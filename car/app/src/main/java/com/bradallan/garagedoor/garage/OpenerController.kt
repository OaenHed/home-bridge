package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.press.IoTController
import com.bradallan.garagedoor.press.Reply

/**
 * What a garage door opener can be asked to do.
 *
 * The verbs live here rather than on [IoTController] because they are a
 * door's, not everything's. A camera has no pulse and a door has no
 * stream, and a base interface carrying both would be shaped like
 * whichever was written first.
 */
interface OpenerController : IoTController {

    /** Ask how it is. Moves nothing. */
    suspend fun look(): Reply<DoorStatus>

    /** One pulse, exactly like the button screwed to the garage wall. */
    suspend fun pulse(pulse: Pulse): Reply<Pulsed>
}

/**
 * One press, and the pauses it asks for if things go that way.
 *
 * The pauses are standing instructions, not predictions: the caller
 * cannot know whether its press will interrupt, or whether it will lift
 * the door off the floor, so it states both policies every time and the
 * controller applies whichever fits.
 */
data class Pulse(
    /** What the press is FOR, in the controller's vocabulary, or null. */
    val intent: String?,
    /** How long NOTHING may act if this press is interrupted. */
    val holdSeconds: Double = 0.0,
    /** How long to leave it alone if this press starts it from shut. */
    val openGuardSeconds: Double = 0.0
) {

    /** What was asked for. Zeroes omitted; they are the common case. */
    fun describe(): String {
        val parts = mutableListOf("intent=${intent ?: "none"}")
        if (holdSeconds > 0.0) {
            parts += "hold=${holdSeconds}s"
        }
        if (openGuardSeconds > 0.0) {
            parts += "guard=${openGuardSeconds}s"
        }
        return parts.joinToString(" ")
    }
}

/**
 * What the door said about a pulse that reached it.
 *
 * Separate from [Reply] on purpose, and the split is the first thing
 * wiring taught us. Reply answers "did I get an answer at all" and is
 * the same for every device ever. This answers "what did the door do",
 * and it has cases no camera will ever have.
 *
 * Squashing these together would have meant [Reply.Refused] carrying a
 * door's recovery label and a countdown - which is how a general type
 * quietly becomes a door-shaped one.
 */
sealed interface Pulsed {

    /**
     * What the door did, for a trace.
     *
     * Three cases, and the compiler will not let a fourth be added
     * without answering this - which is exactly why tracing this layer
     * needs no thought: there is nowhere for an untraced outcome to
     * hide.
     */
    fun describe(): String

    /** It acted. Here is the door afterwards. */
    data class Moved(val door: DoorStatus) : Pulsed {
        override fun describe(): String = "moved -> ${door.position}"
    }

    /**
     * The door was not in the state this press assumed, so nothing
     * moved. Not a fault - this is the safety check working.
     */
    data class Interrupted(
        val door: DoorStatus,
        /** "Already open". Phrased as the correction it is. */
        val because: String,
        /** "Push again to close". What a second press would really do. */
        val offer: String,
        /** How long that offer stands. */
        val standsForSeconds: Double
    ) : Pulsed {
        override fun describe(): String =
            "interrupted: $because, offering \"$offer\" for ${standsForSeconds}s " +
                "(door ${door.position})"
    }

    /**
     * It arrived during a pause somebody opened and did nothing.
     *
     * Distinct from [Interrupted]: that one means "the door is not what
     * you think", this means "you have been told, and the pause is not
     * over". [because] may be null when the pause came from a press this
     * client never saw - another car, or the door lifting off the floor.
     */
    data class Held(
        val door: DoorStatus,
        val because: String?,
        val secondsLeft: Double
    ) : Pulsed {
        override fun describe(): String =
            "held ${secondsLeft}s left, because=${because ?: "not ours"} " +
                "(door ${door.position})"
    }
}
