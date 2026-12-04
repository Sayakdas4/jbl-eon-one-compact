import CoreBluetooth
import Foundation
import SwiftUI
import UIKit

struct DiscoveredSpeaker: Identifiable {
    let id: UUID
    let peripheral: CBPeripheral
    let name: String
    let rssi: Int
}

enum HeadroomLevel {
    case idle, muted, green, amber, red
}

struct HeadroomStatus {
    let level: HeadroomLevel
    let badge: String
    let detail: String
}

final class EonBleManager: NSObject, ObservableObject, CBCentralManagerDelegate, CBPeripheralDelegate {
    @Published var bluetoothState: CBManagerState = .unknown
    @Published var isScanning: Bool = false
    @Published var isConnected: Bool = false
    @Published var statusText: String = "Disconnected"
    @Published var discovered: [DiscoveredSpeaker] = []
    @Published var connectedName: String = ""
    @Published var state = SpeakerState()
    @Published var logs: [String] = []
    @Published var autoSyncSeconds: Double = 2.0

    private var central: CBCentralManager!
    private var activePeripheral: CBPeripheral?
    private var chars: [String: CBCharacteristic] = [:]
    private var useThreeByteVolume: Bool? = nil
    private var pendingVolRetry: Data? = nil
    private var pollTimer: Timer?
    private let hapticLight = UIImpactFeedbackGenerator(style: .light)
    private let hapticMed = UIImpactFeedbackGenerator(style: .medium)

    override init() {
        super.init()
        central = CBCentralManager(delegate: self, queue: .main)
    }

    func tapHaptic(heavy: Bool = false) {
        (heavy ? hapticMed : hapticLight).impactOccurred()
    }

    func log(_ src: String, _ msg: String) {
        let fmt = DateFormatter()
        fmt.dateFormat = "HH:mm:ss"
        logs.append("[\(fmt.string(from: Date()))] [\(src)] \(msg)")
        if logs.count > 160 {
            logs.removeFirst(logs.count - 140)
        }
    }

    // MARK: - Scan & Connect

    func startScan() {
        guard bluetoothState == .poweredOn else {
            statusText = "Turn on iPhone Bluetooth"
            log("BLE", "Bluetooth unavailable (state \(bluetoothState.rawValue))")
            return
        }
        discovered.removeAll()
        isScanning = true
        statusText = "Scanning..."
        central.scanForPeripherals(
            withServices: nil,
            options: [CBCentralManagerScanOptionAllowDuplicatesKey: false]
        )
        DispatchQueue.main.asyncAfter(deadline: .now() + 6.0) { [weak self] in
            self?.stopScan()
        }
    }

    func stopScan() {
        if isScanning {
            central.stopScan()
            isScanning = false
            if !isConnected {
                statusText = discovered.isEmpty ? "No JBL found" : "Found \(discovered.count) speaker(s)"
            }
        }
    }

    func connect(_ item: DiscoveredSpeaker) {
        stopScan()
        tapHaptic(heavy: true)
        statusText = "Connecting..."
        chars.removeAll()
        useThreeByteVolume = nil
        activePeripheral = item.peripheral
        activePeripheral?.delegate = self
        central.connect(item.peripheral, options: nil)
    }

    func disconnect() {
        pollTimer?.invalidate()
        pollTimer = nil
        if let p = activePeripheral {
            central.cancelPeripheralConnection(p)
        }
    }

    func setAutoSync(seconds: Double) {
        autoSyncSeconds = seconds
        pollTimer?.invalidate()
        pollTimer = nil
        guard seconds > 0, isConnected else { return }
        pollTimer = Timer.scheduledTimer(withTimeInterval: seconds, repeats: true) { [weak self] _ in
            self?.refreshAll()
        }
    }

    // MARK: - Read & Notify

    func refreshAll() {
        guard let p = activePeripheral, isConnected else { return }
        let readList = [
            EonUUID.firmware,
            EonUUID.battery,
            EonUUID.powerMgmt,
            EonUUID.volumeMute,
            EonUUID.outputEqStatus,
            EonUUID.outputEqPreset,
            EonUUID.outputEqTune,
            EonUUID.ch4Source,
            EonUUID.chBassMidTreb,
            EonUUID.chEqStatus,
            EonUUID.chEqPreset,
            EonUUID.ch12Phantom,
            EonUUID.ch12MicLine,
            EonUUID.ch13Sensor,
            EonUUID.fxSend,
            EonUUID.fxReturn,
            EonUUID.fxStatus,
            EonUUID.ducking,
            EonUUID.passThru,
            EonUUID.systemLock,
        ]
        for uuid in readList {
            if let ch = chars[uuid.uppercased()] {
                p.readValue(for: ch)
            }
        }
    }

