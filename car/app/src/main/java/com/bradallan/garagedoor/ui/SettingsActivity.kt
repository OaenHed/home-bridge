package com.bradallan.garagedoor.ui

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.location.LocationManager
import android.net.nsd.NsdManager
import android.os.Bundle
import android.widget.Toast
import android.app.Activity
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.ArrowDownward
import androidx.compose.material.icons.filled.ArrowUpward
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import android.os.Build
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Divider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.platform.LocalContext
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.colorResource
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.bradallan.garagedoor.BuildConfig
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.config.Configurable
import com.bradallan.garagedoor.config.HomeConfig
import com.bradallan.garagedoor.config.Setting
import com.bradallan.garagedoor.net.DeviceEnrolment
import com.bradallan.garagedoor.net.DirectoryResult
import com.bradallan.garagedoor.net.FoundBridge
import com.bradallan.garagedoor.net.NsdBridgeSearch
import com.bradallan.garagedoor.net.SearchResult
import com.bradallan.garagedoor.net.EnrolmentResult
import kotlinx.coroutines.launch
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import com.bradallan.garagedoor.diag.BuildIdentity
import com.bradallan.garagedoor.diag.Declared
import com.bradallan.garagedoor.diag.Survey
import com.bradallan.garagedoor.diag.TraceLog

/**
 * Where the owner sets the thing up.
 *
 * Reached from the gear on the tile. It is the only place the bridge
 * address and token are ever entered, which is the point: nothing about one
 * house is compiled in, so the same APK can be handed to anyone.
 *
 * The screen renders Configurables. It asks each group for a heading and a
 * list of settings, and asks each setting to draw itself - so it contains
 * no knowledge of doors, locks or cameras, and adding one requires no edit
 * here. The only thing it treats specially is order, and that is a fact
 * about the collection rather than about any member of it.
 *
 * There is no Save button. Settings write through as they are typed, so
 * there is no state in which the screen shows one thing and the app uses
 * another.
 */
class SettingsActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val config = HomeConfig(this)
        setContent {
            GarageDoorTheme {
                SettingsScreen(config, onClose = ::finish, onEnrolled = ::recreate)
            }
        }
    }
}

@Composable
private fun SettingsScreen(
    config: HomeConfig,
    onClose: () -> Unit,
    onEnrolled: () -> Unit
) {
    // Bumped on every move, so the list redraws in its new order. The
    // positions themselves live in the store, not here.
    var revision by remember { mutableIntStateOf(0) }

    // What the bridge holds, asked once when this screen opens.
    //
    // There is no button for it, deliberately. The groups below ARE the
    // answer, and a control whose only effect is "that list might change"
    // is a cache leaking onto the screen - nobody should have to know
    // this app keeps one.
    //
    // Settings is the right place for the call: it is where somebody
    // goes after adding a door, and it is not the home surface, which
    // still makes no network call until something is pressed. A failure
    // costs nothing - the stored list stands - so there is nothing to
    // report and nothing to retry.
    LaunchedEffect(Unit) {
        if (config.section.isEnrolled) {
            val before = config.catalogue.devices
            if (config.catalogue.refresh() is DirectoryResult.Ok &&
                config.catalogue.devices != before
            ) {
                // Rebuilt rather than patched: the groups were built from
                // the list that just changed. Only when it CHANGED, or
                // this would rebuild itself every time it opened.
                onEnrolled()
            }
        }
    }

    Scaffold { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(24.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Column(modifier = Modifier.widthIn(max = 560.dp)) {
                // An explicit way out, because the car cannot be assumed
                // to offer one. There is no system Back in the AAOS nav
                // bar - the Polestar's bottom row is app shortcuts and
                // climate, not navigation - so a screen that relied on it
                // would be a screen you could not leave. On a phone this
                // simply sits alongside the gesture.
                Row(verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = onClose) {
                        Icon(
                            Icons.AutoMirrored.Filled.ArrowBack,
                            contentDescription = stringResource(R.string.done)
                        )
                    }
                    Spacer(Modifier.width(8.dp))
                    Text(
                        text = stringResource(R.string.settings),
                        style = MaterialTheme.typography.headlineMedium
                    )
                }
                Spacer(Modifier.height(20.dp))

                // Enrolment travels with the LAN address, because that is
                // the only address it can happen over.
                Group(
                    config.section,
                    beside = { setting ->
                        if (setting === config.section.addresses.lanSetting) {
                            // Find, then enrol: the order somebody does
                            // them in, and both belong to this address
                            // rather than to the group.
                            FindButton(config, onChosen = onEnrolled)
                            EnrolButton(config, onEnrolled = onEnrolled)
                        }
                    }
                )

                // Two lists, and the split is the whole arrangement.
                //
                // What is SWITCHED ON comes first, in slot order, under
                // the section's own name - because that list is the
                // grid, in the order the grid shows it. Ordering is only
                // a question about these: a device that takes no slot
                // has nowhere to be moved to, and an arrow beside one
                // would appear to do nothing.
                //
                // Everything else sits below under a heading per family,
                // in the bridge's own words, which is how you find the
                // one to switch on. The headings come from the devices
                // rather than from a table here, so a lock or a camera
                // heads itself without this file learning a word.
                val ordered = remember(revision) { config.devices }
                val (shown, available) = ordered.partition { it.isEnabled }

                if (shown.isNotEmpty()) {
                    FamilyHeading(config.section.title)
                    shown.forEachIndexed { index, device ->
                        DeviceRow(
                            device = device,
                            canMoveUp = index > 0,
                            canMoveDown = index < shown.size - 1,
                            onUp = {
                                config.moveUp(device)
                                revision++
                            },
                            onDown = {
                                config.moveDown(device)
                                revision++
                            }
                        )
                    }
                }

                available.groupBy { it.groupLabel }.forEach { (label, family) ->
                    FamilyHeading(label)
                    family.forEach { device ->
                        // No arrows. Position is which slot in the grid,
                        // and these are not in it.
                        DeviceRow(device = device)
                    }
                }

                // Last, because it is the only thing here that is not
                // configuration: it is a record of what already
                // happened, and it belongs after the things that decide
                // what happens next. It also grows - eighty lines of it
                // - and anything below a panel that long is a thing
                // nobody scrolls to.
                Diagnostics(config)

                // Last of all, below even the record of what happened,
                // because it is the one control here that destroys
                // something. Nothing worth reaching for sits under it.
                ForgetEverything(config)
            }
        }
    }
}

