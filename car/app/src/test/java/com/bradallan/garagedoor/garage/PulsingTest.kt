package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.MainDispatcherRule
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Motion
import com.bradallan.garagedoor.press.Press
import com.bradallan.garagedoor.press.REMARK_MILLIS
import com.bradallan.garagedoor.press.Reply
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * A whole press, as the tile would see it.
 *
 * These assert the SEQUENCE drawn, not a final value, because the thing
 * that kept breaking was the middle: a guard that leaked onto later
 * reads, a notice that outlived its window, a grey cycle at the end of
 * travel. A test that only checks where it ended up cannot see any of
 * those.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class PulsingTest {

    @get:Rule
    val dispatcher = MainDispatcherRule()

    private val FLASH = 3_000L

    private class Recorder : Canvas {
        val shown = mutableListOf<Appearance>()
        override fun show(look: Appearance) {
            shown += look
        }
    }

    /** A controller whose answers the test chooses. */
    private class Opener(
        var onPulse: Reply<Pulsed>,
        var onLook: Reply<DoorStatus>
    ) : OpenerController {
        override val name = "the test garage"
        var pulses = 0
        var looks = 0
        var lastPulse: Pulse? = null

        override suspend fun look(): Reply<DoorStatus> {
            looks++
            return onLook
        }

        override suspend fun pulse(pulse: Pulse): Reply<Pulsed> {
            pulses++
            lastPulse = pulse
            return onPulse
        }
    }

    private fun door(
        position: String,
        moving: Boolean,
        nextAction: String,
        travel: Double = 12.0
    ) = DoorStatus(
        position = position, moving = moving, nextAction = nextAction,
        direction = "up", online = true, sensorClosed = position == "closed",
        label = position.replaceFirstChar { it.uppercase() },
        actionLabel = nextAction, canPress = true, closeFailed = false,
        secondsInPosition = 0.0, travelSeconds = travel
    )

    private fun pulsing(opener: Opener, pulse: Pulse, canvas: Canvas): Press {
        return Pulsing(canvas, opener, DoorLook(), Pulses(assumeClosed = true), pulse, FLASH)
    }

    @Test
    fun `an open from shut greys for the guard before it shows travel`() = runTest {
        val canvas = Recorder()
        val opener = Opener(
            onPulse = Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))),
            onLook = Reply.Ok(door("open", false, "close"))
        )

        val run = launch { pulsing(opener, Pulses(true).next(door("closed", false, "open")), canvas).interrupt() }
        runCurrent()

        // Working, then greyed for the two seconds it asked the
        // controller to lock the door for.
        assertEquals(R.color.polestar_disabled, canvas.shown.last().colour)
        assertFalse("and unpressable while it is", canvas.shown.last().pressable)

        advanceTimeBy(2_100)
        runCurrent()
        assertEquals("then it shows the door travelling", Motion.BREATHING, canvas.shown.last().motion)

        advanceTimeBy(14_000)
        runCurrent()
        run.join()

        assertEquals("one read, at the end, never a loop", 1, opener.looks)
        assertEquals("Open", canvas.shown.last().caption)
        assertEquals(Motion.STEADY, canvas.shown.last().motion)
    }

    @Test
    fun `a stop part way asks for no guard and shows no grey`() = runTest {
        val canvas = Recorder()
        val opener = Opener(
            onPulse = Reply.Ok(Pulsed.Moved(door("stopped", false, "open"))),
            onLook = Reply.Ok(door("stopped", false, "open"))
        )

        // The door is believed to be closing, so nothing is lifting off
        // the floor and the guard does not apply.
        val pulse = Pulses(true).next(door("closing", true, "stop"))
        assertEquals(0.0, pulse.openGuardSeconds, 0.001)

        val run = launch { pulsing(opener, pulse, canvas).interrupt() }
        runCurrent()
        run.join()

        assertFalse(
            "never greyed",
            canvas.shown.any { it.colour == R.color.polestar_disabled }
        )
        assertEquals("stopped is a warning, not a fault", R.color.polestar_warning, canvas.shown.last().colour)
    }

    @Test
    fun `an interruption flashes, then offers the way forward`() = runTest {
        val canvas = Recorder()
        val open = door("open", false, "close")
        val opener = Opener(
            onPulse = Reply.Ok(
                Pulsed.Interrupted(open, "Already open", "Push again to close", 120.0)
            ),
            onLook = Reply.Ok(open)
        )

        val run = launch { pulsing(opener, Pulses(true).next(null), canvas).interrupt() }
        runCurrent()

        assertEquals("Already open", canvas.shown.last().caption)
        assertEquals(Motion.BLINKING, canvas.shown.last().motion)
        assertFalse(canvas.shown.last().pressable)

        advanceTimeBy(FLASH + 100)
        runCurrent()
        run.join()

        assertEquals("Push again to close", canvas.shown.last().caption)
        assertTrue("and it is pressable again", canvas.shown.last().pressable)
        assertEquals("nothing moved, so nothing was read", 0, opener.looks)
    }

    @Test
    fun `a held press greys for what the controller says is left`() = runTest {
        val canvas = Recorder()
        val opening = door("opening", true, "stop")
        val opener = Opener(
            // No reason given: the pause was opened by a press this
            // client never saw.
            onPulse = Reply.Ok(Pulsed.Held(opening, null, 1.4)),
            onLook = Reply.Ok(opening)
        )

        val run = launch { pulsing(opener, Pulses(true).next(null), canvas).interrupt() }
        runCurrent()
        assertEquals(R.color.polestar_disabled, canvas.shown.last().colour)

        advanceTimeBy(1_300)
        runCurrent()
        assertEquals("still held just before it expires", R.color.polestar_disabled, canvas.shown.last().colour)

        advanceTimeBy(200)
        runCurrent()
        run.join()
        assertEquals("then back to the door itself", Motion.BREATHING, canvas.shown.last().motion)
    }

    @Test
    fun `nothing answering stops drawing what we last believed`() = runTest {
        val canvas = Recorder()
        val opener = Opener(
            onPulse = Reply.Unreachable("Can't reach the garage. Press to try again"),
            onLook = Reply.Ok(door("closed", false, "open"))
        )

        val run = launch { pulsing(opener, Pulses(true).next(null), canvas).interrupt() }
        runCurrent()
        run.join()

        // Dimmed, not red: red is a device reporting a problem with
        // itself, and a controller we cannot reach is telling us nothing.
        assertEquals(R.color.polestar_disabled, canvas.shown.last().colour)
        assertEquals("Can't reach the garage. Press to try again", canvas.shown.last().caption)
        assertTrue("but still pressable - pressing is how you retry", canvas.shown.last().pressable)
    }

    @Test
    fun `the next press is decided from what we now believe`() = runTest {
        val canvas = Recorder()
        val opener = Opener(
            onPulse = Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))),
            onLook = Reply.Ok(door("open", false, "close"))
        )

        val first = pulsing(opener, Pulses(true).next(door("closed", false, "open")), canvas)
        var current: Press? = null
        val run = launch { current = first.interrupt() }
        advanceTimeBy(20_000)
        runCurrent()
        run.join()

        // Reusing this routine's own Pulse would re-declare "open"
        // forever, so a door opened once would keep asking to be opened.
        val second = launch { current!!.interrupt() }
        runCurrent()
        second.join()

        assertEquals("close", opener.lastPulse?.intent)
        assertEquals("and an open door asks for no guard", 0.0, opener.lastPulse?.openGuardSeconds ?: -1.0, 0.001)
    }

    @Test
    fun `a failure locks the control for as long as it is explaining`() = runTest {
        val canvas = Recorder()
        val opener = Opener(
            onPulse = Reply.Unreachable("Can't reach the garage. Press to try again"),
            onLook = Reply.Ok(door("closed", false, "open"))
        )

        val run = launch { pulsing(opener, Pulses(true).next(null), canvas).interrupt() }
        runCurrent()

        // A grey control that can be hammered gets hammered: a press
        // that does nothing looks like a press that was missed.
        assertFalse("locked while the reason is up", canvas.shown.last().pressable)
        assertEquals("Can't reach the garage. Press to try again", canvas.shown.last().caption)

        advanceTimeBy(REMARK_MILLIS - 100)
        runCurrent()
        assertFalse("still locked a moment before the line clears", canvas.shown.last().pressable)

        advanceTimeBy(200)
        runCurrent()
        run.join()

        // Pressable again, always. Pressing IS the retry - nothing polls
        // - so a control that stayed dead would be a garage that could
        // not be reopened from the car.
        assertTrue("pressable once the explanation has gone", canvas.shown.last().pressable)
    }
}
