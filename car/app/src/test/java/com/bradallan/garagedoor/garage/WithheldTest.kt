package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.MainDispatcherRule
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.ObservedCanvas
import com.bradallan.garagedoor.press.Reply
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * A press that cannot land must not look available.
 *
 * The opener's module takes a state rather than a button press and
 * fires the relay only when that state changes. The press that stops a
 * rising door sends "closed"; the press that would reverse it sends
 * "closed" again, and the module drops a repeat while it is still
 * acting on the first. Nothing refuses it - it simply does nothing,
 * and the bridge, which cannot see a relay, records it as a press.
 *
 * That is how a tile came to read "Stopped partway" about a door that
 * had closed. So the bridge says how long that press stays pointless
 * and the control greys itself for exactly that long - one number,
 * decided where the hardware is known.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class WithheldTest {

    @get:Rule
    val dispatcher = MainDispatcherRule()

    /** The open guard runs first, for its own mechanical reason. */
    private val GUARD = 2_000L

    private fun door(withheld: Double) = DoorStatus(
        position = "stopped", moving = false, nextAction = "close",
        direction = "up", online = true, sensorClosed = false,
        label = "Stopped partway", actionLabel = "Close", canPress = true,
        closeFailed = false, secondsInPosition = 0.0, travelSeconds = 11.0,
        withheldSeconds = withheld
    )

    private class Opener(private val answer: DoorStatus) : OpenerController {
        override val name = "the test garage"
        override suspend fun look(): Reply<DoorStatus> = Reply.Ok(answer)
        override suspend fun pulse(pulse: Pulse): Reply<Pulsed> =
            Reply.Ok(Pulsed.Moved(answer))
    }

    @Test
    fun `a reverse that cannot land is greyed for as long as the bridge says`() =
        runTest {
            val canvas = ObservedCanvas(Appearance(colour = R.color.polestar_disabled))
            val pulses = Pulses(assumeClosed = true)
            launch {
                Pulsing(canvas, Opener(door(5.0)), DoorLook(), pulses,
                    pulses.next(null), 3_000L).interrupt()
            }
            runCurrent()

            // Past the two-second open guard, which runs first and
            // greys for its own mechanical reason, then part way into
            // the module's window.
            advanceTimeBy(GUARD + 3_000)
            runCurrent()
            assertFalse(
                "still inside the window - pressing achieves nothing",
                canvas.appearance.value.pressable
            )
        }

    @Test
    fun `it comes back by itself`() = runTest {
        val canvas = ObservedCanvas(Appearance(colour = R.color.polestar_disabled))
        val pulses = Pulses(assumeClosed = true)
        launch {
            Pulsing(canvas, Opener(door(5.0)), DoorLook(), pulses,
                pulses.next(null), 3_000L).interrupt()
        }
        runCurrent()

        advanceTimeBy(GUARD + 5_200)
        runCurrent()
        assertTrue(
            "the window passed, so the press would land",
            canvas.appearance.value.pressable
        )
    }

    @Test
    fun `nothing is withheld when the bridge says nothing is`() = runTest {
        // The ordinary case, and the one that must not become slower:
        // a stop always lands, so it is never greyed on this account.
        val canvas = ObservedCanvas(Appearance(colour = R.color.polestar_disabled))
        val pulses = Pulses(assumeClosed = true)
        launch {
            Pulsing(canvas, Opener(door(0.0)), DoorLook(), pulses,
                pulses.next(null), 3_000L).interrupt()
        }
        runCurrent()
        advanceTimeBy(GUARD + 100)
        runCurrent()

        assertTrue(canvas.appearance.value.pressable)
    }
}
