package com.jbl.eoncompact

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.GraphicEq
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material.icons.rounded.Speaker
import androidx.compose.material.icons.rounded.Tune
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.ContextCompat
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewmodel.compose.viewModel
import com.jbl.eoncompact.ble.EonBleManager
import com.jbl.eoncompact.ui.EonColors
import com.jbl.eoncompact.ui.EqTab
import com.jbl.eoncompact.ui.FxProTab
import com.jbl.eoncompact.ui.JblBrandHeader
import com.jbl.eoncompact.ui.JblEonTheme
import com.jbl.eoncompact.ui.LazyTabContainer
import com.jbl.eoncompact.ui.MixerTab
import com.jbl.eoncompact.ui.SpeakerTab

class EonViewModel(val ble: EonBleManager) : ViewModel() {
    override fun onCleared() {
        super.onCleared()
        ble.disconnect()
    }
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            val context = LocalContext.current.applicationContext
            val vm: EonViewModel = viewModel(
                factory = object : ViewModelProvider.Factory {
                    @Suppress("UNCHECKED_CAST")
                    override fun <T : ViewModel> create(modelClass: Class<T>): T {
                        return EonViewModel(EonBleManager(context)) as T
                    }
                }
            )
            EonAppRoot(vm.ble)
        }
    }
}

private data class NavDestination(
    val title: String,
    val icon: ImageVector,
)

@Composable
private fun EonAppRoot(ble: EonBleManager) {
    val context = LocalContext.current
    val requiredPermissions = remember {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            arrayOf(
                Manifest.permission.BLUETOOTH_SCAN,
                Manifest.permission.BLUETOOTH_CONNECT,
            )
        } else {
            arrayOf(
                Manifest.permission.ACCESS_FINE_LOCATION,
                Manifest.permission.BLUETOOTH,
                Manifest.permission.BLUETOOTH_ADMIN,
            )
        }
    }

    var hasBlePermissions by remember {
        mutableStateOf(
            requiredPermissions.all {
                ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED
            }
        )
    }

    val permLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestMultiplePermissions()
    ) { results ->
        hasBlePermissions = results.values.all { it }
    }

    val themeMode by ble.themeMode.collectAsState()
    val state by ble.state.collectAsState()
    val isConnected by ble.isConnected.collectAsState()
    val isScanning by ble.isScanning.collectAsState()
    val connectedName by ble.connectedName.collectAsState()
    val statusText by ble.statusText.collectAsState()
    val discovered by ble.discovered.collectAsState()
    val logs by ble.logs.collectAsState()
    val lastSavedAddress by ble.lastSavedAddress.collectAsState()
    val showAllBle by ble.showAllBleDevices.collectAsState()
    val activePresetLabel by ble.activePresetLabel.collectAsState()
    val autoSyncSeconds by ble.autoSyncSeconds.collectAsState()

    var selectedTab by rememberSaveable { mutableIntStateOf(0) }
    val tabs = remember {
        listOf(
            NavDestination("Speaker", Icons.Rounded.Speaker),
            NavDestination("Mixer", Icons.Rounded.Tune),
            NavDestination("EQ", Icons.Rounded.GraphicEq),
            NavDestination("FX & Pro", Icons.Rounded.Settings),
        )
    }

    JblEonTheme(themeMode = themeMode) {
        Scaffold(
            containerColor = MaterialTheme.colorScheme.background,
            bottomBar = {
                NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
                    tabs.forEachIndexed { idx, dest ->
                        NavigationBarItem(
                            selected = selectedTab == idx,
                            onClick = { selectedTab = idx },
                            icon = { Icon(dest.icon, contentDescription = dest.title) },
                            label = { Text(dest.title) },
                            colors = NavigationBarItemDefaults.colors(
                                selectedIconColor = EonColors.JblOrange,
                                selectedTextColor = EonColors.JblOrange,
                                indicatorColor = EonColors.JblOrange.copy(alpha = 0.14f),
                            ),
                        )
                    }
                }
            },
        ) { innerPadding ->
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(innerPadding),
            ) {
                JblBrandHeader(
                    subtitle = if (isConnected) "Connected • $statusText" else statusText,
                    isConnected = isConnected,
                    onLocateClick = { ble.locateSpeaker() },
                )

                Box(modifier = Modifier.weight(1f)) {
                    when (selectedTab) {
                        0 -> SpeakerTab(
                            ble = ble,
                            state = state,
                            isConnected = isConnected,
                            isScanning = isScanning,
                            connectedName = connectedName,
                            statusText = statusText,
                            discovered = discovered,
                            logs = logs,
                            lastSavedAddress = lastSavedAddress,
                            showAllBle = showAllBle,
                            activePresetLabel = activePresetLabel,
                            hasBlePermissions = hasBlePermissions,
                            onRequestPermissions = { permLauncher.launch(requiredPermissions) },
                        )
                        1 -> LazyTabContainer(isActive = selectedTab == 1) {
                            MixerTab(ble = ble, state = state, isConnected = isConnected)
                        }
                        2 -> LazyTabContainer(isActive = selectedTab == 2) {
                            EqTab(ble = ble, state = state, isConnected = isConnected)
                        }
                        3 -> LazyTabContainer(isActive = selectedTab == 3) {
                            FxProTab(
                                ble = ble,
                                state = state,
                                isConnected = isConnected,
                                themeMode = themeMode,
                                autoSyncSeconds = autoSyncSeconds,
                            )
                        }
                    }
                }
            }
        }
    }
}
