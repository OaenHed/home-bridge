package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.diag.Trace
import com.bradallan.garagedoor.net.BridgeResult
import com.bradallan.garagedoor.net.GarageBridge
import com.bradallan.garagedoor.press.Reply
import com.bradallan.garagedoor.ui.Press as PressRequest

/**
 * The Pi, behind the opener's own vocabulary.
 *
 * This is the only class that knows a garage door is currently reached
 * through a Raspberry Pi running a FastAPI service. Everything above it
 * talks about pulses and replies; swapping the Pi for a Nest, or for an
 * opener with its own cloud, is a second implementation of
 * [OpenerController] and nothing else changes.
 *
 * That is the whole reason the seam exists - the bridge is not the
 * architecture, it is one controller that happens to be first.
 */
class BridgeOpener(
    private val bridge: GarageBridge,
    /**
     * Which door on that bridge. One bridge, several openers.
     *
     * Held here rather than passed down from each routine, so that
     * nothing above this line - not a Pulse, not a Press, not the tile -
     * gained a parameter when the bridge learned to hold more than one
     * door. A controller IS one device; that is what the interface has
     * always meant.
     */
    private val deviceId: String,
    override val name: String = "the garage",
    /**
     * The round trip, recorded at the one place it crosses the wire.
     *
     * Nothing above here has to trace anything: Pulse says what was
     * asked, Reply says whether an answer came, and Pulsed says what the
     * door did - all three exhaustive, so no outcome can slip past
     * untraced. That is the dividend of the sealed types rather than
     * anything clever here.
     */
    private val trace: Trace? = null
) : OpenerController {

    override suspend fun look(): Reply<com.bradallan.garagedoor.net.DoorStatus> {
        val answer = reading()
        // A read's payload IS the thing worth seeing, so it is named here
        // rather than left to Reply, which deliberately does not look
        // inside itself.
        val said = if (answer is Reply.Ok) "ok -> ${answer.value.position}" else answer.describe()
        trace?.note("look: $said")
        return answer
    }

    private suspend fun reading(): Reply<com.bradallan.garagedoor.net.DoorStatus> {
        return when (val result = bridge.readDoor(deviceId)) {
            is BridgeResult.Ok -> Reply.Ok(result.status)
            is BridgeResult.Refused -> Reply.Refused(result.reason)
            is BridgeResult.Unreachable -> Reply.Unreachable(result.message)
            // A read cannot be interrupted or held - those answer a
            // press. If one arrives, the transport is not what we think
            // it is, and saying so is better than inventing a door.
            is BridgeResult.Interrupted -> Reply.Refused(result.interruption.message)
            is BridgeResult.Held -> Reply.Refused("busy")
        }
    }

    override suspend fun pulse(pulse: Pulse): Reply<Pulsed> {
        trace?.note("pulse: ${pulse.describe()}")
        val answer = pulsing(pulse)
        trace?.note(
            "pulse -> " + if (answer is Reply.Ok) {
                answer.value.describe()
            } else {
                answer.describe()
            }
        )
        return answer
    }

    private suspend fun pulsing(pulse: Pulse): Reply<Pulsed> {
        val request = PressRequest(
            intent = pulse.intent,
            holdSeconds = pulse.holdSeconds,
            openGuardSeconds = pulse.openGuardSeconds
        )
        return when (val result = bridge.press(deviceId, request)) {
            is BridgeResult.Ok -> Reply.Ok(Pulsed.Moved(result.status))

            is BridgeResult.Interrupted -> Reply.Ok(
                Pulsed.Interrupted(
                    door = result.status,
                    because = result.interruption.message,
                    offer = result.interruption.recoveryLabel,
                    standsForSeconds = result.interruption.confirmSeconds
                )
            )

            is BridgeResult.Held -> Reply.Ok(
                Pulsed.Held(
                    door = result.status,
                    because = result.interruption?.message,
                    secondsLeft = result.secondsRemaining
                )
            )

            // Note which of these are Ok. An interrupted or held press
            // is the system WORKING - the controller answered, and said
            // something a driver needs to read. Only a transport failure
            // or a controller that cannot see its door is not Ok.
            is BridgeResult.Refused -> Reply.Refused(result.reason)
            is BridgeResult.Unreachable -> Reply.Unreachable(result.message)
        }
    }
}
