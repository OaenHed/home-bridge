package com.bradallan.garagedoor.ui

/**
 * Whether the car is moving.
 *
 * The Polestar greys a control out while driving, and that is a state the
 * section has to be able to express even though nothing in it needs the
 * restriction today. A device declares whether it wants to be withheld
 * (HomeDevice.requiresParked); this says whether the condition for
 * withholding currently holds. Neither one decides alone.
 *
 * It is an interface because the answer comes from somewhere different on
 * every surface: a phone is never driving, the car asks its own restriction
 * manager, and a preview wants to be told.
 */
interface VehicleState {
    val isDriving: Boolean
}

/**
 * Never driving.
 *
 * Correct on a phone, and correct in the car's own app while it sits in the
 * app grid - the restriction that matters there is enforced by the platform
 * against the whole activity, not by us.
 */
class ParkedVehicle : VehicleState {
    override val isDriving: Boolean = false
}

/** For the preview harness and tests: driving, on demand. */
class FixedVehicleState(override val isDriving: Boolean) : VehicleState
