package com.jbl.eoncompact.ble

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.bluetooth.le.BluetoothLeScanner
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.Context
import android.os.Build
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import java.nio.charset.StandardCharsets
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap
import kotlin.math.roundToInt

data class DiscoveredSpeaker(
    val address: String,
    val name: String,
    val rssi: Int,
    val device: BluetoothDevice? = null,
)

private sealed class GattOperation {
    data class Read(val charUuid: UUID) : GattOperation()
    data class Write(val charUuid: UUID, val payload: ByteArray, val allowVolumeRetry: Boolean = false) : GattOperation()
    data class EnableNotify(val charUuid: UUID) : GattOperation()
}

@SuppressLint("MissingPermission")
class EonBleManager(context: Context) {

    private val appContext = context.applicationContext
    private val prefs = appContext.getSharedPreferences("eon_compact_prefs", Context.MODE_PRIVATE)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private val bluetoothManager: BluetoothManager? =
        appContext.getSystemService(Context.BLUETOOTH_SERVICE) as? BluetoothManager
    private val bluetoothAdapter: BluetoothAdapter?
        get() = bluetoothManager?.adapter
    private val scanner: BluetoothLeScanner?
        get() = bluetoothAdapter?.bluetoothLeScanner

    private val _state = MutableStateFlow(SpeakerState())
    val state: StateFlow<SpeakerState> = _state.asStateFlow()

    private val _isConnected = MutableStateFlow(false)
    val isConnected: StateFlow<Boolean> = _isConnected.asStateFlow()

    private val _isScanning = MutableStateFlow(false)
    val isScanning: StateFlow<Boolean> = _isScanning.asStateFlow()

    private val _connectedName = MutableStateFlow("")
    val connectedName: StateFlow<String> = _connectedName.asStateFlow()

    private val _connectedAddress = MutableStateFlow("")
    val connectedAddress: StateFlow<String> = _connectedAddress.asStateFlow()

    private val _lastSavedAddress = MutableStateFlow(
        prefs.getString("last_address", "54:B7:E5:E9:F9:B9") ?: "54:B7:E5:E9:F9:B9"
    )
    val lastSavedAddress: StateFlow<String> = _lastSavedAddress.asStateFlow()

    private val _statusText = MutableStateFlow("Ready")
    val statusText: StateFlow<String> = _statusText.asStateFlow()

    private val _discovered = MutableStateFlow<List<DiscoveredSpeaker>>(emptyList())
    val discovered: StateFlow<List<DiscoveredSpeaker>> = _discovered.asStateFlow()

    private val _logs = MutableStateFlow<List<String>>(emptyList())
    val logs: StateFlow<List<String>> = _logs.asStateFlow()

    private val _themeMode = MutableStateFlow(
        ThemeMode.entries.getOrElse(prefs.getInt("theme_mode", 0)) { ThemeMode.SYSTEM }
    )
    val themeMode: StateFlow<ThemeMode> = _themeMode.asStateFlow()

    private val _autoSyncSeconds = MutableStateFlow(prefs.getInt("auto_sync_sec", 4))
    val autoSyncSeconds: StateFlow<Int> = _autoSyncSeconds.asStateFlow()

    private val _showAllBleDevices = MutableStateFlow(false)
    val showAllBleDevices: StateFlow<Boolean> = _showAllBleDevices.asStateFlow()

    private val _activePresetLabel = MutableStateFlow("Custom / Live")
    val activePresetLabel: StateFlow<String> = _activePresetLabel.asStateFlow()

    private var gatt: BluetoothGatt? = null
    private val characteristics = ConcurrentHashMap<UUID, BluetoothGattCharacteristic>()
    private val seenScanAddresses = ConcurrentHashMap<String, DiscoveredSpeaker>()

    private var opChannel = Channel<GattOperation>(Channel.UNLIMITED)
    private var opWorkerJob: Job? = null
    private var inflightDeferred: CompletableDeferred<Int>? = null
    private var inflightCharUuid: UUID? = null

    @Volatile
    private var useThreeByteVolume: Boolean? = null

    @Volatile
    private var pendingVolRetryPayload: ByteArray? = null

    private val coalescedWriteJobs = ConcurrentHashMap<String, Job>()
    private var scanTimeoutJob: Job? = null
    private var autoSyncJob: Job? = null

    private val timeFmt = SimpleDateFormat("HH:mm:ss", Locale.US)

    private val allReadableUuids = listOf(
        EonUuid.CHAR_FIRMWARE,
        EonUuid.CHAR_BATTERY,
        EonUuid.CHAR_POWER_MGMT,
        EonUuid.CHAR_VOLUME_MUTE,
        EonUuid.CHAR_OUTPUT_EQ_STATUS,
        EonUuid.CHAR_OUTPUT_EQ_PRESET,
        EonUuid.CHAR_OUTPUT_EQ_TUNE,
        EonUuid.CHAR_CH4_SOURCE,
        EonUuid.CHAR_CH_BASS_MID_TREBLE,
        EonUuid.CHAR_CH_EQ_STATUS,
        EonUuid.CHAR_CH_EQ_PRESET,
        EonUuid.CHAR_CH12_PHANTOM,
        EonUuid.CHAR_CH12_MIC_LINE,
        EonUuid.CHAR_CH13_SENSOR,
        EonUuid.CHAR_FX_SEND,
        EonUuid.CHAR_FX_RETURN,
        EonUuid.CHAR_FX_STATUS,
        EonUuid.CHAR_DUCKING,
        EonUuid.CHAR_PASS_THRU,
        EonUuid.CHAR_SYSTEM_LOCK,
    )