/**
 * Hands the device on: forget the house entirely.
 *
 * For a car going back at the end of a lease, or a phone being sold.
 * Whoever gets it next must not be holding a credential that opens
 * somebody's garage, and must not have to be trusted not to look.
 *
 * **It cannot fail, and that is a property of what it does rather than
 * of how carefully it is written.** There is no network call in it. It
 * does not ask the bridge's permission, does not check the bridge is
 * reachable, and does not care whether the bridge still exists - it
 * erases what is on THIS device, which is the only thing that is
 * actually being handed over. A reset that could be refused by an
 * unreachable Raspberry Pi would be useless at exactly the moment
 * somebody needs it: standing at a dealership, miles from the house.
 *
 * The confirmation says what will go, and says the one thing that will
 * NOT: the bridge still lists this device until somebody revokes it on
 * the admin page, because revoking needs the enrolment phrase and this
 * app deliberately never stores one. Finding that out later is worse
 * than reading it here.
 */
@Composable
private fun ForgetEverything(config: HomeConfig) {
    val activity = LocalContext.current as? Activity
    var asking by remember { mutableStateOf(false) }

    Spacer(Modifier.height(32.dp))
    // Orange, like every other rule on this screen. A rule separates
    // groups; it is not itself a warning, and a red one made the whole
    // bottom of the page read as a problem. The BUTTON is red, which is
    // where the warning belongs - on the thing that does something.
    Divider(color = colorResource(R.color.polestar_accent), thickness = 1.dp)
    Spacer(Modifier.height(8.dp))

    TextButton(onClick = { asking = true }) {
        Text(
            text = stringResource(R.string.clear_all),
            color = colorResource(R.color.polestar_fault)
        )
    }
    Spacer(Modifier.height(16.dp))

    if (!asking) {
        return
    }

    AlertDialog(
        onDismissRequest = { asking = false },
        title = { Text(stringResource(R.string.clear_all_title)) },
        text = { Text(stringResource(R.string.clear_all_detail)) },
        confirmButton = {
            TextButton(onClick = {
                asking = false
                config.forgetEverything()
                // Every Setting read its value once, at construction,
                // so the only honest thing now is to build them all
                // again. Recreating does that and lands on the empty
                // screen a first run shows.
                activity?.recreate()
            }) {
                Text(
                    text = stringResource(R.string.clear_all_confirm),
                    color = colorResource(R.color.polestar_fault)
                )
            }
        },
        dismissButton = {
            TextButton(onClick = { asking = false }) {
                Text(stringResource(R.string.cancel))
            }
        }
    )
}

