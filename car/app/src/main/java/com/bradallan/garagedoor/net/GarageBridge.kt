package com.bradallan.garagedoor.net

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
    suspend fun readDoor(): BridgeResult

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
     */
    suspend fun press(intent: String? = null): BridgeResult
}
