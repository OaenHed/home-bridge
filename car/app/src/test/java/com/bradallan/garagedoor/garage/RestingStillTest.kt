package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.MainDispatcherRule
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Motion
import com.bradallan.garagedoor.press.ObservedCanvas
import com.bradallan.garagedoor.press.Reply
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

/**
 * A control that has stopped working must stop saying it is working.
 *
 * Measured, not supposed. A door was opened, stopped after six seconds
 * and asked to close; the close never completed, and when the routine
 * looked at the end of its wait the bridge still said "closing". It
 * settled on that look - which BREATHES, because breathing means a
 * movement is under way - handed over, and nothing drew again. Nothing
 * polls here by instruction, so the tile went on breathing for
 * twenty-four seconds and would have carried on until the next press.
 *
 * The caption and the colour are kept, because "the last read said
 * closing" is true. The claim of ACTIVITY is the lie: the app is no
 * longer doing anything at all.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class RestingStillTest {

    @get:Rule
    val dispatcher = MainDispatcherRule()

    private val stillClosing = DoorStatus(
        position = "closing", moving = true, nextAction = "stop",
        direction = "down", online = true, sensorClosed = false,
        label = "Closing...", actionLabel = "Stop", canPress = true,
        closeFailed = false, secondsInPosition = 0.0, travelSeconds = 5.5
    )

    private class Opener(private val answer: Reply<DoorStatus>) : OpenerController {
        override val name = "the test garage"

        override suspend fun look(): Reply<DoorStatus> = answer

        override suspend fun pulse(pulse: Pulse): Reply<Pulsed> {
            return Reply.Ok(Pulsed.Moved((answer as Reply.Ok).value))
        }
    }

    @Test
    fun `a door still reported moving settles without breathing`() = runTest {
        val canvas = ObservedCanvas(Appearance(colour = R.color.polestar_disabled))
        val pulses = Pulses(assumeClosed = true)
        Pulsing(
            canvas, Opener(Reply.Ok(stillClosing)), DoorLook(), pulses,
            pulses.next(null), 3_000L
        ).interrupt()
        advanceUntilIdle()

        assertEquals(
            "a control nobody is working on must not claim to be working",
            Motion.STEADY,
            canvas.appearance.value.motion
        )
    }

    @Test
    fun `what was last read is still said`() = runTest {
        // Only the motion goes. Dropping the caption as well would throw
        // away the one true thing left on the screen.
        val canvas = ObservedCanvas(Appearance(colour = R.color.polestar_disabled))
        val pulses = Pulses(assumeClosed = true)
        Pulsing(
            canvas, Opener(Reply.Ok(stillClosing)), DoorLook(), pulses,
            pulses.next(null), 3_000L
        ).interrupt()
        advanceUntilIdle()

        assertEquals("Closing...", canvas.appearance.value.caption)
    }
}
