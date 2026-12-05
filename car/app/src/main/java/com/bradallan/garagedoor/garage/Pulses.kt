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

    /**
     * Whether this door re-reads when the app comes back.
     *
     * The same decision as [assumeClosed], read the other way round: an
     * install that chose to assume rather than ask on startup did so to
     * avoid calling an unreliable radio for an answer nobody asked for,
     * and it would be odd for that install to start calling on every
     * resume instead.
     *
     * A FAILURE is exempt and refreshes either way - see Pulsing - which
     * is the whole point of the mechanism. This only governs the
     * ordinary resting case.
     */
    val asksOnReturn: Boolean
        get() = !assumeClosed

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
}