    private val notifyUuids = listOf(
        EonUuid.CHAR_VOLUME_MUTE,
        EonUuid.CHAR_OUTPUT_EQ_TUNE,
        EonUuid.CHAR_OUTPUT_EQ_STATUS,
        EonUuid.CHAR_OUTPUT_EQ_PRESET,
        EonUuid.CHAR_CH4_SOURCE,
        EonUuid.CHAR_CH_BASS_MID_TREBLE,
        EonUuid.CHAR_CH_EQ_STATUS,
        EonUuid.CHAR_CH_EQ_PRESET,
        EonUuid.CHAR_CH12_PHANTOM,
        EonUuid.CHAR_CH12_MIC_LINE,
        EonUuid.CHAR_CH13_SENSOR,
        EonUuid.CHAR_FX_SEND,
        EonUuid.CHAR_FX_RETURN,
        EonUuid.CHAR_FX_STATUS,
        EonUuid.CHAR_DUCKING,
        EonUuid.CHAR_PASS_THRU,
        EonUuid.CHAR_SYSTEM_LOCK,
        EonUuid.CHAR_BATTERY,
        EonUuid.CHAR_POWER_MGMT,
    )

    fun setThemeMode(mode: ThemeMode) {
        _themeMode.value = mode
        prefs.edit().putInt("theme_mode", mode.ordinal).apply()
    }

    fun setShowAllBleDevices(showAll: Boolean) {
        _showAllBleDevices.value = showAll
        updateDiscoveredList()
    }

    fun setAutoSync(seconds: Int) {
        val clamped = seconds.coerceIn(0, 60)
        _autoSyncSeconds.value = clamped
        prefs.edit().putInt("auto_sync_sec", clamped).apply()
        autoSyncJob?.cancel()
        if (clamped > 0 && _isConnected.value) {
            autoSyncJob = scope.launch {
                while (true) {
                    delay(clamped * 1000L)
                    if (_isConnected.value) refreshQuickStatus()
                }
            }
        }
    }

    fun log(tag: String, message: String) {
        val stamp = timeFmt.format(Date())
        val line = "[$stamp] $tag: $message"
        _logs.update { current -> (current + line).takeLast(120) }
    }

    fun clearLogs() {
        _logs.value = emptyList()
    }

    // MARK: - Scan & Connection

    fun startScan() {
        val adapter = bluetoothAdapter
        if (adapter == null) {
            _statusText.value = "Bluetooth unavailable"
            log("BLE", "Device has no Bluetooth adapter.")
            return
        }
        if (!adapter.isEnabled) {
            _statusText.value = "Turn on Bluetooth"
            log("BLE", "Bluetooth is powered off.")
            return
        }
        val leScanner = scanner
        if (leScanner == null) {
            _statusText.value = "BLE Scanner unavailable"
            return
        }

        stopScan()
        seenScanAddresses.clear()
        _discovered.value = emptyList()
        _isScanning.value = true
        _statusText.value = "Scanning..."
        log("BLE", "Scanning for JBL EON ONE Compact...")

        val settings = ScanSettings.Builder()
            .setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY)
            .build()
        try {
            leScanner.startScan(null, settings, scanCallback)
        } catch (ex: SecurityException) {
            _isScanning.value = false
            _statusText.value = "Permission needed"
            log("BLE", "Scan permission denied: ${ex.message}")
            return
        }

