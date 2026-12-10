package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.net.DoorStatus

/**
 * What the next press of this door should ask for.
 *
 * One object, because the three answers are one decision. The intent
 * and the open guard both turn on the same belief - what this client
 * thinks the door is doing - and splitting them is how they end up
 * disagreeing about it.
 *
 * It is BELIEF, deliberately. The controller reads the real door before
 * acting and refuses a press whose premise is wrong, so nothing here has
 * to be right; it only has to be honest about what the screen is
 * showing.
 */
class Pulses(
    /**
     * What to assume before anything has been read.
     *
     * A garage door is usually shut, so the offer is "open". That is
     * what makes a car arriving home ask to OPEN, and it is why a door
     * standing open with somebody working under it is caught rather than
     * closed on them.
     */
    private val assumeClosed: Boolean,
    /** The beat after an interruption. Specified, not tuned. */
    private val holdSeconds: Double = 3.0,
    /** The opener's acceleration off the floor. */
    private val guardSeconds: Double = 2.0
) {

    // asksOnReturn is gone, and deliberately.
    //
    // It said a door that assumes at startup should also stay silent on
    // return, which was sound while the screen held an assumption a
    // read could only confirm. After a press the screen holds a BELIEF,
    // and the wall button, the remote and another phone all move that
    // door without telling us. Worse, a belief can be wrong the moment
    // it is formed: a bridge that records a press the hardware ignored
    // will reason confidently from it. A rested control now always
    // re-reads; see Pulsing.rest.

    /**
     * What the next press should send, or null when this control has no
     * business pulsing at all and must read instead.
     *
     * Separating `null` (no pulse - ask first) from `Pulse(intent = null)`
     * (pulse with no premise declared) is what lets a reported fault be
     * cleared without reopening grey tiles to blind movement:
     *
     *   null                  knows nothing (unread without assumption,
     *                         unreachable, or non-fault ACTION_UNKNOWN)
     *                         -> GET first, never move the door (J1, K1)
     *   Pulse(intent = null)  responding to a reported fault (closeFailed,
     *                         red tile) -> pulse with no premise (F2)
     */
    fun next(door: DoorStatus?): Pulse? {
        if (door == null) {
            if (!assumeClosed) {
                return null
            }
            return Pulse(
                intent = DoorStatus.ACTION_OPEN,
                holdSeconds = holdSeconds,
                openGuardSeconds = guardSeconds
            )
        }
        if (!door.online) {
            return null
        }
        // The door's own answer to "would pressing do anything", and it
        // is asked rather than inferred. It is false in one situation:
        // a door already travelling behind an opener module that takes
        // a position rather than pulsing, which cannot be interrupted
        // at all. The tile greys off the same flag, so what it offers
        // and what it would send cannot disagree.
        if (!door.canPress) {
            return null
        }
        if (door.nextAction != DoorStatus.ACTION_UNKNOWN) {
            return Pulse(
                intent = door.nextAction,
                holdSeconds = holdSeconds,
                openGuardSeconds = if (door.isClosed) guardSeconds else 0.0
            )
        }
        if (door.closeFailed) {
            // The fault is already shown in red on screen, so the owner
            // is responding to it rather than acting out of habit, and a
            // GET would only re-read closeFailed forever. Already off the
            // floor, so no open guard applies.
            return Pulse(
                intent = null,
                holdSeconds = holdSeconds,
                openGuardSeconds = 0.0
            )
        }
        return null
    }

    /**
     * What a press that CUTS INTO a routine already running should send.
     *
     * No premise, and that is the whole difference. The safety check the
     * intent feeds exists for habit - a driver pulls up, presses the
     * button because that is what you do when you get home, and the door
     * comes down on somebody working under it. The press this answers is
     * not that press. The control is mid-routine, so the door moved
     * within the last few seconds at this person's own instruction, and
     * they are pressing again because of what they can see it doing.
     * That is the wall button in the garage, used by somebody looking at
     * the door, and the wall button declares nothing.
     *
     * [next] would declare something, and it would be a GUESS: the only
     * thing a running routine knows is what the door said when it set
     * off, aged by however long it has been travelling. The guess is
     * right for the whole of the travel and wrong at the end of it -
     * which is exactly when somebody presses again. A door reported
     * closing with an eleven-second estimate shut in ten and a half; the
     * press a second later declared "stop", the bridge read the sensor,
     * found it shut, and alarmed the owner for pressing the one button
     * on the screen at the one moment it was safest to.
     *
     * The pauses still come from [next]. They are standing instructions
     * rather than claims, so they are right regardless of what this
     * press turns out to do, and null still means "no business pulsing"
     * for the same reasons it always did.
     *
     * [door] is null when this routine has not heard back yet - a press
     * on top of a press still in flight. Nothing has been learnt, so
     * nothing is stripped: the premise then is the startup assumption,
     * and that assumption IS the arriving car asking to open. Blinding
     * it would throw away the one check that was built for a driver who
     * is still fifty metres away and not looking at anything.
     */
    fun interrupting(door: DoorStatus?): Pulse? {
        if (door == null) {
            return next(null)
        }
        return next(door)?.copy(intent = null)
    }
}
