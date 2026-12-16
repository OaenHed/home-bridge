package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.press.Control
import com.bradallan.garagedoor.press.Extent
import com.bradallan.garagedoor.press.Dwell
import kotlinx.coroutines.delay

/**
 * What a device does about having arrived home.
 *
 * The fence is the same for every device and belongs to the base class;
 * what a crossing MEANS is the device's own business. That split is the
 * whole shape of docs/GEOFENCE.md, and this is the seam it happens on.
 *
 * Two answers are offered, and a device picks one by overriding
 * [DeviceConfig.arrival]:
 *
 *   - [Announce] says so on the status line and changes nothing. The
 *     default, and what every device currently picks.
 *   - [Event] hands the crossing to whoever speaks for the control,
 *     which decides - the hook a device uses when saying so is not
 *     enough.
 *
 * **Neither of them acts.** That is the decision the rest of the design
 * hangs off: a fence large enough to be usable covers a road driven
 * past without stopping, and the door would be opening because a DEVICE
 * arrived rather than because a person decided. An offer costs a glance
 * when it is wrong.
 *
 * It is handed the [Control] rather than built around one because a
 * Control is built FROM a device's choices - taking one as a constructor
 * argument would be a cycle, and the thing that arrives is the control
 * anyway.
 */
interface Arrival {

    /** The fence agreed, and the LAN did not contradict it. */
    suspend fun arrived(control: Control)

    /** What to call this in a trace. */
    fun describe(): String = this::class.simpleName ?: "Arrival"
}

/**
 * Puts the device in front of whoever arrived.
 *
 * The control takes the whole grid - one glyph at nine slots' worth of
 * size, its name, and "Welcome home" - and holds it while an arrival is
 * worth acting on. On Android Automotive a system toast is the wrong
 * instrument, because surfacing anything while driving is governed by
 * distraction rules; a control the app already owns, drawn large enough
 * to hit without looking for it, is both allowed and the right size for
 * the job.
 *
 * A caption under a grid of nine identical squares was the first
 * attempt and was not an offer at all - it was a notification nobody
 * would act on from a driver's seat. The whole point of noticing an
 * arrival is that the door is one press away when you look up.
 */
class Announce(
    private val words: String,
    /**
     * How long the offer stands before it takes itself down.
     *
     * The device's own figure - see Geofence.highlightMillis - handed
     * in rather than looked up, because an Arrival has no settings and
     * should not grow any.
     */
    private val holdMillis: Long
) : Arrival {

    /**
     * Put it up, sit out its welcome, take it down.
     *
     * The same shape as every routine in `press`: it runs to the end
     * and returns when there is nothing left to do, rather than
     * arranging for something to happen later. Nothing ticks it and
     * nothing polls it.
     *
     * **The withdrawal is why this suspends at all**, and it is not
     * decoration. The offer used to be put up and left up: `offering`
     * stayed set for the life of the control while the VIEW kept a
     * private timer deciding whether to honour it. The two could not
     * disagree visibly - the screen looked right - but the next arrival
     * built an identical look, so the view's timer never re-armed and
     * the offer was silently skipped. One ignored arrival latched the
     * following one off.
     *
     * [Control.withdraw] declines if anything else has drawn since, so
     * the ordinary ending - somebody presses the offer and the press
     * draws over it - still happens by replacement, with nothing here
     * having to know it did.
     */
    override suspend fun arrived(control: Control) {
        control.announce(words)
        // SLOTS, not SCREEN: a garage wants a target it can be hit on,
        // and one glyph at nine slots' size already is one. Taking the
        // heading and the caption as well would cost the words that
        // say WHICH device is greeting you - the half that stops
        // "Welcome home" being about any of nine squares.
        //
        // [holdMillis] is passed to the claim and then waited on
        // below: ONE figure, used twice, so the line the surface draws
        // and the moment this releases cannot drift apart.
        control.take(Extent.SLOTS, Dwell.Timed(holdMillis))
        try {
            delay(holdMillis)
        } finally {
            // Also on cancellation - the screen going away must not
            // leave the control asking for a surface it will not get.
            control.withdraw()
        }
    }
}

/**
 * Hands it to the device, which decides.
 *
 * Nothing overrides [com.bradallan.garagedoor.press.Press.arrived] yet,
 * so a device choosing this today gets silence - and that is worth
 * being exact about rather than hiding. This is the named, reachable
 * hook for the device that wants one, with the arbitration already
 * settled where it has to be (see Control.notice): a crossing landing
 * during a press is dropped, and nothing a crossing reaches is allowed
 * to act.
 */
class Event : Arrival {

    override suspend fun arrived(control: Control) {
        control.notice()
    }
}
