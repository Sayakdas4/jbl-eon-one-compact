package com.jbl.eoncompact.ble

import java.util.UUID
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.sin

object EonUuid {
    val SERVICE_INFO: UUID = UUID.fromString("0000180A-0000-1000-8000-00805F9B34FB")
    val CHAR_FIRMWARE: UUID = UUID.fromString("00002A26-0000-1000-8000-00805F9B34FB")
    val SERVICE_BATTERY: UUID = UUID.fromString("0000180F-0000-1000-8000-00805F9B34FB")
    val CHAR_BATTERY: UUID = UUID.fromString("00002A19-0000-1000-8000-00805F9B34FB")

    val SERVICE_AUDIO: UUID = UUID.fromString("0000FDDF-0000-1000-8000-00805F9B34FB")
    val CHAR_POWER_MGMT: UUID = UUID.fromString("7DD2F744-16C4-4C58-88A4-0FAFECC78343")

    val CHAR_VOLUME_MUTE: UUID = UUID.fromString("40E2B030-1A42-33AA-AD33-D11332244338")
    val CHAR_OUTPUT_EQ_TUNE: UUID = UUID.fromString("40E2B030-1A42-33AA-AD33-D22441166546")
    val CHAR_OUTPUT_EQ_STATUS: UUID = UUID.fromString("40E2B030-1A42-33AA-AD33-D22441166342")
    val CHAR_OUTPUT_EQ_PRESET: UUID = UUID.fromString("40E2B030-1A42-33AA-AD33-D22441188636")
    val CHAR_CH4_SOURCE: UUID = UUID.fromString("40E2B030-1A42-33AA-AD33-D22441177654")
    val CHAR_CH_BASS_MID_TREBLE: UUID = UUID.fromString("40E2B030-1A42-3927-BE66-D88997799567")
    val CHAR_CH_EQ_STATUS: UUID = UUID.fromString("40E2B030-1A42-33AA-AD33-D33550055628")
    val CHAR_CH_EQ_PRESET: UUID = UUID.fromString("40E2B030-1A42-33AA-AD11-D66666688567")
    val CHAR_CH12_PHANTOM: UUID = UUID.fromString("40E2B030-1A42-33AA-AD33-D22441122854")
    val CHAR_CH12_MIC_LINE: UUID = UUID.fromString("40E2B030-1A42-33AA-AD33-D22441145688")
    val CHAR_CH13_SENSOR: UUID = UUID.fromString("40E2B030-1A42-33AA-AD33-D22441199765")
    val CHAR_FX_SEND: UUID = UUID.fromString("40E2B030-1A42-33AA-AD33-D22441369741")
    val CHAR_FX_RETURN: UUID = UUID.fromString("40E2B030-1A42-33AA-AD33-D22441392745")
    val CHAR_FX_STATUS: UUID = UUID.fromString("40E2B030-1A42-33AA-AD33-D22441335599")
    val CHAR_DUCKING: UUID = UUID.fromString("40E2B030-1A42-33AA-AD33-D22441199776")
    val CHAR_PASS_THRU: UUID = UUID.fromString("40E2B030-1A42-33AA-AD33-D22441177639")
    val CHAR_SYSTEM_LOCK: UUID = UUID.fromString("40E2B030-1A42-33AA-AD11-D22222111111")
    val CHAR_LOCATE_SPEAKER: UUID = UUID.fromString("40E2B030-1A42-33AA-AD33-D224413021BA")

    val CCCD: UUID = UUID.fromString("00002902-0000-1000-8000-00805F9B34FB")
    const val MANUFACTURER_ID: Int = 0x1EFC
}

object EonTables {
    val MASTER_VOL_DB = intArrayOf(
        -100, -80, -65, -55, -50, -45, -40, -37, -34, -32, -30,
        -28, -26, -24, -22, -20, -18, -16, -14, -13, -12, -11,
        -10, -9, -8, -7, -6, -5, -4, -3, -2, -1, 0,
    )

    val CHANNEL_VOL_DB = intArrayOf(
        -81, -80, -65, -55, -47, -39, -31, -25, -20, -17, -14,
        -11, -9, -7, -5, -4, -3, -2, -1, 0, 1, 3, 5, 7, 9,
        11, 13, 15, 17, 19, 21, 23, 26,
    )

    val FX_DB = intArrayOf(
        -100, -80, -65, -55, -50, -45, -40, -37, -34, -32, -30,
        -28, -26, -24, -22, -20, -18, -16, -14, -13, -12, -11,
        -10, -9, -8, -7, -6, -5, -4, -3, -2, -1, 0,
    )

