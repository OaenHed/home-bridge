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
 * Nothing here knows about pressing, waiting or controllers. It turns a
 * door into an appearance and stops.
 */
class DoorLook {

    /**
     * At rest, or travelling, as the door itself reports.
     *
     * Travel breathes rather than blinks: most of what a door does is a
     * perfectly ordinary wait, and if waiting looked like being stopped
     * the signal that matters would stop meaning anything.
     */
    fun resting(door: DoorStatus): Appearance {
        return Appearance(
            colour = colourOf(door),
            motion = if (door.moving) Motion.BREATHING else Motion.STEADY,
            caption = door.label,
            pressable = door.canPress
        )
    }

    /**
     * A press is in flight, previewing what it is asking for.
     *
     * Deliberately the colour of what the press WANTS, not a prediction
     * that it will get it. Ask a shut door to open and it pulses orange
     * because orange is what an open door looks like here; if the door
     * turns out to be open already, the yellow warning a moment later is
     * the contrast doing its job.
     */
    fun working(intent: String?): Appearance {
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
    fun interrupted(because: String): Appearance {
        return Appearance(
            colour = R.color.polestar_warning,
            motion = Motion.BLINKING,
            caption = because,
            pressable = false
        )
    }

    /** What a second press would really do, offered once the flash ends. */
    fun offering(door: DoorStatus, offer: String): Appearance {
        return Appearance(
            colour = colourOf(door),
            motion = Motion.STEADY,
            caption = offer,
            pressable = true
        )
    }

    /**
     * Deliberately out of use for a moment.
     *
     * Greyed, not merely ignoring you. Never let somebody do a thing
     * they are not allowed to do: a control that swallows a press reads
     * as broken, and the cure for a broken button is pressing harder.
     */
    fun held(because: String?): Appearance {
        return Appearance(
            colour = R.color.polestar_disabled,
            motion = Motion.STEADY,
            caption = because,
            pressable = false
        )
    }

    /**
     * Out of touch.
     *
     * Dimmed rather than red: red is a device reporting a problem with
     * itself, and a controller we cannot reach is telling us nothing at
     * all. It must also stop drawing whatever we last believed - a door
     * rendered shut because the link died is the worst lie available.
     */
    fun outOfTouch(reason: String, pressable: Boolean = true): Appearance {
        return Appearance(
            colour = R.color.polestar_disabled,
            motion = Motion.STEADY,
            caption = reason,
            pressable = pressable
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
        if (!door.online || door.closeFailed) {
            return R.color.polestar_fault
        }
        if (door.position == DoorStatus.POSITION_STOPPED) {
            // Not a fault - the opener did as it was told. But the door
            // is at head height and the car's roof is in play.
            return R.color.polestar_warning
        }
        if (door.moving) {
            // The colour it is heading TOWARD, not the one it is leaving.
            return if (door.isOpening) R.color.polestar_accent else R.color.polestar_icon
        }
        return if (door.isClosed) R.color.polestar_icon else R.color.polestar_accent
    }

    private fun intentColour(intent: String?): Int {
        return when (intent) {
            DoorStatus.ACTION_OPEN -> R.color.polestar_accent
            DoorStatus.ACTION_CLOSE -> R.color.polestar_icon
            DoorStatus.ACTION_STOP -> R.color.polestar_warning
            else -> R.color.polestar_icon
        }
    }
}
