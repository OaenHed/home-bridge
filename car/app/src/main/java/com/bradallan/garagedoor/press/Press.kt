package com.bradallan.garagedoor.press

/**
 * What one control is doing. Exactly one of these per configured device.
 *
 * [interrupt] is the only way in. The handler that notices a press is
 * dumb - it calls this and keeps whatever comes back - and every
 * decision is inside the objects:
 *
 *     current = current.interrupt()
 *
 * A routine runs to completion inside [interrupt]: it sends whatever it
 * sends, waits, draws what happened, sits out any pause, and returns the
 * object that should receive the NEXT press. A state never replaces
 * itself - when a routine finishes it simply waits to be interrupted
 * again. Nothing ticks these and nothing polls them.
 *
 * **It is genuinely async, and that is not a detail.** [interrupt] can
 * be called while a routine is still running - that is what the word
 * means, and a version that could not be would be a queue with a
 * misleading name. The routine then decides for itself: stop the door,
 * flash, refuse, and return either itself or something better suited.
 * That this project's current flow happens to look serial is a
 * coincidence of the garage door; an incoming doorbell call has no press
 * to hang off at all.
 *
 * **These encode BELIEF, not truth.** What the door is really doing is
 * deliberately not modelled here. The controller is robust to a caller
 * being wrong, so a second synchronised copy of reality in the client
 * buys nothing and is the thing that drifts. Everything this replaces -
 * `holding`, `interruption`, `busy`, `isTransitioning` and three
 * coroutine jobs - was exactly that copy, kept in five pieces that could
 * disagree with each other.
 *
 * Implementations are device-agnostic: one represents a press behaviour,
 * not a door. "At rest", "working", "refused" are shapes a lock and a
 * gate use as readily as a garage.
 */
interface Press {

    /**
     * The control was pressed. Returns whoever should receive the next
     * press.
     *
     * May construct another Press and call its [interrupt], handing the
     * rest of the work over, and return whatever that produced.
     *
     * **What happens when two of these are in flight is the
     * implementation's business, not this interface's.** There is no
     * right answer to it in general: one routine may cancel itself and
     * let the interrupting call speak, another may run to the end and
     * return itself, another may hand over to something else entirely.
     * Each decides, which is the whole point of putting the decision in
     * an object.
     *
     * So the contract is only that every call returns something. The
     * handler assigns whatever comes back and does not arbitrate - and
     * because every routine draws to one canvas per device, the screen
     * is correct regardless of which answer lands in that slot last.
     */
    suspend fun interrupt(): Press

    /**
     * A chance to re-check what is believed, WITHOUT acting.
     *
     * Issued when the screen comes back to the foreground, which is a
     * user arriving rather than a loop - nothing polls. It exists
     * because a single transient failure used to latch: with nothing
     * polling, a control showing "can't reach the garage" had no path
     * back except a press, which is exactly what somebody reading that
     * message will not risk.
     *
     * **It must never be able to act.** A refresh that could pulse
     * would be a garage door opened by bringing an app to the
     * foreground. That is not guaranteed by anybody remembering it
     * here: it holds because the only implementation that does anything
     * runs a routine that has no pulse in it at all.
     *
     * Declining is the default and is usually right. A routine that is
     * mid-flight has better information than any read would give it, and
     * a device with nothing behind it has nothing to re-check. Returning
     * [this] means "I am still the one who speaks for this control".
     */
    suspend fun refresh(): Press = this

    /**
     * The device got home, and nobody pressed anything.
     *
     * The EVENT half of the geofence split - see docs/GEOFENCE.md. A
     * crossing is offered to whoever currently speaks for the control,
     * which decides what arriving means for this kind of device: a
     * garage door might make its next press cheaper to reach, a lock
     * might quite reasonably do nothing at all.
     *
     * **It must never be able to act**, and for a harder reason than
     * [refresh] has. A refresh follows somebody picking the app up; this
     * follows a CAR MOVING, so an implementation that pulsed would be a
     * garage door opened by driving past the house. Nothing in this
     * project overrides it today, which is why the only thing a
     * crossing currently does is say so on the status line.
     *
     * Declining - returning [this] - is the default and says the device
     * has nothing to do about where it is.
     */
    suspend fun arrived(): Press = this

    /**
     * Who answers for this control while [interrupt] is running.
     *
     * Without this, a routine is unreachable for as long as it runs:
     * the handler only learns of a successor when interrupt RETURNS, so
     * a press landing during a twelve-second traverse would be answered
     * by the state the previous press started from - which is not
     * interruptible at all, whatever the method is called.
     *
     * Default [this], which is right for anything that does its work
     * and answers for itself. A state whose job is to START something
     * else returns that something, so the press after it reaches the
     * thing actually doing the work.
     */
    fun inCharge(): Press = this

    /**
     * What to call this in a trace. Its own business, deliberately.
     *
     * The alternative is a ladder of type checks somewhere else deciding
     * what each routine is called, which is the shape that goes stale the
     * first time somebody adds a Press and forgets the ladder. An object
     * that knows what it is can say so.
     *
     * The default is the class name, which is right for the states whose
     * name IS the whole story - at rest, inert. A routine with something
     * worth adding overrides it.
     */
    fun describe(): String = this::class.simpleName ?: "Press"
}
