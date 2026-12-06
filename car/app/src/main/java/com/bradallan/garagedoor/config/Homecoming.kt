package com.bradallan.garagedoor.config

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Bundle
import androidx.core.content.ContextCompat
import com.bradallan.garagedoor.diag.Trace
import com.bradallan.garagedoor.net.Presence
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch

/**
 * Notices getting home, while the app is open.
 *
 * **Only while the app is open, and that is the product rather than a
 * shortcut.** On a car "the app is on the centre screen during the drive
 * home" is an ordinary state; on a phone it is a fiction. The background
 * version needs `ACCESS_BACKGROUND_LOCATION`, a Play disclosure, a form
 * and a review, and it is a decision to take later once there is
 * evidence this is useful. See docs/GEOFENCE.md.
 *
 * It samples, feeds each device's fence, and hands any arrival to that
 * device's chosen response. It decides nothing about what an arrival
 * MEANS: the geometry is [Fence]'s, the veto is [Homeward]'s, and the
 * response is the device's.
 *
 * **Debug builds only, by construction**, exactly as the survey is: the
 * location permission is declared in the debug manifest and nowhere
 * else, so Declared.location is false in a release build and nothing
 * ever asks. docs/PRIVACY.md says the shipped app requests no location
 * permission, and that stays true until the owner decides to ship this -
 * which is a Play Data safety decision, not a code change.
 *
 * **No coordinates are logged.** Fixes are compared against a stored
 * centre and thrown away. A trace gets pasted into chats; a house's
 * latitude does not belong in one.
 */
class Homecoming(
    private val context: Context,
    /**
     * One per enabled device that has a fence set.
     *
     * A list rather than a lookup: a watch is cheap, fences are per
     * device on purpose - a garage you want at a hundred metres, a front
     * door lock only when you are at it - and nothing here cares which
     * device is which.
     */
    private val watching: List<Homeward>,
    private val presence: Presence,
    private val trace: Trace? = null
) {

    /**
     * Made per RUN. A cancelled scope stays cancelled, and this is
     * started and stopped every time the screen comes and goes - the
     * same fault the survey had, where a second run silently never
     * probed the LAN at all.
     */
    private var scope: CoroutineScope? = null

    var running: Boolean = false
        private set

    private val listener = object : LocationListener {
        override fun onLocationChanged(fix: Location) = consider(fix)

        @Deprecated("Required by the API level this app still supports")
        override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) {
        }

        override fun onProviderEnabled(provider: String) {}
        override fun onProviderDisabled(provider: String) {}
    }

    /**
     * Suppressed for the reason Survey.start is: lint reads the RELEASE
     * manifest, where the permission is deliberately absent, and it is
     * right to say so. What it cannot see is that nothing calls this in
     * a build that does not declare it, and that the call is guarded at
     * runtime anyway. Declaring a location permission in the shipped app
     * to quiet the check would be the opposite of the point.
     */
    @SuppressLint("MissingPermission")
    fun start() {
        if (running || watching.isEmpty()) {
            return
        }
        if (ContextCompat.checkSelfPermission(
                context, Manifest.permission.ACCESS_FINE_LOCATION
            ) != PackageManager.PERMISSION_GRANTED
        ) {
            // Not a failure. A fence is set up by somebody who granted
            // this and can be left set up by somebody who revoked it.
            trace?.note("homecoming: no location permission - not watching")
            return
        }

        running = true
        scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
        // Each watch starts out knowing nothing about which side it is
        // on, so the first fix of a session is never a crossing - see
        // Fence.inside. Otherwise opening the app at home would announce
        // an arrival to somebody who had been there all day.
        watching.forEach { it.forget() }

        val locations = context.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        try {
            locations.requestLocationUpdates(
                LocationManager.GPS_PROVIDER, SAMPLE_MILLIS, 0f, listener
            )
            trace?.note("homecoming: watching ${watching.size} fence(s)")
        } catch (refused: SecurityException) {
            running = false
        } catch (missing: IllegalArgumentException) {
            trace?.note("homecoming: no GPS on this device")
            running = false
        }
    }

    fun stop() {
        if (!running) {
            return
        }
        running = false
        try {
            val locations =
                context.getSystemService(Context.LOCATION_SERVICE) as LocationManager
            locations.removeUpdates(listener)
        } catch (refused: SecurityException) {
            // Nothing was listening. Nothing to tidy.
        }
        scope?.cancel()
        scope = null
    }

    /**
     * One fix, offered to every watch.
     *
     * The LAN probe is asked ONCE per fix however many fences cross on
     * it, and only if one does. Three doors in one house are one
     * question about where the phone is, not three.
     */
    private fun consider(fix: Location) {
        val where = Place(fix.latitude, fix.longitude)
        val accuracy = fix.accuracy
        scope?.launch {
            var asked: Boolean? = null
            val alreadyHome: suspend () -> Boolean = {
                asked ?: presence.atHome().also { asked = it }
            }
            watching.forEach { watch -> watch.sees(where, accuracy, alreadyHome) }
        }
    }

    private companion object {
        /**
         * Fast enough to catch a crossing, slow enough to be ordinary.
         *
         * A car turning onto the street at 50 km/h covers 40 m between
         * fixes, so a 75 m fence is seen within half its radius of the
         * line. Anything slower risks being in the driveway before the
         * app has noticed; anything faster is a battery cost for
         * precision a fence measured in tens of metres cannot use.
         */
        private const val SAMPLE_MILLIS = 3_000L
    }
}
