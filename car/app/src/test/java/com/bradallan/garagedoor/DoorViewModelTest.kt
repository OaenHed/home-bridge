package com.bradallan.garagedoor

import com.bradallan.garagedoor.net.BridgeResult
import com.bradallan.garagedoor.ui.DoorViewModel
import com.bradallan.garagedoor.ui.GarageDoorDevice
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class DoorViewModelTest {

    @get:Rule
    val mainDispatcher = MainDispatcherRule()

    /**
     * The regression test for the bug found by hand on the emulator: after
     * the bridge came back, the screen read "Closed" AND "Can't reach the
     * garage" at the same time. A successful read is proof of reachability,
     * so any earlier error is now false and must be cleared.
     */
    @Test
    fun `a successful read clears a stale error`() = runTest(mainDispatcher.dispatcher.scheduler) {
        val bridge = FakeBridge()
        bridge.nextRead = BridgeResult.Unreachable("Can't reach the garage")
        val model = DoorViewModel(bridge)

        model.refreshNow()
        runCurrent()
        assertEquals("Can't reach the garage", model.state.value.message)

        bridge.nextRead = FakeBridge.ok(FakeBridge.closed())
        model.refreshNow()
        runCurrent()

        assertNull("stale error survived recovery", model.state.value.message)
        assertEquals("closed", model.state.value.status?.position)
    }

    @Test
    fun `an unreachable bridge drops the stale door state too`() =
        runTest(mainDispatcher.dispatcher.scheduler) {
            val bridge = FakeBridge()
            val model = DoorViewModel(bridge)

            model.refreshNow(); runCurrent()
            assertEquals("closed", model.state.value.status?.position)

            bridge.nextRead = BridgeResult.Unreachable("Can't reach the garage")
            model.refreshNow(); runCurrent()

            // Showing a remembered position while offline would be a lie.
            assertNull(model.state.value.status)
        }

    /**
     * Replaces three tests that existed only to describe the polling loop.
     *
     * The loop is gone by instruction: nothing polls the garage door. This
     * is the property worth keeping from them - that reading happens when
     * something asks, and never on its own.
     */
    @Test
    fun `nothing is read unless something asks`() =
        runTest(mainDispatcher.dispatcher.scheduler) {
            val bridge = FakeBridge()
            val model = DoorViewModel(bridge)

            advanceTimeBy(30_000); runCurrent()
            assertEquals("read without being asked", 0, bridge.reads)

            model.refreshNow(); runCurrent()
            assertEquals(1, bridge.reads)

            advanceTimeBy(30_000); runCurrent()
            assertEquals("kept reading after being asked once", 1, bridge.reads)
        }

    @Test
    fun `a refused press surfaces its reason`() =
        runTest(mainDispatcher.dispatcher.scheduler) {
            val bridge = FakeBridge()
            bridge.nextCommand = BridgeResult.Refused("Can't reach the garage", null)
            val model = DoorViewModel(bridge)

            model.press(GarageDoorDevice.ID, garagePress("open"))
            runCurrent()

            assertEquals("Can't reach the garage", model.state.value.message)
            assertEquals(1, bridge.presses)
        }

    @Test
    fun `a press is sent every time it is tapped`() =
        runTest(mainDispatcher.dispatcher.scheduler) {
            // A wall button does not decide the door is "already there".
            val bridge = FakeBridge()
            val model = DoorViewModel(bridge)

            model.press(GarageDoorDevice.ID, garagePress("open")); runCurrent()
            model.press(GarageDoorDevice.ID, garagePress("open")); runCurrent()
            model.press(GarageDoorDevice.ID, garagePress("open")); runCurrent()

            assertEquals(3, bridge.presses)
        }
}
