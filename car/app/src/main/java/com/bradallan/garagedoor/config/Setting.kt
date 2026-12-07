package com.bradallan.garagedoor.config

import androidx.annotation.StringRes
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation

/**
 * One editable thing.
 *
 * A setting draws its own editor. That is the whole reason this is an
 * interface: the settings screen renders a list of them without knowing
 * whether any given one is a text field, a switch or something not yet
 * written. A `when (setting)` ladder in the screen would be the shape worth
 * avoiding, and it would have to be edited every time a device wants a kind
 * of field nobody has needed before.
 *
 * Settings write through to the store as they are edited. There is no Save
 * button, and so no way to be looking at a value the app is not using.
 */
interface Setting {

    /** Storage key. Namespaced by its owner, so two devices cannot collide. */
    val key: String

    @get:StringRes
    val label: Int

    /**
     * Draw it.
     *
     * [enabled] is false when the thing this setting belongs to is
     * switched off - a geofence whose own switch is down. The setting
     * decides what that LOOKS like, because it is the only thing that
     * knows whether it is a field, a switch or a row of pictures. What
     * it must not do is stay operable: a control that accepts a value
     * nothing reads is exactly the kind of quiet lie this screen is
     * meant not to tell.
     *
     * NO DEFAULT VALUE, and that is not a style choice. A @Composable
     * with a default argument on an INTERFACE generates a synthetic
     * stub belonging to no file, and the Compose compiler's target
     * inferencer walks declarations by file - it dies with "An
     * operation is not implemented: Unknown file" and names nothing at
     * all. Every call site saying `true` is cheap beside a build
     * failure that points nowhere.
     */
    @Composable
    fun Editor(enabled: Boolean)
}

/**
 * The part every setting shares: where it is stored and what it is called.
 */
abstract class SettingBase(
    override val key: String,
    @StringRes override val label: Int,
    protected val store: Preferences
) : Setting

/**
 * Free text: an address, a name, a token.
 *
 * [secret] only hides the characters on screen. It is not storage
 * protection and does not pretend to be; see SettingsStore.
 */
class TextSetting(
    key: String,
    @StringRes label: Int,
    store: Preferences,
    private val fallback: String = "",
    @StringRes private val hint: Int? = null,
    private val secret: Boolean = false,
    /**
     * Shown, but not typed into.
     *
     * A parameter rather than a second class, because read-only is one
     * more property of a text field and not a different kind of thing -
     * the same reason caption and pressability are parameters on an
     * Appearance. It renders identically to an editable field on
     * purpose: a value the owner can SEE but not change should still
     * look like it belongs beside the one they can.
     */
    private val readOnly: Boolean = false,
    /** What an empty read-only field says instead of sitting blank. */
    @StringRes private val placeholder: Int? = null
) : SettingBase(key, label, store) {

    /**
     * Observable, and held by the setting rather than by its editor.
     *
     * The same fix ToggleSetting's own comment describes, and it was
     * missing here for the same reason it was missing there: the editor
     * kept a remembered copy and wrote through to the store, so the
     * value had two homes. Anything ELSE reading the setting carried on
     * seeing what was stored when it last composed.
     *
     * That is what left Enrol greyed out beside a perfectly good
     * address: the button's enabled state is read from this, the Row it
     * sits in composed once while the box was empty, and typing into
     * the box recomposed the box and nothing else. Reading this from a
     * composable now subscribes it, so the button wakes up on the
     * keystroke that makes it usable.
     *
     * Blank still means absent - see SettingsStore.text - so clearing a
     * box shows what it falls back to instead of sitting empty. That is
     * visible rather than hidden, which is the point: a device name
     * cleared to nothing IS the bridge's name.
     */
    private val state = mutableStateOf(store.text(key, fallback))

    val value: String
        get() = state.value

    /** Set from outside the editor - see SectionConfig.adoptToken. */
    fun set(value: String) {
        // The store first: it is the durable answer, and the state is
        // its echo. Read back through the store so the blank-means-
        // absent rule lives in one place.
        store.putText(key, value)
        state.value = store.text(key, fallback)
    }

    @Composable
    override fun Editor(enabled: Boolean) {
        if (readOnly) {
            // Read straight through, with no remembered copy. There is
            // nothing to type, so the only way this changes is somebody
            // else writing it - and a copy taken at first composition
            // would then show the old value until the screen happened
            // to rebuild.
            // DISABLED, not merely readOnly. readOnly alone still draws
            // at full strength - same border, same text colour - so it
            // looks exactly like a field that simply has not been typed
            // in yet, and the first thing anybody does is try to type in
            // it. Disabled dims the whole control, which is the only
            // part of this a person actually reads.
            OutlinedTextField(
                value = value,
                onValueChange = { },
                readOnly = true,
                enabled = false,
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
                label = { Text(stringResource(label)) },
                placeholder = placeholderText(),
                supportingText = hintText()
            )
            return
        }
        OutlinedTextField(
            value = value,
            onValueChange = { set(it) },
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
            label = { Text(stringResource(label)) },
            supportingText = hintText(),
            visualTransformation = if (secret) {
                PasswordVisualTransformation()
            } else {
                VisualTransformation.None
            }
        )
    }

    @Composable
    private fun placeholderText(): (@Composable () -> Unit)? {
        if (placeholder == null) {
            return null
        }
        return { Text(stringResource(placeholder)) }
    }

    @Composable
    private fun hintText(): (@Composable () -> Unit)? {
        if (hint == null) {
            return null
        }
        return { Text(stringResource(hint), style = MaterialTheme.typography.bodySmall) }
    }
}

/** On or off: whether a device is shown at all, for instance. */
class ToggleSetting(
    key: String,
    @StringRes label: Int,
    store: Preferences,
    private val fallback: Boolean = true
) : SettingBase(key, label, store) {

    /**
     * Observable, and held by the setting rather than by whoever draws it.
     *
     * The editor used to keep its own remembered copy, which meant the
     * flag had two homes: the switch knew it had been flipped and the
     * store knew, but anything ELSE reading the setting carried on
     * seeing the old value until something unrelated forced a redraw.
     * That is how turning diagnostics off left the panel on screen.
     *
     * One home, and reading it from a composable subscribes that
     * composable - so a panel that depends on this flag disappears the
     * moment the switch moves, without anybody wiring up a callback.
     */
    private val state = mutableStateOf(store.flag(key, fallback))

    val value: Boolean
        get() = state.value

    private fun set(enabled: Boolean) {
        // The store first: it is the durable answer, and the state is
        // only its echo for the screen's benefit.
        store.putFlag(key, enabled)
        state.value = enabled
    }

    @Composable
    override fun Editor(enabled: Boolean) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(stringResource(label))
            Switch(
                checked = value,
                enabled = enabled,
                onCheckedChange = { set(it) }
            )
        }
    }
}
