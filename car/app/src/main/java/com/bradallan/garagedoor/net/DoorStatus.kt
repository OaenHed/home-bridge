package com.bradallan.garagedoor.net

import kotlinx.serialization.Serializable

/**
 * The door's state exactly as the bridge reported it.
 *
 * Note what this class deliberately does NOT have: any logic that turns
 * [position] into a label, or decides what the button should say. The bridge
 * already worked all of that out and sent it. If the car re-derived it there
 * would be two places answering the same question with nothing forcing them
 * to agree - which is how a screen ends up reading "Closed" above a button
 * marked "Stop".
 *
 * [actionLabel] is the important one: it is what a press will *do*, which is
 * the only thing a driver needs to know. The car renders it; it never guesses
 * it.
 */
@Serializable
data class DoorStatus(
    val position: String,
    val moving: Boolean,
    val nextAction: String,
    val direction: String,
    val online: Boolean,
    val sensorClosed: Boolean,
    val label: String,
    val actionLabel: String,
    val canPress: Boolean,
    val closeFailed: Boolean,
    val secondsInPosition: Double,
    /**
     * How long a full open or close takes, from the bridge.
     *
     * Nothing polls, so this is how the app knows when a door it started
     * moving has arrived. Without it the tile sits on "Opening..." forever
     * and then disagrees with the bridge about every press after that.
     */
    val travelSeconds: Double = 15.0,
    /**
     * How long the next press will go on being pointless.
     *
     * Zero almost always. Non-zero in one situation: the door has been
     * stopped part way and the next press would reverse it. That press
     * repeats the command the opener's module was last given, and the
     * module drops a repeat while it is still acting on the first one -
     * so the press is not refused by anything, it simply does nothing.
     *
     * The BRIDGE decides the figure, because that is where the hardware
     * is known, and this control greys itself for exactly that long. A
     * button that looks pressable and quietly achieves nothing is the
     * fault this app has paid for most often; two places guessing at the
     * same duration would be the next one.
     */
    val withheldSeconds: Double = 0.0
) {
    val isClosed: Boolean get() = position == POSITION_CLOSED
    val isOpening: Boolean get() = position == POSITION_OPENING
    val isClosing: Boolean get() = position == POSITION_CLOSING

    companion object {
        const val POSITION_CLOSED = "closed"
        const val POSITION_STOPPED = "stopped"
        const val POSITION_OPENING = "opening"
        const val POSITION_CLOSING = "closing"
        const val POSITION_MOVING = "moving"

        const val ACTION_OPEN = "open"
        const val ACTION_STOP = "stop"
        const val ACTION_CLOSE = "close"
        const val ACTION_UNKNOWN = "unknown"
    }
}

/**
 * A press the bridge declined to perform, because the door was not what the
 * press said it was.
 *
 * Built by the bridge, not here. It is the only one that can see the door,
 * so it is the only one entitled to say what a second press will really do -
 * a recovery label this app guessed at could promise "close" over a door
 * that is about to stop partway.
 */
@Serializable
data class Interruption(
    /** "Already open". Phrased as the correction it is. */
    val message: String,
    /** open | stop | close | unknown. */
    val recoveryAction: String,
    /** "Push again to close". */
    val recoveryLabel: String,
    /**
     * How long the offer stands, straight from the bridge.
     *
     * Sent rather than agreed, because it was agreed once and the two
     * copies disagreed: a thirty-second window on the bridge against a
     * six-second notice here. The offer outlived its own notice, so a
     * driver who looked away and came back had nothing on screen telling
     * them a single press would now go through.
     *
     * The failure in the other direction is worse - a notice outliving
     * the window invites a press into a closed window and answers it with
     * a second interruption that explains nothing - which is why the
     * fallback below is short rather than generous.
     */
    val confirmSeconds: Double = FALLBACK_CONFIRM_SECONDS
) {

    /**
     * How much longer the offer is good for, once [holdMillis] of it has
     * been spent on the pause.
     *
     * Validity, and nothing else. How long any of it is SHOWN is the
     * status line's business - this once capped itself to six seconds,
     * which meant a value object describing the bridge's state was
     * reaching into how a screen renders.
     */
    fun standsForMillisAfter(holdMillis: Long): Long {
        val window = (confirmSeconds * MILLIS_PER_SECOND).toLong()
        return (window - holdMillis).coerceAtLeast(MIN_OFFER_MILLIS)
    }

    private companion object {
        /**
         * Used only when talking to a bridge too old to state its own
         * window. Deliberately shorter than any window that bridge might
         * be running: showing an offer for less time than it is good for
         * costs a driver one extra press, while showing it for longer
         * costs them a refusal they were invited into.
         */
        const val FALLBACK_CONFIRM_SECONDS = 30.0

        const val MILLIS_PER_SECOND = 1000.0

        /** A window shorter than the hold would leave nothing on screen. */
        const val MIN_OFFER_MILLIS = 3_000L

    }
}

/** A press response: the outcome, plus the resulting state in one trip. */
@Serializable
data class CommandResponse(
    val result: String,
    val door: DoorStatus,
    val interrupt: Interruption? = null,
    /**
     * How much of the pause is left, on a held press.
     *
     * Sent by the bridge rather than counted here because the client
     * being refused may not be the one that started the pause - the hold
     * binds every client, so this phone may be learning about it for the
     * first time.
     */
    val secondsRemaining: Double = 0.0
)
