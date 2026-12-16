package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.MainDispatcherRule
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Stage
import com.bradallan.garagedoor.press.Control
import com.bradallan.garagedoor.press.Inert
import com.bradallan.garagedoor.press.ObservedCanvas
import com.bradallan.garagedoor.press.Reply
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * Coming back to the foreground re-checks, and must never act.
 *
 * The whole mechanism exists to break one latch: a single dropped packet
 * left "Can't reach the garage" on screen indefinitely, because nothing
 * polls and the only way back was a press - which is precisely what
 * somebody reading that message will not risk.
 *
 * The first test here is the one that matters most. A refresh that could
 * pulse would mean a garage door opened by bringing an app to the
 * foreground, and no amount of care elsewhere would make up for it.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class RefreshTest {

    @get:Rule
    val dispatcher = MainDispatcherRule()

    private val FLASH = 3_000L

    private class Opener(
        var onPulse: Reply<Pulsed>,
        var onLook: Reply<DoorStatus>
    ) : OpenerController {
        override val name = "the test garage"
        var pulses = 0
        var looks = 0

        override suspend fun look(): Reply<DoorStatus> {
            looks++
            return onLook
        }

        override suspend fun pulse(pulse: Pulse): Reply<Pulsed> {
            pulses++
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

    private fun canvas() = ObservedCanvas(Appearance(colour = R.color.polestar_disabled))

    /** A control that reads on startup, which is what also reads on return. */
    private fun asking(opener: Opener, canvas: ObservedCanvas): Control {
        val look = DoorLook()
        val pulses = Pulses(assumeClosed = false)
        return Control(
            id = "garage", name = "Garage", glyph = 0, canvas = canvas,
            theStage = Stage(),
            startup = Looking(canvas, opener, look, pulses, FLASH)
        )
    }

    /** The default: assumes rather than asks, and stays quiet. */
    private fun assuming(opener: Opener, canvas: ObservedCanvas): Control {
        val look = DoorLook()
        val pulses = Pulses(assumeClosed = true)
        return Control(
            id = "garage", name = "Garage", glyph = 0, canvas = canvas,
            theStage = Stage(),
            startup = Assuming(canvas, opener, look, pulses, look.assumedShut(), FLASH)
        )
    }

    @Test
    fun `a refresh never pulses, however many times it arrives`() = runTest {
        // THE test. A refresh that could act would be a garage opened by
        // switching back to the app.
        val canvas = canvas()
        val opener = Opener(
            onPulse = Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))),
            onLook = Reply.Ok(door("closed", false, "open"))
        )
        val control = asking(opener, canvas)
        control.press()
        advanceUntilIdle()
        opener.pulses = 0

        repeat(5) {
            control.refresh()
            advanceUntilIdle()
        }

        assertEquals("nothing may be pulsed by a refresh, ever", 0, opener.pulses)
        assertTrue("and it did re-read", opener.looks > 1)
    }

    @Test
    fun `a failure is cleared by coming back`() = runTest {
        // The latch this exists to break.
        val canvas = canvas()
        val opener = Opener(
            onPulse = Reply.Unreachable("Can't reach the garage"),
            onLook = Reply.Unreachable("Can't reach the garage")
        )
        val control = assuming(opener, canvas)
        control.press()
        advanceUntilIdle()

        // Pressed and failed: the tile is showing the reason.
        control.press()
        advanceUntilIdle()
        assertEquals(R.color.polestar_disabled, canvas.appearance.value.colour)

        // The bridge comes back, and so does the app.
        opener.onLook = Reply.Ok(door("closed", false, "open"))
        control.refresh()
        advanceUntilIdle()

        // White, because a shut door is white - accent is open or
        // opening. What matters is that it is no longer the disabled
        // grey of a control that has lost touch.
        assertEquals(
            "a recovered bridge must show through without a press",
            R.color.polestar_icon,
            canvas.appearance.value.colour
        )
        assertTrue("and it is pressable again", canvas.appearance.value.pressable)
    }

    @Test
    fun `a failure refreshes even on an install that never asks`() = runTest {
        // assumeClosed is the default and deliberately silent, but a
        // control stuck on an error is the exception: there is something
        // on screen that a read would correct.
        val canvas = canvas()
        val opener = Opener(
            onPulse = Reply.Unreachable("Can't reach the garage"),
            onLook = Reply.Ok(door("closed", false, "open"))
        )
        val control = assuming(opener, canvas)
        control.press()
        advanceUntilIdle()
        control.press()
        advanceUntilIdle()
        val before = opener.looks

        control.refresh()
        advanceUntilIdle()

        assertTrue("a stuck control must re-read", opener.looks > before)
    }

    @Test
    fun `a quiet install stays quiet when nothing is wrong`() = runTest {
        // The silence is the point of assumeClosed: no network call at
        // all until somebody presses something. An install that chose
        // not to ask on startup must not start asking on every resume.
        val canvas = canvas()
        val opener = Opener(
            onPulse = Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))),
            onLook = Reply.Ok(door("closed", false, "open"))
        )
        val control = assuming(opener, canvas)
        control.press()
        advanceUntilIdle()

        control.refresh()
        advanceUntilIdle()

        assertEquals("startup assumed, so nothing has been read", 0, opener.looks)
    }

    @Test
    fun `a refresh is declined while a press is still running`() = runTest {
        // current is not reassigned until a routine finishes, so during
        // a traverse it still points at the state the press started
        // from. Asking THAT to re-read would draw "Closed" over a door
        // halfway open - the one lie this screen must never tell.
        val canvas = canvas()
        val opener = Opener(
            onPulse = Reply.Ok(Pulsed.Moved(door("opening", true, "stop"))),
            onLook = Reply.Ok(door("closed", false, "open"))
        )
        val control = asking(opener, canvas)
        control.press()
        advanceUntilIdle()
        val settled = opener.looks

        // A press that is now mid-traverse.
        launch { control.press() }
        advanceTimeBy(3_000L)
        runCurrent()

        control.refresh()
        runCurrent()

        assertEquals("no read may happen mid-press", settled, opener.looks)
        assertEquals(
            "and the tile still shows the door travelling",
            R.color.polestar_accent,
            canvas.appearance.value.colour
        )

        advanceUntilIdle()
    }

    @Test
    fun `a control with nothing behind it declines`() = runTest {
        val canvas = canvas()
        val white = Appearance(colour = R.color.polestar_icon)
        val control = Control(
            id = "frontdoor", name = "Front door", glyph = 0, canvas = canvas,
            theStage = Stage(),
            startup = Inert(canvas, white)
        )
        control.press()
        advanceUntilIdle()

        control.refresh()
        advanceUntilIdle()

        // Nothing to re-check, nothing to break.
        assertEquals(R.color.polestar_icon, canvas.appearance.value.colour)
    }
}
