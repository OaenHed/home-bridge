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
    val travelSeconds: Double = 15.0
) {
    val isClosed: Boolean get() = position == POSITION_CLOSED
    val isOpening: Boolean get() = position == POSITION_OPENING
    val isClosing: Boolean get() = position == POSITION_CLOSING

    companion object {
        const val POSITION_CLOSED = "closed"
        const val POSITION_STOPPED = "stopped"
        const val POSITION_OPENING = "opening"
        const val POSITION_CLOSING = "closing"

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
    val recoveryLabel: String
)

/** A press response: the outcome, plus the resulting state in one trip. */
@Serializable
data class CommandResponse(
    val result: String,
    val door: DoorStatus,
    val interrupt: Interruption? = null
)
