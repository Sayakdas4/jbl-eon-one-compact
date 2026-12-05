package com.jbl.eoncompact.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.jbl.eoncompact.R
import com.jbl.eoncompact.ble.EonCodec
import com.jbl.eoncompact.ble.EqBand
import kotlin.math.ln
import kotlin.math.pow
import kotlin.math.roundToInt

/**
 * Defers heavy composition of secondary tabs until first selected, displaying a lightweight loader meanwhile.
 */
@Composable
fun LazyTabContainer(
    isActive: Boolean,
    content: @Composable () -> Unit,
) {
    var hasLoaded by rememberSaveable { mutableStateOf(false) }
    LaunchedEffect(isActive) {
        if (isActive && !hasLoaded) {
            hasLoaded = true
        }
    }
    if (hasLoaded) {
        content()
    } else {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(MaterialTheme.colorScheme.background),
            contentAlignment = Alignment.Center,
        ) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                CircularProgressIndicator(color = EonColors.JblOrange, strokeWidth = 3.dp)
                Spacer(Modifier.height(10.dp))
                Text("Loading panel...", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@Composable
fun JblBrandHeader(
    subtitle: String,
    isConnected: Boolean,
    onLocateClick: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Image(
            painter = painterResource(id = R.drawable.jbl_logo),
            contentDescription = "JBL Logo",
            modifier = Modifier
                .size(34.dp)
                .clip(RoundedCornerShape(8.dp)),
        )
        Spacer(Modifier.width(10.dp))
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = "EON ONE COMPACT",
                fontWeight = FontWeight.ExtraBold,
                fontSize = 15.sp,
                color = MaterialTheme.colorScheme.onBackground,
            )
            Text(
                text = subtitle,
                fontSize = 12.sp,
                color = if (isConnected) EonColors.IosGreen else MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
        if (isConnected) {
            Surface(
                shape = RoundedCornerShape(20.dp),
                color = EonColors.JblOrange.copy(alpha = 0.14f),
                modifier = Modifier.clickable(onClick = onLocateClick),
            ) {
                Text(
                    text = "Locate LED",
                    color = EonColors.JblOrange,
                    fontWeight = FontWeight.Bold,
                    fontSize = 12.sp,
                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                )
            }
        }
    }
}

@Composable
fun EonCard(
    modifier: Modifier = Modifier,
    content: @Composable ColumnScope.() -> Unit,
) {
    Surface(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(18.dp),
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 1.dp,
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            content = content,
        )
    }
}

