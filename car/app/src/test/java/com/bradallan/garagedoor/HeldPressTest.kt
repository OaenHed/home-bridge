package com.bradallan.garagedoor

import com.bradallan.garagedoor.net.BridgeResult
import com.bradallan.garagedoor.net.Interruption
import com.bradallan.garagedoor.ui.DoorViewModel
import com.bradallan.garagedoor.ui.GarageDoorDevice
import com.bradallan.garagedoor.ui.ParkedVehicle
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * The pause, now that the bridge owns it.
 *
 * It used to live here. This view model believed a hold was running and
 * simply never sent the press - which made the pause a property of ONE
 * SCREEN rather than of the door. A second phone, or the home-screen
 * widget that by its own admission "cannot blink or hold a button",
 * pressed straight through a lockout this app was carefully honouring.
 *
 * So the app sends every press, carrying the length it thinks the pause
 * should be, and the bridge decides. The number stays here because this
 * is the thing that flashes for exactly that long - one value, not two
 * that have to agree.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class HeldPressTest {

    @get:Rule
    val dispatcher = MainDispatcherRule()

    private val GARAGE = GarageDoorDevice.ID

    private fun interruption() = Interruption(
        message = "Already open",
        recoveryAction = "close",
        recoveryLabel = "Push again to close",
        confirmSeconds = 90.0
    )

    @Test
    fun `every press is sent, including one made during the pause`() = runTest {
        val bridge = FakeBridge().apply {
            nextCommand = BridgeResult.Interrupted(FakeBridge.open(), interruption())
        }
        val model = DoorViewModel(bridge)

        model.press(GARAGE, garagePress("open"))
        advanceTimeBy(1)
        assertEquals(1, bridge.presses)

        // Mid-pause. The old code swallowed this locally; the bridge is
        // the only thing entitled to refuse it now.
        bridge.nextCommand = BridgeResult.Held(FakeBridge.open(), interruption(), 2.0)
        model.press(GARAGE, garagePress("close"))
        advanceTimeBy(1)

        assertEquals("the press must reach the bridge", 2, bridge.presses)
    }

    @Test
    fun `the press carries both pauses, from the device itself`() = runTest {
        val bridge = FakeBridge().apply { nextCommand = FakeBridge.ok(FakeBridge.open()) }
        val model = DoorViewModel(bridge)

        // The real device's press, not a hand-made one - the point is
        // that these numbers come from the thing that owns them.
        val door = GarageDoorDevice(
            status = null,
            name = "Garage",
            glyph = 0,
            interruption = null,
            isBusy = false,
            isHolding = false,
            isReachable = true,
            assumeClosedOnStart = true,
            vehicle = ParkedVehicle(),
            onActivate = { model.press(GARAGE, it) }
        )
        door.activate()
        advanceTimeBy(1)

        // Three: the same beat the glyph flashes for, so the lock on the
        // door and the flash on the screen cannot drift apart.
        assertEquals(3.0, bridge.lastPress?.holdSeconds ?: 0.0, 0.001)
        // Two: the opener's own slow-down ramp, stated every time because
        // only the bridge can tell whether this press left the floor.
        assertEquals(2.0, bridge.lastPress?.openGuardSeconds ?: 0.0, 0.001)
    }

    @Test
    fun `a held press says so and moves nothing`() = runTest {
        val bridge = FakeBridge().apply {
            nextCommand = BridgeResult.Held(FakeBridge.open(), interruption(), 2.0)
        }
        val model = DoorViewModel(bridge)

        model.press(GARAGE, garagePress("close"))
        advanceTimeBy(1)

        assertEquals(
            "the press must be acknowledged",
            "Holding. Wait for it to release",
            model.state.value.toast?.text
        )
        assertEquals("under the device's own name", GARAGE, model.state.value.toast?.deviceId)
        assertEquals("the door is reported as it really is", "open", model.state.value.status?.position)
    }

    @Test
    fun `a refusal explains itself to a client that never saw the interruption`() = runTest {
        // Nothing has interrupted US. Someone else's press opened the
        // pause - another car, or the widget - and this app is finding
        // out about it from the refusal.
        val bridge = FakeBridge().apply {
            nextCommand = BridgeResult.Held(FakeBridge.open(), interruption(), 2.0)
        }
        val model = DoorViewModel(bridge)

        model.press(GARAGE, garagePress("open"))
        advanceTimeBy(1)

        assertNotNull(
            "a button that stops working needs a visible cause",
            model.state.value.interruption
        )
        assertEquals("Already open", model.state.value.interruption?.message)
    }

    @Test
    fun `the flash follows what is left, not our own three seconds`() = runTest {
        val bridge = FakeBridge().apply {
            // Only 1.2s left of somebody else's pause.
            nextCommand = BridgeResult.Held(FakeBridge.open(), interruption(), 1.2)
        }
        val model = DoorViewModel(bridge)

        model.press(GARAGE, garagePress("open"))
        advanceTimeBy(1)

        advanceTimeBy(1_100)
        assertNotNull("still inside the pause", model.state.value.interruption)

        // Counting our own three from the moment we found out would run
        // a second and a half past the end of it.
        advanceTimeBy(200)
        assertNull("released when the bridge's pause ends", model.state.value.interruption)
    }

    @Test
    fun `nothing is replayed when the pause ends`() = runTest {
        val bridge = FakeBridge().apply {
            nextCommand = BridgeResult.Interrupted(FakeBridge.open(), interruption())
        }
        val model = DoorViewModel(bridge)

        model.press(GARAGE, garagePress("open"))
        advanceTimeBy(1)

        bridge.nextCommand = BridgeResult.Held(FakeBridge.open(), interruption(), 2.0)
        model.press(GARAGE, garagePress("close"))
        advanceTimeBy(1)
        val sent = bridge.presses

        // Out the far side. A press banked during the pause and honoured
        // at the end IS the reflex the pause exists to break, arriving
        // three seconds late.
        advanceTimeBy(3_500)

        assertEquals("nothing may be replayed", sent, bridge.presses)
        assertTrue(
            "and the way forward is offered",
            model.state.value.toast?.text == "Push again to close"
        )
    }

    @Test
    fun `a read does not inherit the pause from an earlier press`() = runTest {
        // The guard belongs to the press that asked for it. It was
        // briefly a field holding the last press, and readDoor() also
        // answers with Ok - so the settle read thirteen seconds later,
        // and every resume after that, re-greyed the tile over a door
        // that had been shut for minutes.
        val bridge = FakeBridge().apply { nextCommand = FakeBridge.ok(FakeBridge.opening()) }
        val model = DoorViewModel(bridge)

        model.press(GARAGE, garagePress("open"))
        advanceTimeBy(1)
        assertTrue("the press itself holds", model.state.value.holding)

        advanceTimeBy(2_100)
        assertFalse("and the hold ends", model.state.value.holding)

        // A plain read, long afterwards. It asked for nothing.
        bridge.nextRead = FakeBridge.ok(FakeBridge.closed())
        model.refreshNow()
        advanceTimeBy(1)

        assertFalse("a read must not grey the tile", model.state.value.holding)
    }
}
