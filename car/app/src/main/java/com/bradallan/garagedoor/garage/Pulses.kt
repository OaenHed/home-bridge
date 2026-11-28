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

    fun next(door: DoorStatus?): Pulse {
        return Pulse(
            intent = intent(door),
            holdSeconds = holdSeconds,
            openGuardSeconds = if (believedShut(door)) guardSeconds else 0.0
        )
    }

    /**
     * What this button is currently OFFERING to do - straight from the
     * door's own nextAction, which is to say the thing the tile is
     * showing.
     *
     * That is the app's expectation, and the expectation is exactly what
     * is worth checking: when it matches the real door the press behaves
     * like the wall button always has, and only when it does not is the
     * press held. So a door the app knows is open CLOSES ON ONE PRESS.
     */
    private fun intent(door: DoorStatus?): String? {
        if (door != null) {
            // A real reading. ACTION_UNKNOWN is the bridge declining to
            // promise a direction - a stop with no known history, or a
            // close that did not complete - and that is not a premise to
            // declare, whatever this client's startup assumption says:
            // assumeClosed is the guess for NOTHING read yet, not a
            // reason to override what was just read. null here is what
            // tells Pulsing to read rather than act.
            return door.nextAction.takeIf { it != DoorStatus.ACTION_UNKNOWN }
        }
        // Nothing has been read at all. The assumption is what a cold
        // start believes, and it is the only guess available.
        return if (assumeClosed) DoorStatus.ACTION_OPEN else null
    }

    /**
     * Only a door this client reads as shut asks for the guard.
     *
     * A door already stopped partway is off the floor and has no such
     * problem - reversing it is not the hazard. The owner's instruction
     * was "opening from a closed state", and this client's own view is
     * what decides whether it asks.
     */
    private fun believedShut(door: DoorStatus?): Boolean {
        return door?.isClosed ?: assumeClosed
    }
}
