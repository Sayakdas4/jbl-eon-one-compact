import Foundation

enum EonUUID {
    static let serviceInfo    = "0000180A-0000-1000-8000-00805F9B34FB"
    static let serviceBattery = "0000180F-0000-1000-8000-00805F9B34FB"
    static let serviceAudio   = "0000FDDF-0000-1000-8000-00805F9B34FB"

    static let firmware       = "00002A26-0000-1000-8000-00805F9B34FB"
    static let battery        = "00002A19-0000-1000-8000-00805F9B34FB"
    static let powerMgmt      = "7DD2F744-16C4-4C58-88A4-0FAFECC78343"

    static let volumeMute     = "40E2B030-1A42-33AA-AD33-D11332244338"
    static let outputEqTune   = "40E2B030-1A42-33AA-AD33-D22441166546"
    static let outputEqStatus = "40E2B030-1A42-33AA-AD33-D22441166342"
    static let outputEqPreset = "40E2B030-1A42-33AA-AD33-D22441188636"

    static let chBassMidTreb  = "40E2B030-1A42-3927-BE66-D88997799567"
    static let chEqStatus     = "40E2B030-1A42-33AA-AD33-D33550055628"
    static let chEqPreset     = "40E2B030-1A42-33AA-AD11-D66666688567"
    static let ch4Source      = "40E2B030-1A42-33AA-AD33-D22441177654"
    static let ch12Phantom    = "40E2B030-1A42-33AA-AD33-D22441122854"
    static let ch12MicLine    = "40E2B030-1A42-33AA-AD33-D22441145688"
    static let ch13Sensor     = "40E2B030-1A42-33AA-AD33-D22441199765"

    static let fxSend         = "40E2B030-1A42-33AA-AD33-D22441369741"
    static let fxReturn       = "40E2B030-1A42-33AA-AD33-D22441392745"
    static let fxStatus       = "40E2B030-1A42-33AA-AD33-D22441462477"
    static let ducking        = "40E2B030-1A42-33AA-AD33-D22441199776"
    static let passThru       = "40E2B030-1A42-33AA-AD55-D66666622135"
    static let systemLock     = "40E2B030-1A42-33AA-AD11-D22222111111"
    static let locateSpeaker  = "40E2B030-1A42-33AA-AD33-D224413021BA"
}

enum EonTables {
    static let masterVolDb: [Int] = [
        -100, -80, -65, -55, -50, -45, -40, -37, -34, -32, -30,
        -28, -26, -24, -22, -20, -18, -16, -14, -13, -12, -11,
        -10, -9, -8, -7, -6, -5, -4, -3, -2, -1, 0
    ]

    static let channelVolDb: [Int] = [
        -81, -80, -65, -55, -47, -39, -31, -25, -20, -17, -14,
        -11, -9, -7, -5, -4, -3, -2, -1, 0, 1, 3, 5, 7, 9,
        11, 13, 15, 17, 19, 21, 23, 26
    ]

    static let fxDb: [Int] = [
        -100, -80, -65, -55, -50, -45, -40, -37, -34, -32, -30,
        -28, -26, -24, -22, -20, -18, -16, -14, -13, -12, -11,
        -10, -9, -8, -7, -6, -5, -4, -3, -2, -1, 0
    ]

    static let outputEqPresets = ["Custom", "Flat", "Speech", "KTV", "DJ", "Cafe", "Brighter", "Darker"]
    static let channelEqPresets = ["Custom", "Speech", "Female Vocal", "Male Vocal", "Female Ballad", "Male Ballad", "Acoustic Gtr", "Bass Gtr"]

    static let deepBassBands: [EqBand] = [
        EqBand(band: 0, freqHz: 58, gainDb: 6.5, q: 1.50),
        EqBand(band: 1, freqHz: 95, gainDb: 6.0, q: 1.70),
        EqBand(band: 2, freqHz: 220, gainDb: -4.5, q: 2.20),
        EqBand(band: 3, freqHz: 550, gainDb: -3.0, q: 2.20),
        EqBand(band: 4, freqHz: 1500, gainDb: -1.0, q: 2.00),
        EqBand(band: 5, freqHz: 3500, gainDb: -0.5, q: 2.50),
        EqBand(band: 6, freqHz: 8000, gainDb: 0.5, q: 2.00),
        EqBand(band: 7, freqHz: 12500, gainDb: 1.5, q: 2.00),
    ]

