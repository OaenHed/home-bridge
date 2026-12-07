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
    val pressable: Boolean = true,

    /**
     * Whether this control is OFFERING itself, and wants the surface.
     *
     * The tile holds nine slots and this says "give me all of them".
     * Arriving home is the case it exists for: an offer that has to be
     * noticed and acted on from a driver's seat cannot be a caption
     * under a grid of nine identical squares. One glyph at nine times
     * the size is a target somebody can hit without looking for it.
     *
     * It is a property of the LOOK rather than an instruction to the
     * view, for the same reason the colour is. The object that knows
     * what happened says so; the surface decides what nine slots'
     * worth of space actually looks like, and how long it is held -
     * see HomeSurface.offerMillis.
     *
     * It ends by itself. Any later look replaces this one, so pressing
     * the offer returns the grid as a consequence of the press being
     * drawn rather than through anything that has to remember to tidy
     * up.
     */
    val offering: Boolean = false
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
            pressable = pressable,
            offering = offering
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
            pressable = pressable,
            offering = offering
        )
    }

    /**
     * The same look, saying [words], and asking for the whole surface.
     *
     * The difference between this and [saying] is the difference between
     * telling somebody something and putting it in front of them. A
     * remark is for a thing that happened; this is for a thing on
     * offer, which somebody is meant to be able to ACT on - and on a
     * car that means a target big enough to hit at a glance.
     */
    fun arriving(words: String): Appearance {
        return Appearance(
            colour = colour,
            motion = motion,
            caption = words,
            pressable = pressable,
            offering = true
        )
    }

    /**
     * The same look, with nothing moving.
     *
     * A control at rest is a control this app is no longer doing
     * anything about, and motion here means activity: BREATHING is
     * "working", BLINKING is "this is news". Either of them left
     * running over a control nobody is working on is the screen
     * claiming something that is not happening.
     *
     * It is the LOOK's to answer rather than the routine's, because the
     * routine would have to know which of three motions it might be
     * holding and reproduce everything else about the look to change
     * one field - which is how a colour and a caption end up disagreeing
     * with each other.
     */
    fun stilled(): Appearance {
        return Appearance(
            colour = colour,
            motion = Motion.STEADY,
            caption = caption,
            pressable = pressable,
            offering = offering
        )
    }

    fun describe(): String {
        val parts = mutableListOf("colour=$colour", "motion=$motion")
        if (!pressable) {
            parts += "unpressable"
        }
        if (offering) {
            parts += "offering"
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