@Composable
fun SectionLabel(text: String) {
    Text(
        text = text.uppercase(),
        fontSize = 11.sp,
        fontWeight = FontWeight.Bold,
        letterSpacing = 0.8.sp,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
}

@Composable
fun MasterRing(
    progress: Float,
    dbLabel: String,
    ringColor: Color,
    isConnected: Boolean,
) {
    Box(
        modifier = Modifier.size(96.dp),
        contentAlignment = Alignment.Center,
    ) {
        val trackColor = ringColor.copy(alpha = 0.20f)
        Canvas(modifier = Modifier.fillMaxSize()) {
            val strokePx = 10.dp.toPx()
            drawArc(
                color = trackColor,
                startAngle = 0f,
                sweepAngle = 360f,
                useCenter = false,
                style = Stroke(width = strokePx, cap = StrokeCap.Round),
            )
            if (isConnected) {
                drawArc(
                    color = ringColor,
                    startAngle = -90f,
                    sweepAngle = 360f * progress.coerceIn(0.03f, 1f),
                    useCenter = false,
                    style = Stroke(width = strokePx, cap = StrokeCap.Round),
                )
            }
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(
                text = if (isConnected) dbLabel else "-- dB",
                fontWeight = FontWeight.Bold,
                fontSize = 15.sp,
                fontFamily = FontFamily.Monospace,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Text(
                text = "MASTER",
                fontSize = 9.sp,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
fun FaderCard(
    title: String,
    subtitle: String,
    dbText: String,
    stepValue: Int,
    isMuted: Boolean,
    accent: Color,
    enabled: Boolean,
    onStepChange: (Int) -> Unit,
    onToggleMute: () -> Unit,
) {
    EonCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(modifier = Modifier.weight(1f)) {
                Text(title, fontWeight = FontWeight.Bold, fontSize = 15.sp, color = MaterialTheme.colorScheme.onSurface)
                Text(subtitle, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Surface(
                shape = RoundedCornerShape(16.dp),
                color = MaterialTheme.colorScheme.surfaceVariant,
            ) {
                Text(
                    text = dbText,
                    fontSize = 13.sp,
                    fontWeight = FontWeight.Bold,
                    fontFamily = FontFamily.Monospace,
                    color = if (isMuted) MaterialTheme.colorScheme.onSurfaceVariant else accent,
                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                )
            }
            Spacer(Modifier.width(8.dp))
            Button(
                onClick = onToggleMute,
                enabled = enabled,
                shape = RoundedCornerShape(16.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = if (isMuted) EonColors.IosRed else MaterialTheme.colorScheme.surfaceVariant,
                    contentColor = if (isMuted) Color.White else MaterialTheme.colorScheme.onSurface,
                ),
                contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 12.dp, vertical = 4.dp),
                modifier = Modifier.height(32.dp),
            ) {
                Text(if (isMuted) "MUTED" else "MUTE", fontSize = 11.sp, fontWeight = FontWeight.Bold)
            }
        }
        Spacer(Modifier.height(6.dp))
        Slider(
            value = stepValue.toFloat(),
            onValueChange = { v -> onStepChange(v.roundToInt().coerceIn(0, 32)) },
            valueRange = 0f..32f,
            enabled = enabled,
            colors = SliderDefaults.colors(
                thumbColor = if (isMuted) Color.Gray else accent,
                activeTrackColor = if (isMuted) Color.Gray else accent,
                inactiveTrackColor = MaterialTheme.colorScheme.surfaceVariant,
            ),
        )
    }
}

@Composable
fun EqCurveCanvas(
    bands: List<EqBand>,
    eqEnabled: Boolean,
    selectedBand: Int,
    onSelectBand: (Int) -> Unit,
    modifier: Modifier = Modifier,
) {
    val gridColor = MaterialTheme.colorScheme.outline.copy(alpha = 0.45f)
    val zeroLineColor = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.6f)
    val surfaceBg = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.35f)
    val accent = if (eqEnabled) EonColors.JblOrange else Color.Gray

    Box(
        modifier = modifier
            .fillMaxWidth()
            .height(180.dp)
            .clip(RoundedCornerShape(14.dp))
            .background(surfaceBg)
            .border(1.dp, gridColor, RoundedCornerShape(14.dp)),
    ) {
        Canvas(modifier = Modifier.fillMaxSize().padding(vertical = 10.dp, horizontal = 8.dp)) {
            val w = size.width
            val h = size.height
            val minF = 20.0
            val maxF = 20000.0
            val logSpan = ln(maxF / minF)

            fun freqToX(f: Double): Float {
                val ratio = ln((f.coerceIn(minF, maxF)) / minF) / logSpan
                return (ratio * w).toFloat()
            }

            fun dbToY(db: Double): Float {
                val clamped = db.coerceIn(-12.0, 12.0)
                return ((12.0 - clamped) / 24.0 * h).toFloat()
            }

            val freqGrid = listOf(50.0, 100.0, 250.0, 500.0, 1000.0, 2000.0, 5000.0, 10000.0)
            freqGrid.forEach { f ->
                val x = freqToX(f)
                drawLine(gridColor, Offset(x, 0f), Offset(x, h), strokeWidth = 1.dp.toPx())
            }

            listOf(-9.0, -6.0, -3.0, 0.0, 3.0, 6.0, 9.0).forEach { db ->
                val y = dbToY(db)
                drawLine(
                    color = if (db == 0.0) zeroLineColor else gridColor,
                    start = Offset(0f, y),
                    end = Offset(w, y),
                    strokeWidth = if (db == 0.0) 1.5.dp.toPx() else 0.8.dp.toPx(),
                )
            }

            val curvePath = Path()
            val fillPath = Path()
            val steps = 96
            for (i in 0..steps) {
                val ratio = i.toDouble() / steps
                val freq = minF * (maxF / minF).pow(ratio)
                val db = if (eqEnabled) EonCodec.peakingEqResponseDb(freq, bands) else 0.0
                val x = (ratio * w).toFloat()
                val y = dbToY(db)
                if (i == 0) {
                    curvePath.moveTo(x, y)
                    fillPath.moveTo(x, dbToY(0.0))
                    fillPath.lineTo(x, y)
                } else {
                    curvePath.lineTo(x, y)
                    fillPath.lineTo(x, y)
                }
            }
            fillPath.lineTo(w, dbToY(0.0))
            fillPath.close()

            drawPath(
                path = fillPath,
                brush = Brush.verticalGradient(
                    colors = listOf(accent.copy(alpha = 0.28f), accent.copy(alpha = 0.04f)),
                ),
            )
            drawPath(
                path = curvePath,
                color = accent,
                style = Stroke(width = 2.6.dp.toPx(), cap = StrokeCap.Round),
            )

            bands.take(8).forEachIndexed { idx, band ->
                val cx = freqToX(band.freqHz.toDouble())
                val cy = dbToY(if (eqEnabled) band.gainDb else 0.0)
                val isSel = idx == selectedBand
                if (isSel) {
                    drawCircle(
                        color = accent.copy(alpha = 0.25f),
                        radius = 12.dp.toPx(),
                        center = Offset(cx, cy),
                    )
                }
                drawCircle(
                    color = if (isSel) accent else Color.White,
                    radius = if (isSel) 6.dp.toPx() else 4.5.dp.toPx(),
                    center = Offset(cx, cy),
                )
                drawCircle(
                    color = accent,
                    radius = if (isSel) 6.dp.toPx() else 4.5.dp.toPx(),
                    center = Offset(cx, cy),
                    style = Stroke(width = 2.dp.toPx()),
                )
            }
        }

        // Band badge strip overlay at bottom
        Row(
            modifier = Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .padding(horizontal = 8.dp, vertical = 4.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            bands.take(8).forEachIndexed { idx, b ->
                val sel = idx == selectedBand
                Text(
                    text = "B${idx + 1}",
                    fontSize = 10.sp,
                    fontWeight = if (sel) FontWeight.ExtraBold else FontWeight.Medium,
                    color = if (sel) EonColors.JblOrange else MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier
                        .clip(CircleShape)
                        .clickable { onSelectBand(idx) }
                        .padding(horizontal = 4.dp, vertical = 1.dp),
                )
            }
        }
    }
}
