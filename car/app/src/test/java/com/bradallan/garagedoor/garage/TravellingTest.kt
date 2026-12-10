package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.FakeBridge
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

/**
 * A door already travelling is not offered a press.
 *
 * The opener's module takes a POSITION rather than a pulse, and a door
 * in motion has none left to give it: "closed" repeats whatever started
 * it moving, and "open" matches a reed switch reading not-closed. Three
 * shapes were tried against the real door and none of them moved it.
 *
 * So the bridge says canPress = false, and this honours it rather than
 * working the answer out again from nextAction. Two places deciding
 * whether a button is live is how a tile came to offer "Stop" over a
 * door that could not be stopped - and then report that it had been,
 * while the door ran to the floor.
 */
class TravellingTest {

    private val pulses = Pulses(assumeClosed = true)

    @Test
    fun `a door that says it cannot be pressed is read instead`() {
        val closing = FakeBridge.closing().copy(canPress = false)

        assertNull(
            "null means read, not press - see Pulses.next",
            pulses.next(closing)
        )
    }

    @Test
    fun `and a press landing on top of a routine does not sneak past it`() {
        val opening = FakeBridge.opening().copy(canPress = false)

        assertNull(pulses.interrupting(opening))
    }

    @Test
    fun `a door at rest is unaffected`() {
        assertNotNull(pulses.next(FakeBridge.closed()))
        assertNotNull(pulses.next(FakeBridge.open()))
    }
}
