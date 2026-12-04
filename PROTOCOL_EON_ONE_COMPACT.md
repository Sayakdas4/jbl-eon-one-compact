# JBL EON ONE Compact — Decoded BLE GATT Protocol

Extracted from **JBL Pro Connect v3.00.00.091** (`JPC_V03.00.00.091.apk`):
- Embedded Qt resource config: `speakerConfig/1efc.json` (`speakerModel`: `"EON ONE COMPACT"`, `manufactureId`: `"1efc"`)
- Native binary verification: `lib/arm64-v8a/libJBLUnifiedApp_arm64-v8a.so` (`IDataPacket`, `BleChannelVolume`, `BleSpkVolume`, `BleChannelMute`, `BleSpkrMute`, `BleEqBand`)

---

## 1. Discovery & Framing
- **Advertised Name:** Typically `JBL EON1COMP` (or custom renamed device name)
- **Manufacturer ID / Data:** `0x1EFC`
- **Primary Control Service UUID:** `0000FDDF-0000-1000-8000-00805F9B34FB`
- **Standard Services:**
  - Device Information: `0000180A-0000-1000-8000-00805F9B34FB`
    - Firmware Version (`R`): `00002A26-0000-1000-8000-00805F9B34FB` (15-byte string)
  - Battery Service: `0000180F-0000-1000-8000-00805F9B34FB`
    - Battery Level (`R/N`): `00002A19-0000-1000-8000-00805F9B34FB` (1 byte, `0–100%`)
  - Power Management (`R/N`): `7DD2F744-16C4-4C58-88A4-0FAFECC78343` (2 bytes: `[power, battery]`)
- **Packet Framing:** Unlike newer PRX900/EON700 models, the EON ONE Compact (`1efc`) uses **raw payloads** with **no header and no CRC**. Multi-byte integers (`freq`, `q`, `HPF`, `LPF`) are **Big Endian**. Writes use **Write With Response** (`response=True`).

---

## 2. Master & Channel Volume / Mute
- **Characteristic UUID:** `40E2B030-1A42-33AA-AD33-D11332244338` (`R/W/N`)

### Write / Notify Packet (3 bytes on FW < 6.3.4, 6 bytes on FW 6.3.4+)
```text
FW < 6.3.4 (e.g. 6.2.1): [channelNumber, type, value]
FW 6.3.4+:               [channelNumber, type, value, 0x00, 0x00, 0x00]
```
- `channelNumber`: `0` = Master (Speaker), `1` = CH1, `2` = CH2, `3` = CH3, `4` = CH4 (BT/AUX)
- `type`: `0` = Volume (`0..32`), `1` = Mute (`0` = Unmuted, `1` = Muted)
- `value`:
  - Master Volume (`0..32`) dB map:
    `[-100, -80, -65, -55, -50, -45, -40, -37, -34, -32, -30, -28, -26, -24, -22, -20, -18, -16, -14, -13, -12, -11, -10, -9, -8, -7, -6, -5, -4, -3, -2, -1, 0]`
  - Channel Volume (`0..32`) dB map:
    `[-81, -80, -65, -55, -47, -39, -31, -25, -20, -17, -14, -11, -9, -7, -5, -4, -3, -2, -1, 0, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23, 26]`
  - Example — set CH4 volume to `0 dB` (index `19`): `04 00 13 00 00 00`
  - Example — mute CH4: `04 01 01 00 00 00`

### Read Packet (10 bytes)
```text
[spkrVol, ch1Vol, ch2Vol, ch3Vol, ch4Vol, spkrMute, ch1Mute, ch2Mute, ch3Mute, ch4Mute]
```

---

## 3. Output EQ (Master 8-Band Parametric EQ)

| Feature | UUID | Permissions | Payload |
|---|---|---|---|
| **Output EQ Enable** | `40E2B030-1A42-33AA-AD33-D22441166342` | `R/W/N` | 1 byte: `0x00` = Off, `0x01` = On |
| **Output EQ Preset** | `40E2B030-1A42-33AA-AD33-D22441188636` | `R/W/N` | 1 byte (`0..7`): `0=Custom, 1=Flat, 2=Speech, 3=KTV, 4=DJ, 5=Cafe, 6=Brighter, 7=Darker` |
| **Output EQ Tune (8 bands)** | `40E2B030-1A42-33AA-AD33-D22441166546` | `R/W/N` | Write/Notify: 6 bytes; Read: 40 bytes (`8 × 5` bytes) |

