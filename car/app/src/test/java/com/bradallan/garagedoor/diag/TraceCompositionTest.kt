package com.bradallan.garagedoor.diag

import com.bradallan.garagedoor.MainDispatcherRule
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.garage.DoorLook
import com.bradallan.garagedoor.garage.Pulse
import com.bradallan.garagedoor.garage.Pulsed
import com.bradallan.garagedoor.garage.Pulses
import com.bradallan.garagedoor.garage.Pulsing
import com.bradallan.garagedoor.garage.OpenerController
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.AtRest
import com.bradallan.garagedoor.press.Control
import com.bradallan.garagedoor.press.ObservedCanvas
import com.bradallan.garagedoor.press.Press
import com.bradallan.garagedoor.press.Stage
import com.bradallan.garagedoor.press.Reply
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * Does the trace actually tell the story?
 *
 * Tracing is wired in at two places only - the control, which sees every
 * press and handover, and the canvas, which sees every frame drawn. The
 * claim is that those two compose into a readable account without any
 * routine knowing it is being watched. This is where that claim is
 * checked, because a diagnostic that quietly stops recording is worse
 * than none: it is evidence that something did not happen.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class TraceCompositionTest {

    @get:Rule
    val dispatcher = MainDispatcherRule()

    private class Recording : TraceSink {
        val lines = mutableListOf<String>()
        override fun append(line: String) {
            lines += line
        }
    }

    private class Opener(
        private val onPulse: Reply<Pulsed>,
        private val onLook: Reply<DoorStatus>
    ) : OpenerController {
        override val name = "the test garage"
        override suspend fun look(): Reply<DoorStatus> = onLook
        override suspend fun pulse(pulse: Pulse): Reply<Pulsed> = onPulse
    }

    private fun door(position: String, moving: Boolean, nextAction: String) = DoorStatus(
        position = position, moving = moving, nextAction = nextAction,
        direction = "up", online = true, sensorClosed = position == "closed",
        label = position.replaceFirstChar { it.uppercase() },
        actionLabel = nextAction, canPress = true, closeFailed = false,
        secondsInPosition = 0.0, travelSeconds = 12.0
    )

    private fun control(sink: Recording, opener: Opener): Control {
        val trace = Trace(toLogcat = { false }, log = sink)
        val canvas = ObservedCanvas(
            initial = Appearance(colour = R.color.polestar_disabled),
            trace = trace,
            name = "Garage"
        )
        val look = DoorLook()
        val pulses = Pulses(assumeClosed = true)
        lateinit var resting: Press
        resting = AtRest(
            canvas,
            look.assumedShut(),
            next = {
                Pulsing(
                    canvas, opener, look, pulses,
                    pulses.next(door("closed", false, "open")), 3_000L
                )
            }
        )
        return Control(
            id = "garage",
            name = "Garage",
            glyph = R.drawable.ic_house_badge,
            canvas = canvas,
            theStage = Stage(),
            startup = resting,
            trace = trace
        )
    }

    @Test
    fun `a press is recorded with whoever answered it`() = runTest {
        val sink = Recording()
        val opener = Opener(
            onPulse = Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))),
            onLook = Reply.Ok(door("open", false, "close"))
        )

        control(sink, opener).press()
        advanceUntilIdle()

        val story = sink.lines.joinToString("\n")
        assertTrue(
            "the press itself must appear, naming what answered: $story",
            sink.lines.any { it.contains("Garage pressed") && it.contains("AtRest") }
        )
        // Deliberately NOT asserting a handover line here. A routine that
        // finishes hands back an AtRest, having started from one, so the
        // successor is the same KIND of thing and change() rightly says
        // nothing - see `the handover is recorded when it is news`.
    }

    @Test
    fun `the handover is recorded when it is news`() = runTest {
        // The successor chain is the state machine, so a press that puts
        // something DIFFERENT in charge is the single most informative
        // event this app has. A press that lands back where it started
        // is not, and must not drown it out.
        val sink = Recording()
        val trace = Trace(toLogcat = { false }, log = sink)
        val canvas = ObservedCanvas(
            initial = Appearance(colour = R.color.polestar_disabled),
            trace = trace,
            name = "Garage"
        )
        val successor = object : Press {
            override suspend fun interrupt(): Press = this
            override fun describe(): String = "SomethingElse"
        }
        val control = Control(
            id = "garage",
            name = "Garage",
            glyph = R.drawable.ic_house_badge,
            canvas = canvas,
            theStage = Stage(),
            startup = object : Press {
                override suspend fun interrupt(): Press = successor
                override fun describe(): String = "TheFirstThing"
            },
            trace = trace
        )

        control.press()
        advanceUntilIdle()

        val story = sink.lines.joinToString("\n")
        assertTrue(
            "the handover must name both ends: $story",
            story.contains("TheFirstThing") && story.contains("SomethingElse")
        )
    }

    @Test
    fun `every frame drawn is recorded, not just the last`() = runTest {
        // The questions that cost the most time were all about the
        // MIDDLE - how long it sat one colour before changing. A trace
        // of the final frame cannot answer any of them.
        val sink = Recording()
        val opener = Opener(
            onPulse = Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))),
            onLook = Reply.Ok(door("open", false, "close"))
        )

        control(sink, opener).press()
        advanceUntilIdle()

        val looks = sink.lines.filter { it.startsWith("Garage look:") }
        assertTrue(
            "a press draws several times; only ${looks.size} recorded:\n" +
                sink.lines.joinToString("\n"),
            looks.size >= 2
        )
    }

    @Test
    fun `an interruption says why and what is offered`() = runTest {
        // The case that was invisible before: whether the notice ever
        // appeared, and what it actually said.
        val sink = Recording()
        val opener = Opener(
            onPulse = Reply.Ok(
                Pulsed.Interrupted(
                    door = door("open", false, "close"),
                    because = "Already open",
                    offer = "Push again to close",
                    standsForSeconds = 120.0
                )
            ),
            onLook = Reply.Ok(door("open", false, "close"))
        )

        control(sink, opener).press()
        advanceUntilIdle()

        val story = sink.lines.joinToString("\n")
        assertTrue(
            "the offer must be readable in the trace: $story",
            story.contains("Push again to close")
        )
    }

    @Test
    fun `a trace with no sink still costs nothing and throws nothing`() = runTest {
        // Production passes a sink; tests and the widget may not. The
        // null path has to be safe or the diagnostic becomes a crash
        // vector in exactly the situation it exists to explain.
        val trace = Trace(toLogcat = { false }, log = null)
        val canvas = ObservedCanvas(Appearance(colour = R.color.polestar_disabled), trace, "Garage")

        canvas.show(Appearance(colour = R.color.polestar_accent))

        assertTrue("nothing to assert but reaching here", true)
    }
}