/** One family's name, over the devices in it. */
@Composable
private fun FamilyHeading(label: String) {
    Spacer(Modifier.height(20.dp))
    Divider(color = colorResource(R.color.polestar_accent), thickness = 1.dp)
    Spacer(Modifier.height(12.dp))
    Text(
        text = label.uppercase(),
        style = MaterialTheme.typography.labelMedium,
        color = colorResource(R.color.polestar_subtitle)
    )
}

/**
 * One device: an icon and a name, and everything else only if asked.
 *
 * Collapsed by DEFAULT, which is the difference between a list you can
 * read and a page you scroll. A bridge with four doors on it used to
 * mean four expanded groups of six fields, and the thing somebody came
 * here to find - which door is which - was the part pushed off screen.
 *
 * The glyph says whether it is switched on: accent when it takes a slot
 * in the grid, grey when it does not. That is the one fact worth having
 * without opening anything, and it costs no space because the icon is
 * there regardless.
 */
@Composable
private fun DeviceRow(
    device: com.bradallan.garagedoor.config.DeviceConfig,
    canMoveUp: Boolean = false,
    canMoveDown: Boolean = false,
    onUp: () -> Unit = {},
    onDown: () -> Unit = {}
) {
    var open by remember(device.id) { mutableStateOf(false) }

    Spacer(Modifier.height(4.dp))
    // Open devices get a box; shut ones stay flat on the page.
    //
    // The name was being lost: a row with eight controls spilling out
    // underneath it reads as eight controls, not as a device, and the
    // next device's name arrived with nothing to say the first one had
    // ended. A container says it without a word - the heading and the
    // settings are visibly one thing, and everything outside it is not.
    //
    // Only when open, deliberately. Boxing all of them would be three
    // boxes to look past on the way to the one that matters.
    Column(
        modifier = if (open) {
            Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(6.dp))
                .background(colorResource(R.color.polestar_panel))
                .padding(horizontal = 12.dp, vertical = 4.dp)
        } else {
            Modifier.fillMaxWidth()
        }
    ) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable { open = !open }
            .padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        DeviceGlyph(
            glyph = device.glyph,
            badge = device.badge,
            tint = if (device.isEnabled) {
                R.color.polestar_accent
            } else {
                R.color.polestar_subtitle
            },
            size = 28.dp
        )
        Spacer(Modifier.width(12.dp))
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = device.name,
                style = MaterialTheme.typography.titleMedium
            )
            // What the bridge calls it. Data, not explanation - the one
            // line that makes a journal entry, an admin page row and a
            // tile on this screen refer to the same door.
            Text(
                text = device.bridgeLabel,
                style = MaterialTheme.typography.bodySmall,
                color = colorResource(R.color.polestar_subtitle)
            )
        }
        // On the row itself, not inside the panel. Ordering is the one
        // thing somebody does to several devices at once, and having to
        // open each one to move it made a list of three doors into six
        // taps and a lot of scrolling.
        if (canMoveUp || canMoveDown) {
            MoveControls(canMoveUp, canMoveDown, onUp, onDown)
            // A gap, because three glyphs in a row with two of them
            // pointing down is a row nobody can read. The pair moves the
            // device; the single one opens it, and they are two
            // different thoughts.
            Spacer(Modifier.width(16.dp))
        }
        Icon(
            if (open) Icons.Filled.KeyboardArrowUp else Icons.Filled.KeyboardArrowDown,
            // The chevron is the only thing saying this opens, so it is
            // the thing that has to be named for a screen reader.
            contentDescription = stringResource(
                if (open) R.string.device_collapse else R.string.device_expand
            ),
            tint = colorResource(R.color.polestar_subtitle)
        )
    }

    if (!open) {
        return@Column
    }

    device.settings().forEach { setting ->
        Spacer(Modifier.height(12.dp))
        setting.Editor(enabled = true)
    }
    Spacer(Modifier.height(8.dp))
    }
}

