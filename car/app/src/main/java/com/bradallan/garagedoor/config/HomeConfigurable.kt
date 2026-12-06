package com.bradallan.garagedoor.config

/**
 * What every button in the Home section can be configured with.
 *
 * Four things, and every device has all four whether or not it cares:
 *
 *   name       what it is called, and the word a toast opens with -
 *              "Garage - Closed". The BRIDGE owns it: it is a label, it
 *              is editable on the admin page, and nothing is keyed off
 *              it. A client that stored its own would be a second name
 *              for one door with nothing obliging the two to agree
 *   enabled    whether it takes a slot and answers a press
 *   position   which slot, counted from the top left
 *   geofence   where it is, how near you must be, and what the device
 *              does about arriving. Set by standing somewhere; watched
 *              only while the app is open, and only in a build that
 *              declares the location permission - see Homecoming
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
