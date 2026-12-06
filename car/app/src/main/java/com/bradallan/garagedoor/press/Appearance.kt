package com.bradallan.garagedoor.press

import androidx.annotation.ColorRes

/**
 * How a control looks right now, complete.
 *
 * Built whole and never edited. A caller cannot reach in and set the
 * colour without also saying what the caption and the motion are, which
 * is the point: a tile once showed a count from one source beside a
 * label from another under a colour meaning a third thing, and each fix
 * corrected one consumer and left the next contradiction standing.
 *
 * Nothing here mentions doors, and nothing here mentions a bridge.
 */
class Appearance(
    /** The glyph's colour. A resource, so the palette stays one place. */
    @ColorRes val colour: Int,

    /** Whether, and how, the glyph moves. */
    val motion: Motion = Motion.STEADY,

    /**
     * What the status line says for this control, or null for nothing.
     *
     * How LONG it is said is the surface's business, not this one's.
     */
    val caption: String? = null,

    /**
     * Whether a press is accepted at all.
     *
     * False means the control is visibly out of use - greyed, not merely
     * ignoring you. Never let somebody do a thing they are not allowed to
     * do: a control that silently swallows a press reads as broken, and
     * the cure for a broken button is pressing it harder.
     */
    val pressable: Boolean = true
) {

    /**
     * This look, in one line, for a trace.
     *
     * Built from its own fields for the same reason the look itself is
     * built whole: anything else would be a second description of one
     * fact, free to disagree with the first.
     *
     * The colour is a resource id, which is a number and means nothing to
     * a reader - but it is a STABLE number within a build, so "did it go
     * back to the colour it started as" is still answerable, which is the
     * question that actually gets asked.
     */
    /**
     * The same look, blinking, for one beat before it settles.
     *
     * Flashing means UNEXPECTED - not wrong, and not bad. It fires
     * whenever somebody is told something they were not in a position to
     * anticipate: another phone opened a pause, a close did not complete,
     * a press failed, a control that knew nothing discovered a state. The
     * COLOUR says what it is; the blinking says this is news.
     *
     * Built whole like any other Appearance - this returns a new one
     * rather than altering this one, so nothing can be caught half-told.
     */
    fun announced(): Appearance {
        return Appearance(
            colour = colour,
            motion = Motion.BLINKING,
            caption = caption,
            pressable = pressable
        )
    }

    /**
     * The same look, with something said about it.
     *
     * Everything else is kept - the colour, the motion, whether it can
     * be pressed - because a remark is not a change of state. Something
     * happened NEAR the device; the device is exactly as it was, and a
     * caption that also altered the colour would be saying so twice,
     * once wrongly.
     *
     * Deliberately not [announced]: blinking means "what you believe is
     * wrong", and arriving home contradicts nothing. The line appearing
     * under the device's name is the whole signal, and the surface
     * fades it by itself - which is why nothing has to be undone
     * afterwards.
     */
    fun saying(words: String): Appearance {
        return Appearance(
            colour = colour,
            motion = motion,
            caption = words,
            pressable = pressable
        )
    }

    fun describe(): String {
        val parts = mutableListOf("colour=$colour", "motion=$motion")
        if (!pressable) {
            parts += "unpressable"
        }
        if (caption != null) {
            parts += "\"$caption\""
        }
        return parts.joinToString(" ")
    }
}

/**
 * Motion carries meaning here, so the three are deliberately unalike.
 *
 * A hard blink has to be caught by somebody who has already looked away;
 * a soft breath must not look like one, or the signal that matters stops
 * meaning anything.
 */
enum class Motion {
    /** At rest. No animation running at all. */
    STEADY,

    /** Working: a slow soft pulse that never reaches off. */
    BREATHING,

    /** Wrong: hard on, hard off, fast enough to be noticed peripherally. */
    BLINKING
}
