package com.bradallan.garagedoor.ui

import android.appwidget.AppWidgetManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import kotlinx.coroutines.launch
import androidx.compose.runtime.rememberCoroutineScope
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.config.HomeConfig
import com.bradallan.garagedoor.widget.GarageWidgetProvider

/** Below this the screen is a hand, not a dashboard. */
private const val COMPACT_WIDTH_DP = 600

/**
 * Which surface this is, decided once at the top of the tree.
 *
 * The platform is measured rather than the build flavour trusted: the phone
 * APK run on a tablet, and the preview harness drawing a car-sized window,
 * both get the size they actually have.
 */
@Composable
private fun homeSurface(): HomeSurface {
    val compact = LocalConfiguration.current.screenWidthDp < COMPACT_WIDTH_DP
    return remember(compact) {
        if (compact) {
            PhoneSurface()
        } else {
            CarSurface()
        }
    }
}

class MainActivity : ComponentActivity() {

    /**
     * Rebuilt in onCreate rather than held as a field, because the address
     * and token it is built from are now the owner's settings and can
     * change while the app is installed. Returning from Settings recreates
     * the activity, which rebuilds this against whatever was entered.
     */
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Everything the screen needs comes from here: the opener, the
        // trace and one Control per enabled device. There is no view
        // model any more - a Control already holds the object that
        // speaks for its device, and that was the only state a view
        // model was keeping.
        val config = HomeConfig(this)
        setContent {
            GarageDoorTheme {
                HomeScreen(config, ::openSettings)
            }
        }
    }

    private fun openSettings() {
        startActivity(Intent(this, SettingsActivity::class.java))
    }

    /**
     * Redraw with whatever settings now say.
     *
     * NOT for credentials - those are read per request, through the
     * suppliers BridgeClient is built with, so they are already current
     * without this. It is only so a renamed section or a newly enabled
     * device shows up.
     */
    override fun onRestart() {
        super.onRestart()
        recreate()
    }
}

/**
 * The whole app: the Home section, and nothing else.
 *
 * There used to be a second layout here - one large button with its own
 * glyph and colour rules - for the car, on the assumption a dashboard
 * wanted something bigger than a tile. It did not: the tile IS the car's
 * layout, because the tile is what a home-view quadrant holds. Keeping the
 * button meant two places deciding what colour a door is, which is exactly
 * the drift worth avoiding, so it is gone.
 */
@Composable
private fun HomeScreen(config: HomeConfig, onSettings: () -> Unit) {
    val surface = homeSurface()

    /**
     * Built ONCE, never per composition.
     *
     * A Control holds the object that currently speaks for its device,
     * so rebuilding one mid-routine would discard a press that is still
     * running. Keyed on nothing: a renamed section or a re-enrolled
     * token does not justify throwing away a door that is halfway open.
     */
    val controls = remember { config.controls() }
    val scope = rememberCoroutineScope()

    /**
     * Startup is one interrupt, not a special path.
     *
     * A device with nothing to do draws its resting look and returns; a
     * garage set to detect the door reads it, through a Press like any
     * other. The two conditions and the retry that used to live in this
     * file are a choice of object in DeviceConfig now.
     */
    LaunchedEffect(controls) {
        controls.forEach { control -> launch { control.press() } }
    }

    /**
     * Coming back to the foreground re-checks. It never acts.
     *
     * This is a RETRY, and it is why it hangs off resume rather than
     * first composition. A single transient failure - one dropped
     * packet, a moment of wifi, a bridge restarting - used to latch:
     * with nothing polling there was no path back, so the app sat on
     * "Can't reach the garage" for as long as it was left open, over a
     * bridge that had been answering for an hour. The only thing that
     * cleared it was a press, which is exactly what somebody reading
     * that message will not risk.
     *
     * The screen decides nothing about what a refresh means. Each
     * control asks whatever currently speaks for it, and most of them
     * decline - a routine mid-flight, a device that assumes rather than
     * asks, a control with nothing behind it. Only a state that was
     * given a way to re-read does anything, and what it was given
     * cannot pulse. See Press.refresh.
     *
     * Keyed on the settings, never on anything it inspects: keying on
     * reachability would re-fire every time that flipped, which is a
     * retry loop wearing a different hat.
     */
    LifecycleResumeEffect(config.section.isConfigured) {
        if (config.section.isConfigured) {
            controls.forEach { control -> scope.launch { control.refresh() } }
        }
        onPauseOrDispose { }
    }

    /**
     * Fences are watched while this screen is in front, and not a
     * moment longer.
     *
     * That IS the feature rather than a limitation of it - on a car the
     * app being up during the drive home is an ordinary state, and the
     * background version is a Play disclosure and a review away. See
     * docs/GEOFENCE.md.
     *
     * Hung off resume rather than composition so that pausing takes the
     * sampling with it. A location listener left running behind a screen
     * nobody is looking at is a battery complaint with a geofence
     * attached, and in a release build - where the permission is not
     * declared at all - this starts nothing.
     *
     * Keyed on the controls, which are built once: a watch holds the
     * control it announces to, so rebuilding one would announce to a
     * tile that is no longer on screen.
     */
    val homecoming = remember(controls) { config.homecoming(controls) }
    LifecycleResumeEffect(homecoming) {
        homecoming.start()
        onPauseOrDispose { homecoming.stop() }
    }

    Scaffold { padding ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
            contentAlignment = Alignment.Center
        ) {
            Column(
                modifier = Modifier
                    .widthIn(max = surface.maxWidth)
                    .padding(horizontal = 48.dp, vertical = 32.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.Center
            ) {
                ControlTile(
                    title = config.section.title,
                    controls = controls,
                    surface = surface,
                    highlightMillis = config::highlightMillis,
                    watching = config::watchesArrivals,
                    onSettings = onSettings,
                    onPress = { control -> scope.launch { control.press() } },
                    modifier = Modifier.fillMaxWidth()
                )
                AddToHomeScreen(surface)
            }
        }
    }
}

/**
 * Offers to put the control on the launcher, where the platform allows it.
 *
 * Shown only when AppWidgetManager says the current launcher can pin a
 * widget. Phone launchers can; the car home view does not expose pinning to
 * apps, and offering a button there that quietly did nothing would be worse
 * than not offering it. The platform is asked rather than the form factor
 * guessed, which is why this needs no surface-specific branch.
 */
@Composable
private fun AddToHomeScreen(surface: HomeSurface) {
    val context = LocalContext.current
    val manager = remember { AppWidgetManager.getInstance(context) }
    if (!manager.isRequestPinAppWidgetSupported) {
        return
    }

    Spacer(Modifier.height(24.dp))
    TextButton(onClick = { requestPin(context, manager) }) {
        Text(
            text = stringResource(R.string.add_to_home_screen),
            fontSize = surface.caption,
            color = MaterialTheme.colorScheme.primary
        )
    }
}

/** Named rather than inlined, so the launcher hand-off is readable. */
private fun requestPin(context: Context, manager: AppWidgetManager) {
    manager.requestPinAppWidget(
        ComponentName(context, GarageWidgetProvider::class.java),
        null,
        null
    )
}
