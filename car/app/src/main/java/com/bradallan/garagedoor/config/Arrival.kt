package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.press.Control

/**
 * What a device does about having arrived home.
 *
 * The fence is the same for every device and belongs to the base class;
 * what a crossing MEANS is the device's own business. That split is the
 * whole shape of docs/GEOFENCE.md, and this is the seam it happens on.
 *
 * Two answers are offered, and a device picks one by overriding
 * [DeviceConfig.arrival]:
 *
 *   - [Announce] says so on the status line and changes nothing. The
 *     default, and what every device currently picks.
 *   - [Event] hands the crossing to whoever speaks for the control,
 *     which decides - the hook a device uses when saying so is not
 *     enough.
 *
 * **Neither of them acts.** That is the decision the rest of the design
 * hangs off: a fence large enough to be usable covers a road driven
 * past without stopping, and the door would be opening because a DEVICE
 * arrived rather than because a person decided. An offer costs a glance
 * when it is wrong.
 *
 * It is handed the [Control] rather than built around one because a
 * Control is built FROM a device's choices - taking one as a constructor
 * argument would be a cycle, and the thing that arrives is the control
 * anyway.
 */
interface Arrival {

    /** The fence agreed, and the LAN did not contradict it. */
    suspend fun arrived(control: Control)

    /** What to call this in a trace. */
    fun describe(): String = this::class.simpleName ?: "Arrival"
}

/**
 * Says so, and that is all.
 *
 * On Android Automotive a system toast is the wrong instrument -
 * surfacing anything while driving is governed by distraction rules -
 * and the tile already owns a line that is both allowed and already on
 * screen. It reads "Garage  -  Welcome home", under the owner's own
 * name for the door, and the surface fades it by itself.
 */
class Announce(private val words: String) : Arrival {

    override suspend fun arrived(control: Control) {
        control.remark(words)
    }
}

/**
 * Hands it to the device, which decides.
 *
 * Nothing overrides [com.bradallan.garagedoor.press.Press.arrived] yet,
 * so a device choosing this today gets silence - and that is worth
 * being exact about rather than hiding. This is the named, reachable
 * hook for the device that wants one, with the arbitration already
 * settled where it has to be (see Control.notice): a crossing landing
 * during a press is dropped, and nothing a crossing reaches is allowed
 * to act.
 */
class Event : Arrival {

    override suspend fun arrived(control: Control) {
        control.notice()
    }
}