/**
 * What the app recorded about itself, readable on the car.
 *
 * It exists because the bridge logs every transition it makes and the
 * client logged none, so any question about the TILE - did the pause
 * re-trigger at the end, did the interruption ever clear - was answered
 * by reading code and arguing. On a Polestar there is no adb and no
 * shell, so logcat is not an answer there; this is.
 *
 * Shown only while recording is on, and only when there is something to
 * show. A permanently visible empty panel is furniture.
 */
@Composable
private fun Diagnostics(config: HomeConfig) {
    if (!config.section.showsDiagnostics) {
        return
    }
    val context = LocalContext.current
    val log = remember { TraceLog(context) }
    var revision by remember { mutableIntStateOf(0) }
    val lines = remember(revision) { log.recent(LINES_SHOWN) }

    Divider(color = colorResource(R.color.polestar_accent), thickness = 1.dp)
    Spacer(Modifier.height(12.dp))
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(
            text = stringResource(R.string.trace_title),
            style = MaterialTheme.typography.titleMedium,
            modifier = Modifier.weight(1f)
        )
        SurveyButton(config, onLine = { revision++ })
        TextButton(onClick = {
            log.clear()
            revision++
        }) {
            Text(stringResource(R.string.trace_clear))
        }
    }
    // Which build wrote the lines below. The first question about any
    // report is "which build?", and on a car there is no adb and no
    // package screen to answer it with.
    Text(
        text = remember { BuildIdentity(context).describe() },
        style = MaterialTheme.typography.bodySmall,
        fontFamily = FontFamily.Monospace,
        color = colorResource(R.color.polestar_title)
    )
    Spacer(Modifier.height(8.dp))
    if (lines.isEmpty()) {
        Text(
            text = stringResource(R.string.trace_empty),
            style = MaterialTheme.typography.bodySmall,
            color = colorResource(R.color.polestar_subtitle)
        )
    } else {
        // Newest first: the question is always "what just happened".
        lines.forEach { line ->
            Text(
                text = line,
                style = MaterialTheme.typography.bodySmall,
                fontFamily = FontFamily.Monospace,
                color = colorResource(R.color.polestar_subtitle)
            )
        }
    }
    Spacer(Modifier.height(20.dp))
}

/** Enough to cover a press and everything it set off. */
private const val LINES_SHOWN = 80

/**
 * Measures a walk, where the build is allowed to.
 *
 * Two conditions, and they stopped being the same one the day the
 * shipped app started declaring a location permission. BuildConfig.DEBUG
 * is the honest test for a WALK RECORDER - it is a development
 * instrument, not a feature, and an owner who turns diagnostics on
 * should not find one - and Declared.location is the honest test for
 * whether anything may ask where we are at all.
 */
@Composable
private fun SurveyButton(config: HomeConfig, onLine: () -> Unit) {
    val context = LocalContext.current
    if (!BuildConfig.DEBUG || !Declared(context).location) {
        return
    }

    val survey = remember {
        Survey(context = context, trace = config.trace, presence = config.presence)
    }
    var running by remember { mutableStateOf(false) }

    val ask = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            survey.start()
            running = true
        } else {
            Toast.makeText(
                context, "Location is what a survey measures.", Toast.LENGTH_LONG
            ).show()
        }
    }

    TextButton(onClick = {
        if (running) {
            survey.stop()
            running = false
            onLine()
            return@TextButton
        }
        val granted = ContextCompat.checkSelfPermission(
            context, Manifest.permission.ACCESS_FINE_LOCATION
        ) == PackageManager.PERMISSION_GRANTED
        if (granted) {
            survey.start()
            running = true
        } else {
            ask.launch(Manifest.permission.ACCESS_FINE_LOCATION)
        }
    }) {
        Text(if (running) "Stop survey" else "Survey")
    }

    val reading = survey.latest.value
    if (running && reading != null) {
        // On screen rather than in the log, because the log does not
        // refresh by itself and this is read while walking.
        Text(
            text = "%s  %s +/-%.0fm  %dm  %s  %s".format(
                reading.elapsed,
                reading.provider,
                reading.accuracyMetres,
                reading.metresFromStart,
                reading.transport,
                when (reading.lanReachable) {
                    true -> "in range"
                    false -> "OUT OF RANGE"
                    null -> "lan ?"
                }
            ),
            style = MaterialTheme.typography.bodySmall,
            fontFamily = FontFamily.Monospace,
            color = colorResource(
                if (reading.lanReachable == false) {
                    R.color.polestar_accent
                } else {
                    R.color.polestar_subtitle
                }
            )
        )
    }
}

