package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.MainDispatcherRule
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Motion
import com.bradallan.garagedoor.press.Press
import com.bradallan.garagedoor.press.Reply
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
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
        // The BRIDGE's wording. The client only ever displays what it
        // is told, so a fake that invents labels makes every caption
        // assertion a test of fiction.
        label = when (position) {
            "stopped" -> "Stopped partway"
            "opening" -> "Opening..."
            "closing" -> "Closing..."
            else -> position.replaceFirstChar { it.uppercase() }
        },
        actionLabel = nextAction, canPress = true, closeFailed = false,
        secondsInPosition = 0.0, travelSeconds = travel
    )

    private fun pulsing(opener: Opener, pulse: Pulse?, canvas: Canvas): Press {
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

        // EVERY frame of the guard is grey, including the first one.
        //
        // It used to paint the hopeful orange while the request was in
        // flight and grey half a second later, which read as the
        // control breaking immediately after being pressed. This client
        // is what asked for the guard, so it knows before it sends -
        // there is no moment at which orange is the honest answer.
        assertTrue(
            "no frame before the guard ends may suggest it is pressable: " +
                canvas.shown.map { it.describe() },
            canvas.shown.all { it.colour == R.color.polestar_disabled && !it.pressable }
        )

        advanceTimeBy(2_100)
        runCurrent()
        assertEquals("then it shows the door travelling", Motion.BREATHING, canvas.shown.last().motion)
        assertEquals(
            "and in the colour of a door that is opening",
            R.color.polestar_accent,
            canvas.shown.last().colour
        )
        assertTrue("which can be pressed, to stop it", canvas.shown.last().pressable)

        advanceTimeBy(14_000)
        runCurrent()
        run.join()

        assertEquals("one read, at the end, never a loop", 1, opener.looks)
        assertEquals("Open", canvas.shown.last().caption)
        assertEquals(Motion.STEADY, canvas.shown.last().motion)
    }

    @Test
    fun `the guard says what the door is doing`() = runTest {
        // Grey with nothing beside it is indistinguishable from broken,
        // and it sat like that for two and a half seconds: the guard had
        // no way to say "Opening...". That silence was the bill for
        // DoorLook enumerating named situations - the combination
        // "opening, but not pressable" had no name, so a captionless
        // ninth one was invented for it.
        //
        // The words are the DOOR'S, never ours. Generating "Opening..."
        // client-side would be a second author for a string the bridge
        // already owns.
        val canvas = Recorder()
        val opener = Opener(
            onPulse = Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))),
            onLook = Reply.Ok(door("open", false, "close"))
        )

        val run = launch {
            pulsing(opener, Pulses(true).next(door("closed", false, "open")), canvas)
                .interrupt()
        }
        runCurrent()

        val guard = canvas.shown.last()
        assertEquals("the door's own label, not ours", "Opening...", guard.caption)
        assertEquals("and still refusing", R.color.polestar_disabled, guard.colour)
        assertFalse(guard.pressable)

        advanceTimeBy(16_200)
        runCurrent()
        run.join()
    }

    @Test
    fun `the guard breathes, so the tile does not read as having died`() = runTest {
        // Grey AND still is the reading "this control stopped working
        // when I pressed it", which is the opposite of what the guard
        // is - it is the app deliberately doing something for two
        // seconds. The caption said "Opening..." over a motionless
        // glyph, so the tile contradicted its own status line, and the
        // cure somebody reaches for when a button looks dead is
        // pressing it harder.
        //
        // Grey and BREATHING says both true things at once: the colour
        // refuses the press, the motion says work is in flight. The
        // colour is what must not change - breathing orange was
        // proposed and rejected, because unpressable has to LOOK
        // unpressable and orange is what a door you may stop looks
        // like. See DoorLook.unavailable.
        val canvas = Recorder()
        val opener = Opener(
            onPulse = Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))),
            onLook = Reply.Ok(door("open", false, "close"))
        )

        val run = launch {
            pulsing(opener, Pulses(true).next(door("closed", false, "open")), canvas)
                .interrupt()
        }
        runCurrent()

        // EVERY frame of the guard, not just the one after the reply.
        // The first frame is drawn before the pulse is even sent, and a
        // tile that sat still for the round trip and then started
        // moving would have the same dead half-second this is about.
        assertTrue(
            "no frame of the guard may be motionless: " +
                canvas.shown.map { it.describe() },
            canvas.shown.all { it.motion == Motion.BREATHING }
        )
        assertTrue(
            "and none of them may stop being grey and unpressable: " +
                canvas.shown.map { it.describe() },
            canvas.shown.all { it.colour == R.color.polestar_disabled && !it.pressable }
        )

        // One unbroken breath across the handover from guard to travel.
        // Nothing here can prove the ANIMATION is continuous - that
        // belongs to Compose and is pinned by BreathingTest - but this
        // is the half it rests on: the motion the view is asked for
        // never leaves BREATHING, so the view is never asked to start a
        // second breath.
        advanceTimeBy(2_100)
        runCurrent()
        assertEquals(
            "travel takes the same breath over, in the door's colour",
            Motion.BREATHING,
            canvas.shown.last().motion
        )
        assertTrue(
            "every frame from the press to the end of travel is breathing: " +
                canvas.shown.map { it.describe() },
            canvas.shown.all { it.motion == Motion.BREATHING }
        )

        advanceTimeBy(14_000)
        runCurrent()
        run.join()

        // And it stops when the app does. A breath left running over a
        // door nobody is working on is the screen claiming activity.
        assertEquals(Motion.STEADY, canvas.shown.last().motion)
    }

    @Test
    fun `a failed press goes still, because nothing is happening`() = runTest {
        // The other half of the same rule, and the reason `working` is a
        // parameter rather than something unavailable() just does. Out
        // of touch is grey for a different reason: we have stopped. A
        // tile breathing over a bridge that is not answering would be
        // promising a retry nobody is running - nothing polls here.
        val canvas = Recorder()
        val opener = Opener(
            onPulse = Reply.Unreachable("Can't reach the garage"),
            onLook = Reply.Unreachable("Can't reach the garage")
        )

        val run = launch {
            pulsing(opener, Pulses(true).next(door("closed", false, "open")), canvas)
                .interrupt()
        }
        runCurrent()
        advanceTimeBy(FLASH + 100)
        runCurrent()
        run.join()

        val settled = canvas.shown.last()
        assertEquals(Motion.STEADY, settled.motion)
        assertEquals(R.color.polestar_disabled, settled.colour)
        assertTrue("pressing IS the retry", settled.pressable)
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
        val pulse = Pulses(true).next(door("closing", true, "stop"))!!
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

        // Back to the door itself - which is what this test is about,
        // and it is the COLOUR and the words that say so.
        //
        // It used to assert BREATHING here. That was pinning a thing
        // that turned out to be wrong: a routine which has finished and
        // handed over is not working on anything, and nothing will ever
        // redraw it, so an animation left running is the screen
        // claiming activity it cannot see. A door genuinely moving says
        // so in its caption, which is as much as this app honestly
        // knows once it has stopped watching. See Appearance.stilled.
        assertNotEquals(
            "no longer the held grey",
            R.color.polestar_disabled,
            canvas.shown.last().colour
        )
        assertEquals("Opening...", canvas.shown.last().caption)
        assertEquals(Motion.STEADY, canvas.shown.last().motion)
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
        // that does nothing looks like a press that was missed. Flashes
        // red first - the press definitively failed - then settles to
        // grey while it holds, for FLASH: the single attention beat now
        // shared by every hold-then-release, since BLOCK_PRESS_ON_FAIL
        // was retired into it (Decisions Needed #5).
        assertEquals(R.color.polestar_fault, canvas.shown.last().colour)
        assertEquals(Motion.BLINKING, canvas.shown.last().motion)
        assertEquals("Can't reach the garage. Press to try again", canvas.shown.last().caption)

        advanceTimeBy(FLASH - 100)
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
