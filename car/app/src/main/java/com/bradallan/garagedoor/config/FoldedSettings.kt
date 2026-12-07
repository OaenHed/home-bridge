package com.bradallan.garagedoor.config

import androidx.annotation.StringRes
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.colorResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.bradallan.garagedoor.R

/**
 * Several settings behind one line, folded away until asked for.
 *
 * It is a Setting itself, which is the whole trick: the settings screen
 * renders a list of them and has no idea one of these contains three
 * more. Anything that wants to tuck a corner of its configuration out of
 * the way returns one of these from settings() and nothing else changes
 * - no flag on the screen, no `when` ladder, no second kind of list.
 *
 * What it is FOR: the fields that are real but rarely touched. A
 * geofence is set once, if ever, and six boxes belonging to it sat above
 * the two somebody actually came to change. Folding is not hiding - the
 * line is right there and says what is under it.
 *
 * The open state is not stored. Which panels somebody had open is about
 * this visit to the screen and nothing else; persisting it would mean a
 * settings screen that remembers a glance from three weeks ago.
 */
class FoldedSettings(
    key: String,
    @StringRes label: Int,
    store: Preferences,
    private val members: List<Setting>,
    /**
     * The switch that turns everything under this line on and off, or
     * null for a panel that is merely folded.
     *
     * Drawn first and always operable - a switch that disabled itself
     * could not be switched back - with everything below it drawn
     * disabled while it is down. Without one, a geofence was live
     * merely because a coordinate had been captured: every panel looked
     * identical whether or not it did anything, and the rule that
     * decided was nowhere on the screen.
     */
    private val gate: Setting? = null,
    /** Whether the gate is currently up. Read from the gate's owner. */
    private val isOpen: () -> Boolean = { true }
) : SettingBase(key, label, store) {

    @Composable
    override fun Editor(enabled: Boolean) {
        var open by remember { mutableStateOf(false) }

        Column(modifier = Modifier.fillMaxWidth()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { open = !open }
                    .padding(vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = stringResource(label),
                    style = MaterialTheme.typography.titleSmall,
                    color = colorResource(R.color.polestar_subtitle),
                    modifier = Modifier.weight(1f)
                )
                Icon(
                    if (open) {
                        Icons.Filled.KeyboardArrowUp
                    } else {
                        Icons.Filled.KeyboardArrowDown
                    },
                    // The chevron is the only thing saying this opens, so
                    // it is the thing a screen reader has to be told.
                    contentDescription = stringResource(
                        if (open) R.string.device_collapse else R.string.device_expand
                    ),
                    tint = colorResource(R.color.polestar_subtitle)
                )
            }
            if (open) {
                if (gate != null) {
                    Spacer(Modifier.height(12.dp))
                    gate.Editor(enabled)
                }
                val live = enabled && isOpen()
                members.forEach { setting ->
                    Spacer(Modifier.height(12.dp))
                    setting.Editor(live)
                }
                Spacer(Modifier.height(4.dp))
            }
        }
    }
}
