"""Windows Desktop Live Monitor & BLE Controller for the JBL EON ONE Compact."""

from __future__ import annotations

import asyncio
from datetime import datetime
import json
import math
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Optional

from jbl_eon_compact import (
    CHANNEL_VOL_DB_MAP,
    DEEP_BASS_EQ_BANDS,
    DEFAULT_SPEAKER_ADDR,
    FLAT_EQ_BANDS,
    FX_DB_MAP,
    MASTER_VOL_DB_MAP,
    OUTPUT_EQ_PRESETS,
    EonOneCompactClient,
    SpeakerState,
    scan_for_speakers,
)
from win_audio_monitor import (
    WindowsAudioMonitor,
    WindowsAudioSnapshot,
    linear_to_dbfs,
    open_classic_sound_panel,
    open_windows_sound_settings,
)

BG = "#11161d"
CARD = "#1a222d"
CARD_ALT = "#212b38"
BORDER = "#293545"
FG = "#e8eef5"
MUTED = "#8fa2b7"
ACCENT = "#ff7a18"
ACCENT_BLUE = "#3da5ff"
GREEN = "#2fd183"
AMBER = "#f5b041"
RED = "#f05454"


class BleWorker:
    """Runs an asyncio event loop in a background thread for bleak."""

    def __init__(self, on_ui_event: Callable[[str, object], None]):
        self.on_ui_event = on_ui_event
        self.loop = asyncio.new_event_loop()
        self.client: Optional[EonOneCompactClient] = None
        self._debounce_handles: dict[str, asyncio.TimerHandle] = {}
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def submit(self, coro) -> None:
        asyncio.run_coroutine_threadsafe(coro, self.loop)

    def submit_debounced(self, key: str, coro_factory: Callable[[], object], delay: float = 0.08) -> None:
        def _schedule():
            old = self._debounce_handles.pop(key, None)
            if old is not None:
                old.cancel()

            def _fire():
                self._debounce_handles.pop(key, None)
                asyncio.ensure_future(coro_factory(), loop=self.loop)

            self._debounce_handles[key] = self.loop.call_later(delay, _fire)

        self.loop.call_soon_threadsafe(_schedule)

    def scan(self) -> None:
        async def _scan():
            try:
                results = await scan_for_speakers(timeout=5.0)
                items = [(dev.address, dev.name or "Unknown", getattr(adv, "rssi", "?")) for dev, adv in results]
                self.on_ui_event("scan_done", items)
            except Exception as exc:
                self.on_ui_event("error", f"Scan failed: {exc}")

        self.submit(_scan())

    def connect(self, address: str) -> None:
        async def _connect():
            try:
                if self.client and self.client.is_connected:
                    await self.client.disconnect()
                self.client = EonOneCompactClient(
                    address,
                    on_state_update=lambda st: self.on_ui_event("state", st),
                    on_event=lambda src, msg: self.on_ui_event("log", (src, msg)),
                )
                st = await self.client.connect(enable_notifications=True)
                self.on_ui_event("connected", st)
            except Exception as exc:
                self.client = None
                self.on_ui_event("error", f"Connection failed: {exc}")

        self.submit(_connect())

    def disconnect(self) -> None:
        async def _disc():
            if self.client:
                try:
                    await self.client.disconnect()
                finally:
                    self.client = None
            self.on_ui_event("disconnected", None)

        self.submit(_disc())

    def stop(self) -> None:
        self.loop.call_soon_threadsafe(self.loop.stop)


class WinAudioWorker:
    """Polls Windows CoreAudio meters and APO status off the UI thread."""

    def __init__(self, on_snapshot: Callable[[WindowsAudioSnapshot], None], interval_s: float = 0.08):
        self.on_snapshot = on_snapshot
        self.interval_s = interval_s
        self._stop_evt = threading.Event()
        self._force_next = False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def trigger_refresh(self) -> None:
        self._force_next = True

    def _run(self) -> None:
        mon = WindowsAudioMonitor()
        while not self._stop_evt.is_set():
            force = self._force_next
            self._force_next = False
            try:
                snap = mon.snapshot(force_metadata=force)
                self.on_snapshot(snap)
            except Exception:
                pass
            self._stop_evt.wait(self.interval_s)

    def stop(self) -> None:
        self._stop_evt.set()


def peaking_eq_db(freq_hz: float, f0: float, gain_db: float, q: float, fs: float = 48000.0) -> float:
    """Standard RBJ peaking EQ biquad magnitude response in dB for visual preview."""
    if abs(gain_db) < 1e-4 or q <= 0 or f0 <= 0 or f0 >= fs * 0.49:
        return 0.0
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * f0 / fs
    alpha = math.sin(w0) / (2.0 * q)
    b0 = 1.0 + alpha * A
    b1 = -2.0 * math.cos(w0)
    b2 = 1.0 - alpha * A
    a0 = 1.0 + alpha / A
    a1 = -2.0 * math.cos(w0)
    a2 = 1.0 - alpha / A

    w = 2.0 * math.pi * freq_hz / fs
    cos_w = math.cos(w)
    cos_2w = math.cos(2.0 * w)
    num = (b0 + b1 * cos_w + b2 * cos_2w) ** 2 + (-b1 * math.sin(w) - b2 * math.sin(2.0 * w)) ** 2
    den = (a0 + a1 * cos_w + a2 * cos_2w) ** 2 + (-a1 * math.sin(w) - a2 * math.sin(2.0 * w)) ** 2
    if den <= 1e-18 or num <= 1e-18:
        return 0.0
    return 10.0 * math.log10(num / den)


def _tone_db_str(raw_step: int) -> str:
    if raw_step > 10:
        return "--"
    return f"{(raw_step - 5) * 1.8:+.1f} dB"


