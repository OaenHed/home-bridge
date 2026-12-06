package com.bradallan.garagedoor.diag

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.Build
import android.os.Bundle
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import androidx.compose.runtime.mutableStateOf
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlin.math.roundToInt

/**
 * A walk, measured, so a geofence can be designed from numbers rather
 * than from what GPS is supposed to do.
 *
 * Three questions, and none of them can be answered from a desk:
 *
 *   - How accurate is a fix at THIS house? Open sky is 3-8m and a
 *     driveway between two buildings can be 30m with a consistent bias.
 *     The spread at one address is the only figure a radius can be
 *     chosen from.
 *   - Where on the approach does the LAN take over? Rejoining the home
 *     network is a free, permission-free "I am home" - but it happens
 *     late, and how late is the whole question.
 *   - How long after the screen wakes is a fix worth trusting? The first
 *     one is often hundreds of metres out.
 *
 * **No coordinates are recorded.** Only the accuracy, the provider, and
 * the distance from wherever the survey was started. A trace gets pasted
 * into chats and bug reports; a house's latitude does not belong in one.
 *
 * **Debug builds only, by construction.** The location permission is
 * declared in the debug manifest and nowhere else, so in a release build
 * this class cannot run and the control that starts it is not offered -
 * see [isAvailableIn]. The shipped app still requests no location
 * permission at all, which is what docs/PRIVACY.md says and what it will
 * go on saying until a geofence actually exists.
 */
