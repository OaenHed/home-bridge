package com.bradallan.garagedoor.diag

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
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
        val lanReachable: Boolean?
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
        val first = origin
        if (first == null) {
            origin = fix
        }
        val metres = first?.distanceTo(fix)?.roundToInt() ?: 0
        val accuracy = fix.accuracy

        accuracies += accuracy
        if (firstTrustedAt == null && accuracy <= TRUSTED_METRES) {
            firstTrustedAt = since
        }

        latest.value = Reading(
            elapsed = clock(since),
            provider = fix.provider ?: "?",
            accuracyMetres = accuracy,
            metresFromStart = metres,
            lanReachable = lanReachable
        )

        probe(since, metres)

        // Every other second. A fix a second for a ten-minute walk would
        // evict everything else from a log that holds three hundred lines.
        if (since - lastLogged < LOG_EVERY_MILLIS && lastLogged != 0L) {
            return
        }
        lastLogged = since
        trace.note(
            "survey %s %s +/-%.0fm %dm from start, lan %s".format(
                clock(since), fix.provider ?: "?", accuracy, metres, lanWord()
            )
        )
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
        if (since - lastProbed < PROBE_EVERY_MILLIS && lastProbed != 0L) {
            return
        }
        lastProbed = since
        val address = lanAddress().split(",").firstOrNull()?.trim().orEmpty()
        if (address.isEmpty()) {
            return
        }
        scope?.launch {
            val reachable = try {
                http.newCall(
                    Request.Builder().url(address.trimEnd('/') + "/api/health").get().build()
                ).execute().use { it.isSuccessful }
            } catch (error: IOException) {
                false
            } catch (error: Exception) {
                false
            }
            // A change, and only a change. Walking out of range is the
            // moment somebody needs to know about without looking at a
            // screen they are not carrying in front of them, and the
            // same buzz on the way back says it is safe to stop.
            if (lanReachable != null && lanReachable != reachable) {
                buzz()
            }
            if (reachable && firstLanAt == null) {
                firstLanAt = since
                lanDistance = metres
                trace.note("survey: LAN first answered at ${clock(since)}, ${metres}m from start")
            }
            lanReachable = reachable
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
    }

    private fun clock(millis: Long): String {
        val seconds = millis / 1000
        return "%d:%02d".format(seconds / 60, seconds % 60)
    }

    companion object {
        private const val SAMPLE_MILLIS = 1_000L
        private const val LOG_EVERY_MILLIS = 2_000L
        private const val PROBE_EVERY_MILLIS = 3_000L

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
