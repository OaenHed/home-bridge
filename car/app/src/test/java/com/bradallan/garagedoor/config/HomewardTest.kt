package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.MainDispatcherRule
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Control
import com.bradallan.garagedoor.press.Motion
import com.bradallan.garagedoor.press.ObservedCanvas
import com.bradallan.garagedoor.press.Press
import com.bradallan.garagedoor.press.Stage
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * Arriving home, and the two things that must not be announced as one.
 *
 * A fix wobbling across the line while the car sits on the driveway is
 * geometrically an arrival and obviously is not one. The thing that
 * tells them apart - without asking for another permission - is whether
 * the bridge was already answering, which is the whole reason the fence
 * has to be bigger than the house wifi. See docs/GEOFENCE.md.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class HomewardTest {

    @get:Rule
    val dispatcher = MainDispatcherRule()

    private val home = Place(43.9000, -79.0000)

    /** Far enough out that no accuracy under 100m straddles the line. */
    private val street = Place(43.9000 + 0.0040, -79.0000)

    private val resting = Appearance(colour = 1, motion = Motion.STEADY)

    /** Counts how often the LAN was asked, which is a rule in itself. */
    private class Asked(private val answer: Boolean) {
        var times = 0
        suspend fun probe(): Boolean {
            times++
            return answer
        }
    }

    private class Resting(private val canvas: Canvas, private val look: Appearance) : Press {
        var noticed = 0

        override suspend fun interrupt(): Press {
            canvas.show(look)
            return this
        }

        override suspend fun arrived(): Press {
            noticed++
            return this
        }
    }

    /**
     * The stage these tests assert against.
     *
     * One per test, held here rather than hidden inside the helper,
     * because "who has the big surface" is now the thing most of these
     * are about - and it is section state, not something a control
     * owns. See Stage.
     */
    private val stage = Stage()

    private fun control(canvas: ObservedCanvas, press: Press) = Control(
        id = GARAGE,
        name = "Garage",
        glyph = 0,
        canvas = canvas,
        theStage = stage,
        startup = press
    )

    /** Whether the garage currently holds the surface. */
    private fun offered(): Boolean = stage.claim.value?.who == GARAGE

    private fun watching(
        arrival: Arrival = Announce(WELCOME, HOLD),
        radius: Int = 75
    ): Triple<Homeward, ObservedCanvas, Resting> {
        val canvas = ObservedCanvas(resting)
        val press = Resting(canvas, resting)
        val homeward = Homeward(control(canvas, press), Fence(home, radius), arrival)
        return Triple(homeward, canvas, press)
    }

    @Test
    fun `arriving says so on the status line`() = runTest {
        val (homeward, canvas, _) = watching()
        val lan = Asked(answer = false)

        homeward.sees(street, 5f, lan::probe)
        val run = launch { homeward.sees(home, 5f, lan::probe) }
        runCurrent()

        assertEquals(WELCOME, canvas.appearance.value.caption)

        advanceUntilIdle()
        run.join()
    }

    @Test
    fun `the announcement disturbs nothing else`() = runTest {
        // Something happened NEAR the door. The door is exactly as it
        // was, and a caption that also moved the colour would be saying
        // so twice, once wrongly.
        val (homeward, canvas, _) = watching()
        val lan = Asked(answer = false)

        homeward.sees(street, 5f, lan::probe)
        val run = launch { homeward.sees(home, 5f, lan::probe) }
        runCurrent()

        val said = canvas.appearance.value
        assertEquals(resting.colour, said.colour)
        assertEquals(resting.motion, said.motion)
        assertTrue(said.pressable)

        advanceUntilIdle()
        run.join()
    }

    @Test
    fun `an arrival takes the surface`() = runTest {
        // The whole point of noticing. A caption under nine identical
        // squares is a notification nobody acts on from a driver's
        // seat; this is what makes the door one press away when you
        // look up.
        val (homeward, canvas, _) = watching()
        val lan = Asked(answer = false)

        homeward.sees(street, 5f, lan::probe)
        val run = launch { homeward.sees(home, 5f, lan::probe) }
        runCurrent()

        assertTrue(offered())

        advanceUntilIdle()
        run.join()
    }

    @Test
    fun `an offer nobody acts on takes itself down`() = runTest {
        // It used to be put up and left up. `offering` stayed set for
        // the life of the control and the VIEW kept a private timer
        // deciding whether to honour it - one fact, two owners.
        val (homeward, canvas, _) = watching()
        val lan = Asked(answer = false)

        homeward.sees(street, 5f, lan::probe)
        val run = launch { homeward.sees(home, 5f, lan::probe) }
        runCurrent()
        assertTrue("up first", offered())

        advanceTimeBy(HOLD + 1)
        runCurrent()
        run.join()

        assertFalse("and down again, by itself", offered())
        assertNull(
            "the greeting goes with it - nobody greets you once you are indoors",
            canvas.appearance.value.caption
        )
        assertEquals("but the door is exactly as it was", resting.colour, canvas.appearance.value.colour)
    }

    @Test
    fun `an arrival nobody acted on does not silence the next one`() = runTest {
        // THE regression. The view armed its timer on LaunchedEffect of
        // id + caption; the canvas never stopped offering, so a second
        // arrival built an IDENTICAL key, the effect never re-ran, and
        // the offer was silently skipped. Ignore one arrival and the
        // following one did not appear - found by driving the emulator
        // home twice on 2026-12-15.
        val (homeward, canvas, _) = watching()
        val lan = Asked(answer = false)

        // Arrive, ignore it, let it lapse.
        homeward.sees(street, 5f, lan::probe)
        val first = launch { homeward.sees(home, 5f, lan::probe) }
        advanceTimeBy(HOLD + 1)
        runCurrent()
        first.join()
        assertFalse(offered())

        // Go out and come home again.
        homeward.sees(street, 5f, lan::probe)
        val second = launch { homeward.sees(home, 5f, lan::probe) }
        runCurrent()

        assertTrue("the second arrival offers too", offered())
        assertEquals(WELCOME, canvas.appearance.value.caption)

        advanceUntilIdle()
        second.join()
    }

    @Test
    fun `pressing the offer does not take the surface away`() = runTest {
        // The offer stands for its 45 seconds. Nothing in that says
        // anything about ending early, and in particular a press is not
        // a reason: the press is what the offer is FOR.
        //
        // It used to collapse instantly, and not by anybody's decision.
        // `offering` was a field on Appearance defaulting to false, so
        // every routine that drew a status look revoked the surface
        // without knowing the field existed - the glyph shrank
        // mid-press and the rest of the routine played out in a
        // one-ninth tile it had never been given.
        //
        // This is the guarantee a doorbell needs too: holding the
        // screen for the length of a call cannot be at the mercy of
        // whatever else happens to redraw.
        val canvas = ObservedCanvas(resting)
        val press = Resting(canvas, resting)
        val control = control(canvas, press)
        val homeward = Homeward(control, Fence(home, 75), Announce(WELCOME, HOLD))
        val lan = Asked(answer = false)

        homeward.sees(street, 5f, lan::probe)
        val run = launch { homeward.sees(home, 5f, lan::probe) }
        runCurrent()
        assertTrue("offered", offered())

        // Press it, and let the routine draw whatever it likes.
        control.press()
        runCurrent()

        assertTrue(
            "still ours - a press is not a reason to hand the space back",
            offered()
        )

        // And it still ends on its own clock, not a moment sooner.
        advanceTimeBy(HOLD + 1)
        runCurrent()
        run.join()
        assertFalse("the clock, and only the clock", offered())
    }

    @Test
    fun `a routine drawing over the offer leaves its words alone`() = runTest {
        // The other half: withdraw() must not tidy up after a routine
        // that is still running. A press replaces "Welcome home" with
        // its own caption, and clearing that at the 45s mark would wipe
        // a live status line.
        val canvas = ObservedCanvas(resting)
        val press = Resting(canvas, resting.saying("Opening..."))
        val control = control(canvas, press)
        val homeward = Homeward(control, Fence(home, 75), Announce(WELCOME, HOLD))
        val lan = Asked(answer = false)

        homeward.sees(street, 5f, lan::probe)
        val run = launch { homeward.sees(home, 5f, lan::probe) }
        runCurrent()

        control.press()
        runCurrent()
        assertEquals("Opening...", canvas.appearance.value.caption)

        advanceTimeBy(HOLD + 1)
        runCurrent()
        run.join()

        assertEquals(
            "the routine's words survive the offer expiring",
            "Opening...",
            canvas.appearance.value.caption
        )
    }

    @Test
    fun `nothing is offered until something arrives`() = runTest {
        val (homeward, canvas, _) = watching()
        val lan = Asked(answer = true)

        homeward.sees(street, 5f, lan::probe)
        homeward.sees(home, 5f, lan::probe)

        assertFalse("vetoed - no offer", offered())
    }

    @Test
    fun `a bridge that already answers vetoes the arrival`() = runTest {
        val (homeward, canvas, _) = watching()
        val lan = Asked(answer = true)

        homeward.sees(street, 5f, lan::probe)
        homeward.sees(home, 5f, lan::probe)

        assertNull("already home - nothing arrived", canvas.appearance.value.caption)
    }

    @Test
    fun `the first fix is never an arrival`() = runTest {
        // Opening the app at home would otherwise welcome somebody who
        // had been there all day.
        val (homeward, canvas, _) = watching()
        val lan = Asked(answer = false)

        homeward.sees(home, 5f, lan::probe)

        assertNull(canvas.appearance.value.caption)
        assertEquals("the geometry said nothing, so nothing was probed", 0, lan.times)
    }

    @Test
    fun `a fix too vague to place says nothing`() = runTest {
        val (homeward, canvas, _) = watching()
        val lan = Asked(answer = false)

        homeward.sees(street, 5f, lan::probe)
        // 300m of error against a 75m fence. Straddling, and the honest
        // answer to a reading that does not know where it is.
        homeward.sees(home, 300f, lan::probe)

        assertNull(canvas.appearance.value.caption)
        assertEquals(0, lan.times)
    }

    @Test
    fun `sitting at home announces once, not once a fix`() = runTest {
        val (homeward, canvas, _) = watching()
        val lan = Asked(answer = false)

        homeward.sees(street, 5f, lan::probe)
        homeward.sees(home, 5f, lan::probe)
        homeward.sees(home, 5f, lan::probe)
        homeward.sees(home, 4f, lan::probe)

        assertEquals("one crossing, one probe", 1, lan.times)
    }

    @Test
    fun `leaving is not announced`() = runTest {
        val (homeward, canvas, _) = watching()
        val lan = Asked(answer = false)

        homeward.sees(home, 5f, lan::probe)
        homeward.sees(street, 5f, lan::probe)

        assertNull(canvas.appearance.value.caption)
        assertEquals("leaving asks nobody anything", 0, lan.times)
    }

    @Test
    fun `going out and coming back is a second arrival`() = runTest {
        val (homeward, canvas, _) = watching()
        val lan = Asked(answer = false)

        homeward.sees(home, 5f, lan::probe)
        homeward.sees(street, 5f, lan::probe)
        val run = launch { homeward.sees(home, 5f, lan::probe) }
        runCurrent()

        assertEquals(WELCOME, canvas.appearance.value.caption)

        advanceUntilIdle()
        run.join()
    }

    @Test
    fun `an event reaches whoever speaks for the control`() = runTest {
        val (homeward, canvas, press) = watching(arrival = Event())
        val lan = Asked(answer = false)

        homeward.sees(street, 5f, lan::probe)
        homeward.sees(home, 5f, lan::probe)

        assertEquals(1, press.noticed)
        assertNull("an event says nothing of its own", canvas.appearance.value.caption)
    }

    @Test
    fun `an event landing during a press is dropped`() = runTest {
        // A routine mid-flight knows more about the door than a fence
        // does, and the object that would answer during a press is the
        // state the press STARTED from. A fence will say so again on
        // the next fix; twelve-second-old news is worse than none.
        val canvas = ObservedCanvas(resting)
        val held = CompletableDeferred<Unit>()
        val press = object : Press {
            var noticed = 0
            override suspend fun interrupt(): Press {
                held.await()
                return this
            }

            override suspend fun arrived(): Press {
                noticed++
                return this
            }
        }
        val control = control(canvas, press)
        val homeward = Homeward(control, Fence(home, 75), Event())
        val lan = Asked(answer = false)

        launch { control.press() }
        advanceUntilIdle()

        homeward.sees(street, 5f, lan::probe)
        homeward.sees(home, 5f, lan::probe)
        assertEquals("dropped while the press runs", 0, press.noticed)

        held.complete(Unit)
        advanceUntilIdle()
    }

    @Test
    fun `a watch can be told to forget which side it was on`() = runTest {
        // The fence was edited underneath it. Its old opinion about
        // which side we were on belongs to the old geometry.
        val (homeward, canvas, _) = watching()
        val lan = Asked(answer = false)

        homeward.sees(street, 5f, lan::probe)
        homeward.forget()
        homeward.sees(home, 5f, lan::probe)

        assertNull("first word on the new fence, not a crossing", canvas.appearance.value.caption)
        assertEquals(0, lan.times)
    }

    private companion object {
        const val WELCOME = "Welcome home"
        const val GARAGE = "garage"

        /**
         * How long an offer stands here.
         *
         * It matters now in a way it did not: an offer is a ROUTINE
         * with a duration, which puts it up, sits out its welcome and
         * takes it down. A test that wants to see one standing has to
         * look while it runs - launch the fix, runCurrent, assert -
         * exactly as PulsingTest looks at a press mid-flight.
         */
        const val HOLD = 45_000L
    }
}
