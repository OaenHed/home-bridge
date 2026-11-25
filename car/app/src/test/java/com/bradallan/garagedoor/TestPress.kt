package com.bradallan.garagedoor

import com.bradallan.garagedoor.ui.Press

/**
 * A press shaped like the one GarageDoorDevice actually sends.
 *
 * Built here rather than left to defaults so a test cannot quietly ask
 * the bridge for something gentler than the car does - the pauses are
 * the part under test, and a zero slipped in by a default would pass
 * every assertion while locking nothing.
 */
fun garagePress(intent: String?): Press {
    return Press(intent = intent, holdSeconds = 3.0, openGuardSeconds = 2.0)
}
