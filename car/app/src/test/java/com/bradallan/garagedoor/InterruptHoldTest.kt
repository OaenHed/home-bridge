package com.bradallan.garagedoor

import com.bradallan.garagedoor.net.BridgeResult
import com.bradallan.garagedoor.net.Interruption
import com.bradallan.garagedoor.ui.DoorViewModel
import com.bradallan.garagedoor.ui.GarageDoorDevice
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * The hold a press gets when the bridge decides it was wrong.
 *
 * The three seconds are the feature. The press being guarded against is
 * habitual - a driver reaching for the button on the way up the drive
 * without looking - so the gap has to be long enough that a second press
 * cannot be part of the same reflex.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class InterruptHoldTest {

    @get:Rule
    val dispatcher = MainDispatcherRule()

    private val GARAGE = GarageDoorDevice.ID

    /** The window the bridge says its offer stands for. */
    private val WINDOW_SECONDS = 90.0

    private fun heldBridge(): FakeBridge {
        return FakeBridge().apply {
            nextRead = FakeBridge.ok(FakeBridge.open())
            nextCommand = BridgeResult.Interrupted(
                status = FakeBridge.open(),
                interruption = Interruption(
                    message = "Already open",
                    recoveryAction = "close",
                    recoveryLabel = "Push again to close",
                    confirmSeconds = WINDOW_SECONDS
                )
            )
        }
    }

    @Test
    fun `a press declares what it is for, and nothing else`() = runTest {
        val bridge = FakeBridge().apply { nextCommand = FakeBridge.ok(FakeBridge.open()) }
        val model = DoorViewModel(bridge)

        model.press(GARAGE, garagePress("open"))
        advanceTimeBy(1)

        // "open" whatever the door is doing: the press is a request to
        // open the garage, not a repeat of what the screen was offering.
        assertEquals("open", bridge.lastIntent)
    }

    @Test
    fun `a held press shows the correction and nothing moves`() = runTest {
        val bridge = heldBridge()
        val model = DoorViewModel(bridge)

        model.press(GARAGE, garagePress("open"))
        advanceTimeBy(1)

        val state = model.state.value
        assertEquals("Already open", state.interruption?.message)
        // The door is reported as what it REALLY is, which is the whole
        // reason the press was held.
        assertEquals("open", state.status?.position)
        assertNull(state.toast)
    }

    @Test
    fun `the hold lasts three seconds, then offers the way forward`() = runTest {
        val bridge = heldBridge()
        val model = DoorViewModel(bridge)

        model.press(GARAGE, garagePress("open"))
        advanceTimeBy(1)

        advanceTimeBy(2_900)
        assertTrue("still held at 2.9s", model.state.value.interruption != null)

        advanceTimeBy(200)
        assertNull("released by 3.1s", model.state.value.interruption)
        assertEquals("Push again to close", model.state.value.toast?.text)
    }

    @Test
    fun `the offer is still valid long after it stops being said`() = runTest {
        val bridge = heldBridge()
        val model = DoorViewModel(bridge)

        model.press(GARAGE, garagePress("open"))
        advanceTimeBy(1)
        advanceTimeBy(3_100)

        val offer = model.state.value.toast
        assertEquals("Push again to close", offer?.text)
        assertEquals("the toast must name its device", GARAGE, offer?.deviceId)

        // It ASKS for the ninety-second window it is good for. Whether
        // the line grants that is the section's call, not this one's -
        // see HomeSectionTest. The two were the same number for a while
        // and the result was a line that sat for a hundred and seventeen
        // seconds and read as a frozen screen.
        val window = (WINDOW_SECONDS * 1000).toLong()
        assertEquals(window - 3_000L, offer?.millis)
    }

    @Test
    fun `an interruption reports validity, not how long to show it`() = runTest {
        // The bridge's window, less the pause already spent out of it.
        // No cap here: how long any of this is SHOWN belongs to the
        // status line, and a value object describing the door has no
        // business knowing how a screen renders.
        val brief = Interruption(
            message = "Already open",
            recoveryAction = "close",
            recoveryLabel = "Push again to close",
            confirmSeconds = 5.0
        )
        val generous = brief.copy(confirmSeconds = 300.0)

        assertEquals(3_000L, brief.standsForMillisAfter(3_000L))
        assertEquals(297_000L, generous.standsForMillisAfter(3_000L))
    }

}
