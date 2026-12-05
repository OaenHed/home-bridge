package com.bradallan.garagedoor.net

import com.bradallan.garagedoor.ui.Press

/**
 * What the app needs from the garage bridge.
 *
 * The view model depends on this rather than on [BridgeClient] so the
 * dependency is both visible in the constructor and substitutable in a test.
 * Without it the only way to exercise the view model is through a real
 * socket, which is how the stale-error bug survived to be found by hand on
 * an emulator.
 */
interface GarageBridge {
    /**
     * [deviceId] is the bridge's id for the door, not its name.
     *
     * Carried on every call because one bridge answers for several
     * doors now. It is the id and never the label: a door renamed on
     * the admin page is the same door, and a client keyed on what it
     * was called would lose it the moment somebody tidied the name.
     */
    suspend fun readDoor(deviceId: String): BridgeResult

    /**
     * One pulse, exactly like the wall button. There is still no open and
     * no close: every activation is the same pulse and the opener alone
     * decides what it means.
     *
     * [intent] is what the press is FOR - "open", for a garage button -
     * and is not a command. Deliberately not the action on screen: the
     * hazard is somebody working under a raised door while a driver
     * presses the button out of habit on the way up the drive, and in that
     * moment the screen is correct, so the screen is not what can be
     * checked.
     *
     * Null means "do not check", which is correct for anything with no
     * habit to be caught out by.
     *
     * Note what is NOT sent: this app's idea of where the door is. State
     * flows one way - the bridge reads the sensor and tells us. Telling it
     * back could never catch anything the intent does not, and could only
     * interrupt presses that were right.
     *
     * [holdSeconds] is how long NOTHING should be allowed to act if this
     * press turns out to be interrupted - the beat that lets somebody who
     * cannot see the door notice it did something unexpected.
     *
     * It is sent rather than configured on the bridge because it is this
     * surface's number: the glyph flashes for exactly this long, so the
     * flash and the lock are one value instead of two that have to agree.
     * A surface with a different way of saying "wait" may reasonably want
     * a different length, and nothing physical governs it.
     *
     * Zero means no pause at all. The bridge supplies no minimum of its
     * own - a client that wants the door locked for everyone says so.
     */
    suspend fun press(deviceId: String, press: Press?): BridgeResult
}