    val OUTPUT_EQ_PRESETS = listOf(
        "Custom", "Flat", "Speech", "KTV", "DJ", "Cafe", "Brighter", "Darker"
    )

    val CHANNEL_EQ_PRESETS = listOf(
        "Custom", "Speech", "Female Vocal", "Male Vocal",
        "Female Ballad", "Male Ballad", "Acoustic Gtr", "Bass Gtr"
    )

    /** Default All-Rounder Heavy Bass Output EQ (+8.5 dB @ 58 Hz). */
    val ALLROUNDER_HEAVY_BASS_BANDS = listOf(
        EqBand(0, 58, 8.5, 1.50),
        EqBand(1, 95, 8.0, 1.70),
        EqBand(2, 220, -3.5, 2.20),
        EqBand(3, 550, -2.0, 2.20),
        EqBand(4, 1500, 0.5, 2.00),
        EqBand(5, 3500, 0.5, 2.50),
        EqBand(6, 8000, 2.0, 2.00),
        EqBand(7, 12500, 3.0, 2.00),
    )

    /** PS5 3.5mm AUX Cinema & Game Output EQ (+6.5 dB sub + clear voice/footsteps). */
    val PS5_AUX_BANDS = listOf(
        EqBand(0, 58, 6.5, 1.50),
        EqBand(1, 95, 6.0, 1.70),
        EqBand(2, 220, -3.0, 2.20),
        EqBand(3, 550, -1.0, 2.20),
        EqBand(4, 1500, 0.5, 2.00),
        EqBand(5, 3500, 1.0, 2.50),
        EqBand(6, 8000, 1.5, 2.00),
        EqBand(7, 12500, 2.0, 2.00),
    )

    /** Clean-Headroom Thumpy Bass Output EQ (maximizes punch before DSP limiter). */
    val CLEAN_HEADROOM_BANDS = listOf(
        EqBand(0, 58, 6.5, 1.50),
        EqBand(1, 95, 6.0, 1.70),
        EqBand(2, 220, -4.5, 2.20),
        EqBand(3, 550, -3.0, 2.20),
        EqBand(4, 1500, -1.0, 2.00),
        EqBand(5, 3500, -0.5, 2.50),
        EqBand(6, 8000, 0.5, 2.00),
        EqBand(7, 12500, 1.5, 2.00),
    )

    /** Neutral Flat Output EQ. */
    val FLAT_BANDS = listOf(
        EqBand(0, 125, 0.0, 1.41),
        EqBand(1, 250, 0.0, 1.41),
        EqBand(2, 500, 0.0, 1.41),
        EqBand(3, 1000, 0.0, 1.41),
        EqBand(4, 2000, 0.0, 1.41),
        EqBand(5, 4000, 0.0, 1.41),
        EqBand(6, 8000, 0.0, 1.41),
        EqBand(7, 16000, 0.0, 1.41),
    )
}

data class EqBand(
    val band: Int,
    val freqHz: Int,
    val gainDb: Double,
    val q: Double,
)

enum class ThemeMode(val label: String) {
    SYSTEM("Auto (System)"),
    LIGHT("Light"),
    DARK("Dark"),
}

enum class HeadroomLevel {
    IDLE,
    MUTED,
    GREEN,
    AMBER,
    RED,
}

data class HeadroomStatus(
    val level: HeadroomLevel,
    val badge: String,
    val detail: String,
)

