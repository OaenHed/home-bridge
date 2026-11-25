package com.bradallan.garagedoor.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.tween
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.colorResource
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.bradallan.garagedoor.R
import kotlinx.coroutines.delay

/**
 * The Home section, drawn as one of the car home-view tiles.
 *
 * Same anatomy as the Favourite shortcuts tile it will sit beside: a small
 * yellow badge top-left, a title, and a grid of hairline glyphs. Nine slots,
 * because that is what P4.3.0 gives that widget.
 *
 * This renders HomeDevices and interprets none of them. It never asks what
 * kind of device it is holding, never switches on a type, and never picks a
 * colour: a device answers for its own glyph, colour, caption and whether it
 * can be pressed. Moving a door lock in means writing one class, not editing
 * this file.
 *
 * Empty slots are drawn rather than omitted on purpose. This is the "Home"
 * section and more is expected to move in; showing the room is more honest
 * than one control floating alone.
 *
 * The same tile is the layout on the phone and in the car. [surface] is the
 * only thing that differs between them.
 */

private const val SLOT_COUNT = 9
private const val SLOTS_PER_ROW = 3

/** Four flashes a second. Specified, not tuned. */
private const val BLINK_MILLIS = 250L

/** Waiting, not warning: slow, and never all the way off. */
private const val BUSY_MILLIS = 700
private const val BUSY_DIM = 0.35f

@Composable
fun HomeTile(
    section: HomeSection,
    surface: HomeSurface,
    notice: String?,
    toast: Toast?,
    onSettings: () -> Unit,
    modifier: Modifier = Modifier
) {
    val devices = section.devices

    Column(
        modifier = modifier
            .background(
                color = colorResource(R.color.polestar_tile),
                shape = RoundedCornerShape(4.dp)
            )
            .padding(surface.padding)
    ) {
        TileHeader(section.title, surface, onSettings)
        Spacer(Modifier.height(surface.padding))
        SlotGrid(devices, surface)
        Spacer(Modifier.height(surface.gap))
        StatusLine(section, notice, toast, surface)
    }
}

@Composable
private fun TileHeader(title: String, surface: HomeSurface, onSettings: () -> Unit) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(
            modifier = Modifier
                .size(surface.badge)
                .background(
                    color = colorResource(R.color.polestar_badge_yellow),
                    shape = RoundedCornerShape(2.dp)
                ),
            contentAlignment = Alignment.Center
        ) {
            Icon(
                painter = painterResource(R.drawable.ic_house_badge),
                contentDescription = null,
                tint = Color.Black,
                modifier = Modifier.size(surface.badgeGlyph)
            )
        }
        Spacer(Modifier.size(12.dp))
        Text(
            text = title,
            fontSize = surface.title,
            color = colorResource(R.color.polestar_title)
        )
        // Pushes the gear to the far corner without a fixed width, so a
        // longer section name simply has less room rather than shoving it
        // off the tile.
        Spacer(Modifier.weight(1f))
        IconButton(onClick = onSettings) {
            Icon(
                imageVector = Icons.Filled.Settings,
                contentDescription = stringResource(R.string.settings),
                tint = colorResource(R.color.polestar_subtitle),
                modifier = Modifier.size(surface.badgeGlyph)
            )
        }
    }
}

@Composable
private fun SlotGrid(devices: List<HomeDevice>, surface: HomeSurface) {
    Column(verticalArrangement = Arrangement.spacedBy(surface.gap)) {
        for (row in 0 until SLOT_COUNT / SLOTS_PER_ROW) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(surface.gap)
            ) {
                for (column in 0 until SLOTS_PER_ROW) {
                    val device = devices.getOrNull(row * SLOTS_PER_ROW + column)
                    if (device == null) {
                        EmptySlot(surface)
                    } else {
                        DeviceSlot(device, surface)
                    }
                }
            }
        }
    }
}

