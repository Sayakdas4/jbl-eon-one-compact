"""BLE GATT client and protocol codec for the JBL EON ONE Compact (1EFC).

Decoded from JBL Pro Connect v3.00.00.091 (speakerConfig/1efc.json and
libJBLUnifiedApp_arm64-v8a.so). Safe control opcodes only (no OTA/FW/factory reset).
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
import json
import struct
from typing import Callable, Iterable, Optional

from bleak import BleakClient, BleakScanner
from bleak.backends.device import BLEDevice

# BLE Service & Characteristic UUIDs (EON ONE Compact - 1EFC)
SERVICE_DEVICE_INFO = "0000180A-0000-1000-8000-00805F9B34FB"
SERVICE_BATTERY = "0000180F-0000-1000-8000-00805F9B34FB"
SERVICE_AUDIO_CONTROL = "0000FDDF-0000-1000-8000-00805F9B34FB"

CHAR_FIRMWARE_VERSION = "00002A26-0000-1000-8000-00805F9B34FB"
CHAR_BATTERY_LEVEL = "00002A19-0000-1000-8000-00805F9B34FB"
CHAR_POWER_MANAGEMENT = "7DD2F744-16C4-4C58-88A4-0FAFECC78343"

CHAR_VOLUME_MUTE = "40E2B030-1A42-33AA-AD33-D11332244338"
CHAR_OUTPUT_EQ_TUNE = "40E2B030-1A42-33AA-AD33-D22441166546"
CHAR_OUTPUT_EQ_STATUS = "40E2B030-1A42-33AA-AD33-D22441166342"
CHAR_OUTPUT_EQ_PRESET = "40E2B030-1A42-33AA-AD33-D22441188636"

CHAR_CH12_EQ_TUNE = "40E2B030-1A42-33AA-AD33-D33550077369"
CHAR_CH34_EQ_TUNE = "40E2B030-1A42-33AA-AD33-D33550088531"
CHAR_CH_BASS_MID_TREBLE = "40E2B030-1A42-3927-BE66-D88997799567"
CHAR_CH_EQ_STATUS = "40E2B030-1A42-33AA-AD33-D33550055628"
CHAR_CH_EQ_PRESET = "40E2B030-1A42-33AA-AD11-D66666688567"
CHAR_CH4_SOURCE = "40E2B030-1A42-33AA-AD33-D22441177654"

CHAR_CH12_PHANTOM = "40E2B030-1A42-33AA-AD33-D22441122854"
CHAR_CH12_MIC_LINE = "40E2B030-1A42-33AA-AD33-D22441145688"
CHAR_CH13_SENSOR = "40E2B030-1A42-33AA-AD33-D22441199765"

CHAR_FX_SEND = "40E2B030-1A42-33AA-AD33-D22441369741"
CHAR_FX_RETURN = "40E2B030-1A42-33AA-AD33-D22441392745"
CHAR_FX_STATUS = "40E2B030-1A42-33AA-AD33-D22441462477"
CHAR_DUCKING = "40E2B030-1A42-33AA-AD33-D22441199776"
CHAR_PASSTHRU = "40E2B030-1A42-33AA-AD55-D66666622135"
CHAR_TWS = "40E2B030-1A42-33AA-AD33-D113324680BA"
CHAR_SYSTEM_LOCK = "40E2B030-1A42-33AA-AD11-D22222111111"
CHAR_LOCATE_SPEAKER = "40E2B030-1A42-33AA-AD33-D224413021BA"

DEFAULT_SPEAKER_ADDR = "54:B7:E5:E9:F9:B9"

# Lookup tables directly from speakerConfig/1efc.json
MASTER_VOL_DB_MAP = [
    -100, -80, -65, -55, -50, -45, -40, -37, -34, -32, -30,
    -28, -26, -24, -22, -20, -18, -16, -14, -13, -12, -11,
    -10, -9, -8, -7, -6, -5, -4, -3, -2, -1, 0,
]

CHANNEL_VOL_DB_MAP = [
    -81, -80, -65, -55, -47, -39, -31, -25, -20, -17, -14,
    -11, -9, -7, -5, -4, -3, -2, -1, 0, 1, 3, 5, 7, 9,
    11, 13, 15, 17, 19, 21, 23, 26,
]

FX_DB_MAP = [
    -100, -80, -65, -55, -50, -45, -40, -37, -34, -32, -30,
    -28, -26, -24, -22, -20, -18, -16, -14, -13, -12, -11,
    -10, -9, -8, -7, -6, -5, -4, -3, -2, -1, 0,
]

OUTPUT_EQ_PRESETS = [
    "Custom",
    "Flat",
    "Speech",
    "KTV",
    "DJ",
    "Cafe",
    "Brighter",
    "Darker",
]

# Clean-Headroom Thumpy Bass 8-band Output EQ (prevents red DSP limiter on bass drops)
DEEP_BASS_EQ_BANDS = [
    (58, 6.5, 1.50),
    (95, 6.0, 1.70),
    (220, -4.5, 2.20),
    (550, -3.0, 2.20),
    (1500, -1.0, 2.00),
    (3500, -0.5, 2.50),
    (8000, 0.5, 2.00),
    (12500, 1.5, 2.00),
]

# Default All-Rounder Heavy Bass 8-band Output EQ (matches preset_allrounder_heavy_bass.json)
ALLROUNDER_HEAVY_BASS_EQ_BANDS = [
    (58, 8.5, 1.50),
    (95, 8.0, 1.70),
    (220, -3.5, 2.20),
    (550, -2.0, 2.20),
    (1500, 0.5, 2.00),
    (3500, 0.5, 2.50),
    (8000, 2.0, 2.00),
    (12500, 3.0, 2.00),
]

# PS5 3.5mm AUX Cinema & Game EQ (sub-bass punch + clear voice/footsteps)
PS5_AUX_EQ_BANDS = [
    (58, 6.5, 1.50),
    (95, 6.0, 1.70),
    (220, -3.0, 2.20),
    (550, -1.0, 2.20),
    (1500, 0.5, 2.00),
    (3500, 1.0, 2.50),
    (8000, 1.5, 2.00),
    (12500, 2.0, 2.00),
]

FLAT_EQ_BANDS = [
    (125, 0.0, 1.41),
    (250, 0.0, 1.41),
    (500, 0.0, 1.41),
    (1000, 0.0, 1.41),
    (2000, 0.0, 1.41),
    (4000, 0.0, 1.41),
    (8000, 0.0, 1.41),
    (16000, 0.0, 1.41),
]


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


@dataclass
class EqBand:
    """Single parametric EQ band."""
    band: int  # 0..7 for Output EQ, 0..3 for Channel EQ
    freq_hz: int
    gain_db: float
    q: float


@dataclass
class SpeakerState:
    """Snapshot of speaker parameters."""
    firmware: str = ""
    battery_pct: int = 0
    ac_power: Optional[bool] = None
    master_vol: int = 0
    channel_vols: list[int] = None  # len 4
    master_mute: bool = False
    channel_mutes: list[bool] = None  # len 4
    eq_enabled: bool = False
    eq_preset: int = 0
    eq_bands: list[EqBand] = None  # len 8
    ch4_source: int = 0
    ducking_enabled: bool = False
    ducking_threshold: int = 3
    ducking_range: int = 60
    ducking_release: int = 0
    fx_return: int = 32
    ch4_bass: int = 5
    ch4_treble: int = 5
    ch_bass: list[int] = None          # len 4 (0..10, 5 = 0.0 dB)
    ch_treble: list[int] = None        # len 4 (0..10, 5 = 0.0 dB)
    ch_eq_enabled: list[bool] = None   # len 4
    ch_eq_presets: list[int] = None    # len 4
    fx_sends: list[list[int]] = None   # 3x3: CH1..CH3 x [reverb, chorus, delay]
    fx_status: list[bool] = None       # [reverb, chorus, delay, all]
    phantom: list[bool] = None         # CH1..CH2
    mic_line: list[int] = None         # CH1..CH2 (0/1)
    ducking_sensors: list[bool] = None # CH1..CH3
    system_locked: bool = False
    tws_status: int = 0
    passthru_enabled: bool = True
    speaker_hpf_hz: int = 20000
    raw_hex: dict[str, str] = None

    def __post_init__(self):
        if self.channel_vols is None:
            self.channel_vols = [0, 0, 0, 0]
        if self.channel_mutes is None:
            self.channel_mutes = [False, False, False, False]
        if self.eq_bands is None:
            self.eq_bands = [
                EqBand(i, f, g, q) for i, (f, g, q) in enumerate(FLAT_EQ_BANDS)
            ]
        if self.ch_bass is None:
            self.ch_bass = [5, 5, 5, 5]
        if self.ch_treble is None:
            self.ch_treble = [5, 5, 5, 5]
        if self.ch_eq_enabled is None:
            self.ch_eq_enabled = [True, True, True, True]
        if self.ch_eq_presets is None:
            self.ch_eq_presets = [0, 0, 0, 0]
        if self.fx_sends is None:
            self.fx_sends = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]
        if self.fx_status is None:
            self.fx_status = [False, False, False, False]
        if self.phantom is None:
            self.phantom = [False, False]
        if self.mic_line is None:
            self.mic_line = [0, 0]
        if self.ducking_sensors is None:
            self.ducking_sensors = [True, True, True]
        if self.raw_hex is None:
            self.raw_hex = {}


# ---------------------------------------------------------------------------
# Pure Packet Encoders & Decoders
# ---------------------------------------------------------------------------

def encode_volume_or_mute(channel_num: int, is_mute: bool, value: int) -> bytes:
    """Encode a 6-byte write packet for CHAR_VOLUME_MUTE.

    channel_num: 0 = Master, 1..4 = CH1..CH4
    is_mute: False = Volume (0..32), True = Mute (0/1)
    """
    if not 0 <= channel_num <= 4:
        raise ValueError(f"channel_num must be 0..4, got {channel_num}")
    param_type = 1 if is_mute else 0
    clamped = int(_clamp(value, 0, 1 if is_mute else 32))
    return bytes([channel_num, param_type, clamped, 0, 0, 0])


def decode_volume_mute_read(payload: bytes) -> dict:
    """Decode the 10-byte read response from CHAR_VOLUME_MUTE."""
    if len(payload) < 10:
        raise ValueError(f"Expected >= 10 bytes for volume/mute read, got {len(payload)}")
    return {
        "master_vol": payload[0],
        "channel_vols": list(payload[1:5]),
        "master_mute": payload[5] == 1,
        "channel_mutes": [b == 1 for b in payload[6:10]],
    }


def decode_volume_mute_notify(payload: bytes) -> Optional[dict]:
    """Decode a 6-byte notification from CHAR_VOLUME_MUTE."""
    if len(payload) < 3:
        return None
    return {
        "channel_num": payload[0],
        "is_mute": bool(payload[1]),
        "value": payload[2],
    }


def encode_gain_db(gain_db: float) -> int:
    """Convert -9.0..+9.0 dB to wire byte 0..180 (0.1 dB steps, 0 dB = 90)."""
    clamped = _clamp(gain_db, -9.0, 9.0)
    return int(_clamp(round((clamped + 9.0) * 10.0), 0, 180))


def decode_gain_db(raw_byte: int) -> float:
    return round((raw_byte * 0.1) - 9.0, 1)


def encode_q(q: float) -> int:
    """Convert Q (0.01..16.00) to Big-Endian uint16 (1..1600)."""
    return int(_clamp(round(q * 100.0), 1, 1600))


def decode_q(raw_q: int) -> float:
    return round(raw_q * 0.01, 2)


def encode_output_eq_band(band: int, gain_db: float, freq_hz: int, q: float) -> bytes:
    """Encode a 6-byte write packet for CHAR_OUTPUT_EQ_TUNE."""
    if not 0 <= band <= 7:
        raise ValueError(f"Output EQ band must be 0..7, got {band}")
    g_byte = encode_gain_db(gain_db)
    f_val = int(_clamp(round(freq_hz), 20, 20000))
    q_val = encode_q(q)
    return struct.pack(">BBHH", band, g_byte, f_val, q_val)


def decode_output_eq_read(payload: bytes) -> list[EqBand]:
    """Decode the 40-byte read response (8 bands x 5 bytes) from CHAR_OUTPUT_EQ_TUNE."""
    if len(payload) == 40:
        bands = []
        for idx in range(8):
            g_raw, freq_hz, q_raw = struct.unpack_from(">BHH", payload, idx * 5)
            bands.append(EqBand(idx, freq_hz, decode_gain_db(g_raw), decode_q(q_raw)))
        return bands
    if len(payload) == 48:
        bands = []
        for idx in range(8):
            band_no, g_raw, freq_hz, q_raw = struct.unpack_from(">BBHH", payload, idx * 6)
            bands.append(EqBand(band_no, freq_hz, decode_gain_db(g_raw), decode_q(q_raw)))
        return bands
    raise ValueError(f"Unexpected Output EQ read payload length: {len(payload)}")


def decode_output_eq_notify(payload: bytes) -> Optional[EqBand]:
    if len(payload) != 6:
        return None
    band_no, g_raw, freq_hz, q_raw = struct.unpack(">BBHH", payload)
    return EqBand(band_no, freq_hz, decode_gain_db(g_raw), decode_q(q_raw))


def encode_channel_tone(channel_idx: int, param: str, db_value: float) -> bytes:
    """Encode 3-byte write packet for CHAR_CH_BASS_MID_TREBLE.

    channel_idx: 0..3 (CH1..CH4)
    param: 'bass' (0) or 'treble' (2)
    db_value: -9.0..+9.0 dB (mapped to 0..10 in 1.8 dB steps; 5 = 0 dB)
    """
    if not 0 <= channel_idx <= 3:
        raise ValueError("channel_idx must be 0..3")
    param_map = {"bass": 0, "mid": 1, "treble": 2}
    if param not in param_map:
        raise ValueError(f"Unknown tone param {param}")
    step_val = int(_clamp(round((db_value + 9.0) / 1.8), 0, 10))
    return bytes([channel_idx, param_map[param], step_val])


def encode_ducking(param_name: str, value: int) -> bytes:
    """Encode 2-byte write packet for CHAR_DUCKING."""
    names = ["threshold", "range", "release", "status"]
    if param_name not in names:
        raise ValueError(f"Unknown ducking param {param_name}")
    limits = {"threshold": (0, 10), "range": (0, 80), "release": (1, 200), "status": (0, 1)}
    lo, hi = limits[param_name]
    return bytes([names.index(param_name), int(_clamp(value, lo, hi))])


def encode_fx_send(channel_idx: int, effect: str, level: int) -> bytes:
    """Encode 3-byte write packet for CHAR_FX_SEND (CH1..CH3)."""
    if not 0 <= channel_idx <= 2:
        raise ValueError("FX sends are available on CH1..CH3 (0..2)")
    effects = ["reverb", "chorus", "delay"]
    if effect not in effects:
        raise ValueError(f"Unknown effect {effect}")
    return bytes([channel_idx, effects.index(effect), int(_clamp(level, 0, 32))])


# ---------------------------------------------------------------------------
# Async BLE Client
# ---------------------------------------------------------------------------

def is_eon_one_compact(device: BLEDevice, adv_data=None) -> bool:
    name = (device.name or "").upper()
    if "EON1COMP" in name or "EON ONE COMPACT" in name:
        return True
    if adv_data is not None:
        mdata = getattr(adv_data, "manufacturer_data", {}) or {}
        for mfg_id, raw in mdata.items():
            # Harman/JBL may place 0x1EFC in company ID or payload bytes
            if mfg_id == 0x1EFC or b"\x1e\xfc" in raw or b"\xfc\x1e" in raw:
                return True
        uuids = [u.upper() for u in (getattr(adv_data, "service_uuids", []) or [])]
        if SERVICE_AUDIO_CONTROL in uuids:
            return True
    return False


async def scan_for_speakers(timeout: float = 6.0) -> list[tuple[BLEDevice, object]]:
    """Scan for nearby JBL BLE speakers, prioritizing EON ONE Compact matches."""
    found = await BleakScanner.discover(timeout=timeout, return_adv=True)
    matches = []
    others = []
    for dev, adv in found.values():
        if is_eon_one_compact(dev, adv):
            matches.append((dev, adv))
        elif dev.name and ("JBL" in dev.name.upper() or "EON" in dev.name.upper()):
            others.append((dev, adv))
    return matches + others


class EonOneCompactClient:
    """High-level async BLE GATT controller for the JBL EON ONE Compact."""

    def __init__(
        self,
        address: str,
        on_state_update: Optional[Callable[[SpeakerState], None]] = None,
        on_event: Optional[Callable[[str, str], None]] = None,
    ):
        self.address = address
        self.client: Optional[BleakClient] = None
        self.state = SpeakerState()
        self.on_state_update = on_state_update
        self.on_event = on_event
        self._vol_packet_len: Optional[int] = None

    def _log_event(self, source: str, msg: str) -> None:
        if self.on_event:
            self.on_event(source, msg)

    @property
    def is_connected(self) -> bool:
        return self.client is not None and self.client.is_connected

    async def connect(self, enable_notifications: bool = True) -> SpeakerState:
        self.client = BleakClient(self.address, timeout=15.0)
        await self.client.connect()
        await self.refresh_all()
        if enable_notifications:
            for char_uuid in (
                CHAR_VOLUME_MUTE,
                CHAR_OUTPUT_EQ_TUNE,
                CHAR_OUTPUT_EQ_STATUS,
                CHAR_OUTPUT_EQ_PRESET,
                CHAR_CH4_SOURCE,
                CHAR_CH_BASS_MID_TREBLE,
                CHAR_CH_EQ_STATUS,
                CHAR_CH_EQ_PRESET,
                CHAR_CH12_PHANTOM,
                CHAR_CH12_MIC_LINE,
                CHAR_CH13_SENSOR,
                CHAR_FX_SEND,
                CHAR_FX_RETURN,
                CHAR_FX_STATUS,
                CHAR_BATTERY_LEVEL,
                CHAR_POWER_MANAGEMENT,
                CHAR_DUCKING,
                CHAR_SYSTEM_LOCK,
            ):
                try:
                    await self.client.start_notify(char_uuid, self._handle_notify)
                except Exception:
                    pass
        self._log_event("BLE", f"Connected to {self.address} (FW {self.state.firmware})")
        return self.state

    async def disconnect(self) -> None:
        if self.client and self.client.is_connected:
            await self.client.disconnect()
        self.client = None

    async def _read(self, uuid: str) -> bytes:
        assert self.client is not None
        return bytes(await self.client.read_gatt_char(uuid))

    async def _write(self, uuid: str, data: bytes) -> None:
        assert self.client is not None
        await self.client.write_gatt_char(uuid, data, response=True)

    def _emit(self) -> None:
        if self.on_state_update:
            self.on_state_update(self.state)

    def _handle_notify(self, sender, data: bytearray) -> None:
        uuid = getattr(sender, "uuid", str(sender)).upper()
        raw = bytes(data)
        if uuid == CHAR_VOLUME_MUTE:
            info = decode_volume_mute_notify(raw)
            if info:
                ch = info["channel_num"]
                if ch == 0:
                    if info["is_mute"]:
                        self.state.master_mute = bool(info["value"])
                        self._log_event("NOTIFY", f"Master Mute -> {self.state.master_mute}")
                    else:
                        self.state.master_vol = info["value"]
                        self._log_event("NOTIFY", f"Master Vol -> {info['value']} ({MASTER_VOL_DB_MAP[min(info['value'], 32)]} dB)")
                elif 1 <= ch <= 4:
                    if info["is_mute"]:
                        self.state.channel_mutes[ch - 1] = bool(info["value"])
                        self._log_event("NOTIFY", f"CH{ch} Mute -> {self.state.channel_mutes[ch - 1]}")
                    else:
                        self.state.channel_vols[ch - 1] = info["value"]
                        self._log_event("NOTIFY", f"CH{ch} Vol -> {info['value']} ({CHANNEL_VOL_DB_MAP[min(info['value'], 32)]} dB)")
        elif uuid == CHAR_OUTPUT_EQ_TUNE:
            band = decode_output_eq_notify(raw)
            if band and 0 <= band.band < 8:
                self.state.eq_bands[band.band] = band
                self._log_event("NOTIFY", f"EQ Band {band.band + 1} -> {band.freq_hz} Hz {band.gain_db:+.1f} dB Q{band.q:.2f}")
        elif uuid == CHAR_OUTPUT_EQ_STATUS and raw:
            self.state.eq_enabled = bool(raw[0])
            self._log_event("NOTIFY", f"Output EQ Enabled -> {self.state.eq_enabled}")
        elif uuid == CHAR_OUTPUT_EQ_PRESET and raw:
            self.state.eq_preset = raw[0]
            pname = OUTPUT_EQ_PRESETS[raw[0]] if raw[0] < len(OUTPUT_EQ_PRESETS) else str(raw[0])
            self._log_event("NOTIFY", f"Output EQ Preset -> {pname}")
        elif uuid == CHAR_CH4_SOURCE and raw:
            self.state.ch4_source = raw[0]
            self._log_event("NOTIFY", f"CH4 Source -> {'AUX' if raw[0] else 'Bluetooth'}")
        elif uuid == CHAR_CH_BASS_MID_TREBLE and len(raw) >= 3:
            ch_idx, param_idx, val = raw[0], raw[1], raw[2]
            if 0 <= ch_idx < 4 and 0 <= val <= 10:
                if param_idx == 0:
                    self.state.ch_bass[ch_idx] = val
                    if ch_idx == 3:
                        self.state.ch4_bass = val
                elif param_idx == 2:
                    self.state.ch_treble[ch_idx] = val
                    if ch_idx == 3:
                        self.state.ch4_treble = val
                self._log_event("NOTIFY", f"CH{ch_idx + 1} Tone param={param_idx} val={val} ({(val - 5) * 1.8:+.1f} dB)")
        elif uuid == CHAR_CH_EQ_STATUS and len(raw) >= 2:
            if 0 <= raw[0] < 4:
                self.state.ch_eq_enabled[raw[0]] = bool(raw[1])
                self._log_event("NOTIFY", f"CH{raw[0] + 1} EQ -> {bool(raw[1])}")
        elif uuid == CHAR_CH_EQ_PRESET and len(raw) >= 2:
            if 0 <= raw[0] < 4:
                self.state.ch_eq_presets[raw[0]] = raw[1]
        elif uuid == CHAR_CH12_PHANTOM and len(raw) >= 2:
            if 0 <= raw[0] < 2:
                self.state.phantom[raw[0]] = bool(raw[1])
                self._log_event("NOTIFY", f"CH{raw[0] + 1} Phantom 48V -> {bool(raw[1])}")
        elif uuid == CHAR_CH12_MIC_LINE and len(raw) >= 2:
            if 0 <= raw[0] < 2:
                self.state.mic_line[raw[0]] = raw[1]
                self._log_event("NOTIFY", f"CH{raw[0] + 1} Mode -> {'Line' if raw[1] else 'Mic'}")
        elif uuid == CHAR_FX_SEND and len(raw) >= 3:
            if 0 <= raw[0] < 3 and 0 <= raw[1] < 3:
                self.state.fx_sends[raw[0]][raw[1]] = raw[2]
        elif uuid == CHAR_FX_RETURN and raw:
            self.state.fx_return = raw[0]
            self._log_event("NOTIFY", f"FX Return -> {raw[0]}")
        elif uuid == CHAR_FX_STATUS and len(raw) >= 2:
            if 0 <= raw[0] < 4:
                self.state.fx_status[raw[0]] = bool(raw[1])
        elif uuid == CHAR_DUCKING and len(raw) >= 2:
            idx, val = raw[0], raw[1]
            if idx == 0:
                self.state.ducking_threshold = val
            elif idx == 1:
                self.state.ducking_range = val
            elif idx == 2:
                self.state.ducking_release = val
            elif idx == 3:
                self.state.ducking_enabled = bool(val)
                self._log_event("NOTIFY", f"Ducking -> {bool(val)}")
        elif uuid == CHAR_SYSTEM_LOCK and raw:
            self.state.system_locked = bool(raw[0])
            self._log_event("NOTIFY", f"System Lock -> {self.state.system_locked}")
        elif uuid == CHAR_BATTERY_LEVEL and raw:
            self.state.battery_pct = raw[0]
            self._log_event("NOTIFY", f"Battery -> {raw[0]}%")
        elif uuid == CHAR_POWER_MANAGEMENT and len(raw) >= 2:
            self.state.ac_power = bool(raw[0])
            self._log_event("NOTIFY", f"Power -> {'AC' if self.state.ac_power else 'Battery'}")
        self._emit()

    async def refresh_all(self) -> SpeakerState:
        """Read current volume, EQ, battery, firmware, and mixer state from the speaker."""
        try:
            fw = await self._read(CHAR_FIRMWARE_VERSION)
            self.state.firmware = fw.decode("utf-8", errors="ignore").strip("\x00 ")
        except Exception:
            pass

        try:
            bat = await self._read(CHAR_BATTERY_LEVEL)
            if bat:
                self.state.battery_pct = bat[0]
        except Exception:
            pass

        try:
            pwr = await self._read(CHAR_POWER_MANAGEMENT)
            if len(pwr) >= 2:
                self.state.ac_power = bool(pwr[0])
        except Exception:
            pass

        vol_raw = await self._read(CHAR_VOLUME_MUTE)
        vol_info = decode_volume_mute_read(vol_raw)
        self.state.master_vol = vol_info["master_vol"]
        self.state.channel_vols = vol_info["channel_vols"]
        self.state.master_mute = vol_info["master_mute"]
        self.state.channel_mutes = vol_info["channel_mutes"]

        eq_status = await self._read(CHAR_OUTPUT_EQ_STATUS)
        if eq_status:
            self.state.eq_enabled = bool(eq_status[0])

        eq_preset = await self._read(CHAR_OUTPUT_EQ_PRESET)
        if eq_preset:
            self.state.eq_preset = eq_preset[0]

        eq_raw = await self._read(CHAR_OUTPUT_EQ_TUNE)
        self.state.eq_bands = decode_output_eq_read(eq_raw)

        try:
            src = await self._read(CHAR_CH4_SOURCE)
            if src:
                self.state.ch4_source = src[0]
        except Exception:
            pass

        try:
            duck = await self._read(CHAR_DUCKING)
            if len(duck) >= 4:
                self.state.ducking_threshold = duck[0]
                self.state.ducking_range = duck[1]
                self.state.ducking_release = duck[2]
                self.state.ducking_enabled = bool(duck[3])
        except Exception:
            pass

        try:
            fxr = await self._read(CHAR_FX_RETURN)
            if fxr:
                self.state.fx_return = fxr[0]
                self.state.raw_hex["fx_return"] = fxr.hex(" ")
        except Exception:
            pass

        try:
            fxs = await self._read(CHAR_FX_SEND)
            self.state.raw_hex["fx_send"] = fxs.hex(" ")
            if len(fxs) >= 9:
                self.state.fx_sends = [list(fxs[0:3]), list(fxs[3:6]), list(fxs[6:9])]
        except Exception:
            pass

        try:
            fxst = await self._read(CHAR_FX_STATUS)
            self.state.raw_hex["fx_status"] = fxst.hex(" ")
            if len(fxst) >= 4:
                self.state.fx_status = [bool(b) for b in fxst[:4]]
        except Exception:
            pass

        try:
            tone = await self._read(CHAR_CH_BASS_MID_TREBLE)
            self.state.raw_hex["ch_bass_mid_treble"] = tone.hex(" ")
            if len(tone) >= 12:
                self.state.ch_bass = [tone[i * 3] for i in range(4)]
                self.state.ch_treble = [tone[i * 3 + 2] for i in range(4)]
                self.state.ch4_bass = self.state.ch_bass[3]
                self.state.ch4_treble = self.state.ch_treble[3]
        except Exception:
            pass

        try:
            cheq = await self._read(CHAR_CH_EQ_STATUS)
            self.state.raw_hex["ch_eq_status"] = cheq.hex(" ")
            if len(cheq) >= 4:
                self.state.ch_eq_enabled = [bool(b) for b in cheq[:4]]
        except Exception:
            pass

        try:
            chpr = await self._read(CHAR_CH_EQ_PRESET)
            self.state.raw_hex["ch_eq_preset"] = chpr.hex(" ")
            if len(chpr) >= 4:
                self.state.ch_eq_presets = list(chpr[:4])
        except Exception:
            pass

        try:
            ph = await self._read(CHAR_CH12_PHANTOM)
            self.state.raw_hex["phantom"] = ph.hex(" ")
            if len(ph) >= 2:
                self.state.phantom = [bool(ph[0]), bool(ph[1])]
            elif len(ph) == 1:
                self.state.phantom = [bool(ph[0] & 1), bool(ph[0] & 2)]
        except Exception:
            pass

        try:
            ml = await self._read(CHAR_CH12_MIC_LINE)
            self.state.raw_hex["mic_line"] = ml.hex(" ")
            if len(ml) >= 2:
                self.state.mic_line = [ml[0], ml[1]]
        except Exception:
            pass

        try:
            sns = await self._read(CHAR_CH13_SENSOR)
            self.state.raw_hex["ducking_sensors"] = sns.hex(" ")
            if len(sns) >= 3:
                self.state.ducking_sensors = [bool(b) for b in sns[:3]]
        except Exception:
            pass

        try:
            lock = await self._read(CHAR_SYSTEM_LOCK)
            self.state.raw_hex["system_lock"] = lock.hex(" ")
            if lock:
                self.state.system_locked = bool(lock[0])
        except Exception:
            pass

        try:
            pt = await self._read(CHAR_PASSTHRU)
            self.state.raw_hex["passthru"] = pt.hex(" ")
            if len(pt) >= 4:
                self.state.passthru_enabled = bool(pt[0])
                self.state.speaker_hpf_hz = struct.unpack_from(">H", pt, 2)[0] * 10
        except Exception:
            pass

        try:
            tws = await self._read(CHAR_TWS)
            self.state.raw_hex["tws"] = tws.hex(" ")
            if tws:
                self.state.tws_status = tws[0]
        except Exception:
            pass

        self.state.raw_hex["volume_mute"] = vol_raw.hex(" ")
        self.state.raw_hex["output_eq_tune"] = eq_raw.hex(" ")
        self._emit()
        return self.state

    # ---- High-Level Control Methods ----

    async def _write_volume_mute(self, channel_num: int, is_mute: bool, value: int) -> None:
        pkt6 = encode_volume_or_mute(channel_num, is_mute, value)
        pkt3 = pkt6[:3]
        if self._vol_packet_len == 3:
            await self._write(CHAR_VOLUME_MUTE, pkt3)
            return
        if self._vol_packet_len == 6:
            await self._write(CHAR_VOLUME_MUTE, pkt6)
            return
        try:
            await self._write(CHAR_VOLUME_MUTE, pkt6)
            self._vol_packet_len = 6
        except Exception as exc:
            if "Invalid Attribute Value Length" in str(exc) or "13" in str(exc):
                await self._write(CHAR_VOLUME_MUTE, pkt3)
                self._vol_packet_len = 3
            else:
                raise

    async def set_master_volume(self, index: int) -> None:
        val = int(_clamp(index, 0, 32))
        await self._write_volume_mute(0, False, val)
        self.state.master_vol = val
        self._emit()

    async def set_master_mute(self, muted: bool) -> None:
        await self._write_volume_mute(0, True, int(muted))
        self.state.master_mute = bool(muted)
        self._emit()

    async def set_channel_volume(self, channel_1_to_4: int, index: int) -> None:
        if not 1 <= channel_1_to_4 <= 4:
            raise ValueError("channel_1_to_4 must be 1..4")
        val = int(_clamp(index, 0, 32))
        await self._write_volume_mute(channel_1_to_4, False, val)
        self.state.channel_vols[channel_1_to_4 - 1] = val
        self._emit()

    async def set_channel_mute(self, channel_1_to_4: int, muted: bool) -> None:
        if not 1 <= channel_1_to_4 <= 4:
            raise ValueError("channel_1_to_4 must be 1..4")
        await self._write_volume_mute(channel_1_to_4, True, int(muted))
        self.state.channel_mutes[channel_1_to_4 - 1] = bool(muted)
        self._emit()

    async def set_output_eq_enabled(self, enabled: bool) -> None:
        await self._write(CHAR_OUTPUT_EQ_STATUS, bytes([1 if enabled else 0]))
        self.state.eq_enabled = bool(enabled)
        self._emit()

    async def set_output_eq_preset(self, preset_index: int) -> None:
        idx = int(_clamp(preset_index, 0, len(OUTPUT_EQ_PRESETS) - 1))
        await self._write(CHAR_OUTPUT_EQ_PRESET, bytes([idx]))
        self.state.eq_preset = idx
        self._emit()

    async def set_output_eq_band(self, band: int, freq_hz: int, gain_db: float, q: float) -> None:
        pkt = encode_output_eq_band(band, gain_db, freq_hz, q)
        await self._write(CHAR_OUTPUT_EQ_TUNE, pkt)
        self.state.eq_bands[band] = EqBand(band, int(freq_hz), round(gain_db, 1), round(q, 2))
        self._emit()

    async def apply_output_eq_curve(
        self,
        bands: Iterable[tuple[int, float, float]],
        enable: bool = True,
        verify: bool = True,
    ) -> list[EqBand]:
        """Select Custom preset (0), enable EQ, write all 8 bands, and read back to verify persistence."""
        # Switch to Custom preset (0) BEFORE writing bands so recalling Custom never overwrites our curve,
        # and so any phone app that connects later sees Custom + these exact 8 bands on the speaker.
        await self.set_output_eq_preset(0)
        await asyncio.sleep(0.15)
        await self.set_output_eq_enabled(enable)
        await asyncio.sleep(0.05)
        for idx, (freq_hz, gain_db, q) in enumerate(bands):
            await self.set_output_eq_band(idx, freq_hz, gain_db, q)
            await asyncio.sleep(0.04)
        if verify:
            await asyncio.sleep(0.1)
            eq_status = await self._read(CHAR_OUTPUT_EQ_STATUS)
            if eq_status:
                self.state.eq_enabled = bool(eq_status[0])
            eq_preset = await self._read(CHAR_OUTPUT_EQ_PRESET)
            if eq_preset:
                self.state.eq_preset = eq_preset[0]
            eq_raw = await self._read(CHAR_OUTPUT_EQ_TUNE)
            self.state.eq_bands = decode_output_eq_read(eq_raw)
            self._emit()
        return self.state.eq_bands

    async def set_ch4_source(self, aux_mode: bool) -> None:
        await self._write(CHAR_CH4_SOURCE, bytes([1 if aux_mode else 0]))
        self.state.ch4_source = 1 if aux_mode else 0
        self._emit()

    async def set_channel_tone(self, channel_1_to_4: int, bass_db: Optional[float] = None, treble_db: Optional[float] = None) -> None:
        ch_idx = channel_1_to_4 - 1
        if bass_db is not None:
            pkt = encode_channel_tone(ch_idx, "bass", bass_db)
            await self._write(CHAR_CH_BASS_MID_TREBLE, pkt)
            self.state.ch_bass[ch_idx] = pkt[2]
            if ch_idx == 3:
                self.state.ch4_bass = pkt[2]
        if treble_db is not None:
            pkt = encode_channel_tone(ch_idx, "treble", treble_db)
            await self._write(CHAR_CH_BASS_MID_TREBLE, pkt)
            self.state.ch_treble[ch_idx] = pkt[2]
            if ch_idx == 3:
                self.state.ch4_treble = pkt[2]
        self._emit()

    async def set_ch_eq_enabled(self, channel_1_to_4: int, enabled: bool) -> None:
        ch_idx = int(_clamp(channel_1_to_4 - 1, 0, 3))
        await self._write(CHAR_CH_EQ_STATUS, bytes([ch_idx, 1 if enabled else 0]))
        self.state.ch_eq_enabled[ch_idx] = bool(enabled)
        self._emit()

    async def set_ch_eq_preset(self, channel_1_to_4: int, preset_index: int) -> None:
        ch_idx = int(_clamp(channel_1_to_4 - 1, 0, 3))
        p_idx = int(_clamp(preset_index, 0, 7))
        await self._write(CHAR_CH_EQ_PRESET, bytes([ch_idx, p_idx]))
        self.state.ch_eq_presets[ch_idx] = p_idx
        self._emit()

    async def set_phantom(self, channel_1_to_2: int, enabled: bool) -> None:
        ch_idx = int(_clamp(channel_1_to_2 - 1, 0, 1))
        await self._write(CHAR_CH12_PHANTOM, bytes([ch_idx, 1 if enabled else 0]))
        self.state.phantom[ch_idx] = bool(enabled)
        self._emit()

    async def set_mic_line(self, channel_1_to_2: int, line_mode: bool) -> None:
        ch_idx = int(_clamp(channel_1_to_2 - 1, 0, 1))
        await self._write(CHAR_CH12_MIC_LINE, bytes([ch_idx, 1 if line_mode else 0]))
        self.state.mic_line[ch_idx] = 1 if line_mode else 0
        self._emit()

    async def set_ducking_sensor(self, channel_1_to_3: int, enabled: bool) -> None:
        ch_idx = int(_clamp(channel_1_to_3 - 1, 0, 2))
        await self._write(CHAR_CH13_SENSOR, bytes([ch_idx, 1 if enabled else 0]))
        self.state.ducking_sensors[ch_idx] = bool(enabled)
        self._emit()

    async def set_ducking(self, enabled: Optional[bool] = None, threshold: Optional[int] = None, range_db: Optional[int] = None, release: Optional[int] = None) -> None:
        if enabled is not None:
            await self._write(CHAR_DUCKING, encode_ducking("status", int(enabled)))
            self.state.ducking_enabled = bool(enabled)
        if threshold is not None:
            await self._write(CHAR_DUCKING, encode_ducking("threshold", threshold))
            self.state.ducking_threshold = threshold
        if range_db is not None:
            await self._write(CHAR_DUCKING, encode_ducking("range", range_db))
            self.state.ducking_range = range_db
        if release is not None:
            await self._write(CHAR_DUCKING, encode_ducking("release", release))
            self.state.ducking_release = release
        self._emit()

    async def set_fx_send(self, channel_1_to_3: int, effect: str, level: int) -> None:
        pkt = encode_fx_send(channel_1_to_3 - 1, effect, level)
        await self._write(CHAR_FX_SEND, pkt)
        self.state.fx_sends[pkt[0]][pkt[1]] = pkt[2]
        self._emit()

    async def set_fx_return(self, level: int) -> None:
        val = int(_clamp(level, 0, 32))
        await self._write(CHAR_FX_RETURN, bytes([val, 0xFF]))
        self.state.fx_return = val
        self._emit()

    async def set_system_lock(self, locked: bool) -> None:
        await self._write(CHAR_SYSTEM_LOCK, bytes([1 if locked else 0]))
        self.state.system_locked = bool(locked)
        self._emit()
        self._log_event("CMD", f"System Lock -> {self.state.system_locked}")

    async def locate_speaker(self) -> None:
        await self._write(CHAR_LOCATE_SPEAKER, bytes([4]))


# ---------------------------------------------------------------------------
# Self-test & CLI
# ---------------------------------------------------------------------------

def run_self_test() -> None:
    assert encode_volume_or_mute(0, False, 20) == bytes([0x00, 0x00, 20, 0x00, 0x00, 0x00])
    assert encode_volume_or_mute(4, False, 19) == bytes([0x04, 0x00, 19, 0x00, 0x00, 0x00])
    assert encode_volume_or_mute(4, True, 1) == bytes([0x04, 0x01, 1, 0x00, 0x00, 0x00])

    # Band 0: 55 Hz, +6.0 dB (150 = 0x96), Q 2.00 (200 = 0x00C8)
    pkt = encode_output_eq_band(0, 6.0, 55, 2.00)
    assert pkt == bytes([0x00, 0x96, 0x00, 0x37, 0x00, 0xC8]), pkt.hex()

    # Round-trip 40-byte Output EQ read
    read_40 = b"".join(
        struct.pack(">BHH", encode_gain_db(g), f, encode_q(q))
        for f, g, q in DEEP_BASS_EQ_BANDS
    )
    decoded = decode_output_eq_read(read_40)
    assert len(decoded) == 8
    assert decoded[0].freq_hz == 58 and decoded[0].gain_db == 6.5 and decoded[0].q == 1.5
    assert decoded[7].freq_hz == 12500 and decoded[7].gain_db == 1.5 and decoded[7].q == 2.0

    vol_read = decode_volume_mute_read(bytes([22, 10, 10, 10, 19, 0, 0, 0, 0, 0]))
    assert vol_read["master_vol"] == 22
    assert vol_read["channel_vols"][3] == 19
    print("All protocol codec self-tests passed!")


async def _cli_main() -> None:
    parser = argparse.ArgumentParser(description="JBL EON ONE Compact BLE CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("test", help="Run offline packet codec self-tests")
    sub.add_parser("scan", help="Scan for nearby JBL speakers")

    for name in ("status", "inspect-all", "apply-bass-eq", "optimize-bt", "locate"):
        p = sub.add_parser(name)
        p.add_argument("--addr", required=True, help="Speaker BLE MAC address")
        if name == "apply-bass-eq":
            p.add_argument("--disable-ducking", action="store_true", help="Also turn Ducking OFF")

    p_vol = sub.add_parser("set-vol", help="Set Master (ch=0) or Channel (ch=1..4) volume index (0..32)")
    p_vol.add_argument("--addr", required=True)
    p_vol.add_argument("--ch", type=int, required=True)
    p_vol.add_argument("--val", type=int, required=True)

    args = parser.parse_args()
    if args.cmd == "test":
        run_self_test()
        return

    if args.cmd == "scan":
        devices = await scan_for_speakers()
        for dev, adv in devices:
            print(f"{dev.address}  name={dev.name!r}  rssi={getattr(adv, 'rssi', '?')}  match={is_eon_one_compact(dev, adv)}")
        return

    client = EonOneCompactClient(args.addr)
    try:
        st = await client.connect(enable_notifications=False)
        if args.cmd == "status":
            print(json.dumps({
                "firmware": st.firmware,
                "battery_pct": st.battery_pct,
                "ac_power": st.ac_power,
                "master_vol": f"{st.master_vol} ({MASTER_VOL_DB_MAP[st.master_vol]} dB)",
                "channel_vols": [f"{v} ({CHANNEL_VOL_DB_MAP[v]} dB)" for v in st.channel_vols],
                "master_mute": st.master_mute,
                "channel_mutes": st.channel_mutes,
                "eq_enabled": st.eq_enabled,
                "eq_preset": OUTPUT_EQ_PRESETS[st.eq_preset] if st.eq_preset < len(OUTPUT_EQ_PRESETS) else st.eq_preset,
                "eq_bands": [b.__dict__ for b in st.eq_bands],
                "ducking_enabled": st.ducking_enabled,
            }, indent=2))
        elif args.cmd == "inspect-all":
            raw_dump = {}
            for label, uuid in [
                ("firmware", CHAR_FIRMWARE_VERSION),
                ("battery", CHAR_BATTERY_LEVEL),
                ("power", CHAR_POWER_MANAGEMENT),
                ("volume_mute", CHAR_VOLUME_MUTE),
                ("output_eq_status", CHAR_OUTPUT_EQ_STATUS),
                ("output_eq_preset", CHAR_OUTPUT_EQ_PRESET),
                ("output_eq_tune", CHAR_OUTPUT_EQ_TUNE),
                ("ch_eq_status", CHAR_CH_EQ_STATUS),
                ("ch_bass_mid_treble", CHAR_CH_BASS_MID_TREBLE),
                ("ch12_eq_tune", CHAR_CH12_EQ_TUNE),
                ("ch34_eq_tune", CHAR_CH34_EQ_TUNE),
                ("ch4_source", CHAR_CH4_SOURCE),
                ("ducking", CHAR_DUCKING),
                ("fx_send", CHAR_FX_SEND),
                ("fx_return", CHAR_FX_RETURN),
                ("system_lock", CHAR_SYSTEM_LOCK),
            ]:
                try:
                    val = await client._read(uuid)
                    raw_dump[label] = {"hex": val.hex(" "), "bytes": list(val)}
                except Exception as exc:
                    raw_dump[label] = {"error": str(exc)}
            print(json.dumps({
                "summary": {
                    "firmware": st.firmware,
                    "battery_pct": st.battery_pct,
                    "ac_power": st.ac_power,
                    "master_vol": f"{st.master_vol} ({MASTER_VOL_DB_MAP[st.master_vol]} dB)",
                    "channel_vols": [f"{v} ({CHANNEL_VOL_DB_MAP[v]} dB)" for v in st.channel_vols],
                    "master_mute": st.master_mute,
                    "channel_mutes": st.channel_mutes,
                    "eq_enabled": st.eq_enabled,
                    "eq_preset": OUTPUT_EQ_PRESETS[st.eq_preset] if st.eq_preset < len(OUTPUT_EQ_PRESETS) else st.eq_preset,
                    "eq_bands": [b.__dict__ for b in st.eq_bands],
                    "ch4_source": "AUX" if st.ch4_source else "Bluetooth",
                    "ducking_enabled": st.ducking_enabled,
                    "fx_return": f"{st.fx_return} ({FX_DB_MAP[st.fx_return]} dB)",
                },
                "raw": raw_dump,
            }, indent=2))
        elif args.cmd == "optimize-bt":
            await client.set_ducking(enabled=False)
            await asyncio.sleep(0.04)
            await client.set_channel_tone(4, bass_db=0.0, treble_db=0.0)
            await asyncio.sleep(0.04)
            for ch in (1, 2, 3):
                await client.set_channel_volume(ch, 0)
                await asyncio.sleep(0.03)
                for fx in ("reverb", "chorus", "delay"):
                    await client.set_fx_send(ch, fx, 0)
                    await asyncio.sleep(0.02)
            await client.set_channel_volume(4, 17)  # -2 dB (clean pre-EQ headroom)
            await asyncio.sleep(0.04)
            await client.set_master_volume(26)      # -6 dB (matches net -8 dB loudness cleanly)
            await asyncio.sleep(0.04)
            verified = await client.apply_output_eq_curve(ALLROUNDER_HEAVY_BASS_EQ_BANDS, enable=True, verify=True)
            await client.refresh_all()
            preset_name = OUTPUT_EQ_PRESETS[client.state.eq_preset] if client.state.eq_preset < len(OUTPUT_EQ_PRESETS) else client.state.eq_preset
            print(f"Optimized Bluetooth Setup (enabled={client.state.eq_enabled}, preset={preset_name}, ducking={client.state.ducking_enabled}):")
            print(f"  Master={client.state.master_vol} ({MASTER_VOL_DB_MAP[client.state.master_vol]} dB), CH1-4={[f'{v}({CHANNEL_VOL_DB_MAP[v]}dB)' for v in client.state.channel_vols]}")
            for b in verified:
                print(f"  Band {b.band + 1}: {b.freq_hz:5d} Hz | {b.gain_db:+5.1f} dB | Q {b.q:.2f}")
        elif args.cmd == "apply-bass-eq":
            if getattr(args, "disable_ducking", False):
                await client.set_ducking(enabled=False)
                await asyncio.sleep(0.05)
            verified = await client.apply_output_eq_curve(ALLROUNDER_HEAVY_BASS_EQ_BANDS, enable=True, verify=True)
            preset_name = OUTPUT_EQ_PRESETS[client.state.eq_preset] if client.state.eq_preset < len(OUTPUT_EQ_PRESETS) else client.state.eq_preset
            print(f"Applied & verified Output EQ (enabled={client.state.eq_enabled}, preset={preset_name}, ducking_enabled={client.state.ducking_enabled}):")
            for b in verified:
                print(f"  Band {b.band + 1}: {b.freq_hz:5d} Hz | {b.gain_db:+5.1f} dB | Q {b.q:.2f}")
        elif args.cmd == "locate":
            await client.locate_speaker()
            print("Sent locate speaker blink command.")
        elif args.cmd == "set-vol":
            if args.ch == 0:
                await client.set_master_volume(args.val)
            else:
                await client.set_channel_volume(args.ch, args.val)
            print(f"Set channel {args.ch} volume index to {args.val}.")
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(_cli_main())
