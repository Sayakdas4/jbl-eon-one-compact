"""Native Windows Desktop App for JBL EON ONE Compact.

Detects the Windows system Light/Dark theme at startup, bridges BLE GATT
control and live Windows CoreAudio monitoring over an in-process localhost
handler on 127.0.0.1, and renders assets/desktop_ui.html inside WebView2.
"""

from __future__ import annotations

import asyncio
import ctypes
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading
from typing import Any, Optional
import winreg

import webview

from jbl_eon_compact import (
    ALLROUNDER_HEAVY_BASS_EQ_BANDS,
    DEFAULT_SPEAKER_ADDR,
    EonOneCompactClient,
    PS5_AUX_EQ_BANDS,
    SpeakerState,
    scan_for_speakers,
)
from win_audio_monitor import WindowsAudioMonitor, WindowsAudioSnapshot


def _asset_path(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


def _windows_uses_light_theme() -> bool:
    try:
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as k:
            val, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
            return bool(val)
    except OSError:
        return False


def _serialize_speaker(client: Optional[EonOneCompactClient], st: SpeakerState) -> dict[str, Any]:
    return {
        "connected": bool(client and client.is_connected),
        "address": client.address if client else DEFAULT_SPEAKER_ADDR,
        "firmware": st.firmware,
        "battery_pct": st.battery_pct,
        "ac_power": st.ac_power,
        "master_vol": st.master_vol,
        "channel_vols": list(st.channel_vols),
        "master_mute": st.master_mute,
        "channel_mutes": list(st.channel_mutes),
        "eq_enabled": st.eq_enabled,
        "eq_preset": st.eq_preset,
        "eq_bands": [
            {"band": b.band, "freq_hz": b.freq_hz, "gain_db": b.gain_db, "q": b.q}
            for b in st.eq_bands
        ],
        "ch4_source": st.ch4_source,
        "ch_bass": list(st.ch_bass),
        "ch_treble": list(st.ch_treble),
        "ch_eq_enabled": list(st.ch_eq_enabled),
        "ch_eq_presets": list(st.ch_eq_presets),
        "mic_line": list(st.mic_line),
        "phantom": list(st.phantom),
        "fx_sends": [list(row) for row in st.fx_sends],
        "ducking_enabled": st.ducking_enabled,
        "ducking_threshold": st.ducking_threshold,
        "ducking_range": st.ducking_range,
        "ducking_release": st.ducking_release,
        "ducking_sensors": list(st.ducking_sensors),
        "fx_return": st.fx_return,
        "system_locked": st.system_locked,
    }


def _serialize_win_audio(snap: Optional[WindowsAudioSnapshot]) -> Optional[dict[str, Any]]:
    if snap is None:
        return None
    rtk_str = ""
    if snap.realtek_endpoint:
        fx = ", ".join(snap.realtek_endpoint.fx_names) if snap.realtek_endpoint.fx_names else "None"
        rtk_str = f"{snap.realtek_endpoint.label} | DisableSysFX={snap.realtek_endpoint.disable_sysfx} | FX: {fx}"
    eps = []
    for ep in snap.active_endpoints:
        mark = "* " if ep.guid == snap.default_guid else "  "
        fx_tag = f" [FX:{len(ep.fx_names)}]" if ep.fx_names else " [Clean]"
        eps.append(f"{mark}{ep.label}{fx_tag}")
    for ep in snap.jbl_endpoints:
        st_txt = "Connected" if ep.device_state == 1 else "Standby"
        eps.append(f"  [BT] {ep.label}: {st_txt}")
    return {
        "default_name": snap.default_name,
        "volume_pct": snap.volume_pct,
        "muted": snap.muted,
        "mono_audio": snap.mono_audio,
        "peak_total": snap.peak_total,
        "peak_left": snap.peak_left,
        "peak_right": snap.peak_right,
        "nahimic_attached": snap.nahimic_attached,
        "active_fx": list(snap.active_fx),
        "realtek_summary": rtk_str,
        "endpoints_summary": eps,
        "error": snap.error,
    }


class BridgeRuntime:
    """Coordinates BLE async operations, Windows CoreAudio polling, and event logs."""

    def __init__(self, start_workers: bool = True):
        self.lock = threading.Lock()
        self._cmd_lock = threading.Lock()
        self.loop = asyncio.new_event_loop()
        self.client: Optional[EonOneCompactClient] = None
        self.state = SpeakerState()
        self.win_snap: Optional[WindowsAudioSnapshot] = None
        self.logs: list[str] = []
        self.saved_devices = [{"name": "JBL EON1COMP (Saved)", "address": DEFAULT_SPEAKER_ADDR}]
        self._stop_evt = threading.Event()
        self._ble_thread: Optional[threading.Thread] = None
        self._win_thread: Optional[threading.Thread] = None

        if start_workers:
            self._ble_thread = threading.Thread(target=self._run_ble_loop, daemon=True)
            self._ble_thread.start()
            self._win_thread = threading.Thread(target=self._run_win_poll, daemon=True)
            self._win_thread.start()

    def add_log(self, source: str, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] [{source}] {msg}"
        with self.lock:
            self.logs.append(line)
            if len(self.logs) > 160:
                self.logs = self.logs[-140:]

    def _run_ble_loop(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def _run_win_poll(self) -> None:
        mon = WindowsAudioMonitor()
        while not self._stop_evt.is_set():
            try:
                snap = mon.snapshot()
                with self.lock:
                    self.win_snap = snap
            except Exception:
                pass
            self._stop_evt.wait(0.12)

    def run_coro(self, coro, timeout: float = 20.0):
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        return fut.result(timeout=timeout)

    def snapshot_payload(self) -> dict[str, Any]:
        with self.lock:
            speaker = _serialize_speaker(self.client, self.state)
            win = _serialize_win_audio(self.win_snap)
            logs = list(self.logs)
            saved = list(self.saved_devices)
        return {
            "speaker": speaker,
            "win_audio": win,
            "logs": logs,
            "saved_devices": saved,
        }

    def _on_ble_state(self, st: SpeakerState) -> None:
        with self.lock:
            self.state = st

    def _require_client(self, auto_connect: bool = False, address: Optional[str] = None) -> EonOneCompactClient:
        if self.client and self.client.is_connected:
            return self.client
        if not auto_connect:
            raise RuntimeError("Speaker is not connected over BLE")
        with self.lock:
            target = address or (self.saved_devices[0]["address"] if self.saved_devices else DEFAULT_SPEAKER_ADDR)

        async def _auto_conn() -> SpeakerState:
            if self.client and self.client.is_connected:
                await self.client.disconnect()
            self.client = EonOneCompactClient(
                target,
                on_state_update=self._on_ble_state,
                on_event=self.add_log,
            )
            return await self.client.connect(enable_notifications=True)

        try:
            st = self.run_coro(_auto_conn(), timeout=22.0)
        except Exception as exc:
            self.client = None
            raise RuntimeError(
                f"Could not connect to speaker BLE ({target}). Ensure speaker is powered ON and close JBL Pro Connect on your phone if open. ({exc})"
            ) from exc
        self._on_ble_state(st)
        return self.client

    def handle_command(self, body: dict[str, Any]) -> dict[str, Any]:
        with self._cmd_lock:
            return self._handle_command_locked(body)

    def _handle_command_locked(self, body: dict[str, Any]) -> dict[str, Any]:
        action = str(body.get("action", ""))
        if action == "scan":
            devs = self.run_coro(scan_for_speakers(timeout=5.0), timeout=12.0)
            items = [
                {"address": d.address, "name": d.name or "Unknown", "rssi": getattr(adv, "rssi", "?")}
                for d, adv in devs
            ]
            with self.lock:
                if items:
                    self.saved_devices = items
            self.add_log("BLE", f"Scan found {len(items)} speaker(s).")
            return {"devices": items}

        if action == "connect":
            addr = str(body.get("address") or DEFAULT_SPEAKER_ADDR)

            async def _conn():
                if self.client and self.client.is_connected:
                    await self.client.disconnect()
                self.client = EonOneCompactClient(
                    addr,
                    on_state_update=self._on_ble_state,
                    on_event=self.add_log,
                )
                return await self.client.connect(enable_notifications=True)

            st = self.run_coro(_conn(), timeout=20.0)
            self._on_ble_state(st)
            return {"speaker": _serialize_speaker(self.client, st)}

        if action == "disconnect":
            async def _disc():
                if self.client:
                    await self.client.disconnect()
                    self.client = None

            self.run_coro(_disc(), timeout=10.0)
            self.add_log("BLE", "Disconnected from speaker.")
            return {"speaker": _serialize_speaker(self.client, self.state)}

        c = self._require_client(
            auto_connect=bool(body.get("auto_connect", action in ("optimize", "eq_curve"))),
            address=body.get("address"),
        )

        if action == "refresh":
            st = self.run_coro(c.refresh_all())
        elif action == "locate":
            self.run_coro(c.locate_speaker())
            self.add_log("CMD", "Sent locate speaker blink.")
            st = c.state
        elif action == "set_vol":
            ch, val = int(body["ch"]), int(body["val"])
            self.run_coro(c.set_master_volume(val) if ch == 0 else c.set_channel_volume(ch, val))
            st = c.state
        elif action == "set_mute":
            ch, muted = int(body["ch"]), bool(body["muted"])
            self.run_coro(c.set_master_mute(muted) if ch == 0 else c.set_channel_mute(ch, muted))
            st = c.state
        elif action == "ch4_source":
            self.run_coro(c.set_ch4_source(bool(body["aux"])))
            st = c.state
        elif action == "set_tone":
            ch, which, db = int(body["ch"]), str(body["which"]), float(body["db"])
            kwargs = {"bass_db": db} if which == "bass" else {"treble_db": db}
            self.run_coro(c.set_channel_tone(ch, **kwargs))
            st = c.state
        elif action == "eq_enable":
            self.run_coro(c.set_output_eq_enabled(bool(body["enabled"])))
            st = c.state
        elif action == "eq_preset":
            async def _preset():
                await c.set_output_eq_preset(int(body["idx"]))
                await asyncio.sleep(0.12)
                return await c.refresh_all()

            st = self.run_coro(_preset())
        elif action == "eq_band":
            self.run_coro(
                c.set_output_eq_band(int(body["band"]), int(body["freq_hz"]), float(body["gain_db"]), float(body["q"]))
            )
            st = c.state
        elif action == "eq_curve":
            bands = [(int(f), float(g), float(q)) for f, g, q in body["bands"][:8]]
            ensure_audible = bool(body.get("ensure_audible", False))

            async def _apply_curve():
                if ensure_audible:
                    await self._ensure_audible(c)
                await c.apply_output_eq_curve(bands, enable=bool(body.get("enabled", True)), verify=True)
                return c.state

            st = self.run_coro(_apply_curve(), timeout=35.0)
            self.add_log("CMD", f"Applied 8-band EQ curve (Master={st.master_vol}, CH4={st.channel_vols[3]}).")
        elif action == "ducking":
            self.run_coro(
                c.set_ducking(
                    enabled=body.get("enabled"),
                    threshold=body.get("threshold"),
                    range_db=body.get("range"),
                    release=body.get("release"),
                )
            )
            st = c.state
        elif action == "ducking_sensor":
            self.run_coro(c.set_ducking_sensor(int(body["ch"]), bool(body["enabled"])))
            st = c.state
        elif action == "ch_eq":
            self.run_coro(c.set_ch_eq_enabled(int(body["ch"]), bool(body["enabled"])))
            st = c.state
        elif action == "ch_preset":
            self.run_coro(c.set_ch_eq_preset(int(body["ch"]), int(body["idx"])))
            st = c.state
        elif action == "phantom":
            self.run_coro(c.set_phantom(int(body["ch"]), bool(body["enabled"])))
            st = c.state
        elif action == "mic_line":
            self.run_coro(c.set_mic_line(int(body["ch"]), bool(body["line"])))
            st = c.state
        elif action == "fx_send":
            self.run_coro(c.set_fx_send(int(body["ch"]), str(body["effect"]), int(body["level"])))
            st = c.state
        elif action == "zero_fx":
            async def _zero():
                for ch in (1, 2, 3):
                    for fx in ("reverb", "chorus", "delay"):
                        await c.set_fx_send(ch, fx, 0)
                        await asyncio.sleep(0.02)
                return await c.refresh_all()

            st = self.run_coro(_zero())
        elif action == "fx_return":
            self.run_coro(c.set_fx_return(int(body["val"])))
            st = c.state
        elif action == "sys_lock":
            self.run_coro(c.set_system_lock(bool(body["locked"])))
            st = c.state
        elif action == "optimize":
            mode = str(body.get("mode", "bt"))
            want_aux = mode == "aux"
            target_curve = PS5_AUX_EQ_BANDS if want_aux else ALLROUNDER_HEAVY_BASS_EQ_BANDS

            async def _opt():
                await c.set_channel_tone(4, bass_db=0.0, treble_db=0.0)
                await asyncio.sleep(0.04)
                for ch in (1, 2, 3):
                    await c.set_channel_volume(ch, 0)
                    await asyncio.sleep(0.03)
                await self._ensure_audible(c, target_master=26, target_ch4=22 if want_aux else 17)
                await c.apply_output_eq_curve(target_curve, enable=True, verify=True)
                return await c.refresh_all()

            st = self.run_coro(_opt(), timeout=35.0)
            self.add_log("CMD", f"Applied {'PS5 AUX' if want_aux else 'BT Music'} config (Master=26, CH4={22 if want_aux else 17}).")
        else:
            raise ValueError(f"Unknown action: {action}")

        self._on_ble_state(st)
        return {"speaker": _serialize_speaker(self.client, st)}

    async def _ensure_audible(
        self,
        c: EonOneCompactClient,
        *,
        target_master: Optional[int] = None,
        target_ch4: Optional[int] = None,
    ) -> None:
        """Unmute only if muted, disable ducking, and ensure audible Master/CH4 levels."""
        if c.state.master_mute:
            await c.set_master_mute(False)
            await asyncio.sleep(0.03)
        if c.state.channel_mutes[3]:
            await c.set_channel_mute(4, False)
            await asyncio.sleep(0.03)
        if c.state.ducking_enabled:
            await c.set_ducking(enabled=False)
            await asyncio.sleep(0.03)
        if target_ch4 is not None:
            await c.set_channel_volume(4, target_ch4)
            await asyncio.sleep(0.03)
        elif c.state.channel_vols[3] < 8:
            await c.set_channel_volume(4, 17)
            await asyncio.sleep(0.03)
        if target_master is not None:
            await c.set_master_volume(target_master)
            await asyncio.sleep(0.03)
        elif c.state.master_vol < 12:
            await c.set_master_volume(26)
            await asyncio.sleep(0.03)

    def stop(self) -> None:
        self._stop_evt.set()
        if self._ble_thread:
            self.loop.call_soon_threadsafe(self.loop.stop)


def make_handler(runtime: BridgeRuntime):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def _send_bytes(self, code: int, content_type: str, data: bytes, cache_control: str = "no-store") -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", cache_control)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _send_json(self, code: int, obj: Any) -> None:
            raw = json.dumps(obj).encode("utf-8")
            self._send_bytes(code, "application/json; charset=utf-8", raw)

        def do_GET(self) -> None:
            route = self.path.split("?", 1)[0]
            if route in ("/", "/index.html"):
                html = _asset_path("assets/desktop_ui.html").read_bytes()
                self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", html)
                return
            if route in ("/assets/jbl_logo.png", "/assets/eon_logo.png"):
                img = _asset_path(route.lstrip("/")).read_bytes()
                self._send_bytes(HTTPStatus.OK, "image/png", img, cache_control="public, max-age=86400")
                return
            if route == "/api/state":
                self._send_json(HTTPStatus.OK, runtime.snapshot_payload())
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def do_POST(self) -> None:
            route = self.path.split("?", 1)[0]
            if route != "/api/command":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                body = json.loads(raw.decode("utf-8"))
                result = runtime.handle_command(body)
                self._send_json(HTTPStatus.OK, result)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

    return Handler


def main() -> None:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("JBL.EONOneCompact.Desktop")
    except Exception:
        pass

    runtime = BridgeRuntime(start_workers=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(runtime))
    port = server.server_address[1]
    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()

    ico = _asset_path("assets/jbl_brand.ico")
    bg_hex = "#F2F2F7" if _windows_uses_light_theme() else "#000000"
    webview.create_window(
        "JBL EON ONE Compact",
        f"http://127.0.0.1:{port}/",
        width=920,
        height=820,
        min_size=(460, 680),
        background_color=bg_hex,
    )

    try:
        webview.start(icon=str(ico) if ico.exists() else None)
    finally:
        server.shutdown()
        server.server_close()
        runtime.stop()


if __name__ == "__main__":
    main()