### Output EQ Band Write / Notify (6 bytes)
```text
[bandNumber, gain_raw, freq_hi, freq_lo, q_hi, q_lo]
```
- `bandNumber`: `0..7` (Band 1..8)
- `gain_raw`: `0..180` (`uint8(round((gain_dB + 9.0) * 10))`, range `-9.0` to `+9.0 dB`, `0.0 dB = 90 = 0x5A`, `+6.0 dB = 150 = 0x96`)
- `freq`: `uint16` Big Endian (`20..20000` Hz)
- `q`: `uint16` Big Endian (`1..1600`, representing `0.01..16.00`, i.e. `round(q * 100)`; Width `2.00` = `200 = 0x00C8`)
- Example — Band 1 (`0`) = `55 Hz`, `+6.0 dB`, `Q 2.00`: `00 96 00 37 00 C8`

### Output EQ Read (40 bytes)
8 consecutive 5-byte band records (for bands `0..7`):
`[gain_raw(1B), freq_hi(1B), freq_lo(1B), q_hi(1B), q_lo(1B)] × 8`

---

## 4. Input Channels (CH1–CH4) & Effects

| Feature | UUID | Permissions | Notes |
|---|---|---|---|
| **CH4 Source (BT / AUX)** | `40E2B030-1A42-33AA-AD33-D22441177654` | `R/W/N` | 1 byte (`0` or `1`) |
| **CH1–4 EQ Status** | `40E2B030-1A42-33AA-AD33-D33550055628` | `R/W/N` | Write: `[ch(0..3), on(0/1)]`; Read: 4 bytes |
| **CH1–4 Bass/Mid/Treble** | `40E2B030-1A42-3927-BE66-D88997799567` | `R/W/N` | Write: `[ch(0..3), param(0=bass,1=mid,2=treble), val(0..10)]` (`5 = 0 dB`, step `1.8 dB`, `-9..+9 dB`); Read: 12 bytes (`[ch, bass, mid, treble] × 3`? or 4×3) |
| **CH1/CH2 4-Band EQ** | `40E2B030-1A42-33AA-AD33-D33550077369` | `R/W/N` | Write: `[ch(0/1), band(0..3), gain, freq(2B BE), q(2B BE)]` |
| **CH3/CH4 4-Band EQ** | `40E2B030-1A42-33AA-AD33-D33550088531` | `R/W/N` | Write: `[ch(2/3), band(0..3), gain, freq(2B BE), q(2B BE)]` |
| **CH1–3 FX Sends** | `40E2B030-1A42-33AA-AD33-D22441369741` | `R/W/N` | Write: `[ch(0..2), fx(0=reverb,1=chorus,2=delay), level(0..32)]` |
| **FX Return Level** | `40E2B030-1A42-33AA-AD33-D22441392745` | `R/W/N` | Write: `[level(0..32), 0xFF]` |
| **Ducking** | `40E2B030-1A42-33AA-AD33-D22441199776` | `R/W/N` | Write: `[param_idx, val]` (`0=threshold 0..10, 1=range 0..80, 2=release 1..200, 3=status 0/1`); Read: 7 bytes |
| **CH1–2 Phantom** | `40E2B030-1A42-33AA-AD33-D22441122854` | `R/W/N` | Write: `[ch(0/1), on(0/1)]` |
| **CH1–2 Mic/Line** | `40E2B030-1A42-33AA-AD33-D22441145688` | `R/W/N` | Write: `[ch(0/1), mic_or_line(0/1)]` |
| **System Lock** | `40E2B030-1A42-33AA-AD11-D22222111111` | `R/W/N` | 1 byte (`0/1`) |
| **Locate Speaker** | `40E2B030-1A42-33AA-AD33-D224413021BA` | `W` | 1 byte (`4` default) |
