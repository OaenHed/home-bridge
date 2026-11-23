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

    @Composable
    fun Editor()
}

/**
 * The part every setting shares: where it is stored and what it is called.
 */
abstract class SettingBase(
    override val key: String,
    @StringRes override val label: Int,
    protected val store: SettingsStore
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
    store: SettingsStore,
    private val fallback: String = "",
    @StringRes private val hint: Int? = null,
    private val secret: Boolean = false
) : SettingBase(key, label, store) {

    val value: String
        get() = store.text(key, fallback)

    /** Set from outside the editor - see SectionConfig.adoptToken. */
    fun set(value: String) {
        store.putText(key, value)
    }

    @Composable
    override fun Editor() {
        var current by remember { mutableStateOf(value) }
        OutlinedTextField(
            value = current,
            onValueChange = {
                current = it
                store.putText(key, it)
            },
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
    store: SettingsStore,
    private val fallback: Boolean = true
) : SettingBase(key, label, store) {

    val value: Boolean
        get() = store.flag(key, fallback)

    @Composable
    override fun Editor() {
        var current by remember { mutableStateOf(value) }
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(stringResource(label))
            Switch(
                checked = current,
                onCheckedChange = {
                    current = it
                    store.putFlag(key, it)
                }
            )
        }
    }
}
