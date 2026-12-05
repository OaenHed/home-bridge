package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.FakeBridge
import com.bradallan.garagedoor.net.BridgeResult
import com.bradallan.garagedoor.net.Interruption
import com.bradallan.garagedoor.press.Reply
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The seam between "a door" and "the Pi that currently answers for one".
 *
 * The line being defended: everything above this speaks in pulses and
 * replies, and only this class knows a garage is presently reached
 * through a FastAPI service on a Raspberry Pi. A second opener - a Nest,
 * or one with its own cloud - is another implementation here and nothing
 * else moves.
 */
class BridgeOpenerTest {

    /** Any id: what matters is that the opener carries one. */
    private val DOOR = "garage"

    private fun interruption() = Interruption(
        message = "Already open",
        recoveryAction = "close",
        recoveryLabel = "Push again to close",
        confirmSeconds = 120.0
    )

    @Test
    fun `an interrupted press is an ANSWER, not a failure`() = runTest {
        val bridge = FakeBridge().apply {
            nextCommand = BridgeResult.Interrupted(FakeBridge.open(), interruption())
        }

        val reply = BridgeOpener(bridge, DOOR).pulse(Pulse("open", holdSeconds = 3.0))

        // The distinction the whole design rests on: the controller
        // answered and the door is fine. Reporting this as Refused would
        // make a working safety check look like a broken link.
        assertTrue(reply is Reply.Ok)
        val said = (reply as Reply.Ok).value
        assertTrue(said is Pulsed.Interrupted)
        said as Pulsed.Interrupted
        assertEquals("Already open", said.because)
        assertEquals("Push again to close", said.offer)
        assertEquals(120.0, said.standsForSeconds, 0.001)
        assertEquals("and the door is reported as it really is", "open", said.door.position)
    }

    @Test
    fun `a held press carries how long is left and may not know why`() = runTest {
        // No interruption attached: the pause was opened by a press this
        // client never saw - another car, or the door lifting off the
        // floor after somebody else's press.
        val bridge = FakeBridge().apply {
            nextCommand = BridgeResult.Held(FakeBridge.opening(), null, 1.4)
        }

        val reply = BridgeOpener(bridge, DOOR).pulse(Pulse("close"))

        val said = (reply as Reply.Ok).value as Pulsed.Held
        assertNull(said.because)
        assertEquals(1.4, said.secondsLeft, 0.001)
    }

    @Test
    fun `a pulse that moved the door reports the door`() = runTest {
        val bridge = FakeBridge().apply { nextCommand = FakeBridge.ok(FakeBridge.opening()) }

        val reply = BridgeOpener(bridge, DOOR).pulse(Pulse("open", openGuardSeconds = 2.0))

        assertEquals("opening", ((reply as Reply.Ok).value as Pulsed.Moved).door.position)
    }

    @Test
    fun `the pauses are passed through, not invented here`() = runTest {
        val bridge = FakeBridge().apply { nextCommand = FakeBridge.ok(FakeBridge.opening()) }

        BridgeOpener(bridge, DOOR).pulse(Pulse("open", holdSeconds = 3.0, openGuardSeconds = 2.0))

        // This class is a translator. A pause it supplied on its own
        // would be a second opinion about a human decision made two
        // layers up.
        assertEquals(3.0, bridge.lastPress?.holdSeconds ?: 0.0, 0.001)
        assertEquals(2.0, bridge.lastPress?.openGuardSeconds ?: 0.0, 0.001)
        assertEquals("open", bridge.lastIntent)
    }

    @Test
    fun `nothing answering is not the same as answering no`() = runTest {
        val unreachable = FakeBridge().apply {
            nextCommand = BridgeResult.Unreachable("Can't reach the garage")
        }
        val refused = FakeBridge().apply {
            nextCommand = BridgeResult.Refused("Bridge cannot reach the garage", null)
        }

        // Collapsing these is how a tile ends up saying "Closed" and
        // "can't reach the garage" at the same time. One leaves the last
        // reading standing; the other means we know nothing at all.
        assertTrue(BridgeOpener(unreachable, DOOR).pulse(Pulse("open")) is Reply.Unreachable)
        assertTrue(BridgeOpener(refused, DOOR).pulse(Pulse("open")) is Reply.Refused)
    }

    @Test
    fun `it is named for people, not addressed`() {
        // "can't reach 192.168.1.126" tells a driver nothing they can
        // act on, and puts a home network's layout on a car's screen.
        assertEquals("the garage", BridgeOpener(FakeBridge(), DOOR).name)
    }
}
