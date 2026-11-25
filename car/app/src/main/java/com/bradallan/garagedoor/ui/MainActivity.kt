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
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.config.HomeConfig
import com.bradallan.garagedoor.config.HomeSnapshot
import com.bradallan.garagedoor.net.BridgeClient
import com.bradallan.garagedoor.net.Interruption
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
        val config = HomeConfig(this)
        // Suppliers, not values. The view model outlives this activity,
        // so a client built from a copied token would keep presenting the
        // one that was current at first launch - which, right after
        // enrolling, is the one that no longer exists.
        // A supplier, not a value: this outlives the screen, and the
        // owner can turn tracing on without restarting the app.
        val trace = Trace({ config.section.showsDiagnostics }, TraceLog(this))
        val client = BridgeClient(
            addresses = { BridgeClient.splitAddresses(config.section.baseUrl) },
            token = { config.section.token }
        )
        setContent {
            GarageDoorTheme {
                val model: DoorViewModel = viewModel(factory = DoorViewModel.Factory(client, trace))
                HomeScreen(model, config, ::openSettings)
            }
        }
    }

    private fun openSettings() {
        startActivity(Intent(this, SettingsActivity::class.java))
    }

    /**
     * Redraw with whatever settings now say.
     *
     * NOT for credentials - those are read per request, because recreating
     * cannot fix them: DoorViewModel is retained across recreate(), so it
     * keeps whatever client it was first given. This is only so a renamed
     * section or a newly enabled device shows up.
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
private fun HomeScreen(model: DoorViewModel, config: HomeConfig, onSettings: () -> Unit) {
    val state by model.state.collectAsStateWithLifecycle()
    val surface = homeSurface()

    // One read when the screen comes forward, or none at all. Never a loop.
    //
    // Nothing is read when the garage is content to draw itself closed,
    // which is the default. The safety check does not depend on this: a
    // press declares "open" whatever is on screen, and the bridge checks
    // it against the door it reads itself.
    //
    // The second clause is a retry, and it is why this runs on RESUME
    // rather than once on first composition. A single transient failure -
    // one dropped packet, a moment of wifi, a bridge restarting - sets a
    // message, and with nothing polling there was no path back: the app
    // sat on "Can't reach the garage" for as long as it was left open,
    // over a bridge that had been answering for an hour. The only thing
    // that cleared it was a press, which is exactly what somebody reading
    // "can't reach the garage" will not trust.
    //
    // isReachable is false only after an attempt that FAILED. Before
    // anything has been tried there is no status and no message, so a
    // fresh start does not read twice.
    // Keyed only on the settings, never on the state it inspects. Keying
    // on reachability would re-fire the effect every time that flipped,
    // which is a retry loop wearing a different hat; the trigger is
    // coming to the foreground and nothing else. The state is read live
    // inside, so it is whatever is true at the moment of resuming rather
    // than whatever was true when this composed.
    LifecycleResumeEffect(config.section.isConfigured, config.readsOnStart) {
        val failed = !model.state.value.isReachable
        if (config.section.isConfigured && (config.readsOnStart || failed)) {
            model.refreshNow()
        }
        onPauseOrDispose { }
    }

    // A phone is never driving. The car substitutes its own answer; see
    // VehicleState for why this is a seam rather than a constant.
    val vehicle = remember { ParkedVehicle() }
    val snapshot = HomeSnapshot(
        door = state.status,
        interruptions = interruptionsFor(state),
        busy = if (state.busy) setOf(GarageDoorDevice.ID) else emptySet(),
        holding = if (state.holding) setOf(GarageDoorDevice.ID) else emptySet(),
        reachable = state.isReachable
    )
    // Bumped when a device with no bridge behind it changes itself, so
    // the grid redraws. The garage needs none of this - its state arrives
    // in the press response.
    var revision by remember { mutableIntStateOf(0) }
    val section = remember(state, revision, surface) {
        HomeSection(config, snapshot, vehicle) { id, press ->
            if (id == GarageDoorDevice.ID) {
                model.press(id, press)
            } else {
                revision++
            }
        }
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
                HomeTile(
                    section = section,
                    surface = surface,
                    notice = noticeFor(state, config),
                    toast = state.toast,
                    onSettings = onSettings,
                    modifier = Modifier.fillMaxWidth()
                )
                AddToHomeScreen(surface)
            }
        }
    }
}

/**
 * Which devices are currently holding a press back.
 *
 * One entry at most today, because there is one device and one press in
 * flight. The map is keyed by device so that a section with a lock and a
 * camera in it can hold one without the others going quiet.
 */
private fun interruptionsFor(state: UiState): Map<String, Interruption> {
    val held = state.interruption ?: return emptyMap()
    return mapOf(GarageDoorDevice.ID to held)
}

/**
 * The app's own trouble, as distinct from a device's.
 *
 * An unconfigured install says so first: there is no point reporting that
 * the bridge is unreachable when nobody has said where it is. After that,
 * transport errors show only while there is no status at all - once the
 * bridge answers, the door speaks for itself, and a stale error beside a
 * live reading is the contradiction this avoids.
 */
@Composable
private fun noticeFor(state: UiState, config: HomeConfig): String? {
    if (!config.section.isConfigured) {
        return stringResource(R.string.settings_not_configured)
    }
    if (state.hasContact) {
        return null
    }
    return state.message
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
