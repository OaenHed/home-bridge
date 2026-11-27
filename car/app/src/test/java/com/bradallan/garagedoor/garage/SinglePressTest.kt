package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Reply
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * One press for a surface that gets one frame - the launcher tile.
 *
 * What is being checked is the CHOICE of frame, because that is the only
 * decision this class makes that [Pulsing] does not. Everything else -
 * which colour, which caption - comes from DoorLook, and is tested there
 * and through PulsingTest. If these two routines ever described one door
 * two ways, this is where it would show.
 */
class SinglePressTest {

    private class Recorder : Canvas {
        val shown = mutableListOf<Appearance>()
        override fun show(look: Appearance) {
            shown += look
        }
    }

    private class Opener(
        private val onPulse: Reply<Pulsed>,
        private val onLook: Reply<DoorStatus> = Reply.Unreachable("not asked")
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

    private fun door(position: String, moving: Boolean, nextAction: String) = DoorStatus(
        position = position, moving = moving, nextAction = nextAction,
        direction = "up", online = true, sensorClosed = position == "closed",
        label = position.replaceFirstChar { it.uppercase() },
        actionLabel = nextAction, canPress = true, closeFailed = false,
        secondsInPosition = 0.0, travelSeconds = 12.0
    )

    private fun single(opener: Opener, canvas: Canvas): SinglePress {
        val pulses = Pulses(assumeClosed = true)
        return SinglePress(canvas, opener, DoorLook(), pulses, pulses.next(null))
    }

    @Test
    fun `exactly one frame is drawn`() = runTest {
        // The constraint this class exists for. Every push to a launcher
        // costs an IPC, and the host is handed a finished picture.
        val canvas = Recorder()
        val opener = Opener(Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))))

        single(opener, canvas).interrupt()

        assertEquals(1, canvas.shown.size)
    }

    @Test
    fun `it does not read the door before pressing`() = runTest {
        // Same reason nothing else does: the bridge reads the sensor
        // itself before acting, so a read here is one more call to an
        // unreliable radio for an answer nobody uses.
        val canvas = Recorder()
        val opener = Opener(Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))))

        single(opener, canvas).interrupt()

        assertEquals(1, opener.pulses)
        assertEquals("no read, before or after", 0, opener.looks)
    }

    @Test
    fun `it asks for the same pauses the in-app tile asks for`() = runTest {
        // A widget that asked for something gentler would be the hole in
        // the pause all over again - this surface used to press straight
        // through a lockout the app was honouring.
        val canvas = Recorder()
        val opener = Opener(Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))))

        single(opener, canvas).interrupt()

        val asked = opener.lastPulse!!
        assertTrue("a hold must be requested", asked.holdSeconds > 0.0)
        assertTrue(
            "and a guard, since it believes the door shut",
            asked.openGuardSeconds > 0.0
        )
    }

    @Test
    fun `an interruption shows the offer, not the flash`() = runTest {
        // With one frame and no animation, the offer is the one that
        // carries both facts: what the door really is, and what a second
        // press would do. The flash says neither to somebody who was not
        // already watching.
        val canvas = Recorder()
        val opener = Opener(
            Reply.Ok(
                Pulsed.Interrupted(
                    door = door("open", false, "close"),
                    because = "Already open",
                    offer = "Push again to close",
                    standsForSeconds = 120.0
                )
            )
        )

        single(opener, canvas).interrupt()

        val frame = canvas.shown.single()
        assertEquals("Push again to close", frame.caption)
        assertTrue("and it must remain pressable to take that second press", frame.pressable)
    }

    @Test
    fun `a held press says why and how long`() = runTest {
        // The pause belongs to the door, so this tile may be hearing of
        // it for the first time - another phone, or the door lifting off
        // the floor. "Wait" with no cause is a button that broke.
        val canvas = Recorder()
        val opener = Opener(
            Reply.Ok(
                Pulsed.Held(
                    door = door("opening", true, "stop"),
                    because = "Already open",
                    secondsLeft = 2.4
                )
            )
        )

        single(opener, canvas).interrupt()

        val frame = canvas.shown.single()
        assertTrue("the reason: ${frame.caption}", frame.caption!!.contains("Already open"))
        assertTrue("rounded up, never down: ${frame.caption}", frame.caption!!.contains("3s"))
        assertFalse("and visibly out of use", frame.pressable)
    }

    @Test
    fun `a hold nobody told us about still says how long`() = runTest {
        val canvas = Recorder()
        val opener = Opener(
            Reply.Ok(
                Pulsed.Held(door("opening", true, "stop"), because = null, secondsLeft = 1.0)
            )
        )

        single(opener, canvas).interrupt()

        assertEquals("Holding 1s", canvas.shown.single().caption)
    }

    @Test
    fun `an unreachable bridge leaves the tile pressable`() = runTest {
        // Pressing IS the retry - nothing polls - so a tile left dead
        // would be a garage that could not be reopened without going to
        // find a phone.
        val canvas = Recorder()
        val opener = Opener(Reply.Unreachable("Can't reach the garage"))

        single(opener, canvas).interrupt()

        val frame = canvas.shown.single()
        assertEquals("Can't reach the garage", frame.caption)
        assertTrue(frame.pressable)
    }

    @Test
    fun `it returns itself, because nothing will be alive to press next`() = runTest {
        val canvas = Recorder()
        val opener = Opener(Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))))
        val press = single(opener, canvas)

        assertSame(press, press.interrupt())
    }

    @Test
    fun `a glance reads without pressing`() = runTest {
        val canvas = Recorder()
        val opener = Opener(
            onPulse = Reply.Unreachable("should not be pulsed"),
            onLook = Reply.Ok(door("closed", false, "open"))
        )

        single(opener, canvas).glance()

        assertEquals("nothing may be pulsed by a refresh", 0, opener.pulses)
        assertEquals(1, opener.looks)
        assertEquals(1, canvas.shown.size)
    }

    @Test
    fun `an unreachable glance stops drawing what it last believed`() = runTest {
        // A tile rendered shut because the link died is the worst lie
        // this surface has available.
        val canvas = Recorder()
        val opener = Opener(
            onPulse = Reply.Unreachable("should not be pulsed"),
            onLook = Reply.Unreachable("Can't reach the garage")
        )

        single(opener, canvas).glance()

        assertEquals(R.color.polestar_disabled, canvas.shown.single().colour)
    }
}
