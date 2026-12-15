package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Motion

/**
 * How a garage door looks. The only place that decides.
 *
 * Kept as one object rather than scattered across routines because a
 * colour, a caption and a motion all describe one fact, and when a fact
 * has several authors they drift without anything failing - the screen
 * simply says two things at once and both look plausible. A tile once
 * read "Closed" above a button marked "Stop" for exactly that reason.
 *
 * **Four shapes, not a list of named situations.** This was eight named
 * combinations of the same four properties, and it was growing: a press
 * needed "opening, but not pressable", that combination had no name, so
 * a ninth was added - and it came with no caption, which is how the tile
 * ended up grey and silent for two and a half seconds. The combinations
 * are not the vocabulary. Caption and pressability are PARAMETERS, so a
 * new situation is a different argument rather than a new method.
 *
 * The four:
 *
 *     showing      what the door is, in its own colours
 *     unavailable  deliberately not actionable, and it says why
 *     asking       sent, not yet answered
 *     alarm        the door was not what the press assumed
 *
 * Nothing here knows about pressing, waiting or controllers. It turns a
 * door into an appearance and stops.
 */
class DoorLook {

    /**
     * The door as itself: its colour, its own words, its own motion.
     *
     * [caption] overrides what the door calls itself, for the one case
     * where there is something better to say - "Push again to close"
     * tells somebody what a second press would do, which the door's own
     * label cannot. The colour and the motion still come from the door,
     * so the words can differ from the state without contradicting it.
     *
     * [pressable] is separate from everything else on purpose. "Opening
     * and you may stop it" and "opening and you may not" are the same
     * door and must look like the same door in every respect but that
     * one - and that one is not a colour, it is whether the control
     * answers. Travel breathes rather than blinks: most of what a door
     * does is an ordinary wait, and if waiting looked like being stopped
     * the signal that matters would stop meaning anything.
     */
    fun showing(
        door: DoorStatus,
        caption: String? = door.label,
        pressable: Boolean = door.canPress
    ): Appearance {
        return Appearance(
            colour = colourOf(door),
            motion = if (door.moving) Motion.BREATHING else Motion.STEADY,
            caption = caption,
            pressable = pressable
        )
    }

    /**
     * Deliberately not actionable, and saying so.
     *
     * Greyed, not merely ignoring you. Never let somebody do a thing
     * they are not allowed to do: a control that swallows a press reads
     * as broken, and the cure for a broken button is pressing harder.
     * That applies to all three reasons a door declines - our own guard
     * while it lifts off the floor, a pause the controller is enforcing,
     * and a controller we cannot reach - which is why they are one shape
     * and not three.
     *
     * [caption] is what makes grey legible. Grey with nothing beside it
     * is indistinguishable from broken, and it sat like that for two and
     * a half seconds because the guard had no way to say "Opening...".
     * Pass the door's own words wherever they exist.
     *
     * [pressable] is true in exactly one case: out of touch. Pressing IS
     * the retry there - nothing polls - so a control left dead would be
     * a garage that could not be reopened from the car.
     *
     * [working] is whether something is HAPPENING behind the grey, and
     * it is a separate fact from both of the others. Grey says "you may
     * not press this"; the breath says "and that is because this app is
     * busy", which is a different sentence from "this app is dead". The
     * guard had neither - a still grey tile under the words "Opening..."
     * was the screen contradicting its own status line, and the one
     * reading somebody takes from a button that has gone still is that
     * it broke when they pressed it.
     *
     * It does NOT make grey into orange, and that distinction is the
     * whole reason this is a motion and not a colour. Breathing orange
     * and unpressable was proposed once and rejected: it is visually
     * identical to a control that can be stopped, which is exactly the
     * "swallows a press" failure above wearing a nicer coat. The COLOUR
     * carries whether it answers, the MOTION carries whether anything is
     * going on, and neither can say the other's thing.
     *
     * False for the cases where the grey means we have stopped: a press
     * that failed, a controller out of touch. Motion over a control this
     * app is no longer working on is the screen claiming activity that
     * is not happening - see Appearance.stilled.
     */
    fun unavailable(
        caption: String?,
        pressable: Boolean = false,
        working: Boolean = false
    ): Appearance {
        return Appearance(
            colour = R.color.polestar_disabled,
            motion = if (working) Motion.BREATHING else Motion.STEADY,
            caption = caption,
            pressable = pressable
        )
    }

