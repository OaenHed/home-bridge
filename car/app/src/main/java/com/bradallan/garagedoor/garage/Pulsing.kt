package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.AtRest
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Press
import com.bradallan.garagedoor.press.REMARK_MILLIS
import com.bradallan.garagedoor.press.Reply
import kotlinx.coroutines.delay

/**
 * One press of a garage door button, start to finish.
 *
 * The whole routine lives here: say what is being asked for, ask it,
 * show what came back, sit out whatever pause that earned, wait for the
 * door to finish travelling, look once to see where it got to, and hand
 * over the object that should receive the next press.
 *
 * It returns only when all of that is over. No callback, no scheduled
 * settle read, no timer living outside this method - the single read
 * that used to be scheduled thirteen seconds into the future from a view
 * model is a line near the bottom of a routine now, and cannot fire into
 * a screen that moved on without it.
 *
 * Still not polling. One read, at the moment the operation is due to be
 * over, because nothing else will ever say the door arrived.
 */
class Pulsing(
    private val canvas: Canvas,
    private val opener: OpenerController,
    private val look: DoorLook,
    private val pulses: Pulses,
    /** What this particular press is asking for. */
    private val pulse: Pulse,
    /**
     * How long to flash after an interruption.
     *
     * This client's own number, and the same one [pulse] asked the
     * controller to lock the door for, so the flash on the screen and
     * the lock on the door cannot be two figures that disagree.
     */
    private val flashMillis: Long
) : Press {

    override suspend fun interrupt(): Press {
        canvas.show(look.working(pulse.intent))

        return when (val reply = opener.pulse(pulse)) {
            is Reply.Ok -> said(reply.value)
            is Reply.Refused -> failed(reply.reason)
            is Reply.Unreachable -> failed(reply.reason)
        }
    }

    private suspend fun said(said: Pulsed): Press {
        return when (said) {
            is Pulsed.Moved -> travelled(said.door)

            is Pulsed.Interrupted -> {
                // Flash first, then offer the way forward. The pause is
                // the feature: long enough that a second press cannot be
                // part of the same reflex as the first.
                canvas.show(look.interrupted(said.because))
                delay(flashMillis)
                rest(look.offering(said.door, said.offer), said.door)
            }

            is Pulsed.Held -> {
                // Somebody's pause, possibly not ours. Grey for what the
                // controller says is left rather than our own figure -
                // we may be learning of it for the first time.
                canvas.show(look.held(said.because))
                delay((said.secondsLeft * MILLIS_PER_SECOND).toLong())
                rest(look.resting(said.door), said.door)
            }
        }
    }

    /**
     * Sit out the guard, wait for travel, then look once.
     *
     * The guard is this client's own request - it only asks for one when
     * it believes the door shut - so it is sat out on the figure it sent
     * rather than by asking whether the controller applied it. Being
     * wrong there costs two seconds of a greyed tile and nothing else.
     */
    private suspend fun travelled(door: DoorStatus): Press {
        if (pulse.openGuardSeconds > 0.0) {
            canvas.show(look.held(null))
            delay((pulse.openGuardSeconds * MILLIS_PER_SECOND).toLong())
        }

        if (!door.moving) {
            return rest(look.resting(door), door)
        }

        canvas.show(look.resting(door))
        delay((door.travelSeconds * MILLIS_PER_SECOND).toLong() + SETTLE_MARGIN_MILLIS)

        // A close that did not complete is indistinguishable from one
        // that did until somebody looks, and a tile cheerfully reading
        // "Closed" over a door still standing open is the worst thing
        // this screen can do. So it looks, rather than assuming.
        return when (val seen = opener.look()) {
            is Reply.Ok -> rest(look.resting(seen.value), seen.value)
            is Reply.Refused -> failed(seen.reason)
            is Reply.Unreachable -> failed(seen.reason)
        }
    }

    /**
     * Say why it failed, and hold the control for as long as that is on
     * screen.
     *
     * A grey control that can be hammered gets hammered: a press that
     * does nothing looks like a press that was missed, and the cure
     * somebody reaches for is pressing harder. Locking it for exactly
     * the length of the explanation means the first moment a retry is
     * possible is a moment after being told why the last one failed.
     *
     * It comes back pressable afterwards, always. Pressing IS the retry
     * - nothing polls - so a control that stayed dead would be a garage
     * that could not be reopened from the car.
     */
    private suspend fun failed(reason: String): Press {
        canvas.show(look.outOfTouch(reason, pressable = false))
        delay(REMARK_MILLIS)
        // ALWAYS re-readable, whatever the device's usual policy is.
        // This is the state the refresh mechanism exists for: one
        // dropped packet used to leave "Can't reach the garage" on
        // screen for as long as the app was left open, over a bridge
        // that had been answering for an hour.
        return resting(look.outOfTouch(reason), believed = null, rereads = true)
    }

    /**
     * Hand over, with the NEXT press already decided from what we now
     * believe - not from what this press asked for.
     *
     * Reusing this routine's own Pulse would re-declare the first
     * press's intent and guard forever, so a door opened once would keep
     * asking to be opened.
     *
     * [believed] is null when nothing is known any more - a controller
     * that stopped answering. The policy then falls back to its
     * assumption, which is the same belief a cold start holds.
     */
    private fun rest(settled: Appearance, believed: DoorStatus?): Press {
        return resting(settled, believed, rereads = pulses.asksOnReturn)
    }

    private fun resting(
        settled: Appearance,
        believed: DoorStatus?,
        rereads: Boolean
    ): Press {
        canvas.show(settled)
        return AtRest(
            canvas,
            settled,
            next = {
                Pulsing(canvas, opener, look, pulses, pulses.next(believed), flashMillis)
            },
            reread = if (rereads) {
                { Looking(canvas, opener, look, pulses, flashMillis) }
            } else {
                null
            }
        )
    }

    private companion object {
        const val MILLIS_PER_SECOND = 1000.0

        /** A little past the controller's own estimate, so it has settled. */
        const val SETTLE_MARGIN_MILLIS = 1_500L
    }
}
