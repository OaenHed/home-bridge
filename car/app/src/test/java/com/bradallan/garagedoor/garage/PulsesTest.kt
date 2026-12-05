package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.FakeBridge
import com.bradallan.garagedoor.net.DoorStatus
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/**
 * What the next press asks for, and why.
 *
 * Ported from OpenGuardTest when the old device was deleted. The policy
 * did not change - it moved. These assertions were written against
 * GarageDoorDevice and are kept verbatim in meaning, because the reason
 * they exist has not gone anywhere:
 *
 * The opener's deceleration ramp is sized for a full travel, so a close
 * beginning a few inches up runs out of distance before it runs out of
 * speed and puts the door into the concrete. A door already stopped
 * partway is off the floor and has no such problem. The owner's
 * instruction was "opening from a closed state", and this client's own
 * BELIEF about the door is what decides whether it asks.
 */
class PulsesTest {

    private fun pulse(door: DoorStatus?, assumeClosed: Boolean = true): Pulse? {
        return Pulses(assumeClosed = assumeClosed).next(door)
    }

    @Test
    fun `a shut door asks for the guard`() {
        assertEquals(2.0, pulse(FakeBridge.closed())!!.openGuardSeconds, 0.001)
    }

    @Test
    fun `a door stopped partway asks for nothing`() {
        // Already off the floor. Reversing it is not the hazard.
        val stopped = FakeBridge.closed().copy(
            position = "stopped", nextAction = "open",
            label = "Stopped partway", sensorClosed = false
        )
        assertEquals(0.0, pulse(stopped)!!.openGuardSeconds, 0.001)
    }

    @Test
    fun `an open door asks for nothing`() {
        assertEquals(0.0, pulse(FakeBridge.open())!!.openGuardSeconds, 0.001)
    }

    @Test
    fun `a travelling door asks for nothing`() {
        assertEquals(0.0, pulse(FakeBridge.opening())!!.openGuardSeconds, 0.001)
    }

    @Test
    fun `an unread door falls back to the assumption`() {
        // Nothing has been read. The assumption is what the first press
        // is checked against, so it is also what decides whether to pulse
        // at all and whether to ask for the guard.
        assertEquals(2.0, pulse(null, assumeClosed = true)!!.openGuardSeconds, 0.001)
        assertNull(pulse(null, assumeClosed = false))
    }

    @Test
    fun `the attention beat is sent regardless`() {
        // The hold is not conditional on anything - every press states
        // it, and the controller applies it only if that press turns out
        // to interrupt something.
        assertEquals(3.0, pulse(FakeBridge.closed())!!.holdSeconds, 0.001)
        assertEquals(3.0, pulse(FakeBridge.open())!!.holdSeconds, 0.001)
        assertEquals(3.0, pulse(null)!!.holdSeconds, 0.001)
    }

    @Test
    fun `the intent is whatever the tile is offering`() {
        // Not a command and not a prediction: it is the app's own
        // expectation, which is exactly the thing worth checking. When
        // it matches the real door the press behaves like the wall
        // button always has - so a door the app knows is open CLOSES ON
        // ONE PRESS.
        assertEquals("close", pulse(FakeBridge.open())!!.intent)
        assertEquals("open", pulse(FakeBridge.closed())!!.intent)
    }

    @Test
    fun `an unread door with no assumption sends no pulse`() {
        // Nothing is known and nothing is assumed, so Pulsing must read
        // rather than move the door (K1).
        assertNull(pulse(null, assumeClosed = false))
    }

    @Test
    fun `a reported fault pulses with no premise and no open guard`() {
        // F2: the fault is already shown in red, so the owner is
        // responding to it rather than acting out of habit, and a GET
        // would only re-read closeFailed forever.
        val asked = pulse(FakeBridge.closeFailed(), assumeClosed = false)!!
        assertNull(asked.intent)
        assertEquals(0.0, asked.openGuardSeconds, 0.001)
        assertEquals(3.0, asked.holdSeconds, 0.001)
    }

    @Test
    fun `unreachable and non-fault unknown states read instead of pulsing`() {
        // J1 and G1: only a reported fault earns an unpromised pulse.
        assertNull(pulse(FakeBridge.offline(), assumeClosed = true))
        val nonFaultUnknown = FakeBridge.stopped().copy(
            nextAction = DoorStatus.ACTION_UNKNOWN,
            direction = "none",
            actionLabel = "Press"
        )
        assertNull(pulse(nonFaultUnknown, assumeClosed = true))
    }
}
