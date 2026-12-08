package com.bradallan.garagedoor.ui

import androidx.annotation.ColorRes
import androidx.annotation.DrawableRes
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.res.colorResource
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.Dp

/**
 * A device's glyph, with whatever mark it is wearing.
 *
 * ONE place draws a device, and every screen uses it. That is the whole
 * reason this exists as a composable rather than as two Icons in a tile:
 * the globe first went on in the tile alone, so a device that greets you
 * on arrival carried the mark on the home screen and was indistinguishable
 * from the others in settings. One fact, two places answering, and only
 * one of them told.
 *
 * **The mark is part of the glyph, not an overlay on it.** One tint
 * covers both, one alpha covers both, so a device that is breathing or
 * blinking or greyed takes its mark with it. There is no second thing
 * to style, no second thing to remember, and no way for the two to end
 * up disagreeing - which is what an overlay with its own colour would
 * have been.
 *
 * What mark to wear is the DEVICE's answer, not this one's - see
 * Configurable.badge. Here it is simply drawn.
 */
@Composable
fun DeviceGlyph(
    @DrawableRes glyph: Int,
    @DrawableRes badge: Int?,
    @ColorRes tint: Int,
    size: Dp,
    /** The device's name, for a screen reader. Null where one is already said. */
    name: String? = null,
    /** How hard it is showing - breathing, blinking, or steady at 1f. */
    alpha: Float = 1f,
    modifier: Modifier = Modifier
) {
    // The alpha goes on each CHILD, never on this Box, and that is not
    // a style choice either.
    //
    // Modifier.alpha below 1f composites the node offscreen, and an
    // offscreen layer is bounded by the node that made it - so anything
    // drawn outside those bounds is cut off. The mark overhangs the
    // glyph's corner on purpose, so the moment a door started breathing
    // it lost its top-right quadrant to a square edge. At rest there is
    // no layer and nothing was wrong, which is why it only appeared
    // while pulsing.
    //
    // Per child, each layer encloses only its own drawing and nothing
    // is clipped. The Box itself stays plain, and a plain Box does not
    // clip.
    Box(modifier = modifier.size(size)) {
        Icon(
            painter = painterResource(glyph),
            contentDescription = name,
            tint = colorResource(tint),
            modifier = Modifier.fillMaxSize().alpha(alpha)
        )
        if (badge != null) {
            // Image, not Icon: Icon tints whatever it is given a single
            // colour, and this one keeps its own. The ALPHA is still
            // the device's, from the Box above, so the mark breathes,
            // blinks and dims with the glyph it sits on - which is the
            // part that has to stay true. Only the hue is its own.
            Image(
                painter = painterResource(badge),
                // Null: the mark is part of the picture, and a reader
                // announcing a second icon on every tile would be
                // reading furniture. What it MEANS is said where it is
                // set, in the geofence panel.
                contentDescription = null,
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    // Proud of the corner, deliberately. Sitting inside
                    // the outline made it read as part of the house -
                    // the first version was taken for a chimney.
                    .offset(x = size * BADGE_NUDGE, y = -size * BADGE_NUDGE)
                    .size(size * BADGE_FRACTION)
                    .alpha(alpha)
            )
        }
    }
}

/**
 * How big a mark is against the glyph it sits on.
 *
 * Asterisk-sized on purpose. It is a mark ON a device rather than a
 * thing to look at: big enough to find when you are looking for which
 * one greets you, small enough that the glyph underneath is still what
 * the slot is about.
 */
private const val BADGE_FRACTION = 0.31f

/**
 * How far it sits outside the glyph's corner, up and to the right.
 *
 * Enough to break the outline. A mark tucked inside a hairline drawing
 * joins it; one that overlaps the corner reads as something attached.
 */
private const val BADGE_NUDGE = 0.10f