    private func write(_ uuid: String, _ data: Data) {
        guard let p = activePeripheral, let ch = chars[uuid.uppercased()], isConnected else { return }
        p.writeValue(data, for: ch, type: .withResponse)
    }

    // MARK: - Volume, Mute & Input Controls

    func setMasterVolume(_ index: Int) {
        let val = max(0, min(32, index))
        writeVolumeOrMute(channelNum: 0, isMute: false, value: val)
        state.masterVol = val
    }

    func setChannelVolume(_ ch1to4: Int, index: Int) {
        let val = max(0, min(32, index))
        writeVolumeOrMute(channelNum: ch1to4, isMute: false, value: val)
        if (1...4).contains(ch1to4) {
            state.channelVols[ch1to4 - 1] = val
        }
    }

    func setMasterMute(_ muted: Bool) {
        tapHaptic(heavy: true)
        writeVolumeOrMute(channelNum: 0, isMute: true, value: muted ? 1 : 0)
        state.masterMute = muted
    }

    func setChannelMute(_ ch1to4: Int, muted: Bool) {
        tapHaptic(heavy: true)
        writeVolumeOrMute(channelNum: ch1to4, isMute: true, value: muted ? 1 : 0)
        if (1...4).contains(ch1to4) {
            state.channelMutes[ch1to4 - 1] = muted
        }
    }

    private func writeVolumeOrMute(channelNum: Int, isMute: Bool, value: Int) {
        let threeByte = useThreeByteVolume ?? false
        let pkt = EonCodec.encodeVolumeOrMute(channelNum: channelNum, isMute: isMute, value: value, threeByte: threeByte)
        if useThreeByteVolume == nil {
            pendingVolRetry = EonCodec.encodeVolumeOrMute(channelNum: channelNum, isMute: isMute, value: value, threeByte: true)
        } else {
            pendingVolRetry = nil
        }
        write(EonUUID.volumeMute, pkt)
    }

    func setCh4Source(aux: Bool) {
        tapHaptic()
        write(EonUUID.ch4Source, Data([aux ? 1 : 0]))
        state.ch4SourceAux = aux
    }

    func setChannelTone(ch1to4: Int, isTreble: Bool, dbValue: Double) {
        let pkt = EonCodec.encodeChannelTone(channelIndex: ch1to4 - 1, isTreble: isTreble, dbValue: dbValue)
        write(EonUUID.chBassMidTreb, pkt)
        let idx = ch1to4 - 1
        if (0...3).contains(idx) {
            if isTreble {
                state.chTreble[idx] = Int(pkt[2])
            } else {
                state.chBass[idx] = Int(pkt[2])
            }
        }
    }

    func setChannelEqEnabled(_ ch1to4: Int, enabled: Bool) {
        let idx = ch1to4 - 1
        guard (0...3).contains(idx) else { return }
        write(EonUUID.chEqStatus, Data([UInt8(idx), enabled ? 1 : 0]))
        state.chEqEnabled[idx] = enabled
    }

    func setChannelEqPreset(_ ch1to4: Int, presetIndex: Int) {
        let idx = ch1to4 - 1
        let p = max(0, min(EonTables.channelEqPresets.count - 1, presetIndex))
        guard (0...3).contains(idx) else { return }
        write(EonUUID.chEqPreset, Data([UInt8(idx), UInt8(p)]))
        state.chEqPresets[idx] = p
    }

    func setPhantom(_ ch1or2: Int, enabled: Bool) {
        let idx = ch1or2 - 1
        guard (0...1).contains(idx) else { return }
        tapHaptic(heavy: true)
        write(EonUUID.ch12Phantom, Data([UInt8(idx), enabled ? 1 : 0]))
        state.phantom[idx] = enabled
    }

    func setMicLine(_ ch1or2: Int, line: Bool) {
        let idx = ch1or2 - 1
        guard (0...1).contains(idx) else { return }
        tapHaptic()
        write(EonUUID.ch12MicLine, Data([UInt8(idx), line ? 1 : 0]))
        state.micLine[idx] = line ? 1 : 0
    }

    // MARK: - Output EQ

