package com.jbl.eoncompact.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import com.jbl.eoncompact.ble.ThemeMode

object EonColors {
    val JblOrange = Color(0xFFFF400A)
    val JblAmber = Color(0xFFFF9F0A)
    val IosBlue = Color(0xFF0A84FF)
    val IosGreen = Color(0xFF30D158)
    val IosRed = Color(0xFFFF3B30)
}

private val LightColors = lightColorScheme(
    primary = EonColors.JblOrange,
    onPrimary = Color.White,
    secondary = EonColors.IosBlue,
    onSecondary = Color.White,
    tertiary = EonColors.JblAmber,
    background = Color(0xFFF2F2F7),
    onBackground = Color(0xFF1C1C1E),
    surface = Color(0xFFFFFFFF),
    onSurface = Color(0xFF1C1C1E),
    surfaceVariant = Color(0xFFE5E5EA),
    onSurfaceVariant = Color(0xFF636366),
    outline = Color(0xFFD1D1D6),
)

private val DarkColors = darkColorScheme(
    primary = EonColors.JblOrange,
    onPrimary = Color.White,
    secondary = EonColors.IosBlue,
    onSecondary = Color.White,
    tertiary = EonColors.JblAmber,
    background = Color(0xFF000000),
    onBackground = Color(0xFFF2F2F7),
    surface = Color(0xFF1C1C1E),
    onSurface = Color(0xFFF2F2F7),
    surfaceVariant = Color(0xFF2C2C2E),
    onSurfaceVariant = Color(0xFFAEAEB2),
    outline = Color(0xFF3A3A3C),
)

@Composable
fun JblEonTheme(
    themeMode: ThemeMode,
    content: @Composable () -> Unit,
) {
    val useDark = when (themeMode) {
        ThemeMode.SYSTEM -> isSystemInDarkTheme()
        ThemeMode.LIGHT -> false
        ThemeMode.DARK -> true
    }

    MaterialTheme(
        colorScheme = if (useDark) DarkColors else LightColors,
        content = content,
    )
}
