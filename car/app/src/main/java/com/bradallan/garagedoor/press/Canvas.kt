package com.bradallan.garagedoor.press

import com.bradallan.garagedoor.diag.Trace
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * The one surface a control draws on. One per configured device.
 *
 * Deliberately write-only from a [Press]'s side. A routine can show
 * things; it cannot read back what is there, and it cannot observe. That
 * keeps "what this control looks like" a thing that is stated rather
 * than negotiated between whoever happens to be running.
 *
 * It exists because appearance cannot live on the Press itself once
 * presses can interrupt one another. The view would be following OBJECT
 * IDENTITY: `current` is replaced during a handover, so the tile would
 * be subscribed to the outgoing object while the incoming one is already
 * working, and whatever is on screen in that window belongs to something
 * that no longer speaks for the control. With one canvas per device the
 * window does not exist - the view watches the surface, and never learns
 * that a handover happened.
 *
 * The object still owns WHAT it shows. It simply does not own where that
 * goes, which is the same distinction as a folder owning its files but
 * not owning where it is filed.
 */
interface Canvas {
    fun show(look: Appearance)
}

/**
 * A canvas the screen can watch.
 *
 * Split from [Canvas] so a routine is handed only the half it needs.
 * Nothing that draws can also observe, which is what stops a Press from
 * making a decision out of what some other Press put on the screen.
 */
class ObservedCanvas(
    initial: Appearance,
    /**
     * Every draw is recorded here, which is why this is the only place
     * tracing has to be wired in for the whole visible story to appear.
     *
     * A routine draws several times - working, then settled - and those
     * intermediate states are exactly what the hard questions have been
     * about: whether something re-triggered at the end, how long it sat
     * orange before going white. Nobody can answer that from the final
     * frame, and this is the chokepoint every frame passes through.
     *
     * Null in tests and anywhere no diagnosis is wanted.
     */
    private val trace: Trace? = null,
    /** Which control this is, so one log can carry several. */
    private val name: String = ""
) : Canvas {

    /**
     * The words [announce] put up, so [withdraw] knows whether they
     * are still its to take down.
     */
    private var greeting: String? = null

    private val shown = MutableStateFlow(initial)

    val appearance: StateFlow<Appearance> = shown.asStateFlow()

    /**
     * Offer this control, over whatever is already showing.
     *
     * The only thing here that reads before it writes, and the only
     * thing entitled to: a remark belongs to the SURFACE rather than to
     * any routine, which is why it is on this half and not on [Canvas].
     * A Press still cannot read what is there, so nothing in a routine
     * can make a decision out of what another routine drew.
     *
     * It exists because arriving home is news about the house, not
     * about the door. Nothing it says may disturb the colour, and only
     * the thing holding the current look can keep it - handing the
     * words to a Press instead would mean threading them through every
     * routine a device has, so that the one object that knows the
     * colour could repeat it.
     */
    fun announce(words: String) {
        greeting = words
        show(shown.value.saying(words))
    }

    /**
     * Take the greeting down, if it is still the one we put up.
     *
     * Says nothing about the surface - that is the [Stage]'s, claimed
     * and released by the control rather than implied by what is
     * drawn. Two separate acts, deliberately: surrendering the screen
     * by accident while meaning only to stop saying something is
     * exactly the failure this split exists to prevent.
     *
     * The check matters. A press during the offer replaces "Welcome
     * home" with "Opening...", and clearing that at the 45 second mark
     * would be this method tidying up after a routine that is still
     * running.
     */
    fun unsay() {
        if (shown.value.caption == greeting) {
            show(shown.value.unsaid())
        }
        greeting = null
    }

    override fun show(look: Appearance) {
        val previous = shown.value
        shown.value = look
        // change() drops no-ops itself, so a routine that redraws the
        // same look does not pad the log.
        trace?.change("$name look", previous.describe(), look.describe())
    }
}
