package com.bradallan.garagedoor.config

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Bundle
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.annotation.StringRes
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.colorResource
import androidx.compose.ui.res.stringResource
import androidx.core.content.ContextCompat
import com.bradallan.garagedoor.R

/**
 * A place, set by standing in it.
 *
 * The centre of a fence is a coordinate, and there are two ways to get
 * one: ask somebody to type it, or take the one the device is already
 * holding. Typing means a geocoder for addresses, or a postcode that
 * names a district rather than a point, or a pair of decimals nobody can
 * check by eye - and all three fail silently, with the fence simply
 * never firing.
 *
 * Standing in the spot and pressing a button cannot be mistyped.
 *
 * **It will not take a vague fix.** The first reading after a screen
 * wakes is routinely a cached one good to a hundred metres, and a fence
 * centred on that is centred down the road. It waits for one worth
 * keeping and says what it got.
 *
 * **The coordinate never leaves the device.** It is written to
 * app-private preferences with backup switched off, and deliberately
 * never to the trace, which is a thing people paste into chats.
 */
class PlaceSetting(
    key: String,
    @StringRes label: Int,
    store: Preferences,
    /** How good a fix has to be before it is worth centring a fence on. */
    private val wantedMetres: Float = 20f
) : SettingBase(key, label, store) {

    private val state = mutableStateOf(store.text(key, ""))

    val place: Place?
        get() = Place.from(state.value)

    fun set(place: Place) {
        store.putText(key, place.stored())
        state.value = place.stored()
    }

    fun clear() {
        store.putText(key, "")
        state.value = ""
    }

    @Composable
    override fun Editor() {
        val context = LocalContext.current
        // Offered only where the build declares the permission - the
        // same rule the survey follows, and the same reason: a release
        // build that asks for nothing cannot draw a button whose whole
        // job is to ask.
        val canAsk = remember { declaresLocation(context) }
        var taking by remember { mutableStateOf(false) }
        var trouble by remember { mutableStateOf<String?>(null) }

        val ask = rememberLauncherForActivityResult(
            ActivityResultContracts.RequestPermission()
        ) { granted ->
            if (granted) {
                taking = true
            } else {
                trouble = "Location is the one thing this needs."
            }
        }

        if (taking) {
            CaptureOneFix(
                wantedMetres = wantedMetres,
                onFix = { place ->
                    set(place)
                    taking = false
                    trouble = null
                },
                onGiveUp = { why ->
                    taking = false
                    trouble = why
                }
            )
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = stringResource(label) + ": " + when {
                    taking -> "taking a fix..."
                    trouble != null -> trouble!!
                    place != null -> "set"
                    else -> "not set"
                },
                style = MaterialTheme.typography.bodyMedium,
                color = colorResource(
                    if (trouble != null) R.color.polestar_fault else R.color.polestar_subtitle
                )
            )
            if (!canAsk) {
                return@Row
            }
            Row {
                if (place != null) {
                    TextButton(onClick = { clear() }) {
                        Text(stringResource(R.string.setting_geofence_forget))
                    }
                }
                TextButton(
                    enabled = !taking,
                    onClick = {
                        trouble = null
                        val granted = ContextCompat.checkSelfPermission(
                            context, Manifest.permission.ACCESS_FINE_LOCATION
                        ) == PackageManager.PERMISSION_GRANTED
                        if (granted) {
                            taking = true
                        } else {
                            ask.launch(Manifest.permission.ACCESS_FINE_LOCATION)
                        }
                    }
                ) {
                    Text(stringResource(R.string.setting_geofence_here))
                }
            }
        }
    }

    private companion object {
        /**
         * Whether the build is allowed to ask at all.
         *
         * The manifest rather than BuildConfig, because what decides is
         * whether the permission was declared - and it is declared in
         * the debug manifest only, until somebody chooses to ship it.
         */
        fun declaresLocation(context: Context): Boolean {
            return try {
                context.packageManager.getPackageInfo(
                    context.packageName, PackageManager.GET_PERMISSIONS
                ).requestedPermissions?.contains(
                    Manifest.permission.ACCESS_FINE_LOCATION
                ) == true
            } catch (missing: PackageManager.NameNotFoundException) {
                false
            }
        }
    }
}

/**
 * Listens until a fix is good enough, then stops.
 *
 * A composable rather than a callback soup so that leaving the screen
 * takes the listener with it - DisposableEffect is the one mechanism
 * here that cannot be forgotten.
 */
@SuppressLint("MissingPermission")
@Composable
private fun CaptureOneFix(
    wantedMetres: Float,
    onFix: (Place) -> Unit,
    onGiveUp: (String) -> Unit
) {
    val context = LocalContext.current
    DisposableEffect(Unit) {
        val locations =
            context.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        var best: Location? = null

        val listener = object : LocationListener {
            override fun onLocationChanged(fix: Location) {
                // Keep the best seen, in case nothing ever reaches the
                // bar: a fence centred on 30m is worth more than one
                // the owner could not set at all.
                if (best == null || fix.accuracy < best!!.accuracy) {
                    best = fix
                }
                if (fix.accuracy <= wantedMetres) {
                    onFix(Place(fix.latitude, fix.longitude))
                }
            }

            @Deprecated("Required by the API level this app still supports")
            override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) {
            }

            override fun onProviderEnabled(provider: String) {}
            override fun onProviderDisabled(provider: String) {}
        }

        try {
            locations.requestLocationUpdates(
                LocationManager.GPS_PROVIDER, 1_000L, 0f, listener
            )
        } catch (refused: SecurityException) {
            onGiveUp("not allowed")
        } catch (missing: IllegalArgumentException) {
            onGiveUp("no GPS here")
        }

        onDispose {
            try {
                locations.removeUpdates(listener)
            } catch (refused: SecurityException) {
                // Nothing was listening. Nothing to tidy.
            }
        }
    }
}
