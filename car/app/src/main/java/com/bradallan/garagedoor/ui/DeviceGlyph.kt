package com.bradallan.garagedoor.ui

import androidx.annotation.ColorRes
import androidx.annotation.DrawableRes
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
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
    Box(modifier = modifier.size(size).alpha(alpha)) {
        Icon(
            painter = painterResource(glyph),
            contentDescription = name,
            tint = colorResource(tint),
            modifier = Modifier.fillMaxSize()
        )
        if (badge != null) {
            Icon(
                painter = painterResource(badge),
                // Null: the mark is part of the picture, and a reader
                // announcing a second icon on every tile would be
                // reading furniture. What it MEANS is said where it is
                // set, in the geofence panel.
                contentDescription = null,
                tint = colorResource(tint),
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .size(size * BADGE_FRACTION)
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
private const val BADGE_FRACTION = 0.34f
