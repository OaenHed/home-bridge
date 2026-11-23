package com.bradallan.garagedoor.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

/**
 * Dark by default. A car screen at night is the hard case, and a bright
 * white panel in the driver's peripheral vision is the worst outcome here.
 */
private val CarColors = darkColorScheme(
    primary = Color(0xFF7FD1AE),
    onPrimary = Color(0xFF00382A),
    secondary = Color(0xFFE5A95C),
    onSecondary = Color(0xFF3A2400),
    background = Color(0xFF101418),
    onBackground = Color(0xFFE2E6EA),
    surface = Color(0xFF1A2027),
    onSurface = Color(0xFFE2E6EA),
    error = Color(0xFFFFB4AB),
    onError = Color(0xFF690005)
)

@Composable
fun GarageDoorTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = CarColors,
        typography = MaterialTheme.typography,
        content = content
    )
}
