package com.bradallan.garagedoor.config

import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * How long an arrival stands, and the two ends it is held between.
 *
 * The bounds are not symmetrical and neither are their reasons. Too
 * short is a notification rather than an offer - four seconds was the
 * first attempt and the owner missed it while looking straight at the
 * screen it appeared on. Too long is furniture, and worse than
 * furniture: the grid is hidden while an offer stands, so an offer
 * nobody wanted takes the other eight devices with it.
 */
class OfferDurationTest {

    private fun section(store: Preferences = Remembering()) =
        SectionConfig(store, defaultTitle = "Home", heading = "General")

    private fun storeSaying(seconds: String): Remembering {
        val store = Remembering()
        store.putText("section.offerSeconds", seconds)
        return store
    }

    @Test
    fun `the default is the measured figure`() {
        assertEquals(45_000L, section().offerMillis)
    }

    @Test
    fun `the owner's figure is used`() {
        assertEquals(90_000L, section(storeSaying("90")).offerMillis)
    }

    @Test
    fun `a figure too short to act on is refused`() {
        // Not clamped to the minimum - returned to the default. Somebody
        // who typed 2 was not asking for 10, they were part way through
        // typing something or testing a hunch.
        assertEquals(45_000L, section(storeSaying("2")).offerMillis)
    }

    @Test
    fun `a figure long enough to be furniture is refused`() {
        assertEquals(45_000L, section(storeSaying("3600")).offerMillis)
    }

    @Test
    fun `nonsense does not become zero`() {
        // Zero would mean the offer never draws at all, which is the
        // feature silently switching itself off.
        assertEquals(45_000L, section(storeSaying("soon")).offerMillis)
    }

    @Test
    fun `an emptied box reads as the default`() {
        // Blank means absent - see SettingsStore.text - so clearing the
        // field is how somebody asks for whatever it came with.
        assertEquals(45_000L, section(storeSaying("   ")).offerMillis)
    }

    @Test
    fun `the ends of the range are allowed`() {
        assertEquals(10_000L, section(storeSaying("10")).offerMillis)
        assertEquals(300_000L, section(storeSaying("300")).offerMillis)
    }
}
