package com.bradallan.garagedoor.config

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The settings half of a fence: what it keeps, what it refuses to keep,
 * and what it hands to a watcher.
 *
 * Note that every test seeds the store BEFORE building the Geofence. A
 * Setting reads its store once and holds the value in observable state
 * after that, which is the fix that made Enrol light up on a keystroke;
 * it also means a stored value written behind a live setting's back is
 * not seen, here or in the app.
 */
class GeofenceTest {

    private val home = Place(43.9000, -79.0000)

    /**
     * Switched ON unless a test says otherwise, so the tests that are
     * about geometry stay about geometry. The switch has tests of its
     * own below.
     */
    private fun fence(store: Preferences = Remembering(), on: Boolean = true): Geofence {
        // Seeded BEFORE the WatchedDevice is built: it reads the store
        // once and holds the answer in observable state, which is what
        // makes every switch on the screen agree about which device is
        // on. The same rule every Setting here follows.
        if (on) {
            store.putText("home.watching", "garage")
        }
        return Geofence("garage", store, WatchedDevice(store))
    }

    private fun storeWith(vararg pairs: Pair<String, String>): Remembering {
        val store = Remembering()
        pairs.forEach { (key, value) -> store.putText(key, value) }
        return store
    }

    @Test
    fun `an unset fence has nothing to watch`() {
        val geofence = fence()

        assertFalse(geofence.isSet)
        assertNull(geofence.centre)
        assertNull("nothing to watch until somebody stood somewhere", geofence.watcher())
    }

    @Test
    fun `the radius defaults to the measured figure`() {
        // Not zero and not null. A fence with a centre and no radius is
        // one somebody started setting up and could not finish.
        assertEquals(DEFAULT_METRES, fence().radiusMetres)
    }

    @Test
    fun `a radius below the floor is refused rather than honoured`() {
        // 10m clears the GPS error but sits well inside the house wifi,
        // so every arrival it declared would be eaten by the LAN veto -
        // a fence that cannot fire. See docs/GEOFENCE.md.
        val geofence = fence(storeWith("garage.geofence.distance" to "10"))

        assertEquals(DEFAULT_METRES, geofence.radiusMetres)
    }

    @Test
    fun `nonsense in the radius box does not become zero`() {
        val geofence = fence(storeWith("garage.geofence.distance" to "soon"))

        assertEquals(DEFAULT_METRES, geofence.radiusMetres)
    }

    @Test
    fun `a radius above the floor is the owner's to choose`() {
        val geofence = fence(storeWith("garage.geofence.distance" to "150"))

        assertEquals(150, geofence.radiusMetres)
    }

    @Test
    fun `a centre makes it watchable`() {
        val geofence = fence(storeWith("garage.geofence.centre" to home.stored()))

        assertTrue(geofence.isSet)
        assertEquals(home, geofence.centre)
        assertNotNull(geofence.watcher())
    }

    @Test
    fun `the watcher is given the stored radius`() {
        val geofence = fence(
            storeWith(
                "garage.geofence.centre" to home.stored(),
                "garage.geofence.distance" to "200"
            )
        )

        // Nothing exposes the radius on a Fence, so ask it the only way
        // anything else does: a point 150m out is inside a 200m fence.
        val watcher = geofence.watcher()!!
        watcher.sees(Place(home.latitude + 0.0100, home.longitude), 5f)
        assertEquals(false, watcher.inside)
        watcher.sees(Place(home.latitude + 0.0013, home.longitude), 5f)
        assertEquals(true, watcher.inside)
    }

    @Test
    fun `each watcher starts out knowing nothing`() {
        // A fence edited under a running watch must not carry its old
        // opinion about which side we were on into the new geometry.
        val geofence = fence(storeWith("garage.geofence.centre" to home.stored()))

        val first = geofence.watcher()!!
        first.sees(home, 5f)
        assertEquals(true, first.inside)

        assertNull(geofence.watcher()!!.inside)
    }

    @Test
    fun `two devices keep their fences apart`() {
        val store = storeWith("garage.geofence.centre" to home.stored())

        val watched = WatchedDevice(store)
        assertTrue(Geofence("garage", store, watched).isSet)
        assertFalse(
            "a lock is not a door",
            Geofence("frontdoor", store, watched).isSet
        )
    }

    @Test
    fun `a fence with its switch down is not watched`() {
        // The whole point of the switch: a captured centre used to be
        // the only thing that decided, which was a rule nothing on the
        // screen showed.
        val store = Remembering()
        store.putText("garage.geofence.centre", home.stored())
        val geofence = fence(store, on = false)

        assertTrue("the centre is still kept", geofence.isSet)
        assertFalse(geofence.isEnabled)
        assertNull("set up, switched off, not watched", geofence.watcher())
    }

    @Test
    fun `only one device can be watching`() {
        val store = Remembering()
        store.putText("garage.geofence.centre", home.stored())
        store.putText("frontdoor.geofence.centre", home.stored())
        store.putText("home.watching", "frontdoor")
        val watched = WatchedDevice(store)

        assertFalse(Geofence("garage", store, watched).isEnabled)
        assertTrue(Geofence("frontdoor", store, watched).isEnabled)
    }

    @Test
    fun `forgetting a centre stops the watching`() {
        val geofence = fence(storeWith("garage.geofence.centre" to home.stored()))

        geofence.settings().filterIsInstance<PlaceSetting>().single().clear()

        assertFalse(geofence.isSet)
        assertNull(geofence.watcher())
    }
}
