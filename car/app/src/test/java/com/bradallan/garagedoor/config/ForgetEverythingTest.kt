package com.bradallan.garagedoor.config

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Handing the device on.
 *
 * A car going back at the end of a lease, or a phone being sold.
 * Whoever gets it next must not be holding a credential that opens
 * somebody's garage, and must not have to be trusted not to look.
 *
 * The rule being pinned is that it clears EVERYTHING rather than a
 * list of things somebody remembered. A list goes stale the next time
 * a setting is added, and the one occasion it matters is the one
 * occasion nobody will check.
 */
class ForgetEverythingTest {

    @Test
    fun `nothing is left behind`() {
        val store = Remembering()
        store.putText("section.lanAddress", "http://192.168.1.10:8420")
        store.putText("section.token", "a-real-credential")
        store.putText("garage.name", "Garage Middle")
        store.putText("garage.geofence.centre", Place(43.9, -79.0).stored())
        store.putText("home.watching", "garage")
        store.putFlag("garage.enabled", true)

        store.clear()

        assertTrue("every key, not a list of them", store.keys.isEmpty())
    }

    @Test
    fun `what is read afterwards is what a first run reads`() {
        val store = Remembering()
        store.putText("section.token", "a-real-credential")
        store.putFlag("section.trace", true)

        store.clear()

        assertEquals("", store.text("section.token", ""))
        assertFalse(store.flag("section.trace", false))
    }

    @Test
    fun `a device set up from a cleared store knows nothing`() {
        val store = Remembering()
        store.putText("garage.geofence.centre", Place(43.9, -79.0).stored())
        store.putText("home.watching", "garage")

        store.clear()

        val geofence = Geofence("garage", store, WatchedDevice(store))
        assertFalse("not watching anybody", geofence.isEnabled)
        assertFalse("and nowhere to watch from", geofence.isSet)
    }
}