@Composable
private fun DeviceSlot(device: HomeDevice, surface: HomeSurface) {
    Box(
        modifier = Modifier
            .size(surface.slot)
            // acceptsPress, not canActivate: a held button still takes
            // the press, so that it can visibly turn it down. The ripple
            // alone is most of the point - it is the part that lands
            // before anybody has read anything.
            .clickable(enabled = device.acceptsPress, onClick = device::activate),
        contentAlignment = Alignment.Center
    ) {
        Icon(
            painter = painterResource(device.glyph),
            contentDescription = device.name,
            tint = colorResource(device.glyphColour()),
            modifier = Modifier
                .size(surface.glyph)
                .alpha(slotAlpha(device))
        )
    }
}

/**
 * How hard the glyph is showing, which is three different answers.
 *
 * Held back: hard on, hard off, four times a second. Not decoration. It
 * has to be caught by somebody who has already looked away - they pressed
 * out of habit and are reaching for the door handle - so it is the
 * loudest thing the tile can do.
 *
 * Busy: a slow soft breath, never reaching off. Deliberately NOT the same
 * gesture. If waiting looked like being stopped, the signal that actually
 * matters would stop meaning anything, and most presses are a wait of a
 * few hundred milliseconds that nobody should be alarmed by.
 *
 * Otherwise: fully lit, and no animation running at all.
 *
 * The colour is the device's in every case. All that is decided here is
 * whether, and how, it moves.
 */
@Composable
private fun slotAlpha(device: HomeDevice): Float {
    if (device.isInterrupted) {
        return blinking()
    }
    if (device.isBusy || device.isTransitioning) {
        return breathing()
    }
    return 1f
}

@Composable
private fun blinking(): Float {
    var lit by remember { mutableStateOf(true) }
    LaunchedEffect(Unit) {
        while (true) {
            delay(BLINK_MILLIS)
            lit = !lit
        }
    }
    return if (lit) 1f else 0f
}

@Composable
private fun breathing(): Float {
    val transition = rememberInfiniteTransition(label = "busy")
    val alpha by transition.animateFloat(
        initialValue = 1f,
        targetValue = BUSY_DIM,
        animationSpec = infiniteRepeatable(
            animation = tween(BUSY_MILLIS),
            repeatMode = RepeatMode.Reverse
        ),
        label = "busy"
    )
    return alpha
}

/**
 * A slot with nothing in it yet. Drawn faintly rather than left blank so the
 * section reads as having room, which it does.
 */
@Composable
private fun EmptySlot(surface: HomeSurface) {
    Box(
        modifier = Modifier
            .size(surface.slot)
            .border(
                width = 1.dp,
                color = colorResource(R.color.polestar_subtitle).copy(alpha = 0.18f),
                shape = RoundedCornerShape(8.dp)
            )
    )
}

/**
 * What just happened, along the bottom, named and brief.
 *
 * The WORDS are HomeSection's, not this view's - the widget shows the same
 * line and the two must not word it differently. All that is decided here
 * is how it appears.
 *
 * It fades. A permanent status line becomes noise once every device has one,
 * so ordinary news shows for a few seconds and leaves. Faults stay: an
 * unreachable bridge is not news, it is a condition, and hiding it after
 * four seconds would be the wrong kind of tidy.
 *
 */
@Composable
private fun StatusLine(
    section: HomeSection,
    notice: String?,
    toast: Toast?,
    surface: HomeSurface
) {
    val isFault = section.isFault(notice)
    // Null means nothing worth saying. It used to fall back to
    // "Contacting garage...", which claimed a request was in flight when
    // none was - a small lie, but one told at exactly the moment the
    // screen is least trustworthy.
    val line = section.statusLine(notice, toast)

    var showing by remember { mutableStateOf(true) }

    // The section owns what the line says; the surface owns how long it
    // holds it. This draws what it is told.
    val life = surface.remarkMillis(toast)

    LaunchedEffect(line, isFault, life) {
        showing = line != null
        if (line != null && !isFault) {
            delay(life)
            showing = false
        }
    }

    Box(modifier = Modifier.fillMaxWidth().height(surface.captionHeight)) {
        AnimatedVisibility(visible = showing, enter = fadeIn(), exit = fadeOut()) {
            Text(
                text = line.orEmpty(),
                fontSize = surface.caption,
                color = if (isFault) {
                    colorResource(R.color.polestar_fault)
                } else {
                    colorResource(R.color.polestar_subtitle)
                }
            )
        }
    }
}
