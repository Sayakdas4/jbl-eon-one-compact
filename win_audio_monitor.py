"""Windows CoreAudio, APO/Enhancement, and Playback Endpoint Monitor.

Pure stdlib (ctypes + winreg) monitor for Windows playback devices, real-time
L/R audio peak meters (WASAPI IAudioMeterInformation), master volume/mute,
Nahimic/Realtek APO status, Windows Mono Audio, and JBL Bluetooth endpoints.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass, field
import math
import subprocess
import time
from typing import Optional
import winreg


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_str(cls, s: str) -> "_GUID":
        cleaned = s.strip("{}")
        parts = cleaned.split("-")
        d4 = bytes.fromhex(parts[3] + parts[4])
        return cls(
            int(parts[0], 16),
            int(parts[1], 16),
            int(parts[2], 16),
            (ctypes.c_ubyte * 8)(*d4),
        )


_CLSID_MMDeviceEnumerator = _GUID.from_str("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
_IID_IMMDeviceEnumerator = _GUID.from_str("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
_IID_IAudioEndpointVolume = _GUID.from_str("{5CDF2C82-841E-4546-9722-0CF74078229A}")
_IID_IAudioMeterInformation = _GUID.from_str("{C02216F6-8C67-4B5B-9D00-D008E73E0064}")

_CLSCTX_ALL = 1 | 4 | 16
_COINIT_MULTITHREADED = 0x0


@dataclass
class EndpointInfo:
    guid: str
    device_state: int
    desc: str
    iface: str
    nahimic_tag: Optional[str] = None
    disable_sysfx: Optional[int] = None
    fx_names: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        if self.desc and self.iface:
            return f"{self.desc} ({self.iface})"
        return self.desc or self.iface or self.guid


@dataclass
class WindowsAudioSnapshot:
    default_id: str = ""
    default_guid: str = ""
    default_name: str = "(Unknown)"
    default_iface: str = ""
    volume_pct: Optional[float] = None
    muted: Optional[bool] = None
    peak_total: float = 0.0
    peak_left: float = 0.0
    peak_right: float = 0.0
    mono_audio: Optional[bool] = None
    disable_sysfx: Optional[int] = None
    active_fx: list[str] = field(default_factory=list)
    nahimic_attached: bool = False
    nahimic_running: bool = False
    active_endpoints: list[EndpointInfo] = field(default_factory=list)
    jbl_endpoints: list[EndpointInfo] = field(default_factory=list)
    realtek_endpoint: Optional[EndpointInfo] = None
    error: str = ""


def linear_to_dbfs(val: float, floor_db: float = -60.0) -> float:
    """Convert normalized linear peak [0.0..1.0] to dBFS."""
    if val <= 1e-6:
        return floor_db
    return max(floor_db, min(0.0, 20.0 * math.log10(val)))


def _read_reg(root, path: str, name: str):
    try:
        with winreg.OpenKey(root, path) as k:
            val, _ = winreg.QueryValueEx(k, name)
            return val
    except OSError:
        return None


def _resolve_clsid_name(clsid: str) -> str:
    clean = str(clsid).strip()
    if not clean.startswith("{"):
        clean = "{" + clean + "}"
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, f"CLSID\\{clean}") as k:
            val, _ = winreg.QueryValueEx(k, "")
            return str(val) if val else clean
    except OSError:
        return clean


def _vtbl_fn(ptr: ctypes.c_void_p, index: int, restype, *argtypes):
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return proto(vtbl[index])


def _release_com(ptr: Optional[ctypes.c_void_p]) -> None:
    if ptr and ptr.value:
        try:
            rel = _vtbl_fn(ptr, 2, wintypes.ULONG)
            rel(ptr)
        except Exception:
            pass


def _extract_guid_from_endpoint_id(endpoint_id: str) -> str:
    if not endpoint_id:
        return ""
    if "}.{" in endpoint_id:
        return "{" + endpoint_id.split("}.{", 1)[1]
    return endpoint_id


def inspect_render_endpoints() -> tuple[list[EndpointInfo], list[EndpointInfo], Optional[EndpointInfo], dict[str, EndpointInfo]]:
    """Read Windows MMDevices Audio Render registry for active, JBL, and Realtek endpoints."""
    base = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render"
    active: list[EndpointInfo] = []
    jbl_list: list[EndpointInfo] = []
    realtek_ep: Optional[EndpointInfo] = None
    by_guid: dict[str, EndpointInfo] = {}

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as root:
            count = winreg.QueryInfoKey(root)[0]
            for i in range(count):
                sub = winreg.EnumKey(root, i)
                state = _read_reg(winreg.HKEY_LOCAL_MACHINE, f"{base}\\{sub}", "DeviceState")
                if state is None:
                    continue
                props = f"{base}\\{sub}\\Properties"
                fx = f"{base}\\{sub}\\FxProperties"
                iface = str(_read_reg(winreg.HKEY_LOCAL_MACHINE, props, "{b3f8fa53-0004-438e-9003-51a46e139bfc},6") or "")
                desc = str(_read_reg(winreg.HKEY_LOCAL_MACHINE, props, "{a45c254e-df1c-4efd-8020-67d146a850e0},2") or "")
                nahimic_tag = _read_reg(winreg.HKEY_LOCAL_MACHINE, props, "{9b8844fe-1650-40e5-a5ea-11b8c83821a1},12")
                disable_sysfx = _read_reg(winreg.HKEY_LOCAL_MACHINE, fx, "{1da5d803-d492-4edd-8c23-e0c0ffee7f0e},5")

                fx_clsids: list[str] = []
                for key_id in (13, 14, 15):
                    val = _read_reg(winreg.HKEY_LOCAL_MACHINE, fx, f"{{d04e05a6-594b-4fb6-a80d-01af5eed7d1d}},{key_id}")
                    if isinstance(val, (list, tuple)):
                        fx_clsids.extend(str(x) for x in val if x)
                    elif isinstance(val, str) and val:
                        fx_clsids.append(val)

                fx_names: list[str] = []
                seen_names: set[str] = set()
                for c in fx_clsids:
                    name = _resolve_clsid_name(c)
                    if name not in seen_names:
                        seen_names.add(name)
                        fx_names.append(name)

                ep = EndpointInfo(
                    guid=sub.lower(),
                    device_state=int(state),
                    desc=desc,
                    iface=iface,
                    nahimic_tag=str(nahimic_tag) if nahimic_tag else None,
                    disable_sysfx=int(disable_sysfx) if disable_sysfx is not None else None,
                    fx_names=fx_names,
                )
                by_guid[sub.lower()] = ep
                if state == 1:
                    active.append(ep)
                if "JBL" in iface.upper() or "EON" in iface.upper():
                    jbl_list.append(ep)
                if "REALTEK" in iface.upper() and state == 1 and realtek_ep is None:
                    realtek_ep = ep
    except OSError:
        pass

    return active, jbl_list, realtek_ep, by_guid


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


def _is_process_prefix_running(prefix: str) -> bool:
    kernel32 = ctypes.WinDLL("kernel32")
    snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if not snap or snap == ctypes.c_void_p(-1).value:
        return False
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        if not kernel32.Process32FirstW(snap, ctypes.byref(entry)):
            return False
        target = prefix.lower()
        while True:
            if entry.szExeFile.lower().startswith(target):
                return True
            if not kernel32.Process32NextW(snap, ctypes.byref(entry)):
                break
        return False
    finally:
        kernel32.CloseHandle(snap)


class WindowsAudioMonitor:
    """Thread-safe CoreAudio WASAPI + registry snapshot reader."""

    def __init__(self) -> None:
        self._ole32 = ctypes.WinDLL("ole32")
        self._com_ready_threads: set[int] = set()
        self._last_slow_refresh = 0.0
        self._cached_endpoints: tuple = ([], [], None, {})
        self._cached_nahimic_running = False
        self._cached_mono: Optional[bool] = None

    def _ensure_com(self) -> None:
        import threading

        tid = threading.get_ident()
        if tid not in self._com_ready_threads:
            self._ole32.CoInitializeEx(None, _COINIT_MULTITHREADED)
            self._com_ready_threads.add(tid)

    def _refresh_slow_metadata(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and (now - self._last_slow_refresh) < 2.5:
            return
        self._last_slow_refresh = now
        self._cached_endpoints = inspect_render_endpoints()
        mono = _read_reg(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Multimedia\Audio",
            "AccessibilityMonoMixState",
        )
        self._cached_mono = bool(mono) if mono is not None else None
        self._cached_nahimic_running = _is_process_prefix_running("nahimic")

    def snapshot(self, force_metadata: bool = False) -> WindowsAudioSnapshot:
        """Capture current default playback endpoint, peak meters, volume, and APO state."""
        self._ensure_com()
        self._refresh_slow_metadata(force=force_metadata)
        active, jbl_list, realtek_ep, by_guid = self._cached_endpoints

        snap = WindowsAudioSnapshot(
            mono_audio=self._cached_mono,
            nahimic_running=self._cached_nahimic_running,
            active_endpoints=active,
            jbl_endpoints=jbl_list,
            realtek_endpoint=realtek_ep,
        )

        enumerator = ctypes.c_void_p()
        device = ctypes.c_void_p()
        ep_vol = ctypes.c_void_p()
        meter = ctypes.c_void_p()
        try:
            hr = self._ole32.CoCreateInstance(
                ctypes.byref(_CLSID_MMDeviceEnumerator),
                None,
                _CLSCTX_ALL,
                ctypes.byref(_IID_IMMDeviceEnumerator),
                ctypes.byref(enumerator),
            )
            if hr != 0 or not enumerator:
                snap.error = f"CoCreateInstance failed: {hr:#x}"
                return snap

            get_default = _vtbl_fn(
                enumerator,
                4,
                ctypes.HRESULT,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.POINTER(ctypes.c_void_p),
            )
            hr = get_default(enumerator, 0, 1, ctypes.byref(device))
            if hr != 0 or not device:
                snap.error = f"No default audio render device ({hr:#x})"
                return snap

            get_id = _vtbl_fn(device, 5, ctypes.HRESULT, ctypes.POINTER(ctypes.c_wchar_p))
            dev_id_ptr = ctypes.c_wchar_p()
            if get_id(device, ctypes.byref(dev_id_ptr)) == 0 and dev_id_ptr.value:
                snap.default_id = dev_id_ptr.value
                self._ole32.CoTaskMemFree(dev_id_ptr)

            guid = _extract_guid_from_endpoint_id(snap.default_id).lower()
            snap.default_guid = guid
            ep_info = by_guid.get(guid)
            if ep_info:
                snap.default_name = ep_info.label
                snap.default_iface = ep_info.iface
                snap.disable_sysfx = ep_info.disable_sysfx
                snap.active_fx = list(ep_info.fx_names)
                snap.nahimic_attached = bool(
                    (ep_info.nahimic_tag and "Nahimic" in ep_info.nahimic_tag)
                    or any("Nahimic" in f for f in ep_info.fx_names)
                )

            activate = _vtbl_fn(
                device,
                3,
                ctypes.HRESULT,
                ctypes.POINTER(_GUID),
                wintypes.DWORD,
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_void_p),
            )

            if activate(device, ctypes.byref(_IID_IAudioEndpointVolume), _CLSCTX_ALL, None, ctypes.byref(ep_vol)) == 0 and ep_vol:
                get_scalar = _vtbl_fn(ep_vol, 9, ctypes.HRESULT, ctypes.POINTER(ctypes.c_float))
                get_mute = _vtbl_fn(ep_vol, 15, ctypes.HRESULT, ctypes.POINTER(wintypes.BOOL))
                vol_f = ctypes.c_float()
                mute_b = wintypes.BOOL()
                if get_scalar(ep_vol, ctypes.byref(vol_f)) == 0:
                    snap.volume_pct = round(vol_f.value * 100.0, 1)
                if get_mute(ep_vol, ctypes.byref(mute_b)) == 0:
                    snap.muted = bool(mute_b.value)

            if activate(device, ctypes.byref(_IID_IAudioMeterInformation), _CLSCTX_ALL, None, ctypes.byref(meter)) == 0 and meter:
                get_peak = _vtbl_fn(meter, 3, ctypes.HRESULT, ctypes.POINTER(ctypes.c_float))
                get_cnt = _vtbl_fn(meter, 4, ctypes.HRESULT, ctypes.POINTER(wintypes.UINT))
                get_ch = _vtbl_fn(meter, 5, ctypes.HRESULT, wintypes.UINT, ctypes.POINTER(ctypes.c_float))
                pf = ctypes.c_float()
                if get_peak(meter, ctypes.byref(pf)) == 0:
                    snap.peak_total = float(pf.value)
                cnt = wintypes.UINT()
                if get_cnt(meter, ctypes.byref(cnt)) == 0 and 0 < cnt.value <= 8:
                    arr = (ctypes.c_float * cnt.value)()
                    if get_ch(meter, cnt.value, arr) == 0:
                        snap.peak_left = float(arr[0])
                        snap.peak_right = float(arr[1]) if cnt.value >= 2 else float(arr[0])
                    else:
                        snap.peak_left = snap.peak_total
                        snap.peak_right = snap.peak_total
                else:
                    snap.peak_left = snap.peak_total
                    snap.peak_right = snap.peak_total
        except Exception as exc:
            snap.error = str(exc)
        finally:
            _release_com(meter)
            _release_com(ep_vol)
            _release_com(device)
            _release_com(enumerator)

        return snap


def open_windows_sound_settings() -> None:
    """Open Windows 11/10 Sound Settings to switch devices or disable Audio Enhancements."""
    subprocess.Popen(["cmd", "/c", "start", "", "ms-settings:sound"], creationflags=0x08000000)


def open_classic_sound_panel() -> None:
    """Open classic Windows Sound Playback Properties (mmsys.cpl)."""
    subprocess.Popen(["control", "mmsys.cpl", "sounds"])


if __name__ == "__main__":
    mon = WindowsAudioMonitor()
    s = mon.snapshot(force_metadata=True)
    print(f"Default: {s.default_name}  Vol: {s.volume_pct}%  Muted: {s.muted}")
    print(f"Peaks: total={s.peak_total:.4f} ({linear_to_dbfs(s.peak_total):.1f} dBFS)  L={s.peak_left:.4f}  R={s.peak_right:.4f}")
    print(f"Mono: {s.mono_audio}  DisableSysFX: {s.disable_sysfx}  NahimicAttached: {s.nahimic_attached}  NahimicRunning: {s.nahimic_running}")
    print(f"Active FX: {s.active_fx}")
    if s.realtek_endpoint:
        print(f"Realtek EP: {s.realtek_endpoint.label}  DisableSysFX={s.realtek_endpoint.disable_sysfx}  FX={s.realtek_endpoint.fx_names}")
    print(f"JBL EPs: {[(e.label, e.device_state) for e in s.jbl_endpoints]}")
