package com.bradallan.garagedoor.press

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Test

/**
 * Who gets the big surface, and how it is given back.
 *
 * WHY IT EXISTS. Prominence used to be a field on Appearance, which
 * meant every routine decided it by accident: a fresh look defaults it
 * off, so drawing any status at all surrendered a surface somebody
 * else had granted. Pressing the arrival offer collapsed the glyph
 * mid-press, having never decided to. The owner's rule:
 *
 *   "The geofence is supposed to be active for 45 seconds. Nothing in
 *   that statement says anything about closing it for any reason other
 *   than the time expiring."
 *
 * And the one exception, named by the owner in the same breath:
 *
 *   "Something COULD override it. A press on the doorbell, for
 *   instance, which would be something else that's asking for the main
 *   stage after we had already started to dance. I'm okay with 'the
 *   last person to ask for the large screen wins' as a rule."
 *
 * So: claims displace, releases are polite, and nothing else moves it.
 */
class StageTest {

    private val stage = Stage()

    /** A welcome's worth, matching Geofence.DEFAULT_HIGHLIGHT_SECONDS. */
    private val WELCOME_DWELL = Dwell.Timed(45_000)

    @Test
    fun `nobody has it to begin with`() {
        assertNull(stage.claim.value)
    }

    @Test
    fun `the last to ask wins`() {
        // The doorbell rings while the garage is still showing its
        // welcome. The call is what somebody needs to see; the
        // greeting is already half a minute old.
        stage.claim("garage", Extent.SLOTS, WELCOME_DWELL)
        stage.claim("doorbell", Extent.SCREEN, Dwell.UntilDismissed)

        assertEquals("doorbell", stage.claim.value?.who)
        assertEquals(Extent.SCREEN, stage.claim.value?.extent)
    }

    @Test
    fun `a displaced claimant cannot release what it no longer holds`() {
        // THE case the check exists for. The garage grants itself the
        // stage for 45 seconds and releases when that is up - but a
        // doorbell took over at second 20, and the garage's timer
        // firing later must not clear a call still in progress.
        stage.claim("garage", Extent.SLOTS, WELCOME_DWELL)
        stage.claim("doorbell", Extent.SCREEN, Dwell.UntilDismissed)

        stage.release("garage")

        assertEquals(
            "the doorbell still has it - the garage released nothing",
            "doorbell",
            stage.claim.value?.who
        )
    }

    @Test
    fun `releasing what you do hold gives it back`() {
        stage.claim("garage", Extent.SLOTS, WELCOME_DWELL)
        stage.release("garage")

        assertNull(stage.claim.value)
    }

    @Test
    fun `asking for the grid is a claim like any other`() {
        // "Put the nine back" has to be sayable while another control
        // is mid-way through its own welcome, without reaching into
        // that control to cancel it. It wins the ordinary way.
        stage.claim("doorbell", Extent.SCREEN, Dwell.UntilDismissed)
        stage.claim("garage", Extent.GRID, WELCOME_DWELL)

        assertEquals("garage", stage.claim.value?.who)
        assertEquals(Extent.GRID, stage.claim.value?.extent)
    }

    @Test
    fun `two identical claims are still two claims`() {
        // THE thing `issue` exists for. Two arrivals produce otherwise
        // equal claims - same device, same extent, same 45 seconds -
        // and the view keys its countdown on them. An offer whose key
        // did not change was exactly how the previous bug worked: the
        // effect never re-ran, so the second arrival would have drawn
        // a line already at zero.
        stage.claim("garage", Extent.SLOTS, WELCOME_DWELL)
        val first = stage.claim.value

        stage.release("garage")
        stage.claim("garage", Extent.SLOTS, WELCOME_DWELL)
        val second = stage.claim.value

        assertEquals("the same device, asking for the same thing", first?.who, second?.who)
        assertNotEquals("and still a different claim", first, second)
    }

    @Test
    fun `a timed claim carries the figure the claimant will wait`() {
        // One number, used twice: the claimant counts it down and the
        // surface draws it. Two numbers would be two clocks, and the
        // line would finish at a different moment from the offer.
        stage.claim("garage", Extent.SLOTS, Dwell.Timed(45_000))

        assertEquals(Dwell.Timed(45_000), stage.claim.value?.dwell)
    }

    @Test
    fun `a dismissable claim names no time at all`() {
        // Not "zero" and not "very long" - a call has no duration
        // until it ends, and a figure here would be a promise nothing
        // can keep.
        stage.claim("doorbell", Extent.SCREEN, Dwell.UntilDismissed)

        assertEquals(Dwell.UntilDismissed, stage.claim.value?.dwell)
    }

    @Test
    fun `a claim says how much room, not how many pixels`() {
        // The extent is a request the surface interprets - see
        // HomeSurface. A claimant that measured its own space would be
        // deciding something it cannot see, and two of them would
        // disagree about what "large" means.
        stage.claim("doorbell", Extent.SCREEN, Dwell.UntilDismissed)

        assertEquals(Extent.SCREEN, stage.claim.value?.extent)
    }
}