/**
 * Asks the bridge for a token belonging to this device alone.
 *
 * This exists so nobody ever types a 64-character secret into a car's
 * virtual keyboard, and so the phone, the car and anything else each hold
 * a different credential that can be withdrawn on its own.
 *
 * The label defaults to the hardware's own name, because a list of devices
 * reading "Pixel 7" and "Polestar 4" is the thing that makes an unexpected
 * entry obvious later.
 */
@Composable
private fun EnrolButton(config: HomeConfig, onEnrolled: () -> Unit) {
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var working by remember { mutableStateOf(false) }
    var asking by remember { mutableStateOf(false) }

    // What the button does differs once there is already a credential, so
    // say which. "Enrol" on a device that is enrolled invites the reading
    // that nothing has happened yet - and the verb is the ONLY thing that
    // needs to say it, which is why the status line beside it is gone.
    val verb = if (config.section.isEnrolled) {
        R.string.enrol_again
    } else {
        R.string.enrol_this_device
    }

    Spacer(Modifier.width(12.dp))
    Button(
        enabled = !working && config.section.isConfigured,
        onClick = { asking = true }
    ) {
        Text(stringResource(if (working) R.string.enrol_working else verb))
    }

    if (asking) {
        EnrolDialog(
            verb = verb,
            onDismiss = { asking = false },
            onConfirm = { owner, phrase ->
                asking = false
                working = true
                scope.launch {
                    val label = Build.MODEL.ifBlank { "this device" }
                    val enrolment =
                        DeviceEnrolment(config.section.addresses.lan, trace = config.trace)
                    val replacing = config.section.token
                    val outcome = enrolment.enrol(label, phrase, owner, replacing)
                    when (outcome) {
                        is EnrolmentResult.Enrolled -> {
                            // Token straight into settings and never shown.
                            // The name is kept so the screen can say who
                            // this install belongs to without asking again.
                            config.section.adoptToken(outcome.token, owner)
                            // The address the bridge reached us by comes
                            // over WITH the token, so nobody ever types a
                            // public address - which is the only way one
                            // gets typed wrong. Absent means keep what we
                            // had, not forget it.
                            config.section.addresses.adopt(outcome.publicAddress)
                            // The one moment the bridge is known to be
                            // reachable AND we hold a credential for it,
                            // so the device list comes across without
                            // anybody being told to press a second
                            // button. Its answer is deliberately not
                            // checked: enrolling worked, and a failure
                            // here is the Devices button's business.
                            config.catalogue.refresh()
                            working = false
                            onEnrolled()
                        }
                        // A failure has to be seen, but it does not have
                        // to live on the screen afterwards. A toast says
                        // it once and takes no layout with it - the same
                        // reasoning as the explainers that used to sit
                        // here permanently and went unread.
                        is EnrolmentResult.Refused -> {
                            Toast.makeText(context, outcome.reason, Toast.LENGTH_LONG).show()
                            working = false
                        }
                        is EnrolmentResult.Unreachable -> {
                            Toast.makeText(context, outcome.message, Toast.LENGTH_LONG).show()
                            working = false
                        }
                    }
                }
            }
        )
    }
}

/**
 * Finds a bridge instead of somebody reading one off a screen.
 *
 * Typing an address is the one step in setting this up that nothing can
 * check for a person: a typo produces "can't reach the garage", which
 * looks exactly like a bridge that is down, and the person who made the
 * typo is the one trying to diagnose it. The bridge announces itself on
 * the LAN (see announce.py) and this asks.
 *
 * Only works at home, which is the only place it needs to: enrolment is
 * refused from anywhere else anyway.
 */
