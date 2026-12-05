package com.jbl.eoncompact.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.BatteryChargingFull
import androidx.compose.material.icons.rounded.BatteryFull
import androidx.compose.material.icons.rounded.Bluetooth
import androidx.compose.material.icons.rounded.BluetoothSearching
import androidx.compose.material.icons.rounded.Cable
import androidx.compose.material.icons.rounded.ExpandLess
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material.icons.rounded.GraphicEq
import androidx.compose.material.icons.rounded.Lightbulb
import androidx.compose.material.icons.rounded.LinkOff
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Speaker
import androidx.compose.material.icons.rounded.Tune
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.jbl.eoncompact.ble.DiscoveredSpeaker
import com.jbl.eoncompact.ble.EonBleManager
import com.jbl.eoncompact.ble.EonTables
import com.jbl.eoncompact.ble.EqBand
import com.jbl.eoncompact.ble.HeadroomLevel
import com.jbl.eoncompact.ble.SpeakerState
import com.jbl.eoncompact.ble.ThemeMode
import kotlin.math.roundToInt

// MARK: - Tab 1: Speaker Home & Monitor

@Composable
fun SpeakerTab(
    ble: EonBleManager,
    state: SpeakerState,
    isConnected: Boolean,
    isScanning: Boolean,
    connectedName: String,
    statusText: String,
    discovered: List<DiscoveredSpeaker>,
    logs: List<String>,
    lastSavedAddress: String,
    showAllBle: Boolean,
    activePresetLabel: String,
    hasBlePermissions: Boolean,
    onRequestPermissions: () -> Unit,
) {
    val headroom = remember(state, isConnected) {
        SpeakerState.computeHeadroom(state, isConnected)
    }
    val ringColor = when (headroom.level) {
        HeadroomLevel.GREEN -> EonColors.IosGreen
        HeadroomLevel.AMBER -> EonColors.JblAmber
        HeadroomLevel.RED -> EonColors.IosRed
        HeadroomLevel.MUTED -> Color.Gray
        HeadroomLevel.IDLE -> MaterialTheme.colorScheme.outline
    }
    var logsExpanded by rememberSaveable { mutableStateOf(false) }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        if (!hasBlePermissions) {
            item {
                EonCard {
                    Text("Bluetooth Permission Required", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                    Spacer(Modifier.height(4.dp))
                    Text(
                        "Android needs Bluetooth Scan & Connect permissions to talk directly to your JBL EON ONE Compact.",
                        fontSize = 12.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Spacer(Modifier.height(10.dp))
                    Button(
                        onClick = onRequestPermissions,
                        colors = ButtonDefaults.buttonColors(containerColor = EonColors.JblOrange),
                    ) {
                        Text("Grant Bluetooth Access")
                    }
                }
            }
        }

        item {
            EonCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = if (isConnected) connectedName.ifEmpty { "JBL EON ONE Compact" } else "Speaker Offline",
                            fontWeight = FontWeight.Bold,
                            fontSize = 16.sp,
                        )
                        Text(
                            text = if (isConnected) "FW ${state.firmware.ifEmpty { "--" }} • $activePresetLabel" else statusText,
                            fontSize = 12.sp,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    if (isConnected) {
                        Surface(
                            shape = RoundedCornerShape(20.dp),
                            color = MaterialTheme.colorScheme.surfaceVariant,
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Icon(
                                    imageVector = if (state.acPower == true) Icons.Rounded.BatteryChargingFull else Icons.Rounded.BatteryFull,
                                    contentDescription = null,
                                    tint = if (state.acPower == true) EonColors.IosGreen else EonColors.JblAmber,
                                    modifier = Modifier.size(16.dp),
                                )
                                Spacer(Modifier.width(4.dp))
                                Text(
                                    text = "${state.batteryPct}%",
                                    fontWeight = FontWeight.Bold,
                                    fontFamily = FontFamily.Monospace,
                                    fontSize = 13.sp,
                                )
                            }
                        }
                    }
                }

                Spacer(Modifier.height(14.dp))

                Row(verticalAlignment = Alignment.CenterVertically) {
                    MasterRing(
                        progress = state.masterVol / 32f,
                        dbLabel = state.masterDbString(),
                        ringColor = ringColor,
                        isConnected = isConnected,
                    )
                    Spacer(Modifier.width(16.dp))
                    Column(modifier = Modifier.weight(1f)) {
                        Surface(
                            shape = RoundedCornerShape(12.dp),
                            color = ringColor.copy(alpha = 0.16f),
                        ) {
                            Text(
                                text = headroom.badge,
                                color = ringColor,
                                fontSize = 11.sp,
                                fontWeight = FontWeight.ExtraBold,
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                            )
                        }
                        Spacer(Modifier.height(6.dp))
                        Text(
                            text = headroom.detail,
                            fontSize = 12.sp,
                            lineHeight = 16.sp,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }

                Spacer(Modifier.height(14.dp))

                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = {
                            if (!hasBlePermissions) onRequestPermissions() else if (isScanning) ble.stopScan() else ble.startScan()
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = EonColors.JblOrange),
                        modifier = Modifier.weight(1f),
                    ) {
                        if (isScanning) {
                            CircularProgressIndicator(
                                color = Color.White,
                                strokeWidth = 2.dp,
                                modifier = Modifier.size(16.dp),
                            )
                            Spacer(Modifier.width(6.dp))
                            Text("Scanning")
                        } else {
                            Icon(Icons.Rounded.BluetoothSearching, null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(6.dp))
                            Text("Scan")
                        }
                    }

                    if (isConnected) {
                        OutlinedButton(onClick = { ble.refreshAll() }) {
                            Icon(Icons.Rounded.Refresh, null, modifier = Modifier.size(18.dp))
                        }
                        OutlinedButton(
                            onClick = { ble.disconnect() },
                            colors = ButtonDefaults.outlinedButtonColors(contentColor = EonColors.IosRed),
                        ) {
                            Icon(Icons.Rounded.LinkOff, null, modifier = Modifier.size(18.dp))
                        }
                    } else if (lastSavedAddress.isNotEmpty()) {
                        OutlinedButton(
                            onClick = {
                                if (!hasBlePermissions) onRequestPermissions() else ble.connectDirectAddress(lastSavedAddress)
                            },
                        ) {
                            Text("Quick Pair", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                        }
                    }
                }

                if (!isConnected) {
                    Spacer(Modifier.height(8.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Text(
                            text = "Last MAC: $lastSavedAddress",
                            fontSize = 11.sp,
                            fontFamily = FontFamily.Monospace,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("Show all BLE", fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            Spacer(Modifier.width(6.dp))
                            Switch(
                                checked = showAllBle,
                                onCheckedChange = { ble.setShowAllBleDevices(it) },
                                colors = SwitchDefaults.colors(checkedTrackColor = EonColors.JblOrange),
                            )
                        }
                    }
                }

                if (!isConnected && discovered.isNotEmpty()) {
                    Spacer(Modifier.height(10.dp))
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        discovered.forEach { dev ->
                            Surface(
                                shape = RoundedCornerShape(12.dp),
                                color = MaterialTheme.colorScheme.surfaceVariant,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable { ble.connect(dev) },
                            ) {
                                Row(
                                    modifier = Modifier.padding(12.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Icon(Icons.Rounded.Speaker, null, tint = EonColors.JblOrange)
                                    Spacer(Modifier.width(10.dp))
                                    Column(modifier = Modifier.weight(1f)) {
                                        Text(dev.name, fontWeight = FontWeight.Bold, fontSize = 14.sp)
                                        Text("${dev.address} • ${dev.rssi} dBm", fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                    }
                                    Surface(shape = RoundedCornerShape(14.dp), color = EonColors.JblOrange) {
                                        Text(
                                            "Connect",
                                            color = Color.White,
                                            fontSize = 11.sp,
                                            fontWeight = FontWeight.Bold,
                                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        item {
            EonCard(modifier = Modifier.alpha(if (isConnected) 1f else 0.55f)) {
                SectionLabel("One-Tap Sound Modes")
                Spacer(Modifier.height(10.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    ModeTile(
                        title = "BT Music (Default)",
                        subtitle = "+8.5 dB All-Rounder\nMaster -6 / CH4 -2",
                        icon = Icons.Rounded.Bluetooth,
                        tint = EonColors.JblOrange,
                        enabled = isConnected,
                        modifier = Modifier.weight(1f),
                        onClick = { ble.applySoundMode(auxMode = false) },
                    )
                    ModeTile(
                        title = "PS5 (3.5mm AUX)",
                        subtitle = "+6.5 dB Cinema/Game\nMaster -6 / CH4 +5",
                        icon = Icons.Rounded.Cable,
                        tint = EonColors.IosBlue,
                        enabled = isConnected,
                        modifier = Modifier.weight(1f),
                        onClick = { ble.applySoundMode(auxMode = true) },
                    )
                }
                Spacer(Modifier.height(10.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    ModeTile(
                        title = "Clean Headroom EQ",
                        subtitle = "+6.5 dB @ 58 Hz\nKeeps volumes",
                        icon = Icons.Rounded.GraphicEq,
                        tint = EonColors.JblAmber,
                        enabled = isConnected,
                        modifier = Modifier.weight(1f),
                        onClick = {
                            ble.applyOutputEqCurve(
                                EonTables.CLEAN_HEADROOM_BANDS,
                                enable = true,
                                label = "Clean Headroom EQ",
                            )
                        },
                    )
                    ModeTile(
                        title = "Flat / Studio EQ",
                        subtitle = "0.0 dB neutral curve\nKeeps volumes",
                        icon = Icons.Rounded.Tune,
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                        enabled = isConnected,
                        modifier = Modifier.weight(1f),
                        onClick = {
                            ble.applyOutputEqCurve(
                                EonTables.FLAT_BANDS,
                                enable = true,
                                label = "Flat / Studio EQ",
                            )
                        },
                    )
                }
            }
        }

        item {
            EonCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    SectionLabel("Live Channels")
                    Spacer(Modifier.weight(1f))
                    Surface(
                        shape = RoundedCornerShape(12.dp),
                        color = EonColors.IosBlue.copy(alpha = 0.14f),
                    ) {
                        Text(
                            text = if (state.ch4SourceAux) "CH4: 3.5mm AUX" else "CH4: Bluetooth",
                            color = EonColors.IosBlue,
                            fontSize = 11.sp,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                        )
                    }
                }
                Spacer(Modifier.height(10.dp))
                for (i in 0 until 4) {
                    val info = when {
                        i == 3 -> if (state.ch4SourceAux) "AUX" else "BT"
                        i < 2 -> if (state.micLine[i] == 1) "Line" else "Mic"
                        else -> "Inst"
                    }
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text("CH${i + 1}", fontWeight = FontWeight.Bold, fontSize = 14.sp, modifier = Modifier.width(42.dp))
                        Text(info, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.width(46.dp))
                        Spacer(Modifier.weight(1f))
                        Text(
                            "B ${SpeakerState.toneDbString(state.chBass[i])}",
                            fontSize = 11.sp,
                            fontFamily = FontFamily.Monospace,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        Spacer(Modifier.width(12.dp))
                        Text(
                            text = if (state.channelMutes[i]) "MUTED" else state.channelDbString(i),
                            fontSize = 13.sp,
                            fontWeight = FontWeight.Bold,
                            fontFamily = FontFamily.Monospace,
                            color = if (state.channelMutes[i]) EonColors.IosRed else MaterialTheme.colorScheme.onSurface,
                        )
                    }
                    if (i < 3) HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.25f))
                }
            }
        }

        item {
            EonCard {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable { logsExpanded = !logsExpanded },
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    SectionLabel("Live Event Log (${logs.size})")
                    Spacer(Modifier.weight(1f))
                    if (logsExpanded && logs.isNotEmpty()) {
                        TextButton(onClick = { ble.clearLogs() }, contentPadding = PaddingValues(horizontal = 8.dp)) {
                            Text("Clear", color = EonColors.JblOrange, fontSize = 12.sp)
                        }
                    }
                    Icon(
                        imageVector = if (logsExpanded) Icons.Rounded.ExpandLess else Icons.Rounded.ExpandMore,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                AnimatedVisibility(visible = logsExpanded) {
                    Column(modifier = Modifier.padding(top = 8.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        if (logs.isEmpty()) {
                            Text("No events yet.", fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        } else {
                            logs.takeLast(25).reversed().forEach { line ->
                                Text(
                                    text = line,
                                    fontSize = 11.sp,
                                    fontFamily = FontFamily.Monospace,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ModeTile(
    title: String,
    subtitle: String,
    icon: ImageVector,
    tint: Color,
    enabled: Boolean,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = MaterialTheme.colorScheme.surfaceVariant,
        modifier = modifier.clickable(enabled = enabled, onClick = onClick),
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            Icon(icon, contentDescription = null, tint = tint, modifier = Modifier.size(22.dp))
            Spacer(Modifier.height(6.dp))
            Text(title, fontWeight = FontWeight.Bold, fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurface)
            Spacer(Modifier.height(2.dp))
            Text(subtitle, fontSize = 11.sp, lineHeight = 14.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

// MARK: - Tab 2: Easy Mixer

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun MixerTab(
    ble: EonBleManager,
    state: SpeakerState,
    isConnected: Boolean,
) {
    val chTitles = listOf("CH1 • Mic / Line", "CH2 • Mic / Line", "CH3 • Line / Guitar", "CH4 • BT / 3.5mm AUX")
    var expandedCh by rememberSaveable { mutableIntStateOf(-1) }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FaderCard(
                title = "Master Output",
                subtitle = if (state.systemLocked) "Hardware knobs locked" else "Main speaker level",
                dbText = state.masterDbString(),
                stepValue = state.masterVol,
                isMuted = state.masterMute,
                accent = EonColors.JblOrange,
                enabled = isConnected,
                onStepChange = { ble.setMasterVolume(it) },
                onToggleMute = { ble.setMasterMute(!state.masterMute) },
            )
        }

        items(4) { i ->
            val sub = when {
                i == 3 -> if (state.ch4SourceAux) "Analog 3.5mm AUX detected" else "Bluetooth audio active"
                i < 2 -> if (state.micLine[i] == 1) "Line sensitivity" else "Mic preamp"
                else -> "Instrument / Line"
            }
            val accent = if (i == 3) EonColors.IosBlue else EonColors.JblOrange

            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                FaderCard(
                    title = chTitles[i],
                    subtitle = sub,
                    dbText = state.channelDbString(i),
                    stepValue = state.channelVols[i],
                    isMuted = state.channelMutes[i],
                    accent = accent,
                    enabled = isConnected,
                    onStepChange = { ble.setChannelVolume(i + 1, it) },
                    onToggleMute = { ble.setChannelMute(i + 1, !state.channelMutes[i]) },
                )

                EonCard {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable { expandedCh = if (expandedCh == i) -1 else i },
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text("Tone, EQ, Input & FX Sends", fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        Spacer(Modifier.weight(1f))
                        Icon(
                            imageVector = if (expandedCh == i) Icons.Rounded.ExpandLess else Icons.Rounded.ExpandMore,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }

                    AnimatedVisibility(visible = expandedCh == i) {
                        Column(modifier = Modifier.padding(top = 10.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            val bassDb = (state.chBass[i] - 5) * 1.8
                            val trebDb = (state.chTreble[i] - 5) * 1.8

                            Text("Bass: ${SpeakerState.toneDbString(state.chBass[i])}", fontSize = 12.sp, fontWeight = FontWeight.Medium)
                            Slider(
                                value = bassDb.toFloat(),
                                onValueChange = { ble.setChannelTone(i + 1, isTreble = false, dbValue = it.toDouble()) },
                                valueRange = -9f..9f,
                                enabled = isConnected,
                                colors = SliderDefaults.colors(thumbColor = accent, activeTrackColor = accent),
                            )

                            Text("Treble: ${SpeakerState.toneDbString(state.chTreble[i])}", fontSize = 12.sp, fontWeight = FontWeight.Medium)
                            Slider(
                                value = trebDb.toFloat(),
                                onValueChange = { ble.setChannelTone(i + 1, isTreble = true, dbValue = it.toDouble()) },
                                valueRange = -9f..9f,
                                enabled = isConnected,
                                colors = SliderDefaults.colors(thumbColor = accent, activeTrackColor = accent),
                            )

                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween, modifier = Modifier.fillMaxWidth()) {
                                Text("Channel EQ", fontSize = 13.sp, fontWeight = FontWeight.Medium)
                                Switch(
                                    checked = state.chEqEnabled[i],
                                    onCheckedChange = { ble.setChannelEqEnabled(i + 1, it) },
                                    enabled = isConnected,
                                    colors = SwitchDefaults.colors(checkedTrackColor = EonColors.JblOrange),
                                )
                            }

                            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                EonTables.CHANNEL_EQ_PRESETS.forEachIndexed { idx, presetName ->
                                    FilterChip(
                                        selected = state.chEqPresets[i] == idx,
                                        onClick = { ble.setChannelEqPreset(i + 1, idx) },
                                        enabled = isConnected,
                                        label = { Text(presetName, fontSize = 11.sp) },
                                        colors = FilterChipDefaults.filterChipColors(
                                            selectedContainerColor = EonColors.JblOrange.copy(alpha = 0.18f),
                                            selectedLabelColor = EonColors.JblOrange,
                                        ),
                                    )
                                }
                            }

                            if (i < 2) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    FilterChip(
                                        selected = state.micLine[i] == 1,
                                        onClick = { ble.setMicLine(i + 1, state.micLine[i] == 0) },
                                        enabled = isConnected,
                                        label = { Text(if (state.micLine[i] == 1) "Mode: Line" else "Mode: Mic") },
                                    )
                                    FilterChip(
                                        selected = state.phantom[i],
                                        onClick = { ble.setPhantom(i + 1, !state.phantom[i]) },
                                        enabled = isConnected,
                                        label = { Text("+48V Phantom") },
                                    )
                                }
                            }

                            if (i < 3) {
                                val fxNames = listOf("Reverb", "Chorus", "Delay")
                                fxNames.forEachIndexed { fxIdx, fxLabel ->
                                    val lvl = state.fxSends[i][fxIdx]
                                    Text("$fxLabel Send: ${SpeakerState.fxDbString(lvl)}", fontSize = 12.sp)
                                    Slider(
                                        value = lvl.toFloat(),
                                        onValueChange = { ble.setFxSend(i + 1, fxIdx, it.roundToInt()) },
                                        valueRange = 0f..32f,
                                        enabled = isConnected,
                                        colors = SliderDefaults.colors(thumbColor = EonColors.IosBlue, activeTrackColor = EonColors.IosBlue),
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

// MARK: - Tab 3: Output EQ

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun EqTab(
    ble: EonBleManager,
    state: SpeakerState,
    isConnected: Boolean,
) {
    var selectedBandIdx by rememberSaveable { mutableIntStateOf(0) }
    val band = state.eqBands.getOrElse(selectedBandIdx) { EqBand(selectedBandIdx, 1000, 0.0, 1.5) }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            EonCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("8-Band Output EQ", fontWeight = FontWeight.Bold, fontSize = 16.sp)
                        Text(
                            text = if (state.eqEnabled) "Active (${EonTables.OUTPUT_EQ_PRESETS.getOrElse(state.eqPreset) { "Custom" }})" else "Bypassed",
                            fontSize = 12.sp,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    Switch(
                        checked = state.eqEnabled,
                        onCheckedChange = { ble.setOutputEqEnabled(it) },
                        enabled = isConnected,
                        colors = SwitchDefaults.colors(checkedTrackColor = EonColors.JblOrange),
                    )
                }

                Spacer(Modifier.height(10.dp))

                EqCurveCanvas(
                    bands = state.eqBands,
                    eqEnabled = state.eqEnabled,
                    selectedBand = selectedBandIdx,
                    onSelectBand = { selectedBandIdx = it },
                )

                Spacer(Modifier.height(10.dp))
                SectionLabel("Signature Bass & Venue Presets")
                Spacer(Modifier.height(6.dp))
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    FilterChip(
                        selected = false,
                        enabled = isConnected,
                        onClick = { ble.applyOutputEqCurve(EonTables.ALLROUNDER_HEAVY_BASS_BANDS, true, "All-Rounder Heavy Bass") },
                        label = { Text("All-Rounder +8.5 dB") },
                    )
                    FilterChip(
                        selected = false,
                        enabled = isConnected,
                        onClick = { ble.applyOutputEqCurve(EonTables.PS5_AUX_BANDS, true, "PS5 Cinema & Game EQ") },
                        label = { Text("PS5 Cinema +6.5 dB") },
                    )
                    FilterChip(
                        selected = false,
                        enabled = isConnected,
                        onClick = { ble.applyOutputEqCurve(EonTables.CLEAN_HEADROOM_BANDS, true, "Clean Headroom EQ") },
                        label = { Text("Clean +6.5 dB") },
                    )
                    FilterChip(
                        selected = false,
                        enabled = isConnected,
                        onClick = { ble.applyOutputEqCurve(EonTables.FLAT_BANDS, true, "Flat 0 dB EQ") },
                        label = { Text("Flat 0 dB") },
                    )
                }

                Spacer(Modifier.height(8.dp))
                SectionLabel("Built-In DSP Presets")
                Spacer(Modifier.height(6.dp))
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    EonTables.OUTPUT_EQ_PRESETS.forEachIndexed { idx, name ->
                        FilterChip(
                            selected = state.eqPreset == idx,
                            enabled = isConnected,
                            onClick = { ble.setOutputEqPreset(idx) },
                            label = { Text(name, fontSize = 11.sp) },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = EonColors.JblOrange.copy(alpha = 0.18f),
                                selectedLabelColor = EonColors.JblOrange,
                            ),
                        )
                    }
                }
            }
        }

        item {
            EonCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Band ${selectedBandIdx + 1} Tuning", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                    Spacer(Modifier.weight(1f))
                    Text(
                        String.format("%d Hz • %+.1f dB • Q %.2f", band.freqHz, band.gainDb, band.q),
                        fontSize = 12.sp,
                        fontFamily = FontFamily.Monospace,
                        color = EonColors.JblOrange,
                    )
                }

                Spacer(Modifier.height(8.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.fillMaxWidth()) {
                    for (bIdx in 0 until 8) {
                        val sel = bIdx == selectedBandIdx
                        Surface(
                            shape = RoundedCornerShape(10.dp),
                            color = if (sel) EonColors.JblOrange else MaterialTheme.colorScheme.surfaceVariant,
                            modifier = Modifier
                                .weight(1f)
                                .clickable { selectedBandIdx = bIdx },
                        ) {
                            Box(modifier = Modifier.padding(vertical = 8.dp), contentAlignment = Alignment.Center) {
                                Text(
                                    text = "B${bIdx + 1}",
                                    fontSize = 11.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = if (sel) Color.White else MaterialTheme.colorScheme.onSurface,
                                )
                            }
                        }
                    }
                }

                Spacer(Modifier.height(12.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Gain: ${String.format("%+.1f dB", band.gainDb)}", fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                    Spacer(Modifier.weight(1f))
                    OutlinedButton(
                        enabled = isConnected,
                        onClick = {
                            ble.sendOutputEqBand(band.copy(gainDb = ((band.gainDb - 0.5).coerceIn(-9.0, 9.0) * 10.0).roundToInt() / 10.0))
                        },
                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 2.dp),
                        modifier = Modifier.height(30.dp),
                    ) { Text("-0.5", fontSize = 11.sp) }
                    Spacer(Modifier.width(6.dp))
                    OutlinedButton(
                        enabled = isConnected,
                        onClick = {
                            ble.sendOutputEqBand(band.copy(gainDb = ((band.gainDb + 0.5).coerceIn(-9.0, 9.0) * 10.0).roundToInt() / 10.0))
                        },
                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 2.dp),
                        modifier = Modifier.height(30.dp),
                    ) { Text("+0.5", fontSize = 11.sp) }
                }
                Slider(
                    value = band.gainDb.toFloat(),
                    onValueChange = { v ->
                        val snapped = ((v * 2f).roundToInt() / 2.0).coerceIn(-9.0, 9.0)
                        ble.sendOutputEqBand(band.copy(gainDb = snapped))
                    },
                    valueRange = -9f..9f,
                    enabled = isConnected,
                    colors = SliderDefaults.colors(thumbColor = EonColors.JblOrange, activeTrackColor = EonColors.JblOrange),
                )

                Text("Frequency: ${band.freqHz} Hz", fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                Slider(
                    value = band.freqHz.toFloat().coerceIn(20f, 20000f),
                    onValueChange = { v -> ble.sendOutputEqBand(band.copy(freqHz = v.roundToInt().coerceIn(20, 20000))) },
                    valueRange = 20f..20000f,
                    enabled = isConnected,
                    colors = SliderDefaults.colors(thumbColor = EonColors.IosBlue, activeTrackColor = EonColors.IosBlue),
                )

                Text("Bandwidth Q: ${String.format("%.2f", band.q)}", fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                Slider(
                    value = band.q.toFloat().coerceIn(0.1f, 16f),
                    onValueChange = { v ->
                        val qClean = (v * 100f).roundToInt() / 100.0
                        ble.sendOutputEqBand(band.copy(q = qClean.coerceIn(0.1, 16.0)))
                    },
                    valueRange = 0.1f..16f,
                    enabled = isConnected,
                    colors = SliderDefaults.colors(thumbColor = EonColors.JblAmber, activeTrackColor = EonColors.JblAmber),
                )
            }
        }
    }
}

// MARK: - Tab 4: FX & Pro Settings

@Composable
fun FxProTab(
    ble: EonBleManager,
    state: SpeakerState,
    isConnected: Boolean,
    themeMode: ThemeMode,
    autoSyncSeconds: Int,
) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            EonCard {
                SectionLabel("App Theme (Light / Dark)")
                Spacer(Modifier.height(8.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                    ThemeMode.entries.forEach { mode ->
                        val selected = themeMode == mode
                        Surface(
                            shape = RoundedCornerShape(12.dp),
                            color = if (selected) EonColors.JblOrange else MaterialTheme.colorScheme.surfaceVariant,
                            modifier = Modifier
                                .weight(1f)
                                .clickable { ble.setThemeMode(mode) },
                        ) {
                            Box(modifier = Modifier.padding(vertical = 10.dp), contentAlignment = Alignment.Center) {
                                Text(
                                    text = mode.label,
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = if (selected) Color.White else MaterialTheme.colorScheme.onSurface,
                                )
                            }
                        }
                    }
                }
            }
        }

        item {
            EonCard {
                SectionLabel("Auto-Sync Poll Interval")
                Spacer(Modifier.height(8.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                    listOf(0 to "Off", 2 to "2s", 4 to "4s", 10 to "10s").forEach { (sec, label) ->
                        val selected = autoSyncSeconds == sec
                        Surface(
                            shape = RoundedCornerShape(12.dp),
                            color = if (selected) EonColors.JblOrange else MaterialTheme.colorScheme.surfaceVariant,
                            modifier = Modifier
                                .weight(1f)
                                .clickable { ble.setAutoSync(sec) },
                        ) {
                            Box(modifier = Modifier.padding(vertical = 8.dp), contentAlignment = Alignment.Center) {
                                Text(
                                    text = label,
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = if (selected) Color.White else MaterialTheme.colorScheme.onSurface,
                                )
                            }
                        }
                    }
                }
            }
        }

        item {
            EonCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("Voice Ducking", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                        Text("Lowers music automatically when mics talk", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Switch(
                        checked = state.duckingEnabled,
                        onCheckedChange = { ble.setDucking(it) },
                        enabled = isConnected,
                        colors = SwitchDefaults.colors(checkedTrackColor = EonColors.JblOrange),
                    )
                }
                Spacer(Modifier.height(8.dp))
                Text("Sensitivity Threshold: ${state.duckingThreshold}/10", fontSize = 12.sp)
                Slider(
                    value = state.duckingThreshold.toFloat(),
                    onValueChange = { ble.setDuckingThreshold(it.roundToInt()) },
                    valueRange = 0f..10f,
                    enabled = isConnected,
                    colors = SliderDefaults.colors(thumbColor = EonColors.JblOrange, activeTrackColor = EonColors.JblOrange),
                )
                Text("Music Attenuation Range: ${state.duckingRange} dB", fontSize = 12.sp)
                Slider(
                    value = state.duckingRange.toFloat(),
                    onValueChange = { ble.setDuckingRange(it.roundToInt()) },
                    valueRange = 0f..80f,
                    enabled = isConnected,
                    colors = SliderDefaults.colors(thumbColor = EonColors.JblOrange, activeTrackColor = EonColors.JblOrange),
                )
                Text("Release Hold Time: ${state.duckingRelease}", fontSize = 12.sp)
                Slider(
                    value = state.duckingRelease.toFloat(),
                    onValueChange = { ble.setDuckingRelease(it.roundToInt()) },
                    valueRange = 1f..200f,
                    enabled = isConnected,
                    colors = SliderDefaults.colors(thumbColor = EonColors.JblOrange, activeTrackColor = EonColors.JblOrange),
                )
                Spacer(Modifier.height(4.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    for (ch in 1..3) {
                        FilterChip(
                            selected = state.duckingSensors[ch - 1],
                            enabled = isConnected,
                            onClick = { ble.setDuckingSensor(ch, !state.duckingSensors[ch - 1]) },
                            label = { Text("CH$ch Trigger") },
                        )
                    }
                }
            }
        }

        item {
            EonCard {
                SectionLabel("Effects Bus & Hardware Utilities")
                Spacer(Modifier.height(8.dp))
                Text("FX Return Level: ${SpeakerState.fxDbString(state.fxReturn)}", fontSize = 13.sp, fontWeight = FontWeight.Medium)
                Slider(
                    value = state.fxReturn.toFloat(),
                    onValueChange = { ble.setFxReturn(it.roundToInt()) },
                    valueRange = 0f..32f,
                    enabled = isConnected,
                    colors = SliderDefaults.colors(thumbColor = EonColors.IosBlue, activeTrackColor = EonColors.IosBlue),
                )
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                    OutlinedButton(
                        onClick = { ble.zeroAllFxSends() },
                        enabled = isConnected,
                        modifier = Modifier.weight(1f),
                    ) {
                        Text("Zero All FX")
                    }
                    OutlinedButton(
                        onClick = { ble.locateSpeaker() },
                        enabled = isConnected,
                        modifier = Modifier.weight(1f),
                    ) {
                        Icon(Icons.Rounded.Lightbulb, null, modifier = Modifier.size(16.dp), tint = EonColors.JblOrange)
                        Spacer(Modifier.width(4.dp))
                        Text("Locate LED")
                    }
                }
                Spacer(Modifier.height(10.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Rounded.Lock, null, tint = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(8.dp))
                    Column(modifier = Modifier.weight(1f)) {
                        Text("Hardware Panel Lock", fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                        Text("Prevent accidental physical knob changes", fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Switch(
                        checked = state.systemLocked,
                        onCheckedChange = { ble.setSystemLock(it) },
                        enabled = isConnected,
                        colors = SwitchDefaults.colors(checkedTrackColor = EonColors.JblOrange),
                    )
                }
            }
        }
    }
}