    func setOutputEqEnabled(_ enabled: Bool) {
        tapHaptic()
        write(EonUUID.outputEqStatus, Data([enabled ? 1 : 0]))
        state.eqEnabled = enabled
    }

    func setOutputEqPreset(_ presetIndex: Int) {
        let idx = max(0, min(EonTables.outputEqPresets.count - 1, presetIndex))
        write(EonUUID.outputEqPreset, Data([UInt8(idx)]))
        state.eqPreset = idx
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { [weak self] in
            self?.refreshAll()
        }
    }

    func sendOutputEqBand(_ band: EqBand) {
        write(EonUUID.outputEqTune, EonCodec.encodeOutputEqBand(band))
        if (0..<8).contains(band.band) {
            state.eqBands[band.band] = band
        }
    }

    func applyOutputEqCurve(_ bands: [EqBand], enable: Bool = true, name: String = "Curve") {
        tapHaptic(heavy: true)
        setOutputEqPreset(0)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { [weak self] in
            guard let self else { return }
            self.setOutputEqEnabled(enable)
            for (offset, band) in bands.prefix(8).enumerated() {
                DispatchQueue.main.asyncAfter(deadline: .now() + Double(offset) * 0.05) {
                    self.sendOutputEqBand(band)
                }
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.55) {
                self.refreshAll()
                self.log("EQ", "Applied \(name)")
            }
        }
    }

    // MARK: - Ducking, FX & Lock

    func setDucking(enabled: Bool) {
        tapHaptic()
        write(EonUUID.ducking, Data([3, enabled ? 1 : 0]))
        state.duckingEnabled = enabled
    }

    func setDuckingThreshold(_ val: Int) {
        let c = max(0, min(10, val))
        write(EonUUID.ducking, Data([0, UInt8(c)]))
        state.duckingThreshold = c
    }

    func setDuckingRange(_ val: Int) {
        let c = max(0, min(80, val))
        write(EonUUID.ducking, Data([1, UInt8(c)]))
        state.duckingRange = c
    }

    func setDuckingRelease(_ val: Int) {
        let c = max(1, min(200, val))
        write(EonUUID.ducking, Data([2, UInt8(c)]))
        state.duckingRelease = c
    }

    func setDuckingSensor(_ ch1to3: Int, enabled: Bool) {
        let idx = ch1to3 - 1
        guard (0...2).contains(idx) else { return }
        write(EonUUID.ch13Sensor, Data([UInt8(idx), enabled ? 1 : 0]))
        state.duckingSensors[idx] = enabled
    }

    func setFxSend(_ ch1to3: Int, effectIndex: Int, level: Int) {
        let ch = ch1to3 - 1
        guard (0...2).contains(ch), (0...2).contains(effectIndex) else { return }
        let lvl = max(0, min(32, level))
        write(EonUUID.fxSend, Data([UInt8(ch), UInt8(effectIndex), UInt8(lvl)]))
        state.fxSends[ch][effectIndex] = lvl
    }

    func zeroAllFxSends() {
        tapHaptic()
        for ch in 1...3 {
            for fx in 0...2 {
                setFxSend(ch, effectIndex: fx, level: 0)
            }
        }
        log("FX", "Zeroed CH1–CH3 Reverb/Chorus/Delay sends")
    }

    func setFxReturn(_ level: Int) {
        let v = max(0, min(32, level))
        write(EonUUID.fxReturn, Data([UInt8(v), 0xFF]))
        state.fxReturn = v
    }

    func setFxStatus(effectIndex: Int, enabled: Bool) {
        guard (0...3).contains(effectIndex) else { return }
        write(EonUUID.fxStatus, Data([UInt8(effectIndex), enabled ? 1 : 0]))
        state.fxStatus[effectIndex] = enabled
    }

    func setSystemLock(_ locked: Bool) {
        tapHaptic(heavy: true)
        write(EonUUID.systemLock, Data([locked ? 1 : 0]))
        state.systemLocked = locked
    }

    func locateSpeaker() {
        tapHaptic(heavy: true)
        write(EonUUID.locateSpeaker, Data([4]))
        log("CMD", "Sent Locate Speaker blink")
    }

    // MARK: - One-Tap Modes

