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
}
