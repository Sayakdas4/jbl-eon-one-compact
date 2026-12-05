package com.jbl.eoncompact.ble

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

class EonCodecTest {

    @Test
    fun `encode and decode gain dB preserves 0_1 dB precision`() {
        assertEquals(175, EonCodec.encodeGainDb(8.5))
        assertEquals(8.5, EonCodec.decodeGainDb(175), 0.001)

        assertEquals(0, EonCodec.encodeGainDb(-12.0))
        assertEquals(-9.0, EonCodec.decodeGainDb(0), 0.001)

        assertEquals(180, EonCodec.encodeGainDb(15.0))
        assertEquals(9.0, EonCodec.decodeGainDb(180), 0.001)
    }

    @Test
    fun `encodeOutputEqBand packs 6 big-endian bytes cleanly`() {
        val band = EqBand(band = 0, freqHz = 58, gainDb = 8.5, q = 1.50)
        val encoded = EonCodec.encodeOutputEqBand(band)
        assertEquals(6, encoded.size)
        assertArrayEquals(
            byteArrayOf(
                0x00,
                175.toByte(),
                0x00,
                58,
                0x00,
                150.toByte(),
            ),
            encoded,
        )
    }

    @Test
    fun `decodeOutputEqRead supports both 40-byte and 48-byte firmware payloads`() {
        val bands = EonTables.ALLROUNDER_HEAVY_BASS_BANDS
        val packet48 = ByteArray(48)
        bands.forEachIndexed { idx, b ->
            val enc = EonCodec.encodeOutputEqBand(b)
            System.arraycopy(enc, 0, packet48, idx * 6, 6)
        }
        val decoded48 = EonCodec.decodeOutputEqRead(packet48)
        assertNotNull(decoded48)
        assertEquals(8, decoded48!!.size)
        assertEquals(58, decoded48[0].freqHz)
        assertEquals(8.5, decoded48[0].gainDb, 0.05)
        assertEquals(1.50, decoded48[0].q, 0.01)

        val packet40 = ByteArray(40)
        bands.forEachIndexed { idx, b ->
            val enc = EonCodec.encodeOutputEqBand(b)
            System.arraycopy(enc, 1, packet40, idx * 5, 5)
        }
        val decoded40 = EonCodec.decodeOutputEqRead(packet40)
        assertNotNull(decoded40)
        assertEquals(8, decoded40!!.size)
        assertEquals(95, decoded40[1].freqHz)
        assertEquals(8.0, decoded40[1].gainDb, 0.05)

        assertNull(EonCodec.decodeOutputEqRead(ByteArray(12)))
    }

    @Test
    fun `encodeVolumeMute supports 3-byte and 6-byte framing`() {
        val three = EonCodec.encodeVolumeMute(ch = 4, isMute = false, value = 17, threeByte = true)
        assertArrayEquals(byteArrayOf(4, 0, 17), three)

        val six = EonCodec.encodeVolumeMute(ch = 0, isMute = true, value = 1, threeByte = false)
        assertArrayEquals(byteArrayOf(0, 1, 1, 0, 0, 0), six)
    }

    @Test
    fun `preset tables match finalized All-Rounder and PS5 AUX curves`() {
        assertEquals(8, EonTables.ALLROUNDER_HEAVY_BASS_BANDS.size)
        assertEquals(58, EonTables.ALLROUNDER_HEAVY_BASS_BANDS[0].freqHz)
        assertEquals(8.5, EonTables.ALLROUNDER_HEAVY_BASS_BANDS[0].gainDb, 0.001)

        assertEquals(8, EonTables.PS5_AUX_BANDS.size)
        assertEquals(58, EonTables.PS5_AUX_BANDS[0].freqHz)
        assertEquals(6.5, EonTables.PS5_AUX_BANDS[0].gainDb, 0.001)

        assertEquals(33, EonTables.MASTER_VOL_DB.size)
        assertEquals(-6, EonTables.MASTER_VOL_DB[26])
        assertEquals(-2, EonTables.CHANNEL_VOL_DB[17])
        assertEquals(5, EonTables.CHANNEL_VOL_DB[22])
    }

    @Test
    fun `peakingEqResponseDb produces expected boost around center frequency`() {
        val subDb = EonCodec.peakingEqResponseDb(58.0, EonTables.ALLROUNDER_HEAVY_BASS_BANDS)
        val flatDb = EonCodec.peakingEqResponseDb(1000.0, EonTables.FLAT_BANDS)
        assertTrue("Expected positive sub-bass boost, got $subDb", subDb > 7.0)
        assertTrue("Expected flat 0 dB response, got $flatDb", abs(flatDb) < 1e-6)
    }

    @Test
    fun `headroom computation accurately classifies muted and clean states`() {
        val muted = SpeakerState(masterVol = 26, masterMute = true)
        assertEquals(
            HeadroomLevel.MUTED,
            SpeakerState.computeHeadroom(muted, isConnected = true).level,
        )

        val auxOk = SpeakerState(
            masterVol = 26,
            channelVols = listOf(0, 0, 0, 22),
            ch4SourceAux = true,
            eqEnabled = true,
            eqBands = EonTables.PS5_AUX_BANDS,
        )
        assertEquals(
            HeadroomLevel.GREEN,
            SpeakerState.computeHeadroom(auxOk, isConnected = true).level,
        )
    }
}
