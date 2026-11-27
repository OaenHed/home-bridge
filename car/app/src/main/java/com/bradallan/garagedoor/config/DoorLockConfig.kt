package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Inert
import com.bradallan.garagedoor.press.Press
import com.bradallan.garagedoor.R
// Aliased: the new press.Press is the state object, this is the
// request value sent with one. The old name goes when the old
// path does - see garage.Pulse, which already describes it better.

/**
 * The sample lock's configuration.
 *
 * Its device-specific settings are deliberately about EXERCISING the
 * interface rather than about a lock: a fault you can turn on, and a
 * withhold-while-driving you can turn on. Both reach states the garage door
 * cannot be made to reach on a desk, which is the entire reason this device
 * exists.
 *
 * Disable it in Settings and the section is back to one button. It is a
 * harness, not furniture.
 */
class DoorLockConfig(
    store: SettingsStore,
    defaultName: String
) : DeviceConfig(ID, store, defaultName, DEFAULT_POSITION) {

    private val locked = ToggleSetting(
        key("locked"),
        R.string.setting_lock_locked,
        store,
        fallback = true
    )

    private val faulted = ToggleSetting(
        key("fault"),
        R.string.setting_lock_fault,
        store,
        fallback = false
    )

    private val withheldWhileDriving = ToggleSetting(
        key("parked"),
        R.string.setting_lock_parked,
        store,
        fallback = true
    )

    override val glyph: Int = R.drawable.ic_lock_outline

    override fun deviceSettings(): List<Setting> {
        return listOf(locked, faulted, withheldWhileDriving)
    }

    /**
     * The whole of its behaviour: remember what it was last told.
     *
     * Written through the same store the settings use, so toggling the
     * button and toggling the Locked setting are the same act - which is
     * what makes it a usable harness rather than two states that drift.
     */
    private fun toggle() {
        store.putFlag(key("locked"), !locked.value)
    }

    /**
     * Nothing is wired to this yet, so it draws a lock and refuses to
     * pretend otherwise. Inert is the correct behaviour for a control
     * with nothing on the other end - not a placeholder for unfinished.
     */
    override fun startup(canvas: Canvas): Press {
        return Inert(
            canvas,
            Appearance(
                colour = R.color.polestar_icon,
                caption = null,
                pressable = false
            )
        )
    }


    private companion object {
        /**
         * Stable, and NOT to be tidied.
         *
         * Every setting this device owns is keyed off "frontdoor" -
         * its name, whether it is enabled, its slot, its geofence.
         * Renaming it would not migrate those, it would orphan
         * them, and the owner's configuration would silently
         * revert to defaults. It moved here from the deleted
         * device class unchanged, for exactly that reason.
         */
        const val ID = "frontdoor"

        /** Second slot. The garage was here first and is in daily use. */
        const val DEFAULT_POSITION = 1
    }
}