    func optimize(auxMode: Bool) {
        tapHaptic(heavy: true)
        setMasterMute(false)
        setChannelMute(4, muted: false)
        setDucking(enabled: false)
        setCh4Source(aux: auxMode)
        setChannelTone(ch1to4: 4, isTreble: false, dbValue: 0.0)
        setChannelTone(ch1to4: 4, isTreble: true, dbValue: 0.0)
        for ch in 1...3 {
            setChannelVolume(ch, index: 0)
        }
        setChannelVolume(4, index: auxMode ? 22 : 17) // +5 dB AUX vs -2 dB BT
        setMasterVolume(26) // -6 dB
        applyOutputEqCurve(EonTables.deepBassBands, enable: true, name: auxMode ? "Optimize AUX (+5 dB)" : "Optimize BT (-2 dB)")
    }

    func headroomStatus() -> HeadroomStatus {
        guard isConnected else {
            return HeadroomStatus(level: .idle, badge: "STANDBY", detail: "Tap Scan to connect to your JBL EON ONE Compact.")
        }
        let mIdx = max(0, min(32, state.masterVol))
        let mDb = EonTables.masterVolDb[mIdx]
        if state.masterMute || state.channelMutes.allSatisfy({ $0 }) || mDb <= -80 {
            return HeadroomStatus(level: .muted, badge: "MUTED", detail: "Master or all channels are currently muted.")
        }
        let ch4Idx = max(0, min(32, state.channelVols[3]))
        let ch4Db = EonTables.channelVolDb[ch4Idx]
        let maxBoost = state.eqEnabled ? (state.eqBands.map(\.gainDb).max() ?? 0.0) : 0.0
        if !state.ch4SourceAux {
            let net = Double(ch4Db + mDb) + max(0.0, maxBoost)
            if net > 0.5 {
                return HeadroomStatus(
                    level: .red,
                    badge: "RED LIMITER RISK",
                    detail: String(format: "BT Peak Sum: %+.1f dB (CH4 %+d + Master %+d + EQ %+.1f). Lower CH4 or Master to stop red ring.", net, ch4Db, mDb, maxBoost)
                )
            } else if net > -2.5 {
                return HeadroomStatus(
                    level: .amber,
                    badge: "AMBER / TIGHT",
                    detail: String(format: "BT Peak Sum: %+.1f dB. Clean for most music; heavy sub drops near limit.", net)
                )
            } else {
                return HeadroomStatus(
                    level: .green,
                    badge: "GREEN HEADROOM",
                    detail: String(format: "Clean Headroom: %+.1f dB net (CH4 %+d + Master %+d + EQ %+.1f).", net, ch4Db, mDb, maxBoost)
                )
            }
        } else {
            if ch4Db < 0 {
                return HeadroomStatus(
                    level: .amber,
                    badge: "AUX LOW GAIN",
                    detail: "CH4 is \(ch4Db) dB in AUX mode — tap Thumpy AUX (+5 dB) for quiet headphone jacks."
                )
            }
            return HeadroomStatus(
                level: .green,
                badge: "AUX GAIN OK",
                detail: String(format: "AUX Mode: CH4 %+d dB, Master %+d dB, Max EQ %+.1f dB.", ch4Db, mDb, maxBoost)
            )
        }
    }

    // MARK: - CBCentralManagerDelegate

    func centralManagerDidUpdateState(_ central: CBCentralManager) {
        bluetoothState = central.state
        switch central.state {
        case .poweredOn: statusText = isConnected ? "Connected" : "Ready"
        case .poweredOff:
            statusText = "Bluetooth Off"
            isConnected = false
        case .unauthorized: statusText = "Allow Bluetooth"
        default: statusText = "BT State \(central.state.rawValue)"
        }
    }

    func centralManager(_ central: CBCentralManager, didDiscover peripheral: CBPeripheral, advertisementData: [String: Any], rssi RSSI: NSNumber) {
        let localName = (advertisementData[CBAdvertisementDataLocalNameKey] as? String) ?? peripheral.name ?? ""
        let uuids = (advertisementData[CBAdvertisementDataServiceUUIDsKey] as? [CBUUID]) ?? []
        let mfg = advertisementData[CBAdvertisementDataManufacturerDataKey] as? Data
        let isJbl = localName.uppercased().contains("EON")
            || localName.uppercased().contains("JBL")
            || uuids.contains(CBUUID(string: EonUUID.serviceAudio))
            || (mfg != nil && (mfg!.range(of: Data([0x1E, 0xFC])) != nil || mfg!.range(of: Data([0xFC, 0x1E])) != nil))

        guard isJbl else { return }
        let display = localName.isEmpty ? "JBL EON1COMP" : localName
        if !discovered.contains(where: { $0.id == peripheral.identifier }) {
            discovered.append(DiscoveredSpeaker(id: peripheral.identifier, peripheral: peripheral, name: display, rssi: RSSI.intValue))
        }
    }

