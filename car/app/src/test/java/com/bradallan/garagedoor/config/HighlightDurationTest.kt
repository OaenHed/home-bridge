package com.bradallan.garagedoor.config

import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * How long an arrival stands, and the two ends it is held between.
 *
 * Per device, because two devices at one house are not one arrival: a
 * garage noticed at the turn onto the street and a lock noticed at the
 * doorstep want different amounts of screen time, and storing a second
 * number costs nothing.
 *
 * The bounds are not symmetrical and neither are their reasons. Too
 * short is a notification rather than an offer - four seconds was the
 * first attempt and the owner missed it while looking straight at the
 * screen it appeared on. Too long is furniture, and worse than
 * furniture: the grid is hidden while an offer stands, so an offer
 * nobody wanted takes the other eight devices with it.
 */
class HighlightDurationTest {

    private fun fence(store: Preferences = Remembering()) =
        Geofence("garage", store, WatchedDevice(store))

    private fun storeSaying(seconds: String): Remembering {
        val store = Remembering()
        store.putText("garage.geofence.highlight", seconds)
        return store
    }

    @Test
    fun `the default is the measured figure`() {
        assertEquals(45_000L, fence().highlightMillis)
    }

    @Test
    fun `the owner's figure is used`() {
        assertEquals(90_000L, fence(storeSaying("90")).highlightMillis)
    }

    @Test
    fun `a figure too short to act on is refused`() {
        // Not clamped to the minimum - returned to the default. Somebody
        // who typed 2 was not asking for 10, they were part way through
        // typing something or testing a hunch.
        assertEquals(45_000L, fence(storeSaying("2")).highlightMillis)
    }

    @Test
    fun `a figure long enough to be furniture is refused`() {
        assertEquals(45_000L, fence(storeSaying("3600")).highlightMillis)
    }

    @Test
    fun `nonsense does not become zero`() {
        // Zero would mean the offer never draws at all, which is the
        // feature silently switching itself off.
        assertEquals(45_000L, fence(storeSaying("soon")).highlightMillis)
    }

    @Test
    fun `an emptied box reads as the default`() {
        // Blank means absent - see SettingsStore.text - so clearing the
        // field is how somebody asks for whatever it came with.
        assertEquals(45_000L, fence(storeSaying("   ")).highlightMillis)
    }

    @Test
    fun `two devices keep their own durations`() {
        val store = storeSaying("20")
        store.putText("frontdoor.geofence.highlight", "120")

        val watched = WatchedDevice(store)
        assertEquals(20_000L, Geofence("garage", store, watched).highlightMillis)
        assertEquals(120_000L, Geofence("frontdoor", store, watched).highlightMillis)
    }

    @Test
    fun `the ends of the range are allowed`() {
        assertEquals(10_000L, fence(storeSaying("10")).highlightMillis)
        assertEquals(300_000L, fence(storeSaying("300")).highlightMillis)
    }
}