    static let allRounderBassBands: [EqBand] = [
        EqBand(band: 0, freqHz: 58, gainDb: 8.5, q: 1.50),
        EqBand(band: 1, freqHz: 95, gainDb: 8.0, q: 1.70),
        EqBand(band: 2, freqHz: 220, gainDb: -3.5, q: 2.20),
        EqBand(band: 3, freqHz: 550, gainDb: -2.0, q: 2.20),
        EqBand(band: 4, freqHz: 1500, gainDb: 0.5, q: 2.00),
        EqBand(band: 5, freqHz: 3500, gainDb: 0.5, q: 2.50),
        EqBand(band: 6, freqHz: 8000, gainDb: 2.0, q: 2.00),
        EqBand(band: 7, freqHz: 12500, gainDb: 3.0, q: 2.00),
    ]

    static let pureHeavyBassBands: [EqBand] = [
        EqBand(band: 0, freqHz: 52, gainDb: 8.5, q: 1.40),
        EqBand(band: 1, freqHz: 95, gainDb: 7.0, q: 1.60),
        EqBand(band: 2, freqHz: 220, gainDb: -3.5, q: 2.20),
        EqBand(band: 3, freqHz: 550, gainDb: -2.0, q: 2.20),
        EqBand(band: 4, freqHz: 1500, gainDb: -0.5, q: 2.00),
        EqBand(band: 5, freqHz: 3500, gainDb: -1.5, q: 2.50),
        EqBand(band: 6, freqHz: 8000, gainDb: 2.0, q: 2.00),
        EqBand(band: 7, freqHz: 12500, gainDb: 3.0, q: 2.00),
    ]

    static let flatBands: [EqBand] = [
        EqBand(band: 0, freqHz: 125, gainDb: 0.0, q: 1.41),
        EqBand(band: 1, freqHz: 250, gainDb: 0.0, q: 1.41),
        EqBand(band: 2, freqHz: 500, gainDb: 0.0, q: 1.41),
        EqBand(band: 3, freqHz: 1000, gainDb: 0.0, q: 1.41),
        EqBand(band: 4, freqHz: 2000, gainDb: 0.0, q: 1.41),
        EqBand(band: 5, freqHz: 4000, gainDb: 0.0, q: 1.41),
        EqBand(band: 6, freqHz: 8000, gainDb: 0.0, q: 1.41),
        EqBand(band: 7, freqHz: 16000, gainDb: 0.0, q: 1.41),
    ]
}

struct EqBand: Identifiable, Equatable {
    var id: Int { band }
    let band: Int
    var freqHz: Int
    var gainDb: Double
    var q: Double
}

struct SpeakerState {
    var firmware: String = ""
    var batteryPct: Int = 0
    var acPower: Bool? = nil
    var masterVol: Int = 0
    var channelVols: [Int] = [0, 0, 0, 0]
    var masterMute: Bool = false
    var channelMutes: [Bool] = [false, false, false, false]
    var eqEnabled: Bool = false
    var eqPreset: Int = 0
    var eqBands: [EqBand] = EonTables.flatBands
    var ch4SourceAux: Bool = false
    var chBass: [Int] = [5, 5, 5, 5]
    var chTreble: [Int] = [5, 5, 5, 5]
    var chEqEnabled: [Bool] = [true, true, true, true]
    var chEqPresets: [Int] = [0, 0, 0, 0]
    var phantom: [Bool] = [false, false]
    var micLine: [Int] = [0, 0]
    var fxSends: [[Int]] = [[0, 0, 0], [0, 0, 0], [0, 0, 0]] // CH1..3 x [Rev, Cho, Del]
    var fxStatus: [Bool] = [false, false, false, false]        // [Rev, Cho, Del, All]
    var duckingEnabled: Bool = false
    var duckingThreshold: Int = 3
    var duckingRange: Int = 60
    var duckingRelease: Int = 0
    var duckingSensors: [Bool] = [true, true, true]
    var fxReturn: Int = 32
    var passThruEnabled: Bool = true
    var speakerHpfHz: Int = 20000
    var systemLocked: Bool = false

    func masterDbString() -> String {
        let idx = max(0, min(32, masterVol))
        let db = EonTables.masterVolDb[idx]
        return db <= -80 ? "-inf dB" : (db >= 0 ? "+\(db) dB" : "\(db) dB")
    }

    func channelDbString(_ chIndex: Int) -> String {
        let idx = max(0, min(32, channelVols[chIndex]))
        let db = EonTables.channelVolDb[idx]
        return db <= -81 ? "-inf dB" : (db >= 0 ? "+\(db) dB" : "\(db) dB")
    }

    static func toneDbString(_ step: Int) -> String {
        let db = Double(max(0, min(10, step)) - 5) * 1.8
        return String(format: "%+.1f dB", db)
    }
}

enum EonCodec {
    static func clamp(_ val: Double, _ lo: Double, _ hi: Double) -> Double {
        max(lo, min(hi, val))
    }

