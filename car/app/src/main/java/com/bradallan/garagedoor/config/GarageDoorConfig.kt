package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.garage.Assuming
import com.bradallan.garagedoor.garage.OpenerController
import com.bradallan.garagedoor.garage.DoorLook
import com.bradallan.garagedoor.garage.Looking
import com.bradallan.garagedoor.garage.Pulses
import com.bradallan.garagedoor.garage.SinglePress
import com.bradallan.garagedoor.net.KnownDevice
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Press
import com.bradallan.garagedoor.R
// Aliased: the new press.Press is the state object, this is the
// request value sent with one. The old name goes when the old
// path does - see garage.Pulse, which already describes it better.

/**
 * One garage door's configuration.
 *
 * Most of the opener's tuning - travel time, close grace - deliberately
 * lives on the bridge, where the state machine that uses it lives, because
 * duplicating it here would create two sources of truth for one fact.
 * The NAME is the exception, and deliberately: it is a label, it is what
 * a toast says on every press, and a client is entitled to its own word
 * for a door. It follows the bridge until somebody types otherwise.
 *
 * What belongs here instead is what this BUTTON believes, which is a
 * different thing from what the door is.
 *
 * There is nothing singular about it any more. The bridge says how many
 * doors there are and one of these is built per door, each with its own
 * opener pointed at its own id - see GarageDoorKind, which does the
 * building, and BridgeOpener, which holds the id.
 */
class GarageDoorConfig(
    known: KnownDevice,
    store: Preferences,
    icons: List<IconChoice>,
    watched: WatchedDevice,
    defaultIcon: String,
    defaultPosition: Int,
    /**
     * What this door is reached through.
     *
     * Handed in rather than built here, because the address and token
     * belong to the section and this class has no business knowing
     * there is a Raspberry Pi involved at all. One per door: the
     * controller IS the device, so two doors are two of these.
     */
    private val opener: OpenerController
) : DeviceConfig(known, store, icons, watched, defaultIcon, defaultPosition) {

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
         * The beat after an interruption. Specified, not tuned, and the
         * same figure Pulses asks the controller to lock the door for -
         * so the flash and the lock cannot be two numbers that disagree.
         */
        const val FLASH_MILLIS = 3_000L
    }
}