    /**
     * Sent, and not yet answered.
     *
     * Deliberately the colour of what the press WANTS, not a prediction
     * that it will get it. Ask a shut door to open and it breathes
     * orange because orange is what an open door looks like here; if the
     * door turns out to be open already, the yellow a moment later is
     * the contrast doing its job.
     *
     * No caption, and that is not an oversight: the words belong to the
     * bridge, and until it answers there are none. Inventing "Opening..."
     * here would be a second author for a string the controller already
     * owns, and the two would drift. It lasts one round trip.
     */
    fun asking(intent: String?): Appearance {
        return Appearance(
            colour = intentColour(intent),
            motion = Motion.BREATHING,
            caption = null,
            pressable = false
        )
    }

    /**
     * The door was not what the press assumed.
     *
     * Hard blink: it has to be caught by somebody who has already looked
     * away - they pressed out of habit and are reaching for the door
     * handle - so it is the loudest thing a tile can do.
     */
    fun alarm(because: String): Appearance {
        return Appearance(
            colour = R.color.polestar_warning,
            motion = Motion.BLINKING,
            caption = because,
            pressable = false
        )
    }

    /**
     * A press that failed outright.
     *
     * Red because the press definitively did not happen, and that is
     * worth the loudest thing available. It does NOT stay red: red is a
     * claim about the door, and after a failed press we still know
     * nothing about the door - so this is announced, and then the
     * control settles to grey.
     */
    fun trouble(reason: String): Appearance {
        return Appearance(
            colour = R.color.polestar_fault,
            motion = Motion.STEADY,
            caption = reason,
            pressable = false
        )
    }

    /**
     * A door nobody has asked about, drawn as the assumption says.
     *
     * Looking closed rather than looking broken: an unread door is not a
     * faulty one. Nothing about safety rests on it - the press declares
     * "open" whatever is drawn, and the controller checks that against
     * the door it reads itself.
     */
    fun assumedShut(): Appearance {
        return Appearance(
            colour = R.color.polestar_icon,
            motion = Motion.STEADY,
            caption = null,
            pressable = true
        )
    }

    private fun colourOf(door: DoorStatus): Int {
        if (door.closeFailed) {
            // RED is for a fault the door is REPORTING about itself. A
            // close that was asked for and did not happen is exactly
            // that: something is wrong with the door, and it knows.
            return R.color.polestar_fault
        }
        if (!door.online) {
            // GREY, not red. Being unable to reach something is not a
            // fault it reported - it is us knowing nothing. Red here
            // would claim knowledge we do not have, and would collide
            // with the genuine fault above.
            return R.color.polestar_disabled
        }
        if (door.position == DoorStatus.POSITION_STOPPED) {
            // Not a fault - the opener did as it was told. But the door
            // is at head height and the car's roof is in play.
            return R.color.polestar_warning
        }
        if (door.moving) {
            // The colour it is heading TOWARD - or yellow when neither
            // open nor closed was promised.
            return when {
                door.isOpening -> R.color.polestar_accent
                door.isClosing -> R.color.polestar_icon
                else -> R.color.polestar_warning
            }
        }
        return if (door.isClosed) R.color.polestar_icon else R.color.polestar_accent
    }

    private fun intentColour(intent: String?): Int {
        return when (intent) {
            DoorStatus.ACTION_OPEN -> R.color.polestar_accent
            DoorStatus.ACTION_CLOSE -> R.color.polestar_icon
            DoorStatus.ACTION_STOP -> R.color.polestar_warning
            // No direction promised - say so from the first frame rather
            // than borrowing closed's white.
            else -> R.color.polestar_warning
        }
    }
}
