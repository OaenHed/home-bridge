package com.bradallan.garagedoor.ui

import com.bradallan.garagedoor.net.Interruption

/**
 * A button whose real-world counterpart can turn out not to be ready.
 *
 * The case this exists for is a garage door standing open with somebody
 * working under it, and a driver pressing the button out of habit on the
 * way up the drive. The press is not mistaken about the door - the screen
 * may be entirely correct - it is mistaken about what it is FOR. So a press
 * declares its purpose, the bridge checks the device is in a state that
 * purpose makes sense for, and a press that would do something else is held
 * back rather than performed.
 *
 * Every device implements this. For most the honest implementation is
 * nothing at all - a lamp that is already on has no dangerous reading of
 * "turn it on" - and HomeDeviceBase provides exactly that, so a device opts
 * in by overriding rather than by remembering to.
 */
interface HomeInterruptible {

    /**
     * What a press is for, in the bridge's vocabulary, or null to skip the
     * check entirely.
     *
     * Deliberately NOT the action currently on screen. For a garage button
     * it is always "open", because arriving home and pressing it is a
     * request to open the garage whatever the door happens to be doing.
     *
     * This is the ONLY thing a device tells the bridge about itself. It
     * does not report where it thinks its counterpart is: state flows the
     * other way, and a device's belief could never catch a press the
     * intent does not - only interrupt one that was right.
     */
    val intent: String?

    /** Set while a press is being held back. Null the rest of the time. */
    val interruption: Interruption?

    /** True during the hold: the button is inert and the glyph pulses. */
    val isInterrupted: Boolean

    /**
     * How long everything should stop for if this device's press is held
     * back, in seconds.
     *
     * The device's own number, because it is the thing that flashes for
     * exactly that long. Sent to the bridge with every press so that the
     * flash and the lock are one value - and so that the lock applies to
     * every other surface too, which a timer running in one view model
     * could never do.
     */
    val holdSeconds: Double

    /**
     * How long this device should be left alone if a press starts it
     * moving from rest, in seconds.
     *
     * Zero for anything with no mechanical reason to want it. A garage
     * door has one: reversing it in the first moments off the floor
     * beats it into the concrete, because the opener's slow-down ramp
     * has no room to work in.
     */
    val openGuardSeconds: Double

    /** Everything above, as the one value a press actually sends. */
    fun press(): Press
}
