package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.AtRest
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Press
import com.bradallan.garagedoor.press.REMARK_MILLIS
import com.bradallan.garagedoor.press.Reply
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.withTimeoutOrNull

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
    /**
     * What this particular press is asking for, or null when nothing is
     * known and the press must read instead.
     */
    private val pulse: Pulse?,
    /**
     * How long to flash after an interruption.
     *
     * This client's own number, and the same one [pulse] asked the
     * controller to lock the door for, so the flash on the screen and
     * the lock on the door cannot be two figures that disagree.
     */
    private val flashMillis: Long
) : Press {

    /**
     * Whether this press carries the guard off the floor.
     *
     * Read once, because the first frame and the pause after the pulse
     * are two halves of one window and must not be able to disagree
     * about whether it exists.
     */
    private val guarded: Boolean = (pulse?.openGuardSeconds ?: 0.0) > 0.0

    /**
     * Whether this routine is mid-flight, and the way to cut its waits
     * short. Its OWN activity, known only to it - which is the only
     * kind of state a Press is allowed to keep.
     */
    @Volatile
    private var running: Boolean = false
    private val abandoned = CompletableDeferred<Unit>()

    /** The last thing the controller actually told us. */
    @Volatile
    private var believed: DoorStatus? = null

    /**
     * Say it loudly for one beat, then let it settle.
     *
     * The single mechanism behind every unexpected case - a hold somebody
     * else opened, a close that did not complete, a press that failed, a
     * state discovered by a control that knew nothing. Returns false if a
     * press cut the announcement short, like any other wait here.
     */
    private suspend fun announce(look: Appearance): Boolean {
        canvas.show(look.announced())
        return pause(flashMillis)
    }

    /**
     * Wait, unless this routine is interrupted first.
     *
     * Returns false when a press cut it short, and every wait in here
     * goes through it - a routine that kept sleeping through its own
     * interruption would finish by drawing a door that has since been
     * told to do something else.
     */
    private suspend fun pause(millis: Long): Boolean {
        return withTimeoutOrNull(millis) { abandoned.await() } == null
    }

    override suspend fun interrupt(): Press {
        if (running) {
            // A press arrived while this routine was working. THIS
            // object decides what that means, and for a door it means
            // what the wall button means: act again, on what we now
            // believe rather than on what the last press assumed.
            //
            // Which is why it is `interrupting` and not `next`. The
            // wall button declares no premise, and neither may this -
            // all a running routine holds is what the door said when it
            // set off, and at the end of a travel that is wrong. See
            // Pulses.interrupting.
            //
            // Our own waits are cut short first so the abandoned run
            // cannot wake up later and draw over its successor.
            abandoned.complete(Unit)
            return Pulsing(
                canvas, opener, look, pulses, pulses.interrupting(believed), flashMillis
            ).interrupt()
        }
        running = true

        // No pulse to send means no business acting. That happens when
        // nothing has been read without a startup assumption, when the
        // opener is unreachable, or on a non-fault unknown state - and in
        // each case the control reads rather than guesses (J1, K1). A
        // reported fault (closeFailed) DOES carry a Pulse, with a null
        // intent, so it runs through the normal pulse path below (F2).
        val requested = pulse ?: return reading()

        // Grey from the FIRST frame when a guard is coming, not after
        // the reply lands. This client is the thing that asked for the
        // guard, so it knows before it sends - and painting the hopeful
        // orange first, then greying half a second later, was the app
        // contradicting itself in front of the owner. It read as the
        // control having broken immediately after being pressed.
        canvas.show(if (guarded) look.unavailable(null) else look.asking(requested.intent))

        return when (val reply = opener.pulse(requested)) {
            is Reply.Ok -> said(reply.value, requested)
            is Reply.Refused -> failed(reply.reason)
            is Reply.Unreachable -> failed(reply.reason)
        }
    }

    /**
     * What a press becomes when there is nothing to declare: a read.
     *
     * Stays grey throughout - it promises nothing it cannot keep, which
     * is the whole reason it is reading instead of acting. A successful
     * read is ANNOUNCED before it settles: the point of reading first was
     * that the direction was unknown, so whatever it turns out to be is,
     * by definition, something the user could not have anticipated. A
     * failed read runs through the same [failed] every other failure
     * does, which is also where "pressable again, because pressing IS
     * the retry" already lives.
     */
    private suspend fun reading(): Press {
        canvas.show(look.unavailable(null))
        return when (val seen = opener.look()) {
            is Reply.Ok -> {
                believed = seen.value
                val settled = look.showing(seen.value)
                if (!announce(settled)) {
                    return handedOver()
                }
                rest(settled, seen.value)
            }
            is Reply.Refused -> failed(seen.reason)
            is Reply.Unreachable -> failed(seen.reason)
        }
    }

    /** Hand the screen over without drawing: our successor owns it. */
    private fun handedOver(): Press = this

    private suspend fun said(said: Pulsed, requested: Pulse): Press {
        return when (said) {
            is Pulsed.Moved -> travelled(said.door, requested)

            is Pulsed.Interrupted -> {
                // Flash first, then offer the way forward. The pause is
                // the feature: long enough that a second press cannot be
                // part of the same reflex as the first.
                believed = said.door
                canvas.show(look.alarm(said.because))
                if (!pause(flashMillis)) {
                    return handedOver()
                }
                rest(look.showing(said.door, caption = said.offer), said.door)
            }

            is Pulsed.Held -> {
                // Somebody's pause, possibly not ours. Grey for what the
                // controller says is left rather than our own figure -
                // we may be learning of it for the first time.
                believed = said.door
                // The user could not have known another device pressed
                // moments ago, so it is announced before it settles.
                val held = look.unavailable(said.because)
                if (!announce(held)) {
                    return handedOver()
                }
                canvas.show(held)
                if (!pause((said.secondsLeft * MILLIS_PER_SECOND).toLong())) {
                    return handedOver()
                }
                rest(look.showing(said.door), said.door)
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
    private suspend fun travelled(door: DoorStatus, requested: Pulse): Press {
        believed = door
        if (guarded) {
            // Already grey since the press - this redraw is a no-op the
            // canvas drops. Stated anyway so this routine does not
            // depend on what some earlier line happened to leave on
            // screen.
            // The door's OWN words, so grey is legible rather than
            // looking like a control that died on being pressed. It is
            // the one thing the silent guard could not say.
            canvas.show(look.unavailable(door.label))
            if (!pause((requested.openGuardSeconds * MILLIS_PER_SECOND).toLong())) {
                return handedOver()
            }
        }

        if (!door.moving) {
            return withheld(door) ?: rest(look.showing(door), door)
        }

        canvas.show(look.showing(door))
        if (!pause((door.travelSeconds * MILLIS_PER_SECOND).toLong() + SETTLE_MARGIN_MILLIS)) {
            return handedOver()
        }

        // A close that did not complete is indistinguishable from one
        // that did until somebody looks, and a tile cheerfully reading
        // "Closed" over a door still standing open is the worst thing
        // this screen can do. So it looks, rather than assuming.
        return when (val seen = opener.look()) {
            is Reply.Ok -> {
                believed = seen.value
                val settled = look.showing(seen.value)
                // They may not have been watching it fail, and an
                // unpromised traverse had no expected landing at all.
                // Anything the door reports that could not have been
                // anticipated is announced before it settles.
                val unexpected = seen.value.closeFailed || requested.intent == null
                if (unexpected && !announce(settled)) {
                    return handedOver()
                }
                rest(settled, seen.value)
            }
            is Reply.Refused -> failed(seen.reason)
            is Reply.Unreachable -> failed(seen.reason)
        }
    }

    /**
     * Grey the control while a press could not possibly land.
     *
     * One situation only: the door is stopped part way and the next
     * press would reverse it. That press repeats the command the
     * module was last given, and a repeat inside the module's own door
     * timer is dropped - not refused, not sent in error, just ignored.
     * Pressing into that window is how a door that never moved came to
     * be recorded as closing.
     *
     * So the tile says so for exactly as long as the bridge says it
     * will last, then comes back by itself. The stop is never affected:
     * it sends the opposite of what the module was last told, so it
     * always lands, and a door you cannot halt would be a far worse
     * thing than this.
     *
     * Returns null when nothing is being withheld, which is almost
     * always.
     */
    private suspend fun withheld(door: DoorStatus): Press? {
        if (door.withheldSeconds <= 0.0) {
            return null
        }
        canvas.show(look.unavailable(door.label, pressable = false))
        if (!pause((door.withheldSeconds * MILLIS_PER_SECOND).toLong())) {
            return handedOver()
        }
        return rest(look.showing(door), door)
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
        // Red for one beat - the press definitively failed - then grey,
        // because red is a claim about the door and we know nothing about
        // the door. One attention beat, the same everywhere.
        if (!announce(look.trouble(reason))) {
            return handedOver()
        }
        // ALWAYS re-readable, whatever the device's usual policy is.
        // This is the state the refresh mechanism exists for: one
        // dropped packet used to leave "Can't reach the garage" on
        // screen for as long as the app was left open, over a bridge
        // that had been answering for an hour.
        return resting(
            look.unavailable(reason, pressable = true),
            believed = null,
            rereads = true
        )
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
        // ALWAYS re-reads from here, whatever the startup setting says.
        //
        // That setting governs whether a FRESH control calls the bridge
        // before anybody has touched it, and the reasoning held while
        // the screen was showing an assumption: a read could only
        // confirm it. By the time this runs a press has happened, so
        // the tile is showing a BELIEF derived from a real interaction
        // - and nothing in the world is obliged to keep it true. The
        // wall button, the remote and another phone all move that door
        // without telling us.
        //
        // The symptom, and it was not staleness. A tile read "Stopped
        // partway" in warning yellow over a door that was closed, and
        // that belief was WRONG WHEN IT WAS WRITTEN: the bridge had
        // sent a command the module ignored, recorded it as a press
        // anyway, and then applied "a press while moving means stop"
        // to a door it only believed was moving. One unverified
        // assumption, and everything after it inherited the error.
        //
        // Beliefs here are not just perishable, they can be false from
        // birth - and the only cure for either is to look. A confident
        // wrong answer is the one thing this screen must never give.
        return resting(settled, believed, rereads = true)
    }

    private fun resting(
        settled: Appearance,
        believed: DoorStatus?,
        rereads: Boolean
    ): Press {
        // STILLED, whatever it was doing a moment ago.
        //
        // A door that is still reported moving when the routine stops
        // watching settles on a BREATHING look - and breathing means
        // "working", so the tile went on saying the app was doing
        // something for as long as the screen was left alone.
        // Twenty-four seconds, in the case that found this, over a door
        // that had stopped moving within six.
        //
        // Nothing redraws it either, because nothing polls here by
        // instruction, so the lie had no end: the next press was the
        // only thing that could clear it. The caption and the colour
        // still say what was last read, which is the honest part - only
        // the claim of activity goes.
        val still = settled.stilled()
        canvas.show(still)
        return AtRest(
            canvas,
            still,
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
