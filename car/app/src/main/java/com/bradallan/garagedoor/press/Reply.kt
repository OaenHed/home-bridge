package com.bradallan.garagedoor.press

/**
 * How a call to a controller ended. Three ways, and they are different.
 *
 * The distinction that earns its place is [Refused] against
 * [Unreachable]. Something that answered and declined is working; the
 * screen should report what it said and the control stays usable.
 * Something that never answered tells us nothing at all, and a control
 * that keeps drawing whatever it last believed over a dead link is the
 * worst thing a garage screen can do.
 *
 * Collapsing those two into "error" is how a tile ends up saying
 * "Closed" and "can't reach the garage" at the same time.
 *
 * [T] is whatever that family of device sends back - a door's state, a
 * lock's, a camera's stream. Nothing here knows which.
 */
sealed interface Reply<out T> {

    /**
     * How this ended, for a trace.
     *
     * Deliberately says nothing about the PAYLOAD. What came back is the
     * payload's own business to describe, and a Reply that tried would
     * be a second description of one fact - free, as ever, to disagree
     * with the first.
     */
    fun describe(): String

    /** It answered, and here is what it said. */
    data class Ok<out T>(val value: T) : Reply<T> {
        override fun describe(): String = "ok"
    }

    /**
     * It answered and declined. Not a fault: the thing is working and
     * has a reason, and [reason] is in words a person can read because
     * it is going on a screen.
     */
    data class Refused(val reason: String) : Reply<Nothing> {
        override fun describe(): String = "refused: $reason"
    }

    /**
     * Nothing came back. Out of range, asleep, powered off, or the
     * controller itself is gone.
     *
     * Deliberately NOT an exception. Being unable to reach a garage door
     * from a car park is an ordinary Tuesday, not an exceptional
     * circumstance, and a routine that has to catch something to handle
     * the normal case will eventually forget to.
     */
    data class Unreachable(val reason: String) : Reply<Nothing> {
        override fun describe(): String = "unreachable: $reason"
    }
}
