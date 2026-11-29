package com.bradallan.garagedoor.ui

import android.os.Bundle
import android.widget.Toast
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import android.os.Build
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Divider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.platform.LocalContext
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.colorResource
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.config.Configurable
import com.bradallan.garagedoor.config.HomeConfig
import com.bradallan.garagedoor.config.Setting
import com.bradallan.garagedoor.net.DeviceEnrolment
import com.bradallan.garagedoor.net.EnrolmentResult
import kotlinx.coroutines.launch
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
                            EnrolButton(config, onEnrolled = onEnrolled)
                        }
                    }
                )
                Diagnostics(config)

                val ordered = remember(revision) { config.devices }
                ordered.forEachIndexed { index, device ->
                    Group(device) {
                        MoveControls(
                            canMoveUp = index > 0,
                            canMoveDown = index < ordered.size - 1,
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
            }
        }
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
        TextButton(onClick = {
            log.clear()
            revision++
        }) {
            Text(stringResource(R.string.trace_clear))
        }
    }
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
                    val enrolment = DeviceEnrolment(config.section.addresses.lan)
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
            Icon(
                painter = painterResource(configurable.glyph),
                contentDescription = null,
                // Always orange here, as on the admin page: in settings
                // the glyph identifies the thing, it does not report on it.
                tint = colorResource(R.color.polestar_accent),
                modifier = Modifier.size(28.dp)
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
                setting.Editor()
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
    Row {
        IconButton(onClick = onUp, enabled = canMoveUp) {
            Icon(
                Icons.Filled.KeyboardArrowUp,
                contentDescription = stringResource(R.string.setting_move_up)
            )
        }
        IconButton(onClick = onDown, enabled = canMoveDown) {
            Icon(
                Icons.Filled.KeyboardArrowDown,
                contentDescription = stringResource(R.string.setting_move_down)
            )
        }
    }
}
