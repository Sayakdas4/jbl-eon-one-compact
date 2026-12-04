"""Universal Web & LAN Bridge Server for the JBL EON ONE Compact.

Serves web_ui/index.html to Windows browsers, iPhone Safari (PWA), and any
other device on your LAN, bridging BLE GATT control and live Windows CoreAudio
monitoring over HTTP+JSON.
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import sys
import threading
from typing import Any, Optional

from jbl_eon_compact import (
    DEEP_BASS_EQ_BANDS,
    DEFAULT_SPEAKER_ADDR,
    EonOneCompactClient,
    SpeakerState,
    scan_for_speakers,
)
from win_audio_monitor import WindowsAudioMonitor, WindowsAudioSnapshot

WEB_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "web_ui"


def _local_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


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

    def _require_client(self) -> EonOneCompactClient:
        if not self.client or not self.client.is_connected:
            raise RuntimeError("Speaker is not connected over BLE")
        return self.client

    def handle_command(self, body: dict[str, Any]) -> dict[str, Any]:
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

        c = self._require_client()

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
            self.run_coro(c.set_output_eq_band(int(body["band"]), int(body["freq_hz"]), float(body["gain_db"]), float(body["q"])))
            st = c.state
        elif action == "eq_curve":
            bands = [(int(f), float(g), float(q)) for f, g, q in body["bands"][:8]]
            self.run_coro(c.apply_output_eq_curve(bands, enable=bool(body.get("enabled", True)), verify=True))
            st = c.state
        elif action == "ducking":
            self.run_coro(c.set_ducking(
                enabled=body.get("enabled"),
                threshold=body.get("threshold"),
                range_db=body.get("range"),
                release=body.get("release"),
            ))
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
            async def _opt():
                await c.set_master_mute(False)
                await asyncio.sleep(0.03)
                await c.set_channel_mute(4, False)
                await asyncio.sleep(0.03)
                await c.set_ducking(enabled=False)
                await asyncio.sleep(0.04)
                await c.set_ch4_source(mode == "aux")
                await asyncio.sleep(0.04)
                await c.set_channel_tone(4, bass_db=0.0, treble_db=0.0)
                await asyncio.sleep(0.04)
                for ch in (1, 2, 3):
                    await c.set_channel_volume(ch, 0)
                    await asyncio.sleep(0.03)
                await c.set_channel_volume(4, 22 if mode == "aux" else 17)
                await asyncio.sleep(0.04)
                await c.set_master_volume(26)
                await asyncio.sleep(0.04)
                await c.apply_output_eq_curve(DEEP_BASS_EQ_BANDS, enable=True, verify=True)
                return await c.refresh_all()
            st = self.run_coro(_opt(), timeout=25.0)
            self.add_log("CMD", f"Applied Optimize for {mode.upper()}.")
        else:
            raise ValueError(f"Unknown action: {action}")

        self._on_ble_state(st)
        return {"speaker": _serialize_speaker(self.client, st)}

    def stop(self) -> None:
        self._stop_evt.set()
        if self._ble_thread:
            self.loop.call_soon_threadsafe(self.loop.stop)


def make_handler(runtime: BridgeRuntime):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def _send_json(self, code: int, obj: Any) -> None:
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                html = (WEB_DIR / "index.html").read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return
            if self.path in ("/jbl_logo.png", "/eon_logo.png"):
                img = (WEB_DIR / self.path.lstrip("/")).read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "image/png")
                self.send_header("Cache-Control", "public, max-age=86400")
                self.send_header("Content-Length", str(len(img)))
                self.end_headers()
                self.wfile.write(img)
                return
            if self.path == "/api/state":
                self._send_json(HTTPStatus.OK, runtime.snapshot_payload())
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def do_POST(self) -> None:
            if self.path != "/api/command":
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
    parser = argparse.ArgumentParser(description="JBL EON ONE Compact Universal Web & LAN Bridge")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address (default 0.0.0.0 for LAN/iPhone)")
    parser.add_argument("--port", type=int, default=8765, help="HTTP port (default 8765)")
    args = parser.parse_args()

    runtime = BridgeRuntime(start_workers=True)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(runtime))
    lan_ip = _local_lan_ip()
    print(f"JBL Universal Monitor & Controller running:")
    print(f"  Windows:       http://localhost:{args.port}")
    print(f"  iPhone / LAN:  http://{lan_ip}:{args.port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        runtime.stop()


if __name__ == "__main__":
    main()
