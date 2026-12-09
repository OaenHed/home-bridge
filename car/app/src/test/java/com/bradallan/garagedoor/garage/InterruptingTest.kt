package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.FakeBridge
import com.bradallan.garagedoor.net.DoorStatus
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/**
 * A press that cuts into a routine already running declares nothing.
 *
 * The premise an ordinary press declares is checked against the door, and
 * it is checked for one reason: habit. A driver pulls up, presses the
 * button because that is what you do when you get home, and the door comes
 * down on somebody working under it.
 *
 * This press is not that press. The control is mid-routine, so the door
 * moved seconds ago at this person's own instruction and they are pressing
 * again because of what they can see it doing. That is the wall button,
 * and the wall button has no premise.
 *
 * The case that found it: a close reported an eleven-second travel and
 * finished in ten and a half. The press a second later declared "stop"
 * from the belief the routine set off with, the bridge read the sensor,
 * found the door shut, and alarmed the owner for pressing the only button
 * on the screen at the safest moment there is.
 */
class InterruptingTest {

    private val pulses = Pulses(assumeClosed = true)

    @Test
    fun `a press mid-travel claims nothing about the door`() {
        assertNull(pulses.interrupting(FakeBridge.closing())!!.intent)
    }

    @Test
    fun `it still asks for the pauses`() {
        // Standing instructions, not claims - right whatever the press
        // turns out to do, so stripping the premise must not strip them.
        val asked = pulses.interrupting(FakeBridge.closed())!!
        assertEquals(3.0, asked.holdSeconds, 0.001)
        assertEquals(2.0, asked.openGuardSeconds, 0.001)
    }

    @Test
    fun `an ordinary press still declares its premise`() {
        // The habit check is untouched. Only a press landing on top of a
        // running routine is blind.
        assertEquals(
            DoorStatus.ACTION_CLOSE,
            pulses.next(FakeBridge.open())!!.intent
        )
    }

    @Test
    fun `nothing heard yet keeps the arrival premise`() {
        // A press on top of a press still in flight. Nothing has been
        // learnt, so there is no stale belief to blind - and the premise
        // in play is the arriving car asking to OPEN, which is the one
        // the check was built for: a driver fifty metres out, looking at
        // the road rather than the door.
        assertEquals(
            DoorStatus.ACTION_OPEN,
            pulses.interrupting(null)!!.intent
        )
    }

    @Test
    fun `an unreachable door still reads instead of pulsing`() {
        assertNull(pulses.interrupting(FakeBridge.offline()))
    }
}
