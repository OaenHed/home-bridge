package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.garage.Assuming
import com.bradallan.garagedoor.garage.OpenerController
import com.bradallan.garagedoor.garage.DoorLook
import com.bradallan.garagedoor.garage.Looking
import com.bradallan.garagedoor.garage.Pulses
import com.bradallan.garagedoor.garage.SinglePress
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Press
import com.bradallan.garagedoor.R
// Aliased: the new press.Press is the state object, this is the
// request value sent with one. The old name goes when the old
// path does - see garage.Pulse, which already describes it better.

/**
 * The garage door's configuration.
 *
 * Most of the opener's tuning - travel time, close grace - deliberately
 * lives on the bridge, where the state machine that uses it lives, because
 * duplicating it here would create two sources of truth for one fact.
 *
 * What belongs here instead is what this BUTTON believes, which is a
 * different thing from what the door is.
 */
class GarageDoorConfig(
    store: SettingsStore,
    defaultName: String,
    /**
     * What this door is reached through.
     *
     * Handed in rather than built here, because the address and token
     * belong to the section and this class has no business knowing
     * there is a Raspberry Pi involved at all.
     */
    private val opener: OpenerController
) : DeviceConfig(ID, store, defaultName, DEFAULT_POSITION) {

    /**
     * Whether a freshly started app draws the door shut without asking.
     *
     * On by default. What it buys is silence: the app makes no network
     * call at all until somebody presses something, which matters when
     * the thing at the other end is an MSG100 on a weak signal.
     *
     * What it does NOT buy is safety, and it is worth being exact about
     * that because an earlier version of this comment claimed otherwise.
     * A press declares "open" whatever is on screen, and the bridge
     * checks that against the door it reads itself - so a door standing
     * open is caught whether or not this is on. The setting only decides
     * whether the tile shows a guess or shows nothing until asked.
     *
     * Turn it off and the app reads once at startup, which is more honest
     * on screen at the cost of a call nobody asked for.
     */
    private val assumeClosed = ToggleSetting(
        key("assumeClosed"),
        R.string.setting_assume_closed,
        store,
        fallback = true
    )

    val assumesClosedOnStart: Boolean
        get() = assumeClosed.value

    override val glyph: Int = R.drawable.ic_garage_outline

    override fun deviceSettings(): List<Setting> {
        return listOf(assumeClosed)
    }

    /**
     * A read if the owner asked for one, an assumption otherwise.
     *
     * Both are routines. The read used to be a LaunchedEffect with two
     * conditions in it and a retry bolted on; choosing an object here
     * instead means the screen has nothing to decide.
     */
    override fun startup(canvas: Canvas): Press {
        val look = DoorLook()
        val pulses = Pulses(assumeClosed = assumesClosedOnStart)
        return if (assumesClosedOnStart) {
            Assuming(canvas, opener, look, pulses, look.assumedShut(), FLASH_MILLIS)
        } else {
            Looking(canvas, opener, look, pulses, FLASH_MILLIS)
        }
    }

    /**
     * One press for a surface that cannot animate - a launcher tile.
     *
     * Built here because the opener, the assumption and the pause policy
     * all belong to this device. A widget asking for this gets the same
     * rules the in-app tile runs on, which is the whole reason it is not
     * allowed to assemble its own.
     */
    fun singlePress(canvas: Canvas): SinglePress {
        val look = DoorLook()
        val pulses = Pulses(assumeClosed = assumesClosedOnStart)
        // No door known: a widget deliberately does not read before it
        // presses, for the same reason nothing else does - the bridge
        // reads the sensor itself before acting. The policy falls back
        // to its assumption, which is what a cold start believes too.
        return SinglePress(canvas, opener, look, pulses, pulses.next(null))
    }


    private companion object {
        /**
         * Stable, and NOT to be tidied.
         *
         * Every setting this device owns is keyed off "garage" -
         * its name, whether it is enabled, its slot, its geofence.
         * Renaming it would not migrate those, it would orphan
         * them, and the owner's configuration would silently
         * revert to defaults. It moved here from the deleted
         * device class unchanged, for exactly that reason.
         */
        const val ID = "garage"

        /** First slot: it was here first, and it is the one in daily use. */
        const val DEFAULT_POSITION = 0

        /**
         * The beat after an interruption. Specified, not tuned, and the
         * same figure Pulses asks the controller to lock the door for -
         * so the flash and the lock cannot be two numbers that disagree.
         */
        const val FLASH_MILLIS = 3_000L
    }
}