    static func encodeGainByte(_ gainDb: Double) -> UInt8 {
        let c = clamp(gainDb, -9.0, 9.0)
        return UInt8(clamp(((c + 9.0) * 10.0).rounded(), 0, 180))
    }

    static func decodeGainDb(_ byte: UInt8) -> Double {
        ((Double(byte) * 0.1) - 9.0).roundedTo1Decimal()
    }

    static func encodeQ(_ q: Double) -> UInt16 {
        UInt16(clamp((q * 100.0).rounded(), 1, 1600))
    }

    static func encodeVolumeOrMute(channelNum: Int, isMute: Bool, value: Int, threeByte: Bool) -> Data {
        let paramType: UInt8 = isMute ? 1 : 0
        let maxVal = isMute ? 1.0 : 32.0
        let clamped = UInt8(clamp(Double(value), 0, maxVal))
        let ch = UInt8(max(0, min(4, channelNum)))
        if threeByte {
            return Data([ch, paramType, clamped])
        }
        return Data([ch, paramType, clamped, 0, 0, 0])
    }

    static func encodeOutputEqBand(_ band: EqBand) -> Data {
        let b = UInt8(max(0, min(7, band.band)))
        let g = encodeGainByte(band.gainDb)
        let f = UInt16(clamp(Double(band.freqHz), 20, 20000))
        let q = encodeQ(band.q)
        return Data([
            b,
            g,
            UInt8((f >> 8) & 0xFF),
            UInt8(f & 0xFF),
            UInt8((q >> 8) & 0xFF),
            UInt8(q & 0xFF),
        ])
    }

    static func decodeOutputEqRead(_ data: Data) -> [EqBand]? {
        if data.count == 40 {
            return (0..<8).map { idx in
                let off = idx * 5
                let g = decodeGainDb(data[off])
                let f = Int(UInt16(data[off + 1]) << 8 | UInt16(data[off + 2]))
                let qRaw = Int(UInt16(data[off + 3]) << 8 | UInt16(data[off + 4]))
                return EqBand(band: idx, freqHz: f, gainDb: g, q: (Double(qRaw) * 0.01).roundedTo2Decimals())
            }
        }
        if data.count == 48 {
            return (0..<8).map { idx in
                let off = idx * 6
                let b = Int(data[off])
                let g = decodeGainDb(data[off + 1])
                let f = Int(UInt16(data[off + 2]) << 8 | UInt16(data[off + 3]))
                let qRaw = Int(UInt16(data[off + 4]) << 8 | UInt16(data[off + 5]))
                return EqBand(band: b, freqHz: f, gainDb: g, q: (Double(qRaw) * 0.01).roundedTo2Decimals())
            }
        }
        return nil
    }

    static func encodeChannelTone(channelIndex: Int, isTreble: Bool, dbValue: Double) -> Data {
        let ch = UInt8(max(0, min(3, channelIndex)))
        let param: UInt8 = isTreble ? 2 : 0
        let step = UInt8(clamp(((dbValue + 9.0) / 1.8).rounded(), 0, 10))
        return Data([ch, param, step])
    }

    /// Standard RBJ peaking EQ biquad magnitude response in dB for live curve drawing.
    static func peakingEqResponseDb(freqHz: Double, band: EqBand, fs: Double = 48000.0) -> Double {
        if abs(band.gainDb) < 1e-4 || band.q <= 0 || band.freqHz <= 0 || Double(band.freqHz) >= fs * 0.49 {
            return 0.0
        }
        let a = pow(10.0, band.gainDb / 40.0)
        let w0 = 2.0 * .pi * Double(band.freqHz) / fs
        let alpha = sin(w0) / (2.0 * band.q)
        let b0 = 1.0 + alpha * a
        let b1 = -2.0 * cos(w0)
        let b2 = 1.0 - alpha * a
        let a0 = 1.0 + alpha / a
        let a1 = -2.0 * cos(w0)
        let a2 = 1.0 - alpha / a

        let w = 2.0 * .pi * freqHz / fs
        let cw = cos(w)
        let c2w = cos(2.0 * w)
        let sw = sin(w)
        let s2w = sin(2.0 * w)
        let num = pow(b0 + b1 * cw + b2 * c2w, 2) + pow(-b1 * sw - b2 * s2w, 2)
        let den = pow(a0 + a1 * cw + a2 * c2w, 2) + pow(-a1 * sw - a2 * s2w, 2)
        guard den > 1e-18, num > 1e-18 else { return 0.0 }
        return 10.0 * log10(num / den)
    }
}

private extension Double {
    func roundedTo1Decimal() -> Double {
        (self * 10.0).rounded() / 10.0
    }

    func roundedTo2Decimals() -> Double {
        (self * 100.0).rounded() / 100.0
    }
}
