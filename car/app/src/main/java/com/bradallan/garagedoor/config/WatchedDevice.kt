package com.bradallan.garagedoor.config

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import com.bradallan.garagedoor.R

/**
 * Which device watches for arriving home. At most one, by construction.
 *
 * Every device can have a fence - its own centre, its own radius, its
 * own highlight - and exactly one of them can be switched on. Turning
 * one on turns the others off.
 *
 * **One value, not one flag per device.** Nine flags can express two
 * devices being on, so somebody would have to maintain the rule that
 * they are not, and a rule maintained is a rule that can be broken. A
 * single stored id cannot represent the state this forbids.
 *
 * It also fixes the thing that makes cross-device switches lie. Each
 * ToggleSetting keeps its own observable copy, so flipping one leaves
 * the others showing what they held when they last drew - the same
 * stale-copy fault that once left a diagnostics panel on screen after
 * its switch went off. Here there is one piece of state and every
 * switch reads it, so turning one on redraws the rest in front of you.
 * That is the difference between a rule you watch happen and a rule
 * applied behind the screen.
 */
class WatchedDevice(private val store: Preferences) {

    private val state = mutableStateOf(store.text(KEY, ""))

    fun watches(id: String): Boolean = state.value == id

    /** The switch this device's geofence panel draws. */
    fun switchFor(id: String): Setting = FenceSwitch(id, this)

    private fun set(id: String, on: Boolean) {
        val value = if (on) {
            id
        } else if (watches(id)) {
            ""
        } else {
            // Switching off something that was not on. Nothing to do,
            // and in particular not clearing somebody else's.
            return
        }
        store.putText(KEY, value)
        state.value = store.text(KEY, "")
    }

    /**
     * One device's end of it.
     *
     * A Setting so the geofence panel can draw it like anything else,
     * and so the settings screen never learns that one of its switches
     * means something about the others.
     */
    private class FenceSwitch(
        private val id: String,
        private val watched: WatchedDevice
    ) : Setting {

        /**
         * Where the ANSWER is kept, which is deliberately not a key of
         * this device's own: the value is "which device", held once.
         * Nothing writes here through this name; it is what a Setting
         * has to have.
         */
        override val key: String = KEY

        override val label: Int = R.string.setting_device_enabled

        @Composable
        override fun Editor(enabled: Boolean) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(stringResource(label))
                Switch(
                    checked = watched.watches(id),
                    enabled = enabled,
                    onCheckedChange = { watched.set(id, it) }
                )
            }
        }
    }

    private companion object {
        /**
         * Not namespaced per device, and that IS the mechanism. See the
         * class note: the shape of the storage is what makes two
         * devices being on unrepresentable.
         */
        const val KEY = "home.watching"
    }
}
