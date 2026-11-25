package com.bradallan.garagedoor

import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.ui.GarageDoorDevice
import com.bradallan.garagedoor.ui.ParkedVehicle
import com.bradallan.garagedoor.ui.Press
import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * The two seconds asked for when opening FROM CLOSED, and only then.
 *
 * The opener's deceleration ramp is sized for a full travel, so a close
 * beginning a few inches up runs out of distance before it runs out of
 * speed and puts the door into the concrete. A door already stopped
 * partway is off the floor and has no such problem.
 *
 * The device's own view of the door decides whether it asks. That is the
 * owner's instruction and it is what these pin.
 */
class OpenGuardTest {

    private fun door(status: DoorStatus?, assumeClosed: Boolean = true): Press {
        var sent: Press? = null
        GarageDoorDevice(
            status = status,
            name = "Garage",
            glyph = 0,
            interruption = null,
            isBusy = false,
            isHolding = false,
            isReachable = true,
            assumeClosedOnStart = assumeClosed,
            vehicle = ParkedVehicle(),
            onActivate = { sent = it }
        ).activate()
        return sent!!
    }

    @Test
    fun `a shut door asks for the guard`() {
        assertEquals(2.0, door(FakeBridge.closed()).openGuardSeconds, 0.001)
    }

    @Test
    fun `a door stopped partway asks for nothing`() {
        // Already off the floor. Reversing it is not the hazard.
        val stopped = FakeBridge.closed().copy(
            position = "stopped", nextAction = "open",
            label = "Stopped partway", sensorClosed = false
        )
        assertEquals(0.0, door(stopped).openGuardSeconds, 0.001)
    }

    @Test
    fun `an open door asks for nothing`() {
        assertEquals(0.0, door(FakeBridge.open()).openGuardSeconds, 0.001)
    }

    @Test
    fun `a travelling door asks for nothing`() {
        assertEquals(0.0, door(FakeBridge.opening()).openGuardSeconds, 0.001)
    }

    @Test
    fun `an unread door falls back to the assumption`() {
        // Nothing has been read. The assumption is what the first press
        // is checked against, so it is also what decides the guard.
        assertEquals(2.0, door(null, assumeClosed = true).openGuardSeconds, 0.001)
        assertEquals(0.0, door(null, assumeClosed = false).openGuardSeconds, 0.001)
    }

    @Test
    fun `the attention beat is sent regardless`() {
        // Only the mechanical guard is conditional. The beat after an
        // interruption has nothing to do with where the door is.
        assertEquals(3.0, door(FakeBridge.open()).holdSeconds, 0.001)
        assertEquals(3.0, door(FakeBridge.closed()).holdSeconds, 0.001)
    }
}
