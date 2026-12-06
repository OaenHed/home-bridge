package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.diag.Trace
import com.bradallan.garagedoor.press.Control

/**
 * One device, its fence, and what it does about getting home.
 *
 * The three pieces are decided in three different places - the fence is
 * the owner's, the response is the device's, the control is the live
 * half the screen holds - and this is the one object that has all three.
 * Nothing else needs them together.
 *
 * **The LAN veto lives here**, and it is the part that cannot be
 * inferred from geometry. A fix wobbling across the line while the car
 * sits on the driveway is geometrically an arrival and is obviously not
 * one; what tells the two apart without another permission is whether
 * the bridge was already answering. On a real approach the phone is
 * still on mobile data and some thirty metres from rejoining the house
 * network (measured - see docs/GEOFENCE.md), so the probe fails and the
 * arrival stands. Sitting at home it succeeds, and the wobble is
 * swallowed.
 *
 * That is also the rule that sizes the fence: it must be BIGGER than the
 * wifi, or the veto eats the arrivals it was meant to protect.
 *
 * Which way the failure falls is deliberate. A phone on a network that
 * cannot reach the Pi at all reads as away, so the veto permits an
 * arrival it might have suppressed - harmless for something that only
 * offers, and one more reason it does not act.
 */
class Homeward(
    private val control: Control,
    private val fence: Fence,
    private val arrival: Arrival,
    private val trace: Trace? = null
) {

    /**
     * Feed it a fix.
     *
     * [alreadyHome] is asked only when the geometry says something
     * happened, which is almost never - a probe per fix would be a
     * request every second or two at a bridge that is answering nothing
     * else. It is a function rather than a value so the question is put
     * at the moment it matters: "was the bridge reachable BEFORE this
     * crossing" and "is it reachable now" are the same question only
     * while the fence is outside the wifi.
     */
    suspend fun sees(where: Place, accuracyMetres: Float, alreadyHome: suspend () -> Boolean) {
        val crossing = fence.sees(where, accuracyMetres) ?: return
        if (crossing == Crossing.LEFT) {
            // Worth a line and nothing else. Leaving is what makes the
            // NEXT arrival possible, and it is the state the fence keeps
            // rather than an event anybody wants reported.
            trace?.note("${control.name}: left the fence")
            return
        }

        if (alreadyHome()) {
            trace?.note("${control.name}: crossed in, but the bridge was already answering")
            return
        }

        trace?.note("${control.name}: arrived, ${arrival.describe()}")
        arrival.arrived(control)
    }

    /** The geometry stopped applying - the fence was edited under us. */
    fun forget() {
        fence.forget()
    }
}
