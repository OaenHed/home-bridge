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

    // `offering` lived here and does not any more.
    //
    // It said "this control wants the whole surface", and it was a
    // property of the LOOK - which meant every routine that drew
    // anything decided it, by DEFAULT, without knowing the field
    // existed. The constructor defaulted it to false and every
    // DoorLook method builds a fresh Appearance, so asking(),
    // unavailable() and showing() all silently revoked a surface
    // somebody else had granted. Press the offer and the glyph
    // collapsed mid-routine: the press never decided to give the
    // space back, it just failed to mention it.
    //
    // The old doc called that a feature - "pressing the offer returns
    // the grid as a consequence of the press being drawn" - and it is
    // the exact shape the house rule exists to prevent. Not "is this
    // correct now" but "could this be made incorrect from outside":
    // anything drawing to the canvas could end the offer, and nothing
    // obliged it to mean to.
    //
    // The grant belongs to whoever gave it, and ends when its time is
    // up and for no other reason. It lives on ObservedCanvas now, where
    // a Press cannot reach it - see ObservedCanvas.offering. A doorbell
    // holding the surface for the length of a call needs exactly the
    // same guarantee, and would have lost it here on the first status
    // redraw.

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

    /**
     * The same look, with nothing said about it.
     *
     * The other end of [saying], and the only reason it exists: a
     * greeting is about an arrival, so when the arrival is over the
     * words go with it rather than leaving the screen welcoming
     * somebody who came in ten minutes ago.
     *
     * It says nothing about the surface. Prominence is not a property
     * of a look any more - see the note at the top of this class - so
     * taking the words down and taking the space back are two separate
     * acts by two different owners, which is what stops a routine
     * doing the second by accident while meaning the first.
     */
    fun unsaid(): Appearance {
        return Appearance(
            colour = colour,
            motion = motion,
            caption = null,
            pressable = pressable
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
