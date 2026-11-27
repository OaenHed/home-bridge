package com.bradallan.garagedoor.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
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
import androidx.compose.material3.MaterialTheme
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
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Control
import com.bradallan.garagedoor.press.Motion
import kotlinx.coroutines.delay

private const val SLOT_COUNT = 9
private const val SLOTS_PER_ROW = 3

/** Interrupt: hard on, hard off. Not decoration. */
private const val BLINK_MILLIS = 250L

/** Working: a slow soft breath that never reaches off. */
private const val BREATH_MILLIS = 700
private const val BREATH_DIM = 0.35f

/**
 * The Home section, drawn as one of the car home-view tiles.
 *
 * This renders [Control]s and interprets none of them. It never asks
 * what kind of device it is holding, never switches on a type, and never
 * picks a colour - it draws the appearance it is handed and reports
 * presses. Moving a door lock in means writing routines, not editing
 * this file.
 *
 * The important change from what it replaces: a slot draws from its
 * control's CANVAS, not from the object currently running. Presses can
 * interrupt one another, so `current` is replaced mid-flight; a view
 * following object identity would spend that window showing something
 * that no longer speaks for the control.
 */
@Composable
fun ControlTile(
    title: String,
    controls: List<Control>,
    surface: HomeSurface,
    onSettings: () -> Unit,
    onPress: (Control) -> Unit,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .background(
                color = colorResource(R.color.polestar_tile),
                shape = RoundedCornerShape(4.dp)
            )
            .padding(surface.padding)
    ) {
        TileHeading(title, surface, onSettings)
        Spacer(Modifier.height(surface.padding))
        ControlGrid(controls, surface, onPress)
        Spacer(Modifier.height(surface.gap))
        ControlStatusLine(controls, surface)
    }
}

@Composable
private fun TileHeading(title: String, surface: HomeSurface, onSettings: () -> Unit) {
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
        Spacer(Modifier.weight(1f))
        IconButton(onClick = onSettings) {
            Icon(
                imageVector = Icons.Filled.Settings,
                contentDescription = stringResource(R.string.settings),
                tint = colorResource(R.color.polestar_subtitle)
            )
        }
    }
}

@Composable
private fun ControlGrid(
    controls: List<Control>,
    surface: HomeSurface,
    onPress: (Control) -> Unit
) {
    Column(verticalArrangement = Arrangement.spacedBy(surface.gap)) {
        for (row in 0 until SLOT_COUNT / SLOTS_PER_ROW) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(surface.gap)
            ) {
                for (column in 0 until SLOTS_PER_ROW) {
                    val control = controls.getOrNull(row * SLOTS_PER_ROW + column)
                    if (control == null) {
                        VacantSlot(surface)
                    } else {
                        ControlSlot(control, surface, onPress)
                    }
                }
            }
        }
    }
}

@Composable
private fun ControlSlot(
    control: Control,
    surface: HomeSurface,
    onPress: (Control) -> Unit
) {
    val look by control.appearance.collectAsStateWithLifecycle()

    Box(
        modifier = Modifier
            .size(surface.slot)
            // Unpressable means VISIBLY unpressable - the appearance is
            // already greyed. Never let somebody do a thing they are not
            // allowed to do; a control that swallows a press reads as
            // broken, and the cure for that is pressing harder.
            .clickable(enabled = look.pressable) { onPress(control) },
        contentAlignment = Alignment.Center
    ) {
        Icon(
            painter = painterResource(control.glyph),
            contentDescription = control.name,
            tint = colorResource(look.colour),
            modifier = Modifier
                .size(surface.glyph)
                .alpha(alphaFor(look.motion))
        )
    }
}

/**
 * How hard the glyph is showing, and the three answers are deliberately
 * unalike.
 *
 * A blink has to be caught by somebody who has already looked away. A
 * breath must not look like one, or the signal that matters stops
 * meaning anything - and most of what a door does is an ordinary wait.
 */
@Composable
private fun alphaFor(motion: Motion): Float {
    return when (motion) {
        Motion.BLINKING -> blinking()
        Motion.BREATHING -> breathing()
        Motion.STEADY -> 1f
    }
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
    val transition = rememberInfiniteTransition(label = "working")
    val alpha by transition.animateFloat(
        initialValue = 1f,
        targetValue = BREATH_DIM,
        animationSpec = infiniteRepeatable(
            animation = tween(BREATH_MILLIS),
            repeatMode = RepeatMode.Reverse
        ),
        label = "working"
    )
    return alpha
}

/**
 * A slot with nothing in it yet, drawn rather than omitted.
 *
 * This is the "Home" section and more is expected to move in; showing
 * the room is more honest than pretending the grid is full.
 */
@Composable
private fun VacantSlot(surface: HomeSurface) {
    Box(
        modifier = Modifier
            .size(surface.slot)
            .border(
                width = 1.dp,
                color = colorResource(R.color.polestar_subtitle).copy(alpha = 0.18f),
                shape = RoundedCornerShape(4.dp)
            )
    )
}

/**
 * What the controls have to say, under the name of whoever said it.
 *
 * "Open" is ambiguous the moment a front door moves in beside the
 * garage; "Garage  -  Open" is not, and that ambiguity is the whole
 * reason the name is settable.
 */
@Composable
private fun ControlStatusLine(controls: List<Control>, surface: HomeSurface) {
    // Collected in a fixed pass, one per control, BEFORE anything is
    // chosen. Collecting inside the search would make the number of
    // composable calls depend on which control happened to be speaking,
    // and Compose cannot keep a slot table straight when the shape of a
    // composition changes between frames.
    val looks = controls.map { it.appearance.collectAsStateWithLifecycle() }
    val speaking = controls.indices.firstNotNullOfOrNull { slot ->
        looks[slot].value.caption?.let { controls[slot].name + SEPARATOR + it }
    }

    var showing by remember { mutableStateOf(true) }
    val life = surface.remarkMillis()

    LaunchedEffect(speaking) {
        showing = speaking != null
        if (speaking != null) {
            delay(life)
            showing = false
        }
    }

    Box(modifier = Modifier.fillMaxWidth().height(surface.captionHeight)) {
        AnimatedVisibility(visible = showing, enter = fadeIn(), exit = fadeOut()) {
            Text(
                text = speaking.orEmpty(),
                fontSize = surface.caption,
                color = colorResource(R.color.polestar_subtitle)
            )
        }
    }
}

/** Spaced hyphen, matching the car's own caption style. */
private const val SEPARATOR = "  -  "