data class SpeakerState(
    val firmware: String = "",
    val batteryPct: Int = 0,
    val acPower: Boolean? = null,
    val masterVol: Int = 0,
    val channelVols: List<Int> = listOf(0, 0, 0, 0),
    val masterMute: Boolean = false,
    val channelMutes: List<Boolean> = listOf(false, false, false, false),
    val eqEnabled: Boolean = false,
    val eqPreset: Int = 0,
    val eqBands: List<EqBand> = EonTables.FLAT_BANDS,
    val ch4SourceAux: Boolean = false,
    val chBass: List<Int> = listOf(5, 5, 5, 5),
    val chTreble: List<Int> = listOf(5, 5, 5, 5),
    val chEqEnabled: List<Boolean> = listOf(false, false, false, false),
    val chEqPresets: List<Int> = listOf(0, 0, 0, 0),
    val phantom: List<Boolean> = listOf(false, false),
    val micLine: List<Int> = listOf(0, 0),
    val duckingEnabled: Boolean = false,
    val duckingThreshold: Int = 5,
    val duckingRange: Int = 12,
    val duckingRelease: Int = 20,
    val duckingSensors: List<Boolean> = listOf(true, true, false),
    val fxSends: List<List<Int>> = listOf(listOf(0, 0, 0), listOf(0, 0, 0), listOf(0, 0, 0)),
    val fxReturn: Int = 24,
    val fxStatus: List<Boolean> = listOf(false, false, false, false),
    val passThruEnabled: Boolean = false,
    val speakerHpfHz: Int = 100,
    val systemLocked: Boolean = false,
) {
    fun masterDbString(): String {
        val db = EonTables.MASTER_VOL_DB[masterVol.coerceIn(0, 32)]
        return if (db <= -80) "-\u221e dB" else String.format("%+d dB", db)
    }

    fun channelDbString(index: Int): String {
        val v = channelVols.getOrElse(index) { 0 }.coerceIn(0, 32)
        val db = EonTables.CHANNEL_VOL_DB[v]
        return if (db <= -80) "-\u221e dB" else String.format("%+d dB", db)
    }

    companion object {
        fun fxDbString(index: Int): String {
            val db = EonTables.FX_DB[index.coerceIn(0, 32)]
            return if (db <= -80) "-\u221e" else String.format("%+d dB", db)
        }

        fun toneDbString(step: Int): String {
            val db = (step.coerceIn(0, 10) - 5) * 1.8
            return String.format("%+.1f dB", db)
        }

        fun computeHeadroom(state: SpeakerState, isConnected: Boolean): HeadroomStatus {
            if (!isConnected) {
                return HeadroomStatus(
                    level = HeadroomLevel.IDLE,
                    badge = "STANDBY",
                    detail = "Tap Scan to connect to your JBL EON ONE Compact.",
                )
            }
            val mDb = EonTables.MASTER_VOL_DB[state.masterVol.coerceIn(0, 32)]
            if (state.masterMute || state.channelMutes.all { it } || mDb <= -80) {
                return HeadroomStatus(
                    level = HeadroomLevel.MUTED,
                    badge = "MUTED",
                    detail = "Master or all channels are currently muted.",
                )
            }
            val ch4Db = EonTables.CHANNEL_VOL_DB[state.channelVols[3].coerceIn(0, 32)]
            val maxBoost = if (state.eqEnabled) (state.eqBands.maxOfOrNull { it.gainDb } ?: 0.0) else 0.0
            return if (!state.ch4SourceAux) {
                val net = ch4Db + mDb + max(0.0, maxBoost)
                when {
                    net > 1.5 -> HeadroomStatus(
                        level = HeadroomLevel.RED,
                        badge = "RED LIMITER RISK",
                        detail = String.format(
                            "BT Peak Sum: %+.1f dB (CH4 %+d + Master %+d + EQ %+.1f). Lower CH4 or Master if red ring triggers.",
                            net, ch4Db, mDb, maxBoost
                        ),
                    )
                    net > -2.5 -> HeadroomStatus(
                        level = HeadroomLevel.AMBER,
                        badge = "HEAVY BASS / WARM",
                        detail = String.format(
                            "BT Peak Sum: %+.1f dB (CH4 %+d + Master %+d + EQ %+.1f). Strong sub punch with slight limit headroom.",
                            net, ch4Db, mDb, maxBoost
                        ),
                    )
                    else -> HeadroomStatus(
                        level = HeadroomLevel.GREEN,
                        badge = "GREEN HEADROOM",
                        detail = String.format(
                            "Clean Headroom: %+.1f dB net (CH4 %+d + Master %+d + EQ %+.1f).",
                            net, ch4Db, mDb, maxBoost
                        ),
                    )
                }
            } else {
                if (ch4Db < 0) {
                    HeadroomStatus(
                        level = HeadroomLevel.AMBER,
                        badge = "AUX LOW GAIN",
                        detail = "CH4 is ${ch4Db} dB in AUX mode — tap PS5 (3.5mm AUX) for +5 dB gain.",
                    )
                } else {
                    HeadroomStatus(
                        level = HeadroomLevel.GREEN,
                        badge = "AUX GAIN OK",
                        detail = String.format(
                            "AUX Mode: CH4 %+d dB, Master %+d dB, Max EQ %+.1f dB.",
                            ch4Db, mDb, maxBoost
                        ),
                    )
                }
            }
        }
    }
}

