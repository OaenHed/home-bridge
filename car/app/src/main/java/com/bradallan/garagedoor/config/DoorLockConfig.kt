package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.ui.DoorLockDevice
import com.bradallan.garagedoor.ui.HomeDevice
import com.bradallan.garagedoor.ui.VehicleState
import com.bradallan.garagedoor.ui.Press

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
) : DeviceConfig(DoorLockDevice.ID, store, defaultName, DEFAULT_POSITION) {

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

    override fun device(
        snapshot: HomeSnapshot,
        vehicle: VehicleState,
        onActivate: (Press) -> Unit
    ): HomeDevice {
        return DoorLockDevice(
            name = name,
            glyph = glyph,
            locked = locked.value,
            faulted = faulted.value,
            requiresParkedSetting = withheldWhileDriving.value,
            vehicle = vehicle,
            onToggle = ::toggle,
            onActivate = onActivate
        )
    }

    private companion object {
        /** Second slot. The garage was here first and is in daily use. */
        const val DEFAULT_POSITION = 1
    }
}
