package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.MainDispatcherRule
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Stage
import com.bradallan.garagedoor.press.Control
import com.bradallan.garagedoor.press.ObservedCanvas
import com.bradallan.garagedoor.press.Reply
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * interrupt() has to actually interrupt.
 *
 * This was wrong for a while and nothing caught it, because every test
 * pressed once and waited. The routine ran to completion inside
 * AtRest.interrupt(), so the handler did not learn of a successor until
 * the work was OVER - meaning that for a twelve-second traverse the
 * object answering for the control was the state the press started
 * from. A press during travel was answered by something that believed
 * the door was still shut.
 *
 * The real trace of it, against the simulated door:
 *
 *     pulse: intent=close      <- door open, correct
 *     pulse: intent=close      <- three seconds later, door already CLOSING
 *
 * The second press should have meant "stop". Only the bridge's own
 * premise check stopped that going through, and a safety net is not a
 * design.
 *
 * What it declares instead is now NOTHING, which came later and from
 * the other end of the same problem: the premise check went off at a
 * press that was right. See Pulses.interrupting.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class InterruptibleTest {

    @get:Rule
    val dispatcher = MainDispatcherRule()

    private val FLASH = 3_000L

    private class Opener(
        var onPulse: Reply<Pulsed>,
        var onLook: Reply<DoorStatus>
    ) : OpenerController {
        override val name = "the test garage"
        val asked = mutableListOf<Pulse>()
        var looks = 0

        override suspend fun look(): Reply<DoorStatus> {
            looks++
            return onLook
        }

        override suspend fun pulse(pulse: Pulse): Reply<Pulsed> {
            asked += pulse
            return onPulse
        }
    }

    private fun door(position: String, moving: Boolean, nextAction: String) = DoorStatus(
        position = position, moving = moving, nextAction = nextAction,
        direction = "up", online = true, sensorClosed = position == "closed",
        // The bridge's own wording, because the client only ever
        // displays what it is told. Nothing here is sensed: one reed
        // switch reports closed or not-closed, and every other state
        // is the bridge's inference from the pulses it sent.
        label = when (position) {
            "stopped" -> "Stopped partway"
            "opening" -> "Opening..."
            "closing" -> "Closing..."
            else -> position.replaceFirstChar { it.uppercase() }
        },
        actionLabel = nextAction, canPress = true, closeFailed = false,
        secondsInPosition = 0.0, travelSeconds = 12.0
    )

    private fun control(opener: Opener, canvas: ObservedCanvas): Control {
        val look = DoorLook()
        val pulses = Pulses(assumeClosed = true)
        return Control(
            id = "garage", name = "Garage", glyph = 0, canvas = canvas,
            theStage = Stage(),
            startup = Assuming(canvas, opener, look, pulses, look.assumedShut(), FLASH)
        )
    }

    private fun canvas() = ObservedCanvas(Appearance(colour = R.color.polestar_disabled))

    @Test
    fun `a press during travel reaches the routine, not the state it started from`() =
        runTest {
            val canvas = canvas()
            val opener = Opener(
                onPulse = Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))),
                onLook = Reply.Ok(door("open", false, "close"))
            )
            val control = control(opener, canvas)
            control.press()
            advanceUntilIdle()

            // Opening, and still travelling.
            launch { control.press() }
            advanceTimeBy(4_000)
            runCurrent()
            // Startup (Assuming) pulses nothing, so this is the first.
            assertEquals("the door is moving", 1, opener.asked.size)

            // A press NOW. The door is opening, so this means stop.
            launch { control.press() }
            advanceTimeBy(100)
            runCurrent()

            assertEquals("the press must reach the controller", 2, opener.asked.size)
            assertNull(
                "and declare NOTHING - not what the last press assumed, " +
                    "and not what the routine believes either. All it holds " +
                    "is what the door said when it set off, and at the end " +
                    "of a travel that is wrong. See Pulses.interrupting: " +
                    opener.asked.joinToString { it.describe() },
                opener.asked.last().intent
            )

            advanceUntilIdle()
        }

    @Test
    fun `an abandoned routine does not wake up and draw over its successor`() = runTest {
        // The failure this guards: the first routine is sleeping out a
        // twelve-second traverse when a press replaces it. If it wakes
        // later and settles, it paints a door that has since been told
        // to do something else.
        val canvas = canvas()
        val opener = Opener(
            onPulse = Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))),
            onLook = Reply.Ok(door("open", false, "close"))
        )
        val control = control(opener, canvas)
        control.press()
        advanceUntilIdle()

        launch { control.press() }
        advanceTimeBy(3_000)
        runCurrent()

        // Interrupted, and from here the second routine owns the screen.
        opener.onPulse = Reply.Ok(Pulsed.Moved(door("stopped", false, "open")))
        launch { control.press() }
        advanceUntilIdle()

        assertEquals(
            "the screen must show what the LAST press produced",
            R.color.polestar_warning,
            canvas.appearance.value.colour
        )
        assertTrue(
            "and it must be pressable again",
            canvas.appearance.value.pressable
        )
    }

    @Test
    fun `the first press still works normally when nothing interrupts it`() = runTest {
        val canvas = canvas()
        val opener = Opener(
            onPulse = Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))),
            onLook = Reply.Ok(door("open", false, "close"))
        )
        val control = control(opener, canvas)
        control.press()
        advanceUntilIdle()

        control.press()
        advanceUntilIdle()

        assertEquals("Open", canvas.appearance.value.caption)
        assertEquals("one settle read, not a loop", 1, opener.looks)
    }
}