object EonCodec {
    fun encodeGainDb(db: Double): Int {
        return ((db.coerceIn(-9.0, 9.0) + 9.0) * 10.0).roundToInt().coerceIn(0, 180)
    }

    fun decodeGainDb(rawByte: Int): Double {
        val db = (rawByte and 0xFF) / 10.0 - 9.0
        return (db * 10.0).roundToInt() / 10.0
    }

    fun encodeOutputEqBand(band: EqBand): ByteArray {
        val idx = band.band.coerceIn(0, 7)
        val gainRaw = encodeGainDb(band.gainDb)
        val freq = band.freqHz.coerceIn(20, 20000)
        val qRaw = (band.q.coerceIn(0.1, 16.0) * 100.0).roundToInt().coerceIn(1, 1600)
        return byteArrayOf(
            idx.toByte(),
            gainRaw.toByte(),
            ((freq shr 8) and 0xFF).toByte(),
            (freq and 0xFF).toByte(),
            ((qRaw shr 8) and 0xFF).toByte(),
            (qRaw and 0xFF).toByte(),
        )
    }

    fun decodeOutputEqRead(data: ByteArray): List<EqBand>? {
        return when (data.size) {
            40 -> (0 until 8).map { i ->
                val o = i * 5
                val g = decodeGainDb(data[o].toInt() and 0xFF)
                val f = ((data[o + 1].toInt() and 0xFF) shl 8) or (data[o + 2].toInt() and 0xFF)
                val qRaw = ((data[o + 3].toInt() and 0xFF) shl 8) or (data[o + 4].toInt() and 0xFF)
                val q = (qRaw * 0.01 * 100.0).roundToInt() / 100.0
                EqBand(i, f, g, q)
            }
            48 -> (0 until 8).map { i ->
                val o = i * 6
                val g = decodeGainDb(data[o + 1].toInt() and 0xFF)
                val f = ((data[o + 2].toInt() and 0xFF) shl 8) or (data[o + 3].toInt() and 0xFF)
                val qRaw = ((data[o + 4].toInt() and 0xFF) shl 8) or (data[o + 5].toInt() and 0xFF)
                val q = (qRaw * 0.01 * 100.0).roundToInt() / 100.0
                EqBand(i, f, g, q)
            }
            else -> null
        }
    }

    fun encodeVolumeMute(ch: Int, isMute: Boolean, value: Int, threeByte: Boolean): ByteArray {
        val base = byteArrayOf(
            ch.coerceIn(0, 4).toByte(),
            if (isMute) 1 else 0,
            value.toByte(),
        )
        return if (threeByte) base else base + byteArrayOf(0, 0, 0)
    }

    fun toneDbToStep(db: Double): Int {
        return (5.0 + db.coerceIn(-9.0, 9.0) / 1.8).roundToInt().coerceIn(0, 10)
    }

    /** Computes composite RBJ peaking EQ magnitude response in dB at `freq` Hz (48 kHz sample rate). */
    fun peakingEqResponseDb(freq: Double, bands: List<EqBand>, fs: Double = 48000.0): Double {
        var totalDb = 0.0
        for (band in bands) {
            if (band.freqHz <= 0 || band.q <= 0.0 || kotlin.math.abs(band.gainDb) < 1e-4) continue
            val fc = band.freqHz.toDouble().coerceIn(20.0, fs * 0.45)
            val a = 10.0.pow(band.gainDb / 40.0)
            val w0 = 2.0 * PI * fc / fs
            val alpha = sin(w0) / (2.0 * max(0.1, band.q))
            val cosW0 = cos(w0)

            val b0 = 1.0 + alpha * a
            val b1 = -2.0 * cosW0
            val b2 = 1.0 - alpha * a
            val a0 = 1.0 + alpha / a
            val a1 = -2.0 * cosW0
            val a2 = 1.0 - alpha / a

            val w = 2.0 * PI * freq / fs
            val c1 = cos(w)
            val s1 = sin(w)
            val c2 = cos(2.0 * w)
            val s2 = sin(2.0 * w)

            val nr = b0 + b1 * c1 + b2 * c2
            val ni = -b1 * s1 - b2 * s2
            val dr = a0 + a1 * c1 + a2 * c2
            val di = -a1 * s1 - a2 * s2

            val mag2 = (nr * nr + ni * ni) / max(1e-18, dr * dr + di * di)
            totalDb += 10.0 * log10(max(1e-12, mag2))
        }
        return totalDb
    }
}
