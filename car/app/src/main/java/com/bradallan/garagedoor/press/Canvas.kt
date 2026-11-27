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

    private val shown = MutableStateFlow(initial)

    val appearance: StateFlow<Appearance> = shown.asStateFlow()

    override fun show(look: Appearance) {
        val previous = shown.value
        shown.value = look
        // change() drops no-ops itself, so a routine that redraws the
        // same look does not pad the log.
        trace?.change("$name look", previous.describe(), look.describe())
    }
}
