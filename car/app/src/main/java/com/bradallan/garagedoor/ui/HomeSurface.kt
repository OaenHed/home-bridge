package com.bradallan.garagedoor.ui

import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/**
 * How big the Home section draws on the screen it finds itself on.
 *
 * The car and a phone are the same section, not two designs. Everything
 * about what the tile SAYS - which devices, which colours, which captions -
 * is identical, and after the home-view tile became the layout on both there
 * is nothing left that differs except dimensions. So dimensions are the only
 * thing this type carries.
 *
 * It exists as a type rather than a branch in the view because the choice is
 * made once, at the top, and handed down. A composable deep in the tile
 * cannot ask "am I on a phone" and answer differently from its parent.
 */
interface HomeSurface {

    /** Widest the section is allowed to draw, centred in whatever it gets. */
    val maxWidth: Dp

    /** Edge of the panel to its contents. */
    val padding: Dp

    /** One device slot, square. */
    val slot: Dp

    /** Between slots, both directions. */
    val gap: Dp

    /** The yellow section badge, square. */
    val badge: Dp

    /** "Home". */
    val title: TextUnit

    /** The status line along the bottom. */
    val caption: TextUnit

    /** A device glyph, inside its slot. */
    val glyph: Dp

    /** The house inside the badge. */
    val badgeGlyph: Dp

    /** Height held for the status line whether or not it is showing. */
    val captionHeight: Dp

    /**
     * How long this surface holds a passing remark on the status line.
     *
     * Presentation, and so the surface's: it already owns how tall that
     * line is and what size it is set in. How long a glance lasts is the
     * same kind of fact, and a phone held in the hand is not a screen
     * looked at sideways while parking.
     *
     * Nothing can ASK for a duration any more, and that is the fix
     * rather than a simplification: a recovery offer valid for two
     * minutes once put its words on screen for 117 seconds, which read
     * as a screen that had frozen. An Appearance now carries no duration
     * at all - how long it is said is this object's business - so the
     * contradiction is no longer expressible.
     */
    fun remarkMillis(): Long
}

/**
 * The parts that follow from the parts above.
 *
 * A glyph is a fraction of its slot on every surface; if it were stated
 * separately the two could disagree and a phone would get a different
 * proportion than the car for no reason anybody chose.
 */
abstract class HomeSurfaceBase : HomeSurface {

    /**
     * The same for both surfaces until there is a reason otherwise.
     * Overridable because the reason is plausible, not because one
     * exists today - inventing a difference would be worse than sharing.
     */
    override fun remarkMillis(): Long {
        return minOf(GLANCE_MILLIS, MAX_REMARK_MILLIS)
    }


    override val glyph: Dp
        get() = slot * GLYPH_FRACTION

    override val badgeGlyph: Dp
        get() = badge * BADGE_GLYPH_FRACTION

    override val captionHeight: Dp
        get() = slot * CAPTION_HEIGHT_FRACTION

    private companion object {
        /** Sampled from docs/reference/polestar4-home-screen.png. */
        const val GLYPH_FRACTION = 0.72f
        const val BADGE_GLYPH_FRACTION = 0.66f
        const val CAPTION_HEIGHT_FRACTION = 0.35f
    }
}

/**
 * In a hand: pressed deliberately, by someone looking straight at it.
 */
class PhoneSurface : HomeSurfaceBase() {
    override val maxWidth: Dp = 420.dp
    override val padding: Dp = 24.dp
    override val slot: Dp = 68.dp
    override val gap: Dp = 16.dp
    override val badge: Dp = 36.dp
    override val title: TextUnit = 22.sp
    override val caption: TextUnit = 15.sp
}

/**
 * On a 15-inch dashboard: pressed by someone who is not looking at it.
 */
class CarSurface : HomeSurfaceBase() {
    override val maxWidth: Dp = 900.dp
    override val padding: Dp = 32.dp
    override val slot: Dp = 104.dp
    override val gap: Dp = 20.dp
    override val badge: Dp = 48.dp
    override val title: TextUnit = 30.sp
    override val caption: TextUnit = 20.sp
}

/** A device's own caption: long enough to read in passing. */
private const val GLANCE_MILLIS = 4_000L

// How long an OFFER stands is deliberately NOT here. A remark is
// presentation and belongs to the surface; the life of an arrival is a
// fact about somebody's own drive - where the fence sits, how long the
// turn-in takes - so it is the owner's, on SectionConfig. Keeping a
// default here as well would be two answers to one question, which is
// exactly what this file's own comment warns about.

/**
 * Nothing said into the status line is allowed to become furniture.
 *
 * Taken from press.REMARK_MILLIS rather than restated, because a routine
 * that has just failed stays unpressable for exactly this long. Two
 * copies and the button comes back before the explanation has gone.
 */
private const val MAX_REMARK_MILLIS = com.bradallan.garagedoor.press.REMARK_MILLIS
