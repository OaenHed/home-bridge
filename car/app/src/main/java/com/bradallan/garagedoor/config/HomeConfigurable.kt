package com.bradallan.garagedoor.config

/**
 * What every button in the Home section can be configured with.
 *
 * Four things, and every device has all four whether or not it cares:
 *
 *   name       what the owner calls it, and the word a toast opens with -
 *              "Garage - Closed". The reason this is settable at all is
 *              that "Open" alone is ambiguous once nine things can say it
 *   enabled    whether it takes a slot and answers a press
 *   position   which slot, counted from the top left
 *   geofence   where it is and how near you must be. A skeleton; see
 *              Geofence for exactly how inert it currently is
 *
 * Anything beyond those four is the item's own business and arrives through
 * settings(), which is why this interface does not grow when a camera turns
 * up wanting a stream URL.
 *
 * Named without the I prefix because that is Kotlin's convention rather than
 * a judgement about the name; say the word and it becomes IHomeConfigurable.
 */
interface HomeConfigurable : Configurable {

    val name: String

    val isEnabled: Boolean

    /** Slot index, from zero. Lower sorts earlier. */
    val position: Int

    val geofence: Geofence

    /** Move within the grid. The only mutating call on a configurable. */
    fun moveTo(position: Int)
}
