package com.bradallan.garagedoor

import com.bradallan.garagedoor.garage.Pulses
import com.bradallan.garagedoor.ui.Press

/**
 * A press shaped like the one the app actually sends.
 *
 * Built here rather than left to defaults so a test cannot quietly ask
 * the bridge for something gentler than the car does - the pauses are
 * the part under test, and a zero slipped in by a default would pass
 * every assertion while locking nothing.
 *
 * The numbers are taken FROM [Pulses] rather than written down again.
 * They were literals once, copied from the device that built them, and a
 * copy is a second opinion waiting to disagree: change the hold to four
 * seconds and the old helper would have gone on cheerfully asserting
 * three.
 */
fun garagePress(intent: String?): Press {
    // A shut door, which is the case that asks for everything - both the
    // attention beat and the guard off the floor.
    val asked = Pulses(assumeClosed = true).next(null)!!
    return Press(
        intent = intent,
        holdSeconds = asked.holdSeconds,
        openGuardSeconds = asked.openGuardSeconds
    )
}
