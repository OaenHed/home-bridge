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
import androidx.compose.foundation.gestures.detectTapGestures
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
import androidx.compose.ui.input.pointer.pointerInput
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

/**
 * How much of the grid's square a taking-over glyph fills.
 *
 * Smaller than a slot's own fraction (0.72) on purpose: at this size the
 * glyph is the whole screen's subject, and filling the square edge to
 * edge reads as a mistake rather than as emphasis.
 */
private const val OFFER_GLYPH_FRACTION = 0.62f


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
    /**
     * How long this control holds the screen when it arrives.
     *
     * Per control, because each device's fence is its own: a garage
     * noticed at the turn onto the street and a lock noticed at the
     * doorstep are not the same arrival. Asked rather than carried so
     * that changing it in settings takes effect without rebuilding a
     * Control, which is built once and must never be rebuilt behind a
     * press that is still running.
     */
    highlightMillis: (Control) -> Long,
    onSettings: () -> Unit,
    onPress: (Control) -> Unit,
    modifier: Modifier = Modifier
) {
    // Collected in ONE fixed pass, before anything is chosen. Doing it
    // inside a search would make the number of composable calls depend
    // on which control happened to be speaking, and Compose cannot keep
    // a slot table straight when the shape of a composition changes
    // between frames.
    val looks = controls.map { it.appearance.collectAsStateWithLifecycle() }

    // The control offering itself, if any, and there is never more
    // than one: at most one device watches for arriving, which is a
    // property of how that is stored rather than a rule anybody
    // maintains. See WatchedDevice.
    val offered = controls.indices.firstOrNull { looks[it].value.offering }
    val offerKey = offered?.let { controls[it].id + ":" + looks[it].value.caption }

    // The offer expires on its own device's clock. Without this a false
    // trigger - a road driven past without stopping - would hold the
    // grid hostage until somebody pressed something.
    var standing by remember { mutableStateOf(false) }
    LaunchedEffect(offerKey) {
        standing = offerKey != null
        if (offered != null) {
            delay(highlightMillis(controls[offered]))
            standing = false
        }
    }
    val offering = if (standing) offered else null

    val speaking = if (offering != null) {
        // It names itself: "Welcome home" under a single glyph could
        // otherwise be about any of nine devices.
        looks[offering].value.caption?.let { controls[offering].name + SEPARATOR + it }
    } else {
        controls.indices.firstNotNullOfOrNull { slot ->
            looks[slot].value.caption?.let { controls[slot].name + SEPARATOR + it }
        }
    }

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
        if (offering != null) {
            OfferedControl(controls[offering], looks[offering].value, surface, onPress)
        } else {
            ControlGrid(controls, surface, onPress)
        }
        Spacer(Modifier.height(surface.gap))
        ControlStatusLine(
            speaking = speaking,
            surface = surface,
            // The words last as long as the thing they are about. A
            // line that vanished while its glyph was still on offer
            // would leave a large picture of a house explaining
            // nothing.
            holdMillis = if (offering != null) {
                highlightMillis(controls[offering])
            } else {
                surface.remarkMillis()
            }
        )
    }
}

/**
 * One control, taking the whole grid.
 *
 * What an arrival looks like. The grid's entire space given to one
 * glyph, because the thing being offered has to be noticed and pressed
 * by somebody who has just turned into their own street and is not
 * studying the screen - and a caption under nine identical squares is
 * neither.
 *
 * There is never more than one. An earlier version shared the space
 * between however many arrived at once, which was correct and
 * unreachable once at most one device could watch; unreachable code
 * rots.
 *
 * It occupies exactly the space the grid did, so nothing below it
 * moves.
 *
 * It decides nothing. Whether to be here at all is the look's
 * (Appearance.offering), how long is the device's
 * (Geofence.highlightMillis), and what a press means is the control's,
 * exactly as in a slot.
 */
@Composable
private fun OfferedControl(
    control: Control,
    look: Appearance,
    surface: HomeSurface,
    onPress: (Control) -> Unit
) {
    val side = surface.slot * SLOTS_PER_ROW + surface.gap * (SLOTS_PER_ROW - 1)
    Box(
        modifier = Modifier
            .size(side)
            .clickable(enabled = look.pressable) { onPress(control) },
        contentAlignment = Alignment.Center
    ) {
        DeviceGlyph(
            glyph = control.glyph,
            badge = control.badge,
            tint = look.colour,
            size = side * OFFER_GLYPH_FRACTION,
            name = control.name,
            alpha = alphaFor(look.motion)
        )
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
            //
            // But a refused tap is still RECORDED. A disabled clickable
            // fires nothing, so an attempt on a greyed control left no
            // mark anywhere - and a tap lost in the two-second guard is
            // how "I pressed stop within three seconds" and "the bridge
            // saw it after six" were both true at once. See
            // Control.ignored.
            .then(
                if (look.pressable) {
                    Modifier.clickable { onPress(control) }
                } else {
                    Modifier.pointerInput(control.id) {
                        detectTapGestures { control.ignored() }
                    }
                }
            ),
        contentAlignment = Alignment.Center
    ) {
        DeviceGlyph(
            glyph = control.glyph,
            badge = control.badge,
            tint = look.colour,
            size = surface.glyph,
            name = control.name,
            alpha = alphaFor(look.motion)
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
 *
 * **It branches on the MOTION and on nothing else, and that is what
 * makes one breath span a whole operation.** A press is several looks -
 * grey for the guard, then orange for the traverse - and they are drawn
 * by two different Press objects handing over mid-breath. Because the
 * only thing this asks is "is it breathing", both of them land in the
 * same branch, the branch is the same composition group, and the
 * animation inside it is never recreated. The glyph changes colour
 * without the breath so much as skipping: the motion belongs to the
 * SLOT, not to whichever routine is speaking.
 *
 * That is the answer to "how does the next routine know where in the
 * breath it is" - it does not, and must not. Handing a phase along from
 * one routine to the next would put the animation's clock inside the
 * objects, which is the thing one canvas per device exists to avoid
 * (see Canvas: a Press states what it shows and owns nothing about
 * where that goes). There is no phase to carry because nothing stopped.
 *
 * What WOULD restart it is a look that leaves BREATHING and comes back,
 * or anything that branches on more than the motion here. The first is
 * deliberate - a breath resuming mid-way out of a blink would make the
 * blink meaningless - and it restarts at full brightness, matching the
 * steady frame before it, so even that edge has nothing to see. The
 * second is a bug, which is why BreathingTest reads this file.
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

/**
 * The working breath, started once and left alone.
 *
 * ONE call site, deliberately. Two would be two independent breaths in
 * two composition groups, and a look that moved from one to the other -
 * say a grey guard drawn by one path and an orange traverse by another
 * - would jump from wherever the first had got to back to full. The
 * continuity is structural, not arranged: it holds because there is
 * nothing to hand over.
 *
 * [BREATH_DIM] rather than zero because this is a wait, not a warning;
 * it starts at full so that arriving here from a steady frame has no
 * step in it.
 */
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
private fun ControlStatusLine(
    speaking: String?,
    surface: HomeSurface,
    /**
     * How long it stands. A remark is read and goes; an offer has to
     * still be there when somebody looks up from parking, so the words
     * under a takeover last as long as the takeover does.
     */
    holdMillis: Long
) {
    var showing by remember { mutableStateOf(true) }

    LaunchedEffect(speaking) {
        showing = speaking != null
        if (speaking != null) {
            delay(holdMillis)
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