@Composable
private fun FindButton(config: HomeConfig, onChosen: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var working by remember { mutableStateOf(false) }
    var found by remember { mutableStateOf<List<FoundBridge>?>(null) }

    Spacer(Modifier.width(4.dp))
    IconButton(
        enabled = !working,
        onClick = {
            working = true
            scope.launch {
                val nsd = context.getSystemService(Context.NSD_SERVICE) as NsdManager
                when (val answer = NsdBridgeSearch(nsd, config.trace).search()) {
                    is SearchResult.Ok -> found = answer.bridges
                    is SearchResult.Failed ->
                        Toast.makeText(context, answer.message, Toast.LENGTH_LONG).show()
                }
                working = false
            }
        }
    ) {
        if (working) {
            // The search runs for a fixed window whether or not anything
            // answers, so there is always something to wait through.
            CircularProgressIndicator(
                modifier = Modifier.size(20.dp),
                strokeWidth = 2.dp,
                color = colorResource(R.color.polestar_accent)
            )
        } else {
            Icon(
                Icons.Filled.Search,
                contentDescription = stringResource(R.string.find_bridges),
                tint = colorResource(R.color.polestar_accent)
            )
        }
    }

    val bridges = found
    if (bridges != null) {
        FoundBridges(
            bridges = bridges,
            current = config.section.addresses.lan,
            onDismiss = { found = null },
            onSelect = { bridge ->
                // Added rather than replacing. A bridge found on the
                // mesh should not erase the address that works from the
                // other network in the house - see alsoKnow.
                config.section.addresses.alsoKnow(bridge.baseUrl)
                found = null
                // The field holds a remembered copy of what it was built
                // with, so the screen is rebuilt rather than patched -
                // the same thing enrolling does with the token.
                onChosen()
            }
        )
    }
}

/**
 * What answered, always as a list - even when it is one.
 *
 * A single result is still shown and still has to be picked. Choosing
 * for somebody is how an app quietly points a car at the neighbour's
 * bridge, and a list of one is the cheapest possible way to say "this
 * is what I found, is it yours".
 */
@Composable
private fun FoundBridges(
    bridges: List<FoundBridge>,
    current: String,
    onDismiss: () -> Unit,
    onSelect: (FoundBridge) -> Unit
) {
    var picked by remember { mutableStateOf(bridges.firstOrNull()) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.find_title)) },
        text = {
            if (bridges.isEmpty()) {
                // The one case with nothing to list. Said here because an
                // empty dialog is not an answer, and "nothing answered"
                // is a real one: it usually means the wrong wifi.
                Text(stringResource(R.string.find_none))
            } else {
                Column {
                    bridges.forEach { bridge ->
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier
                                .fillMaxWidth()
                                .clickable { picked = bridge }
                        ) {
                            RadioButton(
                                selected = bridge == picked,
                                onClick = { picked = bridge }
                            )
                            Column {
                                Text(bridge.name)
                                Text(
                                    text = if (bridge.baseUrl == current) {
                                        bridge.baseUrl + "  ·  " +
                                            stringResource(R.string.find_already)
                                    } else {
                                        bridge.baseUrl
                                    },
                                    style = MaterialTheme.typography.bodySmall,
                                    color = colorResource(R.color.polestar_subtitle)
                                )
                            }
                        }
                    }
                }
            }
        },
        confirmButton = {
            Button(
                enabled = picked != null,
                onClick = { picked?.let(onSelect) }
            ) {
                Text(stringResource(R.string.find_select))
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.cancel))
            }
        }
    )
}

/**
 * Asks for the two things enrolling needs, at the moment it needs them.
 *
 * Both used to sit permanently on the settings screen, which was wrong in
 * two different ways. The name is not a setting - it is fixed at enrolment
 * and the bridge's copy is the one that appears in the log, so an editable
 * field invited the screen to disagree with the server. And a phrase box
 * sitting there inviting input is a standing suggestion to type a secret
 * into a form that, most of the time, has no use for it.
 *
 * Neither is retained. The phrase is used once and forgotten; the name is
 * handed to the bridge and kept only to be displayed back.
 */
