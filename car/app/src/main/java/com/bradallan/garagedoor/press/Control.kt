package com.bradallan.garagedoor.press

import com.bradallan.garagedoor.diag.Trace
import kotlinx.coroutines.flow.StateFlow

/**
 * One control: its canvas, and whatever [Press] currently speaks for it.
 *
 * This is the dumb handler. Its whole job is to interrupt and let the
 * objects sort things out - it reads nothing, decides nothing, and has
 * no idea what kind of device it is holding.
 *
 * One of these per configured device.
 */
class Control(
    /** Stable key for settings and slot order. Never shown to anyone. */
    val id: String,
    /** What the owner calls it, and the word a caption opens with. */
    val name: String,
    /** The hairline glyph. Fixed per device; only its colour moves. */
    @androidx.annotation.DrawableRes val glyph: Int,
    /**
     * A mark worn on that glyph, or null. The device's answer, carried
     * rather than worked out here - see Configurable.badge.
     */
    @androidx.annotation.DrawableRes val badge: Int? = null,
    private val canvas: ObservedCanvas,
    startup: Press,
    /**
     * Records that a press arrived and which object answered for it.
     *
     * The successor chain IS the state machine here - interrupt() returns
     * whoever speaks for the control next - so the handover is the single
     * most informative thing this app does, and it was previously
     * invisible. "Did the press land at all" and "what was in charge when
     * it did" are the two questions that cost the most time, and both are
     * answered by one line each.
     */
    private val trace: Trace? = null
) {

    /**
     * Written from whichever coroutine finishes a routine, read by the
     * next press. Volatile because two interrupts can genuinely be in
     * flight - that is what the word means - and the handler does not
     * arbitrate between them.
     *
     * Whichever assigns last wins, and that is safe precisely because
     * the screen is driven by the canvas rather than by this field: the
     * worst a lost race costs is that the next press is offered by the
     * wrong object, and the routines decide between themselves what to
     * do about that.
     */
    @Volatile
    private var current: Press = startup

    /**
     * Whether a press is running right now.
     *
     * This is NOT a return of the state this design deleted. That was
     * five pieces of DOOR BELIEF - holding, interruption, busy,
     * transitioning, reachable - each computed somewhere different and
     * free to disagree about one fact. This is the handler's own
     * activity, known only here, and nothing else describes it.
     *
     * It earns its place because [current] is not assigned until a
     * routine finishes, so during a twelve-second traverse it still
     * points at the state the press STARTED from. A refresh arriving
     * then would ask that state to re-read, and a read mid-travel draws
     * "Closed" over a door that is halfway open - the one lie this
     * screen must never tell. Arbitrating two different kinds of
     * incoming event is a handler's job, which is why it is done here
     * rather than inside a routine that cannot see the other one.
     */
    @Volatile
    private var pressing: Boolean = false

    /** What the screen draws. The canvas, never the current object. */
    val appearance: StateFlow<Appearance> = canvas.appearance

    /**
     * Something pressed it. Startup is the same thing: the system issues
     * one of these so a device with work to do at startup does it
     * through a Press like everything else, rather than in a conditional
     * inside a screen.
     */
    suspend fun press() {
        val answering = current
        trace?.note("$name pressed, ${answering.describe()} answering")
        // Published BEFORE the work starts, so a press arriving during
        // it reaches the routine rather than the state that launched it.
        // That is what makes interrupt() live up to its name.
        val routine = answering.inCharge()
        current = routine
        pressing = true
        try {
            current = routine.interrupt()
        } finally {
            // In a finally because a cancelled routine must not leave
            // the control permanently unrefreshable.
            pressing = false
        }
        trace?.change("$name press", routine.describe(), current.describe())
    }

    /**
     * Somebody pressed it while it was refusing presses.
     *
     * Recorded and otherwise ignored - the control stays greyed and
     * nothing is queued, which is the rule a withheld press has always
     * followed. What changes is that it stops being INVISIBLE.
     *
     * A disabled control fires no callback, so an attempt on one left
     * no mark anywhere: not in the trace, not on the bridge, nowhere.
     * That cost a real diagnosis. A door was opened and stopped, the
     * owner was certain the stop came within three seconds, and every
     * log said six - because the first tap landed in the two-second
     * guard after a press that lifts the door off the floor, and
     * vanished. Six seconds of travel is what the bridge then had to
     * reason about, and everything downstream inherited it.
     *
     * One line costs nothing and makes the next occurrence a fact
     * rather than a reconstruction.
     */
    fun ignored() {
        trace?.note("$name pressed while withheld - ignored")
    }

    /**
     * Offer this control to whoever is looking.
     *
     * The ANNOUNCE half of the geofence split - see docs/GEOFENCE.md.
     * The control takes the surface, says [words], and keeps everything
     * else: no object changes hands, no colour moves, and it is as
     * pressable afterwards as it was before. Nothing about the DEVICE
     * has changed - it is simply being put in front of somebody who has
     * just arrived, with one press between them and the door.
     *
     * It ends on its own: the surface holds it for a while, and any
     * press draws a new look over it.
     */
    fun announce(words: String) {
        canvas.announce(words)
    }

    /**
     * Something happened that nobody did. Offer it to whoever speaks for
     * the control.
     *
     * The EVENT half, and the arbitration is the same as [refresh]'s and
     * for the same reason: a routine mid-flight knows more about this
     * device than any outside event does, and the object that would
     * answer during one is the state the press STARTED from. So a
     * crossing that lands during a press is dropped rather than queued -
     * a fence will say so again on the next fix, and the alternative is
     * a twelve-second-old piece of news arriving after the door has
     * finished moving.
     */
    suspend fun notice() {
        if (pressing) {
            return
        }
        val answering = current
        current = answering.arrived()
        trace?.change("$name arrived", answering.describe(), current.describe())
    }

    /**
     * The screen came back. Ask the control to re-check, never to act.
     *
     * Declined outright while a press is running, because a routine
     * already knows more than a read would tell it, and because the
     * object that would answer is the one the press started from rather
     * than the one in charge.
     */
    suspend fun refresh() {
        if (pressing) {
            return
        }
        val answering = current
        current = answering.refresh()
        // change() says nothing when a refresh was declined, which is
        // most of them - a resume is frequent and silence is correct.
        trace?.change("$name refresh", answering.describe(), current.describe())
    }
}
