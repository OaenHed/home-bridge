package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.MainDispatcherRule
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Control
import com.bradallan.garagedoor.press.Motion
import com.bradallan.garagedoor.press.ObservedCanvas
import com.bradallan.garagedoor.press.Press
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceUntilIdle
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

    private fun control(canvas: ObservedCanvas, press: Press) = Control(
        id = "garage",
        name = "Garage",
        glyph = 0,
        canvas = canvas,
        startup = press
    )

    private fun watching(
        arrival: Arrival = Announce(WELCOME),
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
        homeward.sees(home, 5f, lan::probe)

        assertEquals(WELCOME, canvas.appearance.value.caption)
    }

    @Test
    fun `the announcement disturbs nothing else`() = runTest {
        // Something happened NEAR the door. The door is exactly as it
        // was, and a caption that also moved the colour would be saying
        // so twice, once wrongly.
        val (homeward, canvas, _) = watching()
        val lan = Asked(answer = false)

        homeward.sees(street, 5f, lan::probe)
        homeward.sees(home, 5f, lan::probe)

        val said = canvas.appearance.value
        assertEquals(resting.colour, said.colour)
        assertEquals(resting.motion, said.motion)
        assertTrue(said.pressable)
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
        homeward.sees(home, 5f, lan::probe)

        assertTrue(canvas.appearance.value.offering)
    }

    @Test
    fun `nothing is offered until something arrives`() = runTest {
        val (homeward, canvas, _) = watching()
        val lan = Asked(answer = true)

        homeward.sees(street, 5f, lan::probe)
        homeward.sees(home, 5f, lan::probe)

        assertFalse("vetoed - no offer", canvas.appearance.value.offering)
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
        homeward.sees(home, 5f, lan::probe)

        assertEquals(WELCOME, canvas.appearance.value.caption)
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
    }
}