    func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        isConnected = true
        connectedName = peripheral.name ?? "JBL EON ONE Compact"
        statusText = "Syncing..."
        log("BLE", "Connected to \(connectedName)")
        peripheral.discoverServices([
            CBUUID(string: EonUUID.serviceAudio),
            CBUUID(string: EonUUID.serviceBattery),
            CBUUID(string: EonUUID.serviceInfo),
        ])
    }

    func centralManager(_ central: CBCentralManager, didDisconnectPeripheral peripheral: CBPeripheral, error: Error?) {
        pollTimer?.invalidate()
        pollTimer = nil
        isConnected = false
        statusText = "Disconnected"
        log("BLE", "Disconnected\(error.map { ": \($0.localizedDescription)" } ?? "")")
    }

    // MARK: - CBPeripheralDelegate

    func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        guard let services = peripheral.services else { return }
        for svc in services {
            peripheral.discoverCharacteristics(nil, for: svc)
        }
    }

    func peripheral(_ peripheral: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        guard let list = service.characteristics else { return }
        for ch in list {
            chars[ch.uuid.uuidString.uppercased()] = ch
            if ch.properties.contains(.notify) {
                peripheral.setNotifyValue(true, for: ch)
            }
        }
        statusText = "Connected"
        refreshAll()
        setAutoSync(seconds: autoSyncSeconds)
    }

    func peripheral(_ peripheral: CBPeripheral, didWriteValueFor characteristic: CBCharacteristic, error: Error?) {
        let key = characteristic.uuid.uuidString.uppercased()
        if let err = error as? CBATTError, err.code == .invalidAttributeValueLength, key == EonUUID.volumeMute, let retry = pendingVolRetry {
            useThreeByteVolume = true
            pendingVolRetry = nil
            peripheral.writeValue(retry, for: characteristic, type: .withResponse)
            log("BLE", "FW < 6.3.4 detected: using 3-byte volume packets")
            return
        }
        if error == nil && key == EonUUID.volumeMute && useThreeByteVolume == nil {
            useThreeByteVolume = false
            pendingVolRetry = nil
        }
    }

    func peripheral(_ peripheral: CBPeripheral, didUpdateValueFor characteristic: CBCharacteristic, error: Error?) {
        guard error == nil, let data = characteristic.value else { return }
        let uuid = characteristic.uuid.uuidString.uppercased()
        let bytes = [UInt8](data)

        switch uuid {
        case EonUUID.firmware:
            state.firmware = String(data: data, encoding: .utf8)?.trimmingCharacters(in: CharacterSet(charactersIn: "\0 ")) ?? ""
        case EonUUID.battery where !bytes.isEmpty:
            state.batteryPct = Int(bytes[0])
        case EonUUID.powerMgmt where bytes.count >= 2:
            state.acPower = bytes[0] != 0
        case EonUUID.volumeMute:
            if bytes.count >= 10 {
                state.masterVol = Int(bytes[0])
                state.channelVols = [Int(bytes[1]), Int(bytes[2]), Int(bytes[3]), Int(bytes[4])]
                state.masterMute = bytes[5] == 1
                state.channelMutes = [bytes[6] == 1, bytes[7] == 1, bytes[8] == 1, bytes[9] == 1]
            } else if bytes.count >= 3 {
                let ch = Int(bytes[0]), isMute = bytes[1] != 0, val = Int(bytes[2])
                if ch == 0 {
                    if isMute { state.masterMute = (val == 1) } else { state.masterVol = val }
                } else if (1...4).contains(ch) {
                    if isMute { state.channelMutes[ch - 1] = (val == 1) } else { state.channelVols[ch - 1] = val }
                }
                log("NOTIFY", "Vol/Mute ch=\(ch) mute=\(isMute) val=\(val)")
            }
        case EonUUID.outputEqStatus where !bytes.isEmpty:
            state.eqEnabled = bytes[0] != 0
        case EonUUID.outputEqPreset where !bytes.isEmpty:
            state.eqPreset = Int(bytes[0])
        case EonUUID.outputEqTune:
            if let bands = EonCodec.decodeOutputEqRead(data) {
                state.eqBands = bands
            } else if bytes.count == 6 {
                let b = Int(bytes[0])
                let g = EonCodec.decodeGainDb(bytes[1])
                let f = Int(UInt16(bytes[2]) << 8 | UInt16(bytes[3]))
                let q = (Double(UInt16(bytes[4]) << 8 | UInt16(bytes[5])) * 0.01 * 100).rounded() / 100
                if (0..<8).contains(b) { state.eqBands[b] = EqBand(band: b, freqHz: f, gainDb: g, q: q) }
            }
        case EonUUID.ch4Source where !bytes.isEmpty:
            state.ch4SourceAux = bytes[0] != 0
        case EonUUID.chBassMidTreb:
            if bytes.count >= 12 {
                state.chBass = (0..<4).map { Int(bytes[$0 * 3]) }
                state.chTreble = (0..<4).map { Int(bytes[$0 * 3 + 2]) }
            } else if bytes.count >= 3 {
                let chIdx = Int(bytes[0]), param = Int(bytes[1]), val = Int(bytes[2])
                if (0...3).contains(chIdx) && val <= 10 {
                    if param == 0 { state.chBass[chIdx] = val }
                    if param == 2 { state.chTreble[chIdx] = val }
                }
            }
        case EonUUID.chEqStatus:
            if bytes.count >= 4 {
                state.chEqEnabled = bytes.prefix(4).map { $0 != 0 }
            } else if bytes.count == 2 && (0...3).contains(Int(bytes[0])) {
                state.chEqEnabled[Int(bytes[0])] = bytes[1] != 0
            }
        case EonUUID.chEqPreset:
            if bytes.count >= 4 {
                state.chEqPresets = bytes.prefix(4).map { Int($0) }
            } else if bytes.count == 2 && (0...3).contains(Int(bytes[0])) {
                state.chEqPresets[Int(bytes[0])] = Int(bytes[1])
            }
        case EonUUID.ch12Phantom where bytes.count >= 2:
            if bytes.count == 2 && bytes[0] <= 1 {
                state.phantom[Int(bytes[0])] = bytes[1] != 0
            }
        case EonUUID.ch12MicLine where bytes.count >= 2:
            if bytes[0] <= 1 { state.micLine[Int(bytes[0])] = Int(bytes[1]) }
        case EonUUID.ch13Sensor:
            if bytes.count >= 3 {
                state.duckingSensors = bytes.prefix(3).map { $0 != 0 }
            } else if bytes.count == 2 && bytes[0] <= 2 {
                state.duckingSensors[Int(bytes[0])] = bytes[1] != 0
            }
        case EonUUID.fxSend:
            if bytes.count >= 9 {
                state.fxSends = [
                    [Int(bytes[0]), Int(bytes[1]), Int(bytes[2])],
                    [Int(bytes[3]), Int(bytes[4]), Int(bytes[5])],
                    [Int(bytes[6]), Int(bytes[7]), Int(bytes[8])],
                ]
            } else if bytes.count == 3 && bytes[0] <= 2 && bytes[1] <= 2 {
                state.fxSends[Int(bytes[0])][Int(bytes[1])] = Int(bytes[2])
            }
        case EonUUID.fxReturn where !bytes.isEmpty:
            state.fxReturn = Int(bytes[0])
        case EonUUID.fxStatus:
            if bytes.count >= 4 {
                state.fxStatus = bytes.prefix(4).map { $0 != 0 }
            } else if bytes.count == 2 && bytes[0] <= 3 {
                state.fxStatus[Int(bytes[0])] = bytes[1] != 0
            }
        case EonUUID.ducking:
            if bytes.count >= 4 {
                state.duckingThreshold = Int(bytes[0])
                state.duckingRange = Int(bytes[1])
                state.duckingRelease = Int(bytes[2])
                state.duckingEnabled = bytes[3] != 0
            } else if bytes.count >= 2 {
                switch bytes[0] {
                case 0: state.duckingThreshold = Int(bytes[1])
                case 1: state.duckingRange = Int(bytes[1])
                case 2: state.duckingRelease = Int(bytes[1])
                case 3: state.duckingEnabled = bytes[1] != 0
                default: break
                }
            }
        case EonUUID.passThru where bytes.count >= 4:
            state.passThruEnabled = bytes[0] != 0
            state.speakerHpfHz = Int(UInt16(bytes[2]) << 8 | UInt16(bytes[3])) * 10
        case EonUUID.systemLock where !bytes.isEmpty:
            state.systemLocked = bytes[0] != 0
        default:
            break
        }
    }
}
