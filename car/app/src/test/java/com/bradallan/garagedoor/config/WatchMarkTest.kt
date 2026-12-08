package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.KnownDevice
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * What a device wears, and who decides it.
 *
 * The globe went on in the tile first, which meant the home screen knew
 * which device greets you on arrival and the settings screen did not -
 * one fact with two places answering it, and only one of them told. The
 * device answers it now, so anything that draws a device gets the mark
 * for free and the two cannot drift.
 */
class WatchMarkTest {

    private val known = KnownDevice(
        id = "garage", name = "Garage", kind = "lock", groupLabel = "Locks"
    )

    private fun lock(store: Preferences, watched: WatchedDevice) = DoorLockConfig(
        known,
        store,
        listOf(IconChoice("padlock", R.drawable.ic_lock_outline, R.string.icon_lock_padlock)),
        watched,
        "padlock",
        0
    )

    private fun storeWith(vararg pairs: Pair<String, String>): Remembering {
        val store = Remembering()
        pairs.forEach { (key, value) -> store.putText(key, value) }
        return store
    }

    @Test
    fun `a device wearing nothing says so`() {
        val store = Remembering()

        assertNull(lock(store, WatchedDevice(store)).badge)
    }

    @Test
    fun `the device that greets you wears the globe`() {
        val store = storeWith("home.watching" to "garage")
        store.putFlag("garage.enabled", true)

        assertEquals(R.drawable.ic_watching, lock(store, WatchedDevice(store)).badge)
    }

    @Test
    fun `a switched-off device wears nothing, and keeps its title`() {
        // A device that takes no slot and answers no press cannot greet
        // anybody either - but nothing about its fence is forgotten, so
        // switching it back on restores the greeting with nothing to
        // set up again.
        val store = storeWith(
            "home.watching" to "garage",
            "garage.geofence.centre" to Place(43.9, -79.0).stored(),
            "garage.geofence.distance" to "120"
        )
        store.putFlag("garage.enabled", false)
        val device = lock(store, WatchedDevice(store))

        assertNull("switched off, so not greeting", device.badge)
        assertTrue("but still holds the title", device.geofence.isEnabled)
        assertEquals("and keeps its radius", 120, device.geofence.radiusMetres)
        assertEquals("and its centre", Place(43.9, -79.0), device.geofence.centre)
    }

    @Test
    fun `a section wears nothing at all`() {
        // Not a device, has no fence, and the settings screen asks it
        // the same question it asks everything else.
        val section = SectionConfig(Remembering(), defaultTitle = "Home", heading = "General")

        assertNull(section.badge)
    }
}