class EonCompactApp(tk.Tk):
    def __init__(self, start_workers: bool = True):
        super().__init__()
        self.title("JBL EON ONE Compact — Live Monitor & BLE Controller")
        self.geometry("1180x800")
        self.minsize(980, 680)
        self.configure(bg=BG)

        self.ui_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self._latest_win_snap: Optional[WindowsAudioSnapshot] = None
        self._win_lock = threading.Lock()
        self.state = SpeakerState()
        self._updating_ui = False
        self.devices_map: dict[str, str] = {}

        # Peak hold state for stereo VU meter
        self._hold_left = 0.0
        self._hold_right = 0.0
        self._hold_left_ts = 0.0
        self._hold_right_ts = 0.0
        self._last_default_dev = ""
        self._last_clip_log_ts = 0.0
        self._last_poll_ts = 0.0
        self._log_paused = False

        if start_workers:
            self.worker: Optional[BleWorker] = BleWorker(lambda kind, payload: self.ui_queue.put((kind, payload)))
            self.win_worker: Optional[WinAudioWorker] = WinAudioWorker(self._on_win_snapshot, interval_s=0.08)
        else:
            self.worker = None
            self.win_worker = None

        self._setup_styles()
        self._build_ui()

        default_label = f"JBL EON1COMP  [{DEFAULT_SPEAKER_ADDR}]  (Saved)"
        self.devices_map[default_label] = DEFAULT_SPEAKER_ADDR
        self.device_combo["values"] = [default_label]
        self.device_combo.current(0)

        if start_workers:
            self.after(60, self._poll_queue)
            self.after(300, self._on_scan)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_win_snapshot(self, snap: WindowsAudioSnapshot) -> None:
        with self._win_lock:
            self._latest_win_snap = snap

    def _setup_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD)
        style.configure("TLabel", background=BG, foreground=FG, font=("Segoe UI", 10))
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=CARD, foreground=MUTED, padding=(14, 7), font=("Segoe UI", 10, "bold"))
        style.map("TNotebook.Tab", background=[("selected", CARD_ALT)], foreground=[("selected", ACCENT)])

    def _build_ui(self) -> None:
        # Top connection & status bar
        top = tk.Frame(self, bg=CARD, padx=14, pady=9, highlightthickness=1, highlightbackground=BORDER)
        top.pack(fill="x", padx=12, pady=(10, 6))

        tk.Label(top, text="JBL EON ONE COMPACT", bg=CARD, fg=ACCENT, font=("Segoe UI", 12, "bold")).pack(side="left", padx=(0, 12))

        self.device_var = tk.StringVar()
        self.device_combo = ttk.Combobox(top, textvariable=self.device_var, width=33, state="readonly")
        self.device_combo.pack(side="left", padx=(0, 6))

        self.scan_btn = self._btn(top, "Scan BLE", self._on_scan, CARD_ALT)
        self.scan_btn.pack(side="left", padx=3)

        self.conn_btn = self._btn(top, "Connect", self._on_toggle_connect, ACCENT, fg="#111")
        self.conn_btn.pack(side="left", padx=3)

        self.refresh_btn = self._btn(top, "Sync Now", self._on_refresh, CARD_ALT)
        self.refresh_btn.pack(side="left", padx=3)

        self.locate_btn = self._btn(top, "Locate", self._on_locate, CARD_ALT)
        self.locate_btn.pack(side="left", padx=3)

        tk.Label(top, text="Auto-Sync:", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(10, 4))
        self.poll_var = tk.StringVar(value="2s")
        poll_cb = ttk.Combobox(top, textvariable=self.poll_var, values=["Off", "1s", "2s", "5s"], width=5, state="readonly")
        poll_cb.pack(side="left", padx=(0, 8))

        self.status_lbl = tk.Label(top, text="BLE Disconnected", bg=CARD, fg=RED, font=("Segoe UI", 10, "bold"))
        self.status_lbl.pack(side="right", padx=(8, 0))

        self.info_lbl = tk.Label(top, text="Battery: --%  |  FW: --  |  Lock: --", bg=CARD, fg=MUTED, font=("Segoe UI", 9))
        self.info_lbl.pack(side="right", padx=10)

        # Tabs
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=12, pady=(0, 10))

        self.monitor_tab = tk.Frame(nb, bg=BG)
        self.mixer_tab = tk.Frame(nb, bg=BG)
        self.eq_tab = tk.Frame(nb, bg=BG)
        self.fx_tab = tk.Frame(nb, bg=BG)

        nb.add(self.monitor_tab, text="Live Monitor")
        nb.add(self.mixer_tab, text="Mixer & Tone")
        nb.add(self.eq_tab, text="8-Band Output EQ")
        nb.add(self.fx_tab, text="Ducking, FX & Lock")

        self._build_monitor_tab()
        self._build_mixer_tab()
        self._build_eq_tab()
        self._build_fx_tab()

    def _btn(self, parent, text: str, cmd, bg: str, fg: str = FG) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=cmd,
            bg=bg,
            fg=fg,
            activebackground=ACCENT_BLUE,
            activeforeground="#111",
            relief="flat",
            padx=10,
            pady=4,
            cursor="hand2",
            font=("Segoe UI", 9, "bold"),
        )

    # ---------------- Live Monitor Tab ----------------
    def _build_monitor_tab(self) -> None:
        paned = tk.Frame(self.monitor_tab, bg=BG)
        paned.pack(fill="both", expand=True, pady=(6, 4))
        paned.columnconfigure(0, weight=1)
        paned.columnconfigure(1, weight=1)
        paned.rowconfigure(0, weight=1)

        # Left column: Windows PC Audio & Signal Path
        pc_card = tk.Frame(paned, bg=CARD, padx=12, pady=10, highlightthickness=1, highlightbackground=BORDER)
        pc_card.grid(row=0, column=0, sticky="nsew", padx=(4, 6), pady=4)

        hdr_l = tk.Frame(pc_card, bg=CARD)
        hdr_l.pack(fill="x", pady=(0, 6))
        tk.Label(hdr_l, text="WINDOWS PC AUDIO PATH (ALWAYS LIVE)", bg=CARD, fg=ACCENT_BLUE, font=("Segoe UI", 10, "bold")).pack(side="left")
        self.pc_path_badge = tk.Label(hdr_l, text="CHECKING...", bg=CARD_ALT, fg=MUTED, font=("Consolas", 9, "bold"), padx=8, pady=2)
        self.pc_path_badge.pack(side="right")

        self.pc_dev_lbl = tk.Label(pc_card, text="Default Device: --", bg=CARD, fg=FG, font=("Segoe UI", 10, "bold"), anchor="w")
        self.pc_dev_lbl.pack(fill="x", pady=2)

        self.pc_vol_lbl = tk.Label(pc_card, text="Win Volume: --%  |  Muted: --  |  Mono Audio: --", bg=CARD, fg=MUTED, font=("Consolas", 9), anchor="w")
        self.pc_vol_lbl.pack(fill="x", pady=(0, 6))

        # Stereo Peak VU Meter Canvas
        self.vu_canvas = tk.Canvas(pc_card, height=96, bg="#0d1218", highlightthickness=1, highlightbackground=BORDER)
        self.vu_canvas.pack(fill="x", pady=(2, 8))

        # APO / Nahimic Diagnostics
        apo_box = tk.Frame(pc_card, bg=CARD_ALT, padx=10, pady=8)
        apo_box.pack(fill="x", pady=(0, 8))
        tk.Label(apo_box, text="APO / Audio Enhancements Inspection", bg=CARD_ALT, fg=ACCENT, font=("Segoe UI", 9, "bold"), anchor="w").pack(fill="x")
        self.apo_active_lbl = tk.Label(apo_box, text="Active Output FX: --", bg=CARD_ALT, fg=FG, font=("Consolas", 9), anchor="w", justify="left", wraplength=500)
        self.apo_active_lbl.pack(fill="x", pady=(2, 2))
        self.apo_realtek_lbl = tk.Label(apo_box, text="Realtek 3.5mm Jack: --", bg=CARD_ALT, fg=MUTED, font=("Consolas", 9), anchor="w", justify="left", wraplength=500)
        self.apo_realtek_lbl.pack(fill="x")

        btn_row = tk.Frame(pc_card, bg=CARD)
        btn_row.pack(fill="x", pady=(0, 8))
        self._btn(btn_row, "Open Win Sound Settings", open_windows_sound_settings, CARD_ALT).pack(side="left", padx=(0, 6))
        self._btn(btn_row, "Classic Sound (Disable APOs)", open_classic_sound_panel, CARD_ALT).pack(side="left", padx=(0, 6))
        self._btn(btn_row, "Refresh Win Devices", lambda: self.win_worker and self.win_worker.trigger_refresh(), CARD_ALT).pack(side="right")

        tk.Label(pc_card, text="Playback Endpoints & Bluetooth Status", bg=CARD, fg=MUTED, font=("Segoe UI", 9, "bold"), anchor="w").pack(fill="x")
        self.ep_text = tk.Text(pc_card, height=6, bg="#0d1218", fg=FG, font=("Consolas", 9), relief="flat", state="disabled", wrap="word")
        self.ep_text.pack(fill="both", expand=True, pady=(4, 0))

        # Right column: JBL Speaker BLE Telemetry & Headroom
        spk_card = tk.Frame(paned, bg=CARD, padx=12, pady=10, highlightthickness=1, highlightbackground=BORDER)
        spk_card.grid(row=0, column=1, sticky="nsew", padx=(6, 4), pady=4)

        hdr_r = tk.Frame(spk_card, bg=CARD)
        hdr_r.pack(fill="x", pady=(0, 6))
        tk.Label(hdr_r, text="JBL SPEAKER LIVE DSP TELEMETRY", bg=CARD, fg=ACCENT, font=("Segoe UI", 10, "bold")).pack(side="left")
        self.headroom_badge = tk.Label(hdr_r, text="WAITING BLE", bg=CARD_ALT, fg=MUTED, font=("Consolas", 9, "bold"), padx=8, pady=2)
        self.headroom_badge.pack(side="right")

        self.headroom_detail_lbl = tk.Label(
            spk_card,
            text="Connect BLE to calculate headroom & monitor live speaker parameters.",
            bg=CARD,
            fg=MUTED,
            font=("Consolas", 9),
            anchor="w",
            justify="left",
            wraplength=520,
        )
        self.headroom_detail_lbl.pack(fill="x", pady=(0, 6))

        # Quick optimize strip
        qbar = tk.Frame(spk_card, bg=CARD)
        qbar.pack(fill="x", pady=(0, 8))
        self._btn(qbar, "Optimize for Bluetooth", self._on_optimize_bt, ACCENT, fg="#111").pack(side="left", padx=(0, 6))
        self._btn(qbar, "Optimize for AUX (+5 dB)", self._on_optimize_aux, ACCENT_BLUE, fg="#111").pack(side="left", padx=(0, 6))
        self._btn(qbar, "Master Safe (-8 dB)", lambda: self._set_master_safe(24), CARD_ALT).pack(side="left")

        # Channel Matrix
        self.matrix_text = tk.Text(spk_card, height=11, bg="#0d1218", fg=FG, font=("Consolas", 9), relief="flat", state="disabled", wrap="none")
        self.matrix_text.pack(fill="both", expand=True, pady=(0, 6))

        self.dsp_summary_lbl = tk.Label(spk_card, text="Output EQ: --  |  Ducking: --  |  FX Return: --", bg=CARD_ALT, fg=FG, font=("Consolas", 9), padx=8, pady=6, anchor="w", justify="left")
        self.dsp_summary_lbl.pack(fill="x")

        # Bottom Live Event Log
        log_card = tk.Frame(self.monitor_tab, bg=CARD, padx=12, pady=8, highlightthickness=1, highlightbackground=BORDER)
        log_card.pack(fill="x", padx=4, pady=(2, 4))

        log_hdr = tk.Frame(log_card, bg=CARD)
        log_hdr.pack(fill="x", pady=(0, 4))
        tk.Label(log_hdr, text="LIVE EVENT & TELEMETRY LOG", bg=CARD, fg=MUTED, font=("Segoe UI", 9, "bold")).pack(side="left")
        self.pause_log_btn = self._btn(log_hdr, "Pause Log", self._toggle_log_pause, CARD_ALT)
        self.pause_log_btn.pack(side="right", padx=3)
        self._btn(log_hdr, "Clear", self._clear_log, CARD_ALT).pack(side="right", padx=3)
        self._btn(log_hdr, "Copy Raw BLE Hex", self._copy_raw_hex, CARD_ALT).pack(side="right", padx=3)

        self.log_text = tk.Text(log_card, height=6, bg="#0d1218", fg="#b8c9dc", font=("Consolas", 8), relief="flat", state="disabled", wrap="word")
        self.log_text.pack(fill="x")

    # ---------------- Mixer Tab ----------------
    def _build_mixer_tab(self) -> None:
        grid = tk.Frame(self.mixer_tab, bg=BG)
        grid.pack(fill="both", expand=True, pady=10)

        self.vol_vars: list[tk.IntVar] = []
        self.vol_db_lbls: list[tk.Label] = []
        self.mute_vars: list[tk.BooleanVar] = []
        self.mute_btns: list[tk.Button] = []

        titles = ["CH1 (Mic/Line)", "CH2 (Mic/Line)", "CH3 (Line/Inst)", "CH4 (BT / AUX)", "MASTER OUT"]
        ch_nums = [1, 2, 3, 4, 0]

        for col, (title, ch_num) in enumerate(zip(titles, ch_nums)):
            is_master = ch_num == 0
            card = tk.Frame(grid, bg=CARD, padx=12, pady=12, highlightthickness=1, highlightbackground=ACCENT if is_master else BORDER)
            card.grid(row=0, column=col, sticky="nsew", padx=6, pady=4)
            grid.columnconfigure(col, weight=1)
            grid.rowconfigure(0, weight=1)

            tk.Label(card, text=title, bg=CARD, fg=ACCENT if is_master else FG, font=("Segoe UI", 10, "bold")).pack(pady=(0, 8))

            db_lbl = tk.Label(card, text="-inf dB", bg=CARD, fg=ACCENT_BLUE, font=("Consolas", 11, "bold"))
            db_lbl.pack(pady=(0, 6))
            self.vol_db_lbls.append(db_lbl)

            var = tk.IntVar(value=0)
            self.vol_vars.append(var)

            scale = tk.Scale(
                card,
                from_=32,
                to=0,
                orient="vertical",
                variable=var,
                command=lambda v, c=ch_num, idx=col: self._on_vol_slide(c, idx, int(v)),
                bg=CARD,
                fg=FG,
                troughcolor=CARD_ALT,
                activebackground=ACCENT,
                highlightthickness=0,
                showvalue=False,
                length=270,
                width=22,
            )
            scale.pack(expand=True, pady=6)

            mvar = tk.BooleanVar(value=False)
            self.mute_vars.append(mvar)
            mbtn = self._btn(card, "MUTE", lambda c=ch_num, idx=col: self._on_toggle_mute(c, idx), CARD_ALT)
            mbtn.pack(fill="x", pady=(8, 0))
            self.mute_btns.append(mbtn)

        # CH4 Source & Tone bar
        ch4_bar = tk.Frame(self.mixer_tab, bg=CARD, padx=14, pady=10, highlightthickness=1, highlightbackground=BORDER)
        ch4_bar.pack(fill="x", padx=6, pady=(4, 4))

        tk.Label(ch4_bar, text="CH4 Input & Tone:", bg=CARD, fg=ACCENT, font=("Segoe UI", 10, "bold")).pack(side="left", padx=(0, 10))
        self.ch4_aux_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            ch4_bar,
            text="AUX Input (unchecked = Bluetooth)",
            variable=self.ch4_aux_var,
            command=self._on_ch4_source,
            bg=CARD,
            fg=FG,
            selectcolor=CARD_ALT,
            activebackground=CARD,
            activeforeground=FG,
        ).pack(side="left", padx=6)

        tk.Label(ch4_bar, text="CH4 Bass:", bg=CARD, fg=MUTED).pack(side="left", padx=(14, 4))
        self.ch4_bass_var = tk.DoubleVar(value=0.0)
        tk.Scale(
            ch4_bar,
            from_=-9.0,
            to=9.0,
            resolution=1.8,
            orient="horizontal",
            variable=self.ch4_bass_var,
            command=lambda v: self._on_ch4_tone("bass", float(v)),
            bg=CARD,
            fg=FG,
            troughcolor=CARD_ALT,
            highlightthickness=0,
            length=120,
        ).pack(side="left", padx=4)

        tk.Label(ch4_bar, text="CH4 Treble:", bg=CARD, fg=MUTED).pack(side="left", padx=(10, 4))
        self.ch4_treble_var = tk.DoubleVar(value=0.0)
        tk.Scale(
            ch4_bar,
            from_=-9.0,
            to=9.0,
            resolution=1.8,
            orient="horizontal",
            variable=self.ch4_treble_var,
            command=lambda v: self._on_ch4_tone("treble", float(v)),
            bg=CARD,
            fg=FG,
            troughcolor=CARD_ALT,
            highlightthickness=0,
            length=120,
        ).pack(side="left", padx=4)

        self._btn(ch4_bar, "Flatten CH4 Tone (0 dB)", self._on_flatten_ch4_tone, CARD_ALT).pack(side="right")

    # ---------------- Output EQ Tab ----------------
    def _build_eq_tab(self) -> None:
        hdr = tk.Frame(self.eq_tab, bg=CARD, padx=14, pady=10, highlightthickness=1, highlightbackground=BORDER)
        hdr.pack(fill="x", padx=6, pady=(10, 8))

        self.eq_enable_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            hdr,
            text="Output EQ ON",
            variable=self.eq_enable_var,
            command=self._on_eq_enable,
            bg=CARD,
            fg=GREEN,
            selectcolor=CARD_ALT,
            activebackground=CARD,
            activeforeground=GREEN,
            font=("Segoe UI", 10, "bold"),
        ).pack(side="left", padx=(0, 14))

        tk.Label(hdr, text="Preset:", bg=CARD, fg=MUTED).pack(side="left", padx=(0, 6))
        self.eq_preset_var = tk.StringVar(value="Custom")
        preset_cb = ttk.Combobox(hdr, textvariable=self.eq_preset_var, values=OUTPUT_EQ_PRESETS, width=14, state="readonly")
        preset_cb.pack(side="left", padx=(0, 12))
        preset_cb.bind("<<ComboboxSelected>>", self._on_eq_preset_select)

        self._btn(hdr, "Apply Deep Bass Preset", self._on_apply_deep_bass, ACCENT, fg="#111").pack(side="left", padx=4)
        self._btn(hdr, "Reset Flat", self._on_apply_flat, CARD_ALT).pack(side="left", padx=4)
        self._btn(hdr, "Save JSON", self._on_save_eq_json, CARD_ALT).pack(side="right", padx=4)
        self._btn(hdr, "Load JSON", self._on_load_eq_json, CARD_ALT).pack(side="right", padx=4)

        self.eq_canvas = tk.Canvas(self.eq_tab, height=200, bg="#0d1218", highlightthickness=1, highlightbackground=BORDER)
        self.eq_canvas.pack(fill="x", padx=6, pady=(0, 8))
        self.eq_canvas.bind("<Configure>", lambda _e: self._draw_eq_curve())

        bands_frame = tk.Frame(self.eq_tab, bg=CARD, padx=12, pady=10, highlightthickness=1, highlightbackground=BORDER)
        bands_frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        headers = ["Band", "Freq (Hz)", "Gain (dB)", "Width / Q", ""]
        for c, text in enumerate(headers):
            tk.Label(bands_frame, text=text, bg=CARD, fg=MUTED, font=("Segoe UI", 9, "bold")).grid(row=0, column=c, padx=8, pady=(0, 6), sticky="w")

        self.band_freq_vars: list[tk.IntVar] = []
        self.band_gain_vars: list[tk.DoubleVar] = []
        self.band_q_vars: list[tk.DoubleVar] = []

        for i in range(8):
            r = i + 1
            tk.Label(bands_frame, text=f"Band {i + 1}", bg=CARD, fg=ACCENT, font=("Segoe UI", 9, "bold")).grid(row=r, column=0, padx=8, pady=4, sticky="w")

            fvar = tk.IntVar(value=FLAT_EQ_BANDS[i][0])
            gvar = tk.DoubleVar(value=FLAT_EQ_BANDS[i][1])
            qvar = tk.DoubleVar(value=FLAT_EQ_BANDS[i][2])
            self.band_freq_vars.append(fvar)
            self.band_gain_vars.append(gvar)
            self.band_q_vars.append(qvar)

            tk.Spinbox(bands_frame, from_=20, to=20000, increment=5, textvariable=fvar, width=9, bg=CARD_ALT, fg=FG, buttonbackground=CARD_ALT, relief="flat").grid(row=r, column=1, padx=8, pady=3)
            tk.Spinbox(bands_frame, from_=-9.0, to=9.0, increment=0.5, format="%.1f", textvariable=gvar, width=8, bg=CARD_ALT, fg=FG, buttonbackground=CARD_ALT, relief="flat").grid(row=r, column=2, padx=8, pady=3)
            tk.Spinbox(bands_frame, from_=0.10, to=16.0, increment=0.10, format="%.2f", textvariable=qvar, width=8, bg=CARD_ALT, fg=FG, buttonbackground=CARD_ALT, relief="flat").grid(row=r, column=3, padx=8, pady=3)

            self._btn(bands_frame, "Send Band", lambda idx=i: self._on_send_band(idx), CARD_ALT).grid(row=r, column=4, padx=8, pady=3)

        self._btn(bands_frame, "Send All 8 Bands", self._on_send_all_bands, ACCENT_BLUE, fg="#111").grid(row=9, column=0, columnspan=5, pady=(10, 2), sticky="ew")

    # ---------------- Ducking, FX & Lock Tab ----------------
    def _build_fx_tab(self) -> None:
        duck_card = tk.Frame(self.fx_tab, bg=CARD, padx=14, pady=12, highlightthickness=1, highlightbackground=BORDER)
        duck_card.pack(fill="x", padx=6, pady=(10, 8))

        tk.Label(duck_card, text="Ducking (Voiceover Priority)", bg=CARD, fg=ACCENT, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 8))

        self.duck_enable_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            duck_card,
            text="Enable Ducking (Keep OFF for full bass music playback)",
            variable=self.duck_enable_var,
            command=self._on_duck_toggle,
            bg=CARD,
            fg=FG,
            selectcolor=CARD_ALT,
            activebackground=CARD,
            activeforeground=FG,
        ).pack(anchor="w", pady=4)

        self.duck_params_lbl = tk.Label(duck_card, text="Threshold: --  |  Range: --  |  Release: --  |  Sensors CH1-3: --", bg=CARD, fg=MUTED, font=("Consolas", 9))
        self.duck_params_lbl.pack(anchor="w", pady=(2, 0))

        fx_card = tk.Frame(self.fx_tab, bg=CARD, padx=14, pady=12, highlightthickness=1, highlightbackground=BORDER)
        fx_card.pack(fill="x", padx=6, pady=6)
        tk.Label(fx_card, text="FX Return & Channel FX Sends", bg=CARD, fg=ACCENT, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 8))

        row = tk.Frame(fx_card, bg=CARD)
        row.pack(fill="x", pady=4)
        tk.Label(row, text="Master FX Return:", bg=CARD, fg=FG).pack(side="left", padx=(0, 8))
        self.fx_ret_var = tk.IntVar(value=32)
        self.fx_ret_lbl = tk.Label(row, text="0 dB", bg=CARD, fg=ACCENT_BLUE, width=8)
        self.fx_ret_lbl.pack(side="right")
        tk.Scale(
            row,
            from_=0,
            to=32,
            orient="horizontal",
            variable=self.fx_ret_var,
            command=lambda v: self._on_fx_return(int(v)),
            bg=CARD,
            fg=FG,
            troughcolor=CARD_ALT,
            highlightthickness=0,
            showvalue=False,
        ).pack(side="left", fill="x", expand=True, padx=8)

        self._btn(fx_card, "Zero All CH1–CH3 FX Sends (Reverb/Chorus/Delay = Off)", self._on_zero_all_fx, CARD_ALT).pack(anchor="w", pady=(10, 0))

        lock_card = tk.Frame(self.fx_tab, bg=CARD, padx=14, pady=12, highlightthickness=1, highlightbackground=BORDER)
        lock_card.pack(fill="x", padx=6, pady=6)
        tk.Label(lock_card, text="Front-Panel Hardware Lock", bg=CARD, fg=ACCENT, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 6))
        self.lock_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            lock_card,
            text="Lock Speaker Physical Knobs (System Lock)",
            variable=self.lock_var,
            command=self._on_lock_toggle,
            bg=CARD,
            fg=FG,
            selectcolor=CARD_ALT,
            activebackground=CARD,
            activeforeground=FG,
        ).pack(anchor="w")

    # ---------------- Event Handlers ----------------
    def _require_client(self) -> Optional[EonOneCompactClient]:
        if not self.worker or not self.worker.client or not self.worker.client.is_connected:
            return None
        return self.worker.client

    def _append_log(self, source: str, msg: str) -> None:
        if self._log_paused:
            return
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] [{source}] {msg}\n"
        self.log_text.config(state="normal")
        self.log_text.insert("end", line)
        line_count = int(self.log_text.index("end-1c").split(".")[0])
        if line_count > 180:
            self.log_text.delete("1.0", f"{line_count - 150}.0")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def _toggle_log_pause(self) -> None:
        self._log_paused = not self._log_paused
        self.pause_log_btn.config(text="Resume Log" if self._log_paused else "Pause Log", bg=AMBER if self._log_paused else CARD_ALT, fg="#111" if self._log_paused else FG)

    def _clear_log(self) -> None:
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.config(state="disabled")

    def _copy_raw_hex(self) -> None:
        payload = json.dumps(self.state.raw_hex, indent=2)
        self.clipboard_clear()
        self.clipboard_append(payload)
        self._append_log("UI", "Copied raw BLE hex dump to clipboard.")

    def _on_scan(self) -> None:
        if not self.worker:
            return
        self.status_lbl.config(text="Scanning BLE...", fg=ACCENT)
        self.worker.scan()

    def _on_toggle_connect(self) -> None:
        if not self.worker:
            return
        if self.worker.client and self.worker.client.is_connected:
            self.worker.disconnect()
            return
        sel = self.device_var.get()
        addr = self.devices_map.get(sel) or DEFAULT_SPEAKER_ADDR
        self.status_lbl.config(text="Connecting...", fg=ACCENT)
        self.worker.connect(addr)

    def _on_refresh(self) -> None:
        c = self._require_client()
        if c and self.worker:
            self.worker.submit(c.refresh_all())

    def _on_locate(self) -> None:
        c = self._require_client()
        if c and self.worker:
            self.worker.submit(c.locate_speaker())
            self._append_log("CMD", "Sent Locate Speaker blink.")

    def _set_master_safe(self, vol_idx: int) -> None:
        c = self._require_client()
        if c and self.worker:
            self.worker.submit(c.set_master_volume(vol_idx))
            self._append_log("CMD", f"Set Master Volume -> {vol_idx} ({MASTER_VOL_DB_MAP[vol_idx]} dB)")

    def _on_optimize_bt(self) -> None:
        c = self._require_client()
        if not c or not self.worker:
            messagebox.showinfo("BLE Not Connected", "Connect to your JBL speaker first to apply Optimize for Bluetooth.")
            return

        async def _apply():
            await c.set_ducking(enabled=False)
            await asyncio.sleep(0.04)
            await c.set_ch4_source(False)
            await asyncio.sleep(0.04)
            await c.set_channel_tone(4, bass_db=0.0, treble_db=0.0)
            await asyncio.sleep(0.04)
            for ch in (1, 2, 3):
                await c.set_channel_volume(ch, 0)
                await asyncio.sleep(0.03)
            await c.set_channel_volume(4, 17)  # -2 dB
            await asyncio.sleep(0.04)
            await c.set_master_volume(26)      # -6 dB
            await asyncio.sleep(0.04)
            await c.apply_output_eq_curve(DEEP_BASS_EQ_BANDS, enable=True, verify=True)
            await c.refresh_all()

        self.worker.submit(_apply())
        self._append_log("CMD", "Applied Optimize for Bluetooth (CH4 -2 dB, Master -6 dB, Deep Bass EQ, Ducking OFF).")

    def _on_optimize_aux(self) -> None:
        c = self._require_client()
        if not c or not self.worker:
            messagebox.showinfo("BLE Not Connected", "Connect to your JBL speaker first to apply Optimize for AUX.")
            return

        async def _apply():
            await c.set_ducking(enabled=False)
            await asyncio.sleep(0.04)
            await c.set_ch4_source(True)
            await asyncio.sleep(0.04)
            await c.set_channel_tone(4, bass_db=0.0, treble_db=0.0)
            await asyncio.sleep(0.04)
            for ch in (1, 2, 3):
                await c.set_channel_volume(ch, 0)
                await asyncio.sleep(0.03)
            await c.set_channel_volume(4, 22)  # +5 dB for lower-voltage 3.5mm analog input
            await asyncio.sleep(0.04)
            await c.set_master_volume(26)      # -6 dB
            await asyncio.sleep(0.04)
            await c.apply_output_eq_curve(DEEP_BASS_EQ_BANDS, enable=True, verify=True)
            await c.refresh_all()

        self.worker.submit(_apply())
        self._append_log("CMD", "Applied Optimize for AUX (CH4 +5 dB, Master -6 dB, Deep Bass EQ, AUX Source).")

    def _on_vol_slide(self, ch_num: int, col_idx: int, val: int) -> None:
        db_map = MASTER_VOL_DB_MAP if ch_num == 0 else CHANNEL_VOL_DB_MAP
        db_val = db_map[val]
        self.vol_db_lbls[col_idx].config(text="-inf dB" if db_val <= -81 else f"{db_val:+d} dB")
        if self._updating_ui:
            return
        c = self._require_client()
        if not c or not self.worker:
            return
        if ch_num == 0:
            self.worker.submit_debounced(f"vol_{ch_num}", lambda: c.set_master_volume(val))
        else:
            self.worker.submit_debounced(f"vol_{ch_num}", lambda: c.set_channel_volume(ch_num, val))

    def _on_toggle_mute(self, ch_num: int, col_idx: int) -> None:
        new_mute = not self.mute_vars[col_idx].get()
        self.mute_vars[col_idx].set(new_mute)
        self._update_mute_btn(col_idx, new_mute)
        c = self._require_client()
        if not c or not self.worker:
            return
        if ch_num == 0:
            self.worker.submit(c.set_master_mute(new_mute))
        else:
            self.worker.submit(c.set_channel_mute(ch_num, new_mute))

    def _update_mute_btn(self, idx: int, muted: bool) -> None:
        self.mute_btns[idx].config(text="MUTED" if muted else "MUTE", bg=RED if muted else CARD_ALT)

    def _on_ch4_source(self) -> None:
        c = self._require_client()
        if c and self.worker and not self._updating_ui:
            self.worker.submit(c.set_ch4_source(self.ch4_aux_var.get()))

    def _on_ch4_tone(self, which: str, db_val: float) -> None:
        c = self._require_client()
        if c and self.worker and not self._updating_ui:
            if which == "bass":
                self.worker.submit_debounced("tone_b", lambda: c.set_channel_tone(4, bass_db=db_val))
            else:
                self.worker.submit_debounced("tone_t", lambda: c.set_channel_tone(4, treble_db=db_val))

    def _on_flatten_ch4_tone(self) -> None:
        self.ch4_bass_var.set(0.0)
        self.ch4_treble_var.set(0.0)
        c = self._require_client()
        if c and self.worker:
            self.worker.submit(c.set_channel_tone(4, bass_db=0.0, treble_db=0.0))

    def _on_eq_enable(self) -> None:
        c = self._require_client()
        if c and self.worker and not self._updating_ui:
            self.worker.submit(c.set_output_eq_enabled(self.eq_enable_var.get()))

    def _on_eq_preset_select(self, _evt=None) -> None:
        c = self._require_client()
        if not c or not self.worker or self._updating_ui:
            return
        name = self.eq_preset_var.get()
        if name in OUTPUT_EQ_PRESETS:
            idx = OUTPUT_EQ_PRESETS.index(name)

            async def _apply():
                await c.set_output_eq_preset(idx)
                await asyncio.sleep(0.12)
                await c.refresh_all()

            self.worker.submit(_apply())

    def _on_apply_deep_bass(self) -> None:
        self._load_curve_to_ui(DEEP_BASS_EQ_BANDS)
        c = self._require_client()
        if c and self.worker:
            self.eq_enable_var.set(True)
            self.eq_preset_var.set("Custom")
            self.worker.submit(c.apply_output_eq_curve(DEEP_BASS_EQ_BANDS, enable=True, verify=True))

    def _on_apply_flat(self) -> None:
        self._load_curve_to_ui(FLAT_EQ_BANDS)
        c = self._require_client()
        if c and self.worker:
            self.worker.submit(c.apply_output_eq_curve(FLAT_EQ_BANDS, enable=self.eq_enable_var.get()))

    def _load_curve_to_ui(self, bands: list[tuple[int, float, float]]) -> None:
        for i, (f, g, q) in enumerate(bands):
            self.band_freq_vars[i].set(f)
            self.band_gain_vars[i].set(g)
            self.band_q_vars[i].set(q)
        self._draw_eq_curve()

    def _on_send_band(self, idx: int) -> None:
        self._draw_eq_curve()
        c = self._require_client()
        if c and self.worker:
            f = int(self.band_freq_vars[idx].get())
            g = float(self.band_gain_vars[idx].get())
            q = float(self.band_q_vars[idx].get())
            self.worker.submit(c.set_output_eq_band(idx, f, g, q))

    def _on_send_all_bands(self) -> None:
        self._draw_eq_curve()
        c = self._require_client()
        if c and self.worker:
            bands = [
                (int(self.band_freq_vars[i].get()), float(self.band_gain_vars[i].get()), float(self.band_q_vars[i].get()))
                for i in range(8)
            ]
            self.worker.submit(c.apply_output_eq_curve(bands, enable=self.eq_enable_var.get()))

    def _on_save_eq_json(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")])
        if not path:
            return
        data = [
            {"band": i + 1, "freq_hz": int(self.band_freq_vars[i].get()), "gain_db": float(self.band_gain_vars[i].get()), "q": float(self.band_q_vars[i].get())}
            for i in range(8)
        ]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def _on_load_eq_json(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not path:
            return
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        bands = [(int(item["freq_hz"]), float(item["gain_db"]), float(item["q"])) for item in data[:8]]
        self._load_curve_to_ui(bands)
        c = self._require_client()
        if c and self.worker:
            self.worker.submit(c.apply_output_eq_curve(bands, enable=self.eq_enable_var.get()))

    def _on_duck_toggle(self) -> None:
        c = self._require_client()
        if c and self.worker and not self._updating_ui:
            self.worker.submit(c.set_ducking(enabled=self.duck_enable_var.get()))

    def _on_fx_return(self, val: int) -> None:
        db_val = FX_DB_MAP[val]
        self.fx_ret_lbl.config(text="-inf dB" if db_val <= -100 else f"{db_val:+d} dB")
        c = self._require_client()
        if c and self.worker and not self._updating_ui:
            self.worker.submit_debounced("fx_ret", lambda: c.set_fx_return(val))

    def _on_zero_all_fx(self) -> None:
        c = self._require_client()
        if not c or not self.worker:
            return

        async def _zero():
            for ch in (1, 2, 3):
                for fx in ("reverb", "chorus", "delay"):
                    await c.set_fx_send(ch, fx, 0)
                    await asyncio.sleep(0.02)
            await c.refresh_all()

        self.worker.submit(_zero())

    def _on_lock_toggle(self) -> None:
        c = self._require_client()
        if c and self.worker and not self._updating_ui:
            self.worker.submit(c.set_system_lock(self.lock_var.get()))

    # ---------------- Renderers (VU Meter, Telemetry, EQ Curve) ----------------
    def _render_windows_audio(self, snap: WindowsAudioSnapshot) -> None:
        if snap.default_name != self._last_default_dev and snap.default_name != "(Unknown)":
            if self._last_default_dev:
                self._append_log("WIN", f"Default audio output changed -> {snap.default_name}")
            self._last_default_dev = snap.default_name

        is_bt = "JBL" in snap.default_name.upper() or "EON" in snap.default_name.upper()
        is_rtk = "REALTEK" in snap.default_name.upper()
        if is_bt and not snap.active_fx:
            self.pc_path_badge.config(text="BT CLEAN PATH", bg=GREEN, fg="#111")
        elif snap.nahimic_attached:
            self.pc_path_badge.config(text="NAHIMIC APO ACTIVE", bg=RED, fg="#fff")
        elif is_rtk and snap.active_fx:
            self.pc_path_badge.config(text="ANALOG + FX", bg=AMBER, fg="#111")
        else:
            self.pc_path_badge.config(text="ACTIVE", bg=CARD_ALT, fg=FG)

        self.pc_dev_lbl.config(text=f"Default Device: {snap.default_name}")
        vol_s = f"{snap.volume_pct:.0f}%" if snap.volume_pct is not None else "--%"
        mute_s = "YES" if snap.muted else ("No" if snap.muted is False else "--")
        mono_s = "ON" if snap.mono_audio else ("Off" if snap.mono_audio is False else "--")
        self.pc_vol_lbl.config(text=f"Win Volume: {vol_s}  |  Muted: {mute_s}  |  Mono Mix: {mono_s}")

        if snap.active_fx:
            fx_str = ", ".join(snap.active_fx)
            self.apo_active_lbl.config(text=f"Active Output FX: {fx_str} (DisableSysFX={snap.disable_sysfx})", fg=AMBER if not snap.nahimic_attached else RED)
        else:
            self.apo_active_lbl.config(text="Active Output FX: None (bit-clean path)", fg=GREEN)

        if snap.realtek_endpoint:
            r_fx = ", ".join(snap.realtek_endpoint.fx_names) if snap.realtek_endpoint.fx_names else "None"
            self.apo_realtek_lbl.config(
                text=f"Realtek 3.5mm ({snap.realtek_endpoint.label}): DisableSysFX={snap.realtek_endpoint.disable_sysfx} | FX: {r_fx}",
                fg=AMBER if snap.realtek_endpoint.fx_names and snap.realtek_endpoint.disable_sysfx != 1 else MUTED,
            )
        else:
            self.apo_realtek_lbl.config(text="Realtek 3.5mm Jack: Not currently active", fg=MUTED)

        # Endpoints summary box
        lines = []
        for ep in snap.active_endpoints:
            mark = "* " if ep.guid == snap.default_guid else "  "
            fx_note = f" [FX:{len(ep.fx_names)}]" if ep.fx_names else " [Clean]"
            lines.append(f"{mark}{ep.label}{fx_note}")
        if snap.jbl_endpoints:
            lines.append("--- Paired JBL Audio Endpoints ---")
            for ep in snap.jbl_endpoints:
                st_txt = "Connected" if ep.device_state == 1 else "Standby/Unplugged"
                lines.append(f"  {ep.label}: {st_txt}")
        self.ep_text.config(state="normal")
        self.ep_text.delete("1.0", "end")
        self.ep_text.insert("1.0", "\n".join(lines) if lines else snap.error or "No active audio endpoints")
        self.ep_text.config(state="disabled")

        # Update VU Meter Canvas
        now = time.monotonic()
        if snap.peak_left >= self._hold_left or (now - self._hold_left_ts) > 1.0:
            self._hold_left = snap.peak_left
            self._hold_left_ts = now
        if snap.peak_right >= self._hold_right or (now - self._hold_right_ts) > 1.0:
            self._hold_right = snap.peak_right
            self._hold_right_ts = now

        if snap.peak_total >= 0.96 and (now - self._last_clip_log_ts) > 3.0:
            self._last_clip_log_ts = now
            self._append_log("PC-CLIP", f"Windows output peaking near 0 dBFS ({linear_to_dbfs(snap.peak_total):.1f} dBFS)!")

        cv = self.vu_canvas
        w = max(cv.winfo_width(), 360)
        h = max(cv.winfo_height(), 90)
        cv.delete("all")
        bar_x0, bar_x1 = 44, w - 74
        bar_w = max(bar_x1 - bar_x0, 80)

        for idx, (label, val, hold) in enumerate([
            ("CH L", snap.peak_left, self._hold_left),
            ("CH R", snap.peak_right, self._hold_right),
        ]):
            y0 = 16 + idx * 34
            y1 = y0 + 18
            cv.create_text(10, (y0 + y1) / 2, text=label, fill=MUTED, anchor="w", font=("Consolas", 9, "bold"))
            cv.create_rectangle(bar_x0, y0, bar_x1, y1, fill="#161f29", outline=BORDER)

            db = linear_to_dbfs(val)
            frac = max(0.0, min(1.0, (db + 60.0) / 60.0))
            fill_x = bar_x0 + frac * bar_w
            color = RED if db > -3.0 else (AMBER if db > -12.0 else GREEN)
            if frac > 0.005:
                cv.create_rectangle(bar_x0, y0, fill_x, y1, fill=color, outline="")

            hold_db = linear_to_dbfs(hold)
            hold_frac = max(0.0, min(1.0, (hold_db + 60.0) / 60.0))
            hx = bar_x0 + hold_frac * bar_w
            if hold_frac > 0.01:
                cv.create_line(hx, y0 - 1, hx, y1 + 1, fill="#ffffff", width=2)

            cv.create_text(w - 8, (y0 + y1) / 2, text=f"{db:5.1f} dB", fill=color if val > 1e-4 else MUTED, anchor="e", font=("Consolas", 9, "bold"))

        # Scale ticks
        for db_mark in (-48, -36, -24, -12, -6, -3, 0):
            tx = bar_x0 + ((db_mark + 60.0) / 60.0) * bar_w
            cv.create_line(tx, 80, tx, 85, fill=MUTED)
            cv.create_text(tx, 90, text=str(db_mark), fill=MUTED, font=("Consolas", 7))

    def _update_monitor_speaker_telemetry(self, st: SpeakerState) -> None:
        # Channel table
        rows = ["CH    VOL          MUTE   BASS     TREBLE   EQ   EXTRA"]
        rows.append("-" * 64)
        for i in range(4):
            v_idx = min(st.channel_vols[i], 32)
            v_db = CHANNEL_VOL_DB_MAP[v_idx]
            v_str = f"{v_idx:2d}({('-inf' if v_db <= -81 else f'{v_db:+d}')}dB)"
            m_str = "MUTE" if st.channel_mutes[i] else " On "
            b_str = _tone_db_str(st.ch_bass[i])
            t_str = _tone_db_str(st.ch_treble[i])
            eq_str = "ON " if st.ch_eq_enabled[i] else "OFF"
            if i < 2:
                ph = "48V" if st.phantom[i] else "   "
                ml = "Line" if st.mic_line[i] else "Mic "
                fx = f"R{st.fx_sends[i][0]}/C{st.fx_sends[i][1]}/D{st.fx_sends[i][2]}"
                extra = f"{ml} {ph} {fx}"
            elif i == 2:
                extra = f"R{st.fx_sends[2][0]}/C{st.fx_sends[2][1]}/D{st.fx_sends[2][2]}"
            else:
                extra = "AUX" if st.ch4_source else "Bluetooth"
            rows.append(f"CH{i+1}  {v_str:<12} {m_str}  {b_str:<8} {t_str:<8} {eq_str}  {extra}")

        m_idx = min(st.master_vol, 32)
        m_db = MASTER_VOL_DB_MAP[m_idx]
        m_vstr = f"{m_idx:2d}({('-inf' if m_db <= -100 else f'{m_db:+d}')}dB)"
        rows.append("-" * 64)
        rows.append(f"MSTR {m_vstr:<12} {'MUTE' if st.master_mute else ' On '}  --       --       {'ON ' if st.eq_enabled else 'OFF'}  Lock={'ON' if st.system_locked else 'OFF'}")

        self.matrix_text.config(state="normal")
        self.matrix_text.delete("1.0", "end")
        self.matrix_text.insert("1.0", "\n".join(rows))
        self.matrix_text.config(state="disabled")

        preset_name = OUTPUT_EQ_PRESETS[st.eq_preset] if 0 <= st.eq_preset < len(OUTPUT_EQ_PRESETS) else str(st.eq_preset)
        max_boost = max((b.gain_db for b in st.eq_bands), default=0.0) if st.eq_enabled else 0.0
        fx_db = FX_DB_MAP[min(st.fx_return, 32)]
        self.dsp_summary_lbl.config(
            text=(
                f"Output EQ: {'ON' if st.eq_enabled else 'OFF'} ({preset_name}, max {max_boost:+.1f} dB)  |  "
                f"FX Ret: {fx_db:+d} dB\n"
                f"Ducking: {'ON' if st.ducking_enabled else 'OFF'} (Thresh={st.ducking_threshold}, Range={st.ducking_range}, Rel={st.ducking_release})  |  "
                f"HPF: {st.speaker_hpf_hz} Hz"
            )
        )

        # Estimate limiter headroom risk for active unmuted channels (focus on CH4 for BT/AUX)
        ch4_db = CHANNEL_VOL_DB_MAP[min(st.channel_vols[3], 32)]
        if st.master_mute or (all(st.channel_mutes) or (m_db <= -80)):
            self.headroom_badge.config(text="MUTED / SILENT", bg=CARD_ALT, fg=MUTED)
            self.headroom_detail_lbl.config(text="Master or channels are muted.", fg=MUTED)
        else:
            net_db = ch4_db + m_db + max(0.0, max_boost)
            if not st.ch4_source:  # Bluetooth 0 dBFS digital path
                if net_db > 0.5:
                    self.headroom_badge.config(text="RED LIMITER RISK", bg=RED, fg="#fff")
                    self.headroom_detail_lbl.config(
                        text=f"BT 0 dBFS Drive: CH4({ch4_db:+d}) + Master({m_db:+d}) + EQ({max_boost:+.1f}) = {net_db:+.1f} dB (>0 dB clips bass drops!). Lower CH4 or Master.",
                        fg=RED,
                    )
                elif net_db > -2.5:
                    self.headroom_badge.config(text="AMBER / TIGHT", bg=AMBER, fg="#111")
                    self.headroom_detail_lbl.config(
                        text=f"BT Peak Sum: {net_db:+.1f} dB (CH4 {ch4_db:+d} + Master {m_db:+d} + EQ {max_boost:+.1f}). Heavy sub drops may tickle limiter.",
                        fg=AMBER,
                    )
                else:
                    self.headroom_badge.config(text="GREEN HEADROOM", bg=GREEN, fg="#111")
                    self.headroom_detail_lbl.config(
                        text=f"Clean BT Headroom: Net Peak Sum {net_db:+.1f} dB (CH4 {ch4_db:+d} + Master {m_db:+d} + EQ {max_boost:+.1f}). Red ring avoided.",
                        fg=GREEN,
                    )
            else:  # AUX analog mode
                if ch4_db < 0:
                    self.headroom_badge.config(text="AUX UNDER-DRIVEN", bg=AMBER, fg="#111")
                    self.headroom_detail_lbl.config(
                        text=f"CH4 is at {ch4_db:+d} dB in AUX mode — low-voltage 3.5mm jacks need +3 to +9 dB here (try 'Optimize for AUX').",
                        fg=AMBER,
                    )
                else:
                    self.headroom_badge.config(text="AUX GAIN OK", bg=GREEN, fg="#111")
                    self.headroom_detail_lbl.config(
                        text=f"AUX Mode: CH4 {ch4_db:+d} dB, Master {m_db:+d} dB, EQ boost {max_boost:+.1f} dB.",
                        fg=GREEN,
                    )

    def _draw_eq_curve(self) -> None:
        cv = self.eq_canvas
        w = max(cv.winfo_width(), 400)
        h = max(cv.winfo_height(), 160)
        cv.delete("all")

        pad_x, pad_y = 36, 18
        plot_w = w - 2 * pad_x
        plot_h = h - 2 * pad_y

        for db in (-12, -6, 0, 6, 12):
            y = pad_y + (12.0 - db) / 24.0 * plot_h
            color = "#3d4f63" if db == 0 else "#1c2633"
            cv.create_line(pad_x, y, w - pad_x, y, fill=color, dash=(2, 3) if db != 0 else None)
            cv.create_text(pad_x - 6, y, text=f"{db:+d}", fill=MUTED, anchor="e", font=("Consolas", 8))

        log_min, log_max = math.log10(20.0), math.log10(20000.0)
        for f in (20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000):
            x = pad_x + (math.log10(f) - log_min) / (log_max - log_min) * plot_w
            cv.create_line(x, pad_y, x, h - pad_y, fill="#1c2633")
            lbl = f"{f // 1000}k" if f >= 1000 else str(f)
            cv.create_text(x, h - 6, text=lbl, fill=MUTED, font=("Consolas", 8))

        bands = [
            (int(self.band_freq_vars[i].get()), float(self.band_gain_vars[i].get()), float(self.band_q_vars[i].get()))
            for i in range(8)
        ]

        pts = []
        steps = 160
        for s in range(steps + 1):
            t = s / steps
            freq = 10.0 ** (log_min + t * (log_max - log_min))
            total_db = sum(peaking_eq_db(freq, f0, g, q) for f0, g, q in bands)
            total_db = max(-12.0, min(12.0, total_db))
            x = pad_x + t * plot_w
            y = pad_y + (12.0 - total_db) / 24.0 * plot_h
            pts.extend([x, y])

        if len(pts) >= 4:
            cv.create_line(*pts, fill=ACCENT, width=2.5, smooth=True)

        for i, (f0, g, _q) in enumerate(bands):
            f_clamped = max(20.0, min(20000.0, float(f0)))
            x = pad_x + (math.log10(f_clamped) - log_min) / (log_max - log_min) * plot_w
            y = pad_y + (12.0 - max(-12.0, min(12.0, g))) / 24.0 * plot_h
            cv.create_oval(x - 5, y - 5, x + 5, y + 5, fill=ACCENT_BLUE, outline="#fff", width=1)
            cv.create_text(x, y - 10, text=str(i + 1), fill=FG, font=("Consolas", 8, "bold"))

    def _apply_state_to_ui(self, st: SpeakerState) -> None:
        self._updating_ui = True
        try:
            self.state = st
            pwr_txt = "AC" if st.ac_power is True else ("BAT" if st.ac_power is False else "?")
            lock_txt = "LOCKED" if st.system_locked else "Unlocked"
            self.info_lbl.config(text=f"Battery: {st.battery_pct}% ({pwr_txt})  |  FW: {st.firmware or '--'}  |  {lock_txt}")

            vols = list(st.channel_vols) + [st.master_vol]
            mutes = list(st.channel_mutes) + [st.master_mute]
            for idx, (v, m) in enumerate(zip(vols, mutes)):
                self.vol_vars[idx].set(v)
                db_map = MASTER_VOL_DB_MAP if idx == 4 else CHANNEL_VOL_DB_MAP
                db_val = db_map[min(v, 32)]
                self.vol_db_lbls[idx].config(text="-inf dB" if db_val <= -81 else f"{db_val:+d} dB")
                self.mute_vars[idx].set(m)
                self._update_mute_btn(idx, m)

            self.ch4_aux_var.set(bool(st.ch4_source))
            if st.ch4_bass <= 10:
                self.ch4_bass_var.set(round((st.ch4_bass - 5) * 1.8, 1))
            if st.ch4_treble <= 10:
                self.ch4_treble_var.set(round((st.ch4_treble - 5) * 1.8, 1))

            self.eq_enable_var.set(st.eq_enabled)
            if 0 <= st.eq_preset < len(OUTPUT_EQ_PRESETS):
                self.eq_preset_var.set(OUTPUT_EQ_PRESETS[st.eq_preset])

            for i, b in enumerate(st.eq_bands[:8]):
                self.band_freq_vars[i].set(b.freq_hz)
                self.band_gain_vars[i].set(b.gain_db)
                self.band_q_vars[i].set(b.q)
            self._draw_eq_curve()

            self.duck_enable_var.set(st.ducking_enabled)
            self.duck_params_lbl.config(
                text=f"Threshold: {st.ducking_threshold}  |  Range: {st.ducking_range}  |  Release: {st.ducking_release}  |  Sensors CH1-3: {st.ducking_sensors}"
            )
            self.fx_ret_var.set(st.fx_return)
            fx_db = FX_DB_MAP[min(st.fx_return, 32)]
            self.fx_ret_lbl.config(text="-inf dB" if fx_db <= -100 else f"{fx_db:+d} dB")
            self.lock_var.set(st.system_locked)

            self._update_monitor_speaker_telemetry(st)
        finally:
            self._updating_ui = False

    def _poll_queue(self) -> None:
        # 1. Drain BLE events
        try:
            while True:
                kind, payload = self.ui_queue.get_nowait()
                if kind == "scan_done":
                    self.devices_map.clear()
                    labels = []
                    for addr, name, rssi in payload:
                        label = f"{name}  [{addr}]  ({rssi} dBm)"
                        self.devices_map[label] = addr
                        labels.append(label)
                    saved_lbl = f"JBL EON1COMP  [{DEFAULT_SPEAKER_ADDR}]  (Saved)"
                    if DEFAULT_SPEAKER_ADDR not in self.devices_map.values():
                        self.devices_map[saved_lbl] = DEFAULT_SPEAKER_ADDR
                        labels.append(saved_lbl)
                    self.device_combo["values"] = labels
                    if labels:
                        self.device_combo.current(0)
                    if payload:
                        self.status_lbl.config(text=f"Found {len(payload)} JBL BLE", fg=ACCENT_BLUE)
                        self._append_log("BLE", f"Scan found {len(payload)} device(s).")
                    else:
                        self.status_lbl.config(text="No JBL found (Saved ready)", fg=AMBER)
                elif kind == "connected":
                    self.status_lbl.config(text="BLE Connected", fg=GREEN)
                    self.conn_btn.config(text="Disconnect", bg=RED, fg="#fff")
                    self._apply_state_to_ui(payload)
                elif kind == "disconnected":
                    self.status_lbl.config(text="BLE Disconnected", fg=RED)
                    self.conn_btn.config(text="Connect", bg=ACCENT, fg="#111")
                    self.headroom_badge.config(text="BLE DISCONNECTED", bg=CARD_ALT, fg=MUTED)
                    self._append_log("BLE", "Disconnected from speaker.")
                elif kind == "state":
                    self._apply_state_to_ui(payload)
                elif kind == "log":
                    src, msg = payload
                    self._append_log(src, msg)
                elif kind == "error":
                    self.status_lbl.config(text="BLE Off / Error", fg=RED)
                    self._append_log("ERR", str(payload))
        except queue.Empty:
            pass

        # 2. Render latest Windows audio snapshot (meters + APO)
        with self._win_lock:
            snap = self._latest_win_snap
            self._latest_win_snap = None
        if snap is not None:
            self._render_windows_audio(snap)

        # 3. Auto-poll connected BLE speaker if enabled
        poll_str = self.poll_var.get()
        if poll_str != "Off" and self.worker and self.worker.client and self.worker.client.is_connected:
            interval = float(poll_str.rstrip("s"))
            now = time.monotonic()
            if (now - self._last_poll_ts) >= interval:
                self._last_poll_ts = now
                self.worker.submit(self.worker.client.refresh_all())

        self.after(70, self._poll_queue)

    def _on_close(self) -> None:
        if self.win_worker:
            self.win_worker.stop()
        if self.worker:
            self.worker.stop()
        self.destroy()


if __name__ == "__main__":
    app = EonCompactApp()
    app.mainloop()