@Composable
private fun EnrolDialog(
    verb: Int,
    onDismiss: () -> Unit,
    onConfirm: (owner: String, phrase: String) -> Unit
) {
    var owner by remember { mutableStateOf("") }
    var phrase by remember { mutableStateOf("") }
    // Off by default: the box is masked unless somebody asks otherwise.
    // Worth offering at all because this is a phrase typed on a CAR's
    // virtual keyboard, where a silent typo is both easy and invisible,
    // and the only feedback is a refusal several seconds later.
    var revealed by remember { mutableStateOf(false) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(verb)) },
        text = {
            Column {
                OutlinedTextField(
                    value = owner,
                    onValueChange = { owner = it },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                    label = { Text(stringResource(R.string.enrol_owner)) },
                    supportingText = { Text(stringResource(R.string.enrol_owner_hint)) }
                )
                Spacer(Modifier.height(12.dp))
                OutlinedTextField(
                    value = phrase,
                    onValueChange = { phrase = it },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                    visualTransformation = if (revealed) {
                        VisualTransformation.None
                    } else {
                        PasswordVisualTransformation()
                    },
                    trailingIcon = {
                        IconButton(onClick = { revealed = !revealed }) {
                            Icon(
                                imageVector = if (revealed) {
                                    Icons.Filled.VisibilityOff
                                } else {
                                    Icons.Filled.Visibility
                                },
                                // Says what the TAP will do, not what the
                                // state is - the icon is a button, and a
                                // button's name is its action.
                                contentDescription = stringResource(
                                    if (revealed) {
                                        R.string.enrol_phrase_hide
                                    } else {
                                        R.string.enrol_phrase_show
                                    }
                                )
                            )
                        }
                    },
                    label = { Text(stringResource(R.string.enrol_phrase)) },
                    supportingText = { Text(stringResource(R.string.enrol_phrase_hint)) }
                )
            }
        },
        confirmButton = {
            Button(
                enabled = owner.isNotBlank(),
                onClick = { onConfirm(owner.trim(), phrase) }
            ) {
                Text(stringResource(verb))
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.cancel))
            }
        }
    )
}

/**
 * One group: its heading, anything the collection wants to add beside it,
 * and whatever fields the group itself declares.
 */
@Composable
private fun Group(
    configurable: Configurable,
    trailing: @Composable () -> Unit = {},
    /**
     * An action belonging to ONE of the settings, drawn next to it.
     *
     * The group still has no idea what any of its settings mean - it
     * offers the slot and the caller decides which setting, if any,
     * earns it. Default draws nothing, which is every setting but one.
     */
    beside: @Composable (Setting) -> Unit = {}
) {
    // Orange rules, and each group wearing its own glyph.
    //
    // A column of identically-styled groups is genuinely hard to scan -
    // every heading looks like every other, and the eye has nothing to
    // anchor on when scrolling past. The icon says WHICH thing without
    // reading, and the rule says WHERE one group ends.
    Spacer(Modifier.height(20.dp))
    Divider(color = colorResource(R.color.polestar_accent), thickness = 1.dp)
    Spacer(Modifier.height(16.dp))

    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            DeviceGlyph(
                glyph = configurable.glyph,
                badge = configurable.badge,
                // Always orange here, as on the admin page: in settings
                // the glyph identifies the thing, it does not report on it.
                tint = R.color.polestar_accent,
                size = 28.dp
            )
            Spacer(Modifier.width(12.dp))
            Text(
                text = configurable.heading,
                style = MaterialTheme.typography.titleMedium
            )
        }
        trailing()
    }

    configurable.settings().forEach { setting ->
        Spacer(Modifier.height(12.dp))
        // Most settings draw alone and [beside] renders nothing. The one
        // that does not is enrolment, which belongs to the LAN address
        // rather than floating below both addresses as though it applied
        // to either - you cannot enrol over the WAN one.
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(modifier = Modifier.weight(1f)) {
                setting.Editor(enabled = true)
            }
            beside(setting)
        }
    }
    Spacer(Modifier.height(8.dp))
}

/**
 * Up and down rather than drag.
 *
 * Drag-to-reorder is the nicer gesture and is worth doing once there is
 * more than one thing to drag; two buttons move a single-item list exactly
 * as well and cannot leave a half-finished drag behind.
 */
@Composable
private fun MoveControls(
    canMoveUp: Boolean,
    canMoveDown: Boolean,
    onUp: () -> Unit,
    onDown: () -> Unit
) {
    // ARROWS, not chevrons. The chevron beside them opens the device,
    // and a row carrying a chevron-up, a chevron-down and a second
    // chevron-down read as three of the same control - which is exactly
    // what it looked like on a phone. An arrow has a shaft and says
    // "move"; a chevron is a direction and says "there is more this
    // way".
    Row {
        IconButton(onClick = onUp, enabled = canMoveUp) {
            Icon(
                Icons.Filled.ArrowUpward,
                contentDescription = stringResource(R.string.setting_move_up),
                modifier = Modifier.size(20.dp)
            )
        }
        IconButton(onClick = onDown, enabled = canMoveDown) {
            Icon(
                Icons.Filled.ArrowDownward,
                contentDescription = stringResource(R.string.setting_move_down),
                modifier = Modifier.size(20.dp)
            )
        }
    }
}