        scanTimeoutJob = scope.launch {
            delay(8000L)
            stopScan()
            if (!_isConnected.value && _discovered.value.isEmpty()) {
                _statusText.value = "No JBL EON found"
            }
        }
    }

    fun stopScan() {
        scanTimeoutJob?.cancel()
        scanTimeoutJob = null
        if (_isScanning.value) {
            runCatching { scanner?.stopScan(scanCallback) }
            _isScanning.value = false
            if (!_isConnected.value && _statusText.value == "Scanning...") {
                _statusText.value = "Ready"
            }
        }
    }

    fun connect(speaker: DiscoveredSpeaker) {
        val device = speaker.device ?: runCatching {
            bluetoothAdapter?.getRemoteDevice(speaker.address)
        }.getOrNull() ?: return
        connectDevice(device, speaker.name)
    }

    fun connectDirectAddress(address: String) {
        val normalized = address.trim().uppercase(Locale.US)
        val adapter = bluetoothAdapter ?: return
        if (!BluetoothAdapter.checkBluetoothAddress(normalized)) {
            _statusText.value = "Invalid MAC address"
            return
        }
        val device = adapter.getRemoteDevice(normalized)
        connectDevice(device, "EON ONE Compact")
    }

    private fun connectDevice(device: BluetoothDevice, displayName: String) {
        stopScan()
        disconnectInternal(keepLogs = true)

        _statusText.value = "Connecting..."
        _connectedName.value = displayName
        _connectedAddress.value = device.address
        log("BLE", "Connecting to $displayName (${device.address})...")

        startGattWorker()
        gatt = try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                device.connectGatt(appContext, false, gattCallback, BluetoothDevice.TRANSPORT_LE)
            } else {
                device.connectGatt(appContext, false, gattCallback)
            }
        } catch (ex: SecurityException) {
            _statusText.value = "Permission needed"
            log("BLE", "Connect security exception: ${ex.message}")
            null
        }
    }

    fun disconnect() {
        disconnectInternal(keepLogs = true)
        _statusText.value = "Disconnected"
        log("BLE", "Disconnected by user.")
    }

    private fun disconnectInternal(keepLogs: Boolean) {
        autoSyncJob?.cancel()
        coalescedWriteJobs.values.forEach { it.cancel() }
        coalescedWriteJobs.clear()
        opWorkerJob?.cancel()
        opChannel.close()
        opChannel = Channel(Channel.UNLIMITED)
        inflightDeferred?.cancel()
        inflightDeferred = null
        characteristics.clear()
        useThreeByteVolume = null
        pendingVolRetryPayload = null
        runCatching {
            gatt?.disconnect()
            gatt?.close()
        }
        gatt = null
        _isConnected.value = false
        if (!keepLogs) _logs.value = emptyList()
    }

    private val scanCallback = object : ScanCallback() {
        override fun onScanResult(callbackType: Int, result: ScanResult) {
            handleScanResult(result)
        }

        override fun onBatchScanResults(results: MutableList<ScanResult>) {
            results.forEach(::handleScanResult)
        }

        override fun onScanFailed(errorCode: Int) {
            _isScanning.value = false
            _statusText.value = "Scan error ($errorCode)"
            log("BLE", "LE scan failed with code $errorCode")
        }
    }

    private fun handleScanResult(result: ScanResult) {
        val device = result.device ?: return
        val record = result.scanRecord
        val localName = (record?.deviceName ?: runCatching { device.name }.getOrNull() ?: "").trim()
        val hasJblMfg = record?.getManufacturerSpecificData(EonUuid.MANUFACTURER_ID) != null
        val hasAudioSvc = record?.serviceUuids?.any { it.uuid == EonUuid.SERVICE_AUDIO } == true
        val looksLikeJbl = hasJblMfg || hasAudioSvc ||
            localName.contains("EON", ignoreCase = true) ||
            localName.contains("JBL", ignoreCase = true)

        if (!_showAllBleDevices.value && !looksLikeJbl) return

        val display = if (localName.isNotEmpty()) localName else if (looksLikeJbl) "JBL EON ONE Compact" else "BLE Device"
        seenScanAddresses[device.address] = DiscoveredSpeaker(
            address = device.address,
            name = display,
            rssi = result.rssi,
            device = device,
        )
        updateDiscoveredList()
    }

    private fun updateDiscoveredList() {
        val sorted = seenScanAddresses.values
            .filter { item ->
                _showAllBleDevices.value ||
                    item.name.contains("EON", ignoreCase = true) ||
                    item.name.contains("JBL", ignoreCase = true) ||
                    item.address == _lastSavedAddress.value
            }
            .sortedByDescending { it.rssi }
        _discovered.value = sorted
    }

    // MARK: - Synchronized GATT Operation Queue

    private fun startGattWorker() {
        opWorkerJob?.cancel()
        opChannel = Channel(Channel.UNLIMITED)
        opWorkerJob = scope.launch {
            for (op in opChannel) {
                val activeGatt = gatt ?: break
                val ch = characteristics[when (op) {
                    is GattOperation.Read -> op.charUuid
                    is GattOperation.Write -> op.charUuid
                    is GattOperation.EnableNotify -> op.charUuid
                }] ?: continue

                val deferred = CompletableDeferred<Int>()
                inflightDeferred = deferred
                inflightCharUuid = ch.uuid

                val started = when (op) {
                    is GattOperation.Read -> activeGatt.readCharacteristic(ch)
                    is GattOperation.Write -> {
                        if (op.allowVolumeRetry) {
                            pendingVolRetryPayload = byteArrayOf(op.payload[0], op.payload[1], op.payload[2])
                        }
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                            activeGatt.writeCharacteristic(
                                ch,
                                op.payload,
                                BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT
                            ) == android.bluetooth.BluetoothStatusCodes.SUCCESS
                        } else {
                            @Suppress("DEPRECATION")
                            ch.writeType = BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT
                            @Suppress("DEPRECATION")
                            ch.value = op.payload
                            @Suppress("DEPRECATION")
                            activeGatt.writeCharacteristic(ch)
                        }
                    }
                    is GattOperation.EnableNotify -> {
                        activeGatt.setCharacteristicNotification(ch, true)
                        val cccd = ch.getDescriptor(EonUuid.CCCD)
                        if (cccd != null) {
                            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                                activeGatt.writeDescriptor(cccd, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE) ==
                                    android.bluetooth.BluetoothStatusCodes.SUCCESS
                            } else {
                                @Suppress("DEPRECATION")
                                cccd.value = BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
                                @Suppress("DEPRECATION")
                                activeGatt.writeDescriptor(cccd)
                            }
                        } else {
                            deferred.complete(BluetoothGatt.GATT_SUCCESS)
                            true
                        }
                    }
                }

                if (!started) {
                    deferred.complete(-1)
                }

                withTimeoutOrNull(2500L) { deferred.await() }
                inflightDeferred = null
                inflightCharUuid = null
                delay(18L)
            }
        }
    }

    private fun enqueueRead(uuid: UUID) {
        opChannel.trySend(GattOperation.Read(uuid))
    }

    private fun enqueueWrite(uuid: UUID, payload: ByteArray, allowVolumeRetry: Boolean = false) {
        opChannel.trySend(GattOperation.Write(uuid, payload, allowVolumeRetry))
    }

    private fun enqueueCoalescedWrite(key: String, delayMs: Long = 45L, block: () -> Unit) {
        coalescedWriteJobs[key]?.cancel()
        coalescedWriteJobs[key] = scope.launch {
            delay(delayMs)
            block()
        }
    }

    // MARK: - BluetoothGattCallback

    private val gattCallback = object : BluetoothGattCallback() {
        override fun onConnectionStateChange(g: BluetoothGatt, status: Int, newState: Int) {
            if (newState == BluetoothProfile.STATE_CONNECTED && status == BluetoothGatt.GATT_SUCCESS) {
                _isConnected.value = true
                _statusText.value = "Discovering..."
                val addr = g.device.address
                _lastSavedAddress.value = addr
                prefs.edit().putString("last_address", addr).apply()
                log("BLE", "Connected to $addr, discovering services...")
                g.discoverServices()
            } else if (newState == BluetoothProfile.STATE_DISCONNECTED) {
                val addr = g.device.address
                _isConnected.value = false
                autoSyncJob?.cancel()
                _statusText.value = if (status == 0) "Disconnected" else "Disconnected ($status)"
                log("BLE", "GATT disconnected ($addr, status=$status)")
                runCatching { g.close() }
                if (gatt === g) gatt = null
            }
        }

        override fun onServicesDiscovered(g: BluetoothGatt, status: Int) {
            if (status != BluetoothGatt.GATT_SUCCESS) {
                _statusText.value = "Service discovery failed ($status)"
                log("BLE", "Service discovery error $status")
                return
            }
            characteristics.clear()
            for (svc in g.services) {
                for (ch in svc.characteristics) {
                    characteristics[ch.uuid] = ch
                }
            }
            notifyUuids.forEach { uuid ->
                val ch = characteristics[uuid]
                if (ch != null && (ch.properties and BluetoothGattCharacteristic.PROPERTY_NOTIFY) != 0) {
                    opChannel.trySend(GattOperation.EnableNotify(uuid))
                }
            }
            _statusText.value = "Connected"
            log("BLE", "Ready (${characteristics.size} characteristics). Reading full state...")
            refreshAll()
            setAutoSync(_autoSyncSeconds.value)
        }

        override fun onDescriptorWrite(g: BluetoothGatt, descriptor: BluetoothGattDescriptor, status: Int) {
            inflightDeferred?.complete(status)
        }

        override fun onCharacteristicWrite(g: BluetoothGatt, characteristic: BluetoothGattCharacteristic, status: Int) {
            if (characteristic.uuid == EonUuid.CHAR_VOLUME_MUTE) {
                if (status == BluetoothGatt.GATT_INVALID_ATTRIBUTE_LENGTH && pendingVolRetryPayload != null) {
                    val retry = pendingVolRetryPayload!!
                    pendingVolRetryPayload = null
                    useThreeByteVolume = true
                    log("BLE", "FW < 6.3.4 detected: switching to 3-byte volume packets")
                    enqueueWrite(EonUuid.CHAR_VOLUME_MUTE, retry, allowVolumeRetry = false)
                } else if (status == BluetoothGatt.GATT_SUCCESS && useThreeByteVolume == null) {
                    useThreeByteVolume = false
                    pendingVolRetryPayload = null
                }
            }
            inflightDeferred?.complete(status)
        }

        @Deprecated("Legacy callback for Android < 13")
        @Suppress("DEPRECATION")
        override fun onCharacteristicRead(g: BluetoothGatt, characteristic: BluetoothGattCharacteristic, status: Int) {
            if (status == BluetoothGatt.GATT_SUCCESS) {
                characteristic.value?.let { handleCharacteristicData(characteristic.uuid, it) }
            }
            inflightDeferred?.complete(status)
        }

        override fun onCharacteristicRead(
            g: BluetoothGatt,
            characteristic: BluetoothGattCharacteristic,
            value: ByteArray,
            status: Int
        ) {
            if (status == BluetoothGatt.GATT_SUCCESS) {
                handleCharacteristicData(characteristic.uuid, value)
            }
            inflightDeferred?.complete(status)
        }

        @Deprecated("Legacy callback for Android < 13")
        @Suppress("DEPRECATION")
        override fun onCharacteristicChanged(g: BluetoothGatt, characteristic: BluetoothGattCharacteristic) {
            characteristic.value?.let { handleCharacteristicData(characteristic.uuid, it) }
        }

        override fun onCharacteristicChanged(
            g: BluetoothGatt,
            characteristic: BluetoothGattCharacteristic,
            value: ByteArray
        ) {
            handleCharacteristicData(characteristic.uuid, value)
        }
    }

    private fun handleCharacteristicData(uuid: UUID, data: ByteArray) {
        if (data.isEmpty()) return
        fun u8(i: Int) = data[i].toInt() and 0xFF

        _state.update { cur ->
            when (uuid) {
                EonUuid.CHAR_FIRMWARE -> {
                    val fw = String(data, StandardCharsets.UTF_8).trim('\u0000', ' ')
                    cur.copy(firmware = fw)
                }
                EonUuid.CHAR_BATTERY -> cur.copy(batteryPct = u8(0))
                EonUuid.CHAR_POWER_MGMT -> if (data.size >= 2) cur.copy(acPower = u8(0) != 0) else cur
                EonUuid.CHAR_VOLUME_MUTE -> {
                    if (data.size >= 10) {
                        cur.copy(
                            masterVol = u8(0),
                            channelVols = listOf(u8(1), u8(2), u8(3), u8(4)),
                            masterMute = u8(5) == 1,
                            channelMutes = listOf(u8(6) == 1, u8(7) == 1, u8(8) == 1, u8(9) == 1),
                        )
                    } else if (data.size >= 3) {
                        val ch = u8(0)
                        val isMute = u8(1) != 0
                        val v = u8(2)
                        when (ch) {
                            0 -> if (isMute) cur.copy(masterMute = v == 1) else cur.copy(masterVol = v)
                            in 1..4 -> {
                                val idx = ch - 1
                                if (isMute) {
                                    val mutes = cur.channelMutes.toMutableList()
                                    mutes[idx] = (v == 1)
                                    cur.copy(channelMutes = mutes)
                                } else {
                                    val vols = cur.channelVols.toMutableList()
                                    vols[idx] = v
                                    cur.copy(channelVols = vols)
                                }
                            }
                            else -> cur
                        }
                    } else cur
                }
                EonUuid.CHAR_OUTPUT_EQ_STATUS -> cur.copy(eqEnabled = u8(0) != 0)
                EonUuid.CHAR_OUTPUT_EQ_PRESET -> cur.copy(eqPreset = u8(0))
                EonUuid.CHAR_OUTPUT_EQ_TUNE -> {
                    val decodedAll = EonCodec.decodeOutputEqRead(data)
                    if (decodedAll != null) {
                        cur.copy(eqBands = decodedAll)
                    } else if (data.size == 6) {
                        val b = u8(0)
                        if (b in 0..7) {
                            val gDb = EonCodec.decodeGainDb(u8(1))
                            val freq = (u8(2) shl 8) or u8(3)
                            val qRaw = (u8(4) shl 8) or u8(5)
                            val q = (qRaw * 0.01 * 100.0).roundToInt() / 100.0
                            val next = cur.eqBands.toMutableList()
                            next[b] = EqBand(b, freq, gDb, q)
                            cur.copy(eqBands = next)
                        } else cur
                    } else cur
                }
                EonUuid.CHAR_CH4_SOURCE -> cur.copy(ch4SourceAux = u8(0) != 0)
                EonUuid.CHAR_CH_BASS_MID_TREBLE -> {
                    if (data.size >= 12) {
                        cur.copy(
                            chBass = (0 until 4).map { u8(it * 3) },
                            chTreble = (0 until 4).map { u8(it * 3 + 2) },
                        )
                    } else if (data.size >= 3) {
                        val chIdx = u8(0)
                        val param = u8(1)
                        val v = u8(2)
                        if (chIdx in 0..3 && v <= 10) {
                            when (param) {
                                0 -> cur.copy(chBass = cur.chBass.toMutableList().apply { set(chIdx, v) })
                                2 -> cur.copy(chTreble = cur.chTreble.toMutableList().apply { set(chIdx, v) })
                                else -> cur
                            }
                        } else cur
                    } else cur
                }
                EonUuid.CHAR_CH_EQ_STATUS -> {
                    if (data.size >= 4) {
                        cur.copy(chEqEnabled = (0 until 4).map { u8(it) != 0 })
                    } else if (data.size == 2 && u8(0) in 0..3) {
                        cur.copy(chEqEnabled = cur.chEqEnabled.toMutableList().apply { set(u8(0), u8(1) != 0) })
                    } else cur
                }
                EonUuid.CHAR_CH_EQ_PRESET -> {
                    if (data.size >= 4) {
                        cur.copy(chEqPresets = (0 until 4).map { u8(it) })
                    } else if (data.size == 2 && u8(0) in 0..3) {
                        cur.copy(chEqPresets = cur.chEqPresets.toMutableList().apply { set(u8(0), u8(1)) })
                    } else cur
                }
                EonUuid.CHAR_CH12_PHANTOM -> {
                    if (data.size >= 2 && u8(0) <= 1) {
                        cur.copy(phantom = cur.phantom.toMutableList().apply { set(u8(0), u8(1) != 0) })
                    } else cur
                }
                EonUuid.CHAR_CH12_MIC_LINE -> {
                    if (data.size >= 2 && u8(0) <= 1) {
                        cur.copy(micLine = cur.micLine.toMutableList().apply { set(u8(0), u8(1)) })
                    } else cur
                }
                EonUuid.CHAR_CH13_SENSOR -> {
                    if (data.size >= 3) {
                        cur.copy(duckingSensors = (0 until 3).map { u8(it) != 0 })
                    } else if (data.size == 2 && u8(0) <= 2) {
                        cur.copy(duckingSensors = cur.duckingSensors.toMutableList().apply { set(u8(0), u8(1) != 0) })
                    } else cur
                }
                EonUuid.CHAR_FX_SEND -> {
                    if (data.size >= 9) {
                        cur.copy(
                            fxSends = listOf(
                                listOf(u8(0), u8(1), u8(2)),
                                listOf(u8(3), u8(4), u8(5)),
                                listOf(u8(6), u8(7), u8(8)),
                            )
                        )
                    } else if (data.size == 3 && u8(0) <= 2 && u8(1) <= 2) {
                        val next = cur.fxSends.map { it.toMutableList() }.toMutableList()
                        next[u8(0)][u8(1)] = u8(2)
                        cur.copy(fxSends = next)
                    } else cur
                }
                EonUuid.CHAR_FX_RETURN -> cur.copy(fxReturn = u8(0))
                EonUuid.CHAR_FX_STATUS -> {
                    if (data.size >= 4) {
                        cur.copy(fxStatus = (0 until 4).map { u8(it) != 0 })
                    } else if (data.size == 2 && u8(0) <= 3) {
                        cur.copy(fxStatus = cur.fxStatus.toMutableList().apply { set(u8(0), u8(1) != 0) })
                    } else cur
                }
                EonUuid.CHAR_DUCKING -> {
                    if (data.size >= 4) {
                        cur.copy(
                            duckingThreshold = u8(0),
                            duckingRange = u8(1),
                            duckingRelease = u8(2),
                            duckingEnabled = u8(3) != 0,
                        )
                    } else if (data.size >= 2) {
                        when (u8(0)) {
                            0 -> cur.copy(duckingThreshold = u8(1))
                            1 -> cur.copy(duckingRange = u8(1))
                            2 -> cur.copy(duckingRelease = u8(1))
                            3 -> cur.copy(duckingEnabled = u8(1) != 0)
                            else -> cur
                        }
                    } else cur
                }
                EonUuid.CHAR_PASS_THRU -> {
                    if (data.size >= 4) {
                        val hpf = ((u8(2) shl 8) or u8(3)) * 10
                        cur.copy(passThruEnabled = u8(0) != 0, speakerHpfHz = hpf)
                    } else cur
                }
                EonUuid.CHAR_SYSTEM_LOCK -> cur.copy(systemLocked = u8(0) != 0)
                else -> cur
            }
        }
    }

    // MARK: - Refresh & Hardware Actions

    fun refreshAll() {
        if (!_isConnected.value) return
        allReadableUuids.forEach(::enqueueRead)
    }

    fun refreshQuickStatus() {
        if (!_isConnected.value) return
        enqueueRead(EonUuid.CHAR_BATTERY)
        enqueueRead(EonUuid.CHAR_POWER_MGMT)
        enqueueRead(EonUuid.CHAR_VOLUME_MUTE)
        enqueueRead(EonUuid.CHAR_CH4_SOURCE)
    }

    private fun sendVolumeOrMute(ch: Int, isMute: Boolean, value: Int) {
        val threeByte = useThreeByteVolume ?: false
        val payload = EonCodec.encodeVolumeMute(ch, isMute, value, threeByte = threeByte)
        enqueueWrite(EonUuid.CHAR_VOLUME_MUTE, payload, allowVolumeRetry = (useThreeByteVolume == null))
    }

    fun setMasterVolume(index: Int, coalesced: Boolean = true) {
        val v = index.coerceIn(0, 32)
        _state.update { it.copy(masterVol = v) }
        if (coalesced) {
            enqueueCoalescedWrite("vol_0") { sendVolumeOrMute(0, false, v) }
        } else {
            sendVolumeOrMute(0, false, v)
        }
    }

    fun setChannelVolume(ch1to4: Int, index: Int, coalesced: Boolean = true) {
        if (ch1to4 !in 1..4) return
        val v = index.coerceIn(0, 32)
        _state.update { st ->
            val next = st.channelVols.toMutableList().apply { set(ch1to4 - 1, v) }
            st.copy(channelVols = next)
        }
        if (coalesced) {
            enqueueCoalescedWrite("vol_$ch1to4") { sendVolumeOrMute(ch1to4, false, v) }
        } else {
            sendVolumeOrMute(ch1to4, false, v)
        }
    }

    fun setMasterMute(muted: Boolean) {
        _state.update { it.copy(masterMute = muted) }
        sendVolumeOrMute(0, true, if (muted) 1 else 0)
        log("MIXER", if (muted) "Master muted" else "Master unmuted")
    }

    fun setChannelMute(ch1to4: Int, muted: Boolean) {
        if (ch1to4 !in 1..4) return
        _state.update { st ->
            val next = st.channelMutes.toMutableList().apply { set(ch1to4 - 1, muted) }
            st.copy(channelMutes = next)
        }
        sendVolumeOrMute(ch1to4, true, if (muted) 1 else 0)
        log("MIXER", "CH$ch1to4 ${if (muted) "muted" else "unmuted"}")
    }

    fun setChannelTone(ch1to4: Int, isTreble: Boolean, dbValue: Double, coalesced: Boolean = true) {
        val chIdx = ch1to4 - 1
        if (chIdx !in 0..3) return
        val step = EonCodec.toneDbToStep(dbValue)
        _state.update { st ->
            if (isTreble) st.copy(chTreble = st.chTreble.toMutableList().apply { set(chIdx, step) })
            else st.copy(chBass = st.chBass.toMutableList().apply { set(chIdx, step) })
        }
        val param = if (isTreble) 2 else 0
        val op = { enqueueWrite(EonUuid.CHAR_CH_BASS_MID_TREBLE, byteArrayOf(chIdx.toByte(), param.toByte(), step.toByte())) }
        if (coalesced) enqueueCoalescedWrite("tone_${chIdx}_$param") { op() } else op()
    }

    fun setChannelEqEnabled(ch1to4: Int, enabled: Boolean) {
        val chIdx = ch1to4 - 1
        if (chIdx !in 0..3) return
        _state.update { st ->
            st.copy(chEqEnabled = st.chEqEnabled.toMutableList().apply { set(chIdx, enabled) })
        }
        enqueueWrite(EonUuid.CHAR_CH_EQ_STATUS, byteArrayOf(chIdx.toByte(), if (enabled) 1 else 0))
    }

    fun setChannelEqPreset(ch1to4: Int, presetIndex: Int) {
        val chIdx = ch1to4 - 1
        if (chIdx !in 0..3) return
        val p = presetIndex.coerceIn(0, EonTables.CHANNEL_EQ_PRESETS.lastIndex)
        _state.update { st ->
            st.copy(chEqPresets = st.chEqPresets.toMutableList().apply { set(chIdx, p) })
        }
        enqueueWrite(EonUuid.CHAR_CH_EQ_PRESET, byteArrayOf(chIdx.toByte(), p.toByte()))
    }

    fun setPhantom(ch1to2: Int, enabled: Boolean) {
        val chIdx = ch1to2 - 1
        if (chIdx !in 0..1) return
        _state.update { st ->
            st.copy(phantom = st.phantom.toMutableList().apply { set(chIdx, enabled) })
        }
        enqueueWrite(EonUuid.CHAR_CH12_PHANTOM, byteArrayOf(chIdx.toByte(), if (enabled) 1 else 0))
    }

    fun setMicLine(ch1to2: Int, lineMode: Boolean) {
        val chIdx = ch1to2 - 1
        if (chIdx !in 0..1) return
        _state.update { st ->
            st.copy(micLine = st.micLine.toMutableList().apply { set(chIdx, if (lineMode) 1 else 0) })
        }
        enqueueWrite(EonUuid.CHAR_CH12_MIC_LINE, byteArrayOf(chIdx.toByte(), if (lineMode) 1 else 0))
    }

    fun setOutputEqEnabled(enabled: Boolean) {
        _state.update { it.copy(eqEnabled = enabled) }
        enqueueWrite(EonUuid.CHAR_OUTPUT_EQ_STATUS, byteArrayOf(if (enabled) 1 else 0))
    }

    fun setOutputEqPreset(presetIndex: Int) {
        val idx = presetIndex.coerceIn(0, EonTables.OUTPUT_EQ_PRESETS.lastIndex)
        _state.update { it.copy(eqPreset = idx) }
        enqueueWrite(EonUuid.CHAR_OUTPUT_EQ_PRESET, byteArrayOf(idx.toByte()))
        scope.launch {
            delay(160L)
            refreshAll()
        }
    }

    fun sendOutputEqBand(band: EqBand, coalesced: Boolean = true) {
        if (band.band !in 0..7) return
        _state.update { st ->
            val next = st.eqBands.toMutableList().apply { set(band.band, band) }
            st.copy(eqBands = next)
        }
        val payload = EonCodec.encodeOutputEqBand(band)
        if (coalesced) {
            enqueueCoalescedWrite("eq_${band.band}") { enqueueWrite(EonUuid.CHAR_OUTPUT_EQ_TUNE, payload) }
        } else {
            enqueueWrite(EonUuid.CHAR_OUTPUT_EQ_TUNE, payload)
        }
    }

    fun applyOutputEqCurve(bands: List<EqBand>, enable: Boolean = true, label: String = "Custom EQ") {
        if (!_isConnected.value) return
        _activePresetLabel.value = label
        _state.update { it.copy(eqPreset = 0, eqEnabled = enable, eqBands = bands.take(8)) }
        enqueueWrite(EonUuid.CHAR_OUTPUT_EQ_PRESET, byteArrayOf(0))
        enqueueWrite(EonUuid.CHAR_OUTPUT_EQ_STATUS, byteArrayOf(if (enable) 1 else 0))
        bands.take(8).forEach { band ->
            enqueueWrite(EonUuid.CHAR_OUTPUT_EQ_TUNE, EonCodec.encodeOutputEqBand(band))
        }
        scope.launch {
            delay(650L)
            refreshAll()
            log("EQ", "Applied $label")
        }
    }

    // MARK: - One-Tap Modes (matches finalized BT Default + PS5 AUX behavior)

    /**
     * Applies BT Music (Default) or PS5 (3.5mm AUX) profile safely:
     * - Unmutes ONLY if muted (never forces CHAR_CH4_SOURCE override).
     * - Disables ducking, zeros CH4 tone & CH1..CH3 volumes.
     * - BT Music: Master=26 (-6 dB), CH4=17 (-2 dB), All-Rounder Heavy Bass (+8.5 dB @ 58 Hz).
     * - PS5 AUX: Master=26 (-6 dB), CH4=22 (+5 dB), PS5 Cinema & Game EQ (+6.5 dB @ 58 Hz).
     */
    fun applySoundMode(auxMode: Boolean) {
        if (!_isConnected.value) return
        val label = if (auxMode) "PS5 (3.5mm AUX)" else "BT Music (Default)"
        _activePresetLabel.value = label

        val cur = _state.value
        if (cur.masterMute) setMasterMute(false)
        if (cur.channelMutes.getOrElse(3) { false }) setChannelMute(4, false)
        if (cur.duckingEnabled) setDucking(false)

        setChannelTone(4, isTreble = false, dbValue = 0.0, coalesced = false)
        setChannelTone(4, isTreble = true, dbValue = 0.0, coalesced = false)
        for (ch in 1..3) {
            setChannelVolume(ch, 0, coalesced = false)
        }
        val ch4Target = if (auxMode) 22 else 17
        setChannelVolume(4, ch4Target, coalesced = false)
        setMasterVolume(26, coalesced = false)

        val curve = if (auxMode) EonTables.PS5_AUX_BANDS else EonTables.ALLROUNDER_HEAVY_BASS_BANDS
        applyOutputEqCurve(curve, enable = true, label = label)
        log("MODE", "Applied $label (Master=-6 dB, CH4=${EonTables.CHANNEL_VOL_DB[ch4Target]} dB)")
    }

    // MARK: - Ducking, FX & System Controls

    fun setDucking(enabled: Boolean) {
        _state.update { it.copy(duckingEnabled = enabled) }
        enqueueWrite(EonUuid.CHAR_DUCKING, byteArrayOf(3, if (enabled) 1 else 0))
        log("PRO", "Ducking ${if (enabled) "ON" else "OFF"}")
    }

    fun setDuckingThreshold(valStep: Int) {
        val c = valStep.coerceIn(0, 10)
        _state.update { it.copy(duckingThreshold = c) }
        enqueueCoalescedWrite("duck_t") { enqueueWrite(EonUuid.CHAR_DUCKING, byteArrayOf(0, c.toByte())) }
    }

    fun setDuckingRange(valDb: Int) {
        val c = valDb.coerceIn(0, 80)
        _state.update { it.copy(duckingRange = c) }
        enqueueCoalescedWrite("duck_r") { enqueueWrite(EonUuid.CHAR_DUCKING, byteArrayOf(1, c.toByte())) }
    }

    fun setDuckingRelease(valStep: Int) {
        val c = valStep.coerceIn(1, 200)
        _state.update { it.copy(duckingRelease = c) }
        enqueueCoalescedWrite("duck_rel") { enqueueWrite(EonUuid.CHAR_DUCKING, byteArrayOf(2, c.toByte())) }
    }

    fun setDuckingSensor(ch1to3: Int, enabled: Boolean) {
        val idx = ch1to3 - 1
        if (idx !in 0..2) return
        _state.update { st ->
            st.copy(duckingSensors = st.duckingSensors.toMutableList().apply { set(idx, enabled) })
        }
        enqueueWrite(EonUuid.CHAR_CH13_SENSOR, byteArrayOf(idx.toByte(), if (enabled) 1 else 0))
    }

    fun setFxSend(ch1to3: Int, fxIndex: Int, level: Int, coalesced: Boolean = true) {
        val ch = ch1to3 - 1
        if (ch !in 0..2 || fxIndex !in 0..2) return
        val lvl = level.coerceIn(0, 32)
        _state.update { st ->
            val next = st.fxSends.map { it.toMutableList() }.toMutableList()
            next[ch][fxIndex] = lvl
            st.copy(fxSends = next)
        }
        val op = { enqueueWrite(EonUuid.CHAR_FX_SEND, byteArrayOf(ch.toByte(), fxIndex.toByte(), lvl.toByte())) }
        if (coalesced) enqueueCoalescedWrite("fx_${ch}_$fxIndex") { op() } else op()
    }

    fun zeroAllFxSends() {
        for (ch in 1..3) {
            for (fx in 0..2) {
                setFxSend(ch, fx, 0, coalesced = false)
            }
        }
        log("FX", "Zeroed CH1-CH3 Reverb/Chorus/Delay sends")
    }

    fun setFxReturn(level: Int) {
        val v = level.coerceIn(0, 32)
        _state.update { it.copy(fxReturn = v) }
        enqueueCoalescedWrite("fx_ret") {
            enqueueWrite(EonUuid.CHAR_FX_RETURN, byteArrayOf(v.toByte(), 0xFF.toByte()))
        }
    }

    fun setSystemLock(locked: Boolean) {
        _state.update { it.copy(systemLocked = locked) }
        enqueueWrite(EonUuid.CHAR_SYSTEM_LOCK, byteArrayOf(if (locked) 1 else 0))
        log("PRO", if (locked) "Hardware knobs locked" else "Hardware knobs unlocked")
    }

    fun locateSpeaker() {
        if (!_isConnected.value) return
        enqueueWrite(EonUuid.CHAR_LOCATE_SPEAKER, byteArrayOf(4))
        log("CMD", "Sent Locate Speaker LED blink")
    }
}