class Survey(
    private val context: Context,
    private val trace: Trace,
    /** Read fresh: the address can change under a running survey. */
    private val lanAddress: () -> String,
    private val http: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(2, TimeUnit.SECONDS)
        .readTimeout(2, TimeUnit.SECONDS)
        .build()
) {

    /**
     * Made per RUN, not once per Survey.
     *
     * stop() cancels it, and a cancelled scope stays cancelled - so a
     * second survey in the same sitting silently never probed the LAN
     * and reported "never answered" over a bridge that was answering
     * fine. Anybody measuring a walk stops and starts more than once.
     */
    private var scope: CoroutineScope? = null

    private var startedAt: Long = 0L

    /**
     * Where distances are measured from - and NOT simply the first fix.
     *
     * The first callback after start() is usually the coarse one: a
     * cached network-provider position good to tens of metres, which
     * arrives immediately because it was already lying around. Taking
     * that as the origin put the zero mark somewhere down the road, and
     * the first honest GPS fix then read "25m from start" to somebody
     * standing still.
     *
     * So the origin waits for a fix worth building on. Until one
     * arrives the distance is reported as zero, which is true of a
     * survey that has not started measuring yet.
     */
    private var origin: Location? = null
    private var lastLogged: Long = 0L
    private var lastProbed: Long = 0L

    /** Everything seen, for the summary that is the real output. */
    private val accuracies = mutableListOf<Float>()
    private var firstTrustedAt: Long? = null
    private var firstLanAt: Long? = null
    private var lanDistance: Int? = null

    @Volatile
    private var lanReachable: Boolean? = null

    /**
     * One probe at a time, and a change believed only when it repeats.
     *
     * Both of these are fixes for the same observed fault: walking away
     * from the house, the line said OUT OF RANGE and then IN RANGE a
     * second later while still walking away.
     *
     * TWO CAUSES, and they compound. Probes were fired on a timer and
     * each one launched its own coroutine, so a slow success from
     * inside the house could land AFTER a quick failure from outside it
     * - last writer wins, and the last writer was the oldest question.
     * And the edge of wifi range genuinely flaps: a phone deciding
     * whether it can still hear an access point really does change its
     * mind, several times, over a few steps.
     *
     * So: never more than one question outstanding, and an answer has
     * to be given twice before it counts. The flaps are still recorded
     * - how unstable the edge is turns out to be worth knowing - they
     * just no longer move the state or buzz the phone.
     */
    @Volatile
    private var probing = false

    @Volatile
    private var candidate: Boolean? = null
    private var agreed = 0
    private var flaps = 0

    var running: Boolean = false
        private set

    /**
     * The last sample, for a screen to watch.
     *
     * Compose state rather than a getter, so reading it subscribes -
     * the same rule every setting here follows, and for the same
     * reason: a value nothing is told about is a value nothing redraws
     * for.
     *
     * It exists because of the walk this was built for. The log is
     * written to a file and shown newest-first, but the panel does not
     * refresh under its own steam, so somebody standing at the end of
     * the road had no way to tell whether they had gone far enough to
     * turn round.
     */
    val latest = mutableStateOf<Reading?>(null)

    /** What one sample looks like to a screen. No coordinates. */
    data class Reading(
        val elapsed: String,
        val provider: String,
        val accuracyMetres: Float,
        val metresFromStart: Int,
        val lanReachable: Boolean?,
        /** wifi, cell, none - which network the probe went over. */
        val transport: String
    )

    private val listener = object : LocationListener {
        override fun onLocationChanged(fix: Location) = record(fix)

        // Required on API 29 and below, and deprecated above. Empty on
        // purpose: provider availability is not what is being measured.
        @Deprecated("Required by the API level this app still supports")
        override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) {
        }

        override fun onProviderEnabled(provider: String) {}
        override fun onProviderDisabled(provider: String) {}
    }

    /**
     * Suppressed because lint is reading the RELEASE manifest, where the
     * permission is deliberately absent - see the class note. It is
     * right that it is absent and right that lint says so; what lint
     * cannot see is that the control which calls this is not drawn in a
     * build that does not declare it, and that the call below is guarded
     * at runtime regardless. The alternative is declaring a location
     * permission in the shipped app to keep a check quiet, which is the
     * opposite of what the check is for.
     */
    @SuppressLint("MissingPermission")
    fun start() {
        if (running) {
            return
        }
        running = true
        scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
        startedAt = System.currentTimeMillis()
        origin = null
        // Everything that gates on elapsed time has to go back to zero
        // with the clock it is measured against. Left over from a
        // previous run, these are in the future and every sample is
        // judged "too soon to log" - which is a survey that records a
        // summary and no evidence.
        lastLogged = 0L
        lastProbed = 0L
        probing = false
        candidate = null
        agreed = 0
        flaps = 0
        lanReachable = null
        accuracies.clear()
        firstTrustedAt = null
        firstLanAt = null
        lanDistance = null
        trace.note("survey: started - accuracy and LAN only, no coordinates")

        // Asked here, immediately before the call that needs it, rather
        // than trusted from the caller. It is the honest guard - a
        // survey started without permission should say so rather than
        // sit there recording nothing - and it is also what lets lint
        // see that the call below is protected.
        if (ContextCompat.checkSelfPermission(
                context, Manifest.permission.ACCESS_FINE_LOCATION
            ) != PackageManager.PERMISSION_GRANTED
        ) {
            trace.note("survey: no location permission - nothing to record")
            running = false
            return
        }

        val locations = context.getSystemService(Context.LOCATION_SERVICE) as LocationManager

        // Both providers, tagged in every line. Which one is answering is
        // itself a finding: network positioning indoors is 20-50m and
        // will quietly stand in for GPS without saying so.
        for (provider in listOf(LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER)) {
            try {
                locations.requestLocationUpdates(provider, SAMPLE_MILLIS, 0f, listener)
            } catch (refused: SecurityException) {
                trace.note("survey: $provider refused - permission not granted")
            } catch (missing: IllegalArgumentException) {
                trace.note("survey: $provider is not on this device")
            }
        }
    }

    fun stop() {
        if (!running) {
            return
        }
        running = false
        latest.value = null
        try {
            val locations =
                context.getSystemService(Context.LOCATION_SERVICE) as LocationManager
            locations.removeUpdates(listener)
        } catch (refused: SecurityException) {
            // Nothing to remove, which is not a problem worth reporting.
        }
        summarise()
        scope?.cancel()
        scope = null
    }

    private fun record(fix: Location) {
        val now = System.currentTimeMillis()
        val since = now - startedAt
        val accuracy = fix.accuracy
        val first = origin
        if (first == null && accuracy <= TRUSTED_METRES) {
            origin = fix
            trace.note("survey: measuring from here, ${clock(since)}, +/-%.0fm".format(accuracy))
        }
        val metres = first?.distanceTo(fix)?.roundToInt() ?: 0

        accuracies += accuracy
        if (firstTrustedAt == null && accuracy <= TRUSTED_METRES) {
            firstTrustedAt = since
        }

        latest.value = Reading(
            elapsed = clock(since),
            provider = fix.provider ?: "?",
            accuracyMetres = accuracy,
            metresFromStart = metres,
            lanReachable = lanReachable,
            transport = transport()
        )

        probe(since, metres)

        // Every other second. A fix a second for a ten-minute walk would
        // evict everything else from a log that holds three hundred lines.
        if (since - lastLogged < LOG_EVERY_MILLIS && lastLogged != 0L) {
            return
        }
        lastLogged = since
        trace.note(
            "survey %s %s +/-%.0fm %dm from start, %s, lan %s".format(
                clock(since), fix.provider ?: "?", accuracy, metres,
                transport(), lanWord()
            )
        )
    }

    private fun answers(address: String): Boolean {
        return try {
            http.newCall(
                Request.Builder().url("$address/api/health").get().build()
            ).execute().use { it.isSuccessful }
        } catch (error: IOException) {
            false
        } catch (error: Exception) {
            false
        }
    }

    /**
     * Believe an answer only when it repeats, then act on the change.
     *
     * Confirmations are cheap here - a walk lasts minutes and this
     * costs one extra probe interval - and the alternative is a phone
     * that buzzes in somebody's pocket every time an access point at
     * the edge of its range changes its mind.
     */
    private fun settle(reachable: Boolean, since: Long, metres: Int) {
        if (reachable == candidate) {
            agreed++
        } else {
            candidate = reachable
            agreed = 1
            if (lanReachable != null && reachable != lanReachable) {
                flaps++
            }
        }
        if (agreed < CONFIRMATIONS || reachable == lanReachable) {
            return
        }

        val was = lanReachable
        lanReachable = reachable
        if (reachable && firstLanAt == null) {
            firstLanAt = since
            lanDistance = metres
            trace.note("survey: LAN first answered at ${clock(since)}, ${metres}m from start")
        }
        trace.note(
            "survey: LAN " + (if (reachable) "back in range" else "out of range") +
                " at ${clock(since)}, ${metres}m from start, on ${transport()}"
        )
        // Only once it is believed. The point of the buzz is that it
        // means something.
        if (was != null) {
            buzz()
        }
    }

    /**
     * One short pulse. Not a notification: a notification while walking
     * is a thing to be read, and this is a thing to be felt.
     *
     * Suppressed for the same reason start() is - VIBRATE is declared
     * in the debug manifest and nowhere else, and the shipped app has
     * no business asking for it. The try/catch is the real guard.
     */
    @SuppressLint("MissingPermission")
    private fun buzz() {
        try {
            val vibrator = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                val manager = context.getSystemService(Context.VIBRATOR_MANAGER_SERVICE)
                    as VibratorManager
                manager.defaultVibrator
            } else {
                @Suppress("DEPRECATION")
                context.getSystemService(Context.VIBRATOR_SERVICE) as Vibrator
            }
            vibrator.vibrate(
                VibrationEffect.createOneShot(180, VibrationEffect.DEFAULT_AMPLITUDE)
            )
        } catch (missing: Exception) {
            // A phone with no vibrator, or a build without the
            // permission. The line in the log is the real record; this
            // was only ever a convenience.
        }
    }

    /**
     * Which network a probe would go over.
     *
     * Added because "it took a long time to come back in range" is two
     * different findings wearing one coat: the phone had not rejoined
     * the wifi yet, or it had and the bridge still was not answering.
     * ACCESS_NETWORK_STATE is already held for other reasons, so this
     * costs nothing and tells the two apart.
     */
    private fun transport(): String {
        return try {
            val connectivity =
                context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
            val capabilities =
                connectivity.getNetworkCapabilities(connectivity.activeNetwork)
            when {
                capabilities == null -> "no net"
                capabilities.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "wifi"
                capabilities.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> "cell"
                else -> "other"
            }
        } catch (missing: Exception) {
            "?"
        }
    }

    private fun lanWord(): String = when (lanReachable) {
        true -> "yes"
        false -> "no"
        null -> "?"
    }

    /**
     * Does the bridge answer on its LAN address?
     *
     * /api/health needs no credential, which is what makes this usable
     * as a presence signal: no token, no permission, no wifi API - and
     * reading the SSID would have needed the very location permission
     * this is trying to do without.
     */
    private fun probe(since: Long, metres: Int) {
        if (probing) {
            // Out of range, a probe takes as long as its timeout, which
            // is longer than the interval between them. Asking again
            // while one is outstanding is how they overtake each other.
            return
        }
        if (since - lastProbed < PROBE_EVERY_MILLIS && lastProbed != 0L) {
            return
        }
        lastProbed = since
        probing = true
        // EVERY known LAN address, not just the first. The question is
        // "is this device at home", and a house with two networks has
        // two answers to it - taking only the first measures which
        // network the phone happened to join.
        val addresses = lanAddress().split(",")
            .map { it.trim().trimEnd('/') }
            .filter { it.isNotEmpty() }
        if (addresses.isEmpty()) {
            probing = false
            return
        }
        scope?.launch {
            val reachable = addresses.any { answers(it) }
            settle(reachable, since, metres)
            probing = false
        }
    }

    /** The part worth reading. The per-sample lines are the evidence. */
    private fun summarise() {
        if (accuracies.isEmpty()) {
            trace.note("survey: stopped with no fixes - was location switched on?")
            return
        }
        val sorted = accuracies.sorted()
        val median = sorted[sorted.size / 2]
        trace.note(
            "survey: %d fixes, best %.0fm, median %.0fm, worst %.0fm".format(
                sorted.size, sorted.first(), median, sorted.last()
            )
        )
        trace.note(
            "survey: first fix within ${TRUSTED_METRES.toInt()}m after " +
                (firstTrustedAt?.let { clock(it) } ?: "never")
        )
        trace.note(
            "survey: LAN " + (firstLanAt?.let {
                "answered at ${clock(it)}, ${lanDistance}m from start"
            } ?: "never answered")
        )
        // How unstable the edge is, which is a finding rather than
        // noise: a fence that hangs off "am I on the home network"
        // has to survive this many changes of mind.
        trace.note("survey: LAN changed its mind $flaps time(s) without settling")
    }

    private fun clock(millis: Long): String {
        val seconds = millis / 1000
        return "%d:%02d".format(seconds / 60, seconds % 60)
    }

    companion object {
        private const val SAMPLE_MILLIS = 1_000L
        private const val LOG_EVERY_MILLIS = 2_000L
        private const val PROBE_EVERY_MILLIS = 3_000L

        /** How many probes must agree before the state changes. */
        private const val CONFIRMATIONS = 2

        /** What a fence could plausibly be built on. See the class note. */
        private const val TRUSTED_METRES = 10f

        /**
         * Whether this build can survey at all.
         *
         * Asked of the MANIFEST rather than of BuildConfig, because the
         * thing that actually decides is whether the permission was
         * declared - and it is declared in the debug manifest only. A
         * release build answers false and the control is never drawn,
         * which is the same answer for the same reason.
         */
        fun isAvailableIn(context: Context): Boolean {
            return try {
                val info = context.packageManager.getPackageInfo(
                    context.packageName, PackageManager.GET_PERMISSIONS
                )
                info.requestedPermissions?.contains(
                    android.Manifest.permission.ACCESS_FINE_LOCATION
                ) == true
            } catch (missing: PackageManager.NameNotFoundException) {
                false
            }
        }
    }
}
