package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.net.KnownDevice
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Inert
import com.bradallan.garagedoor.press.Press
import com.bradallan.garagedoor.R
// Aliased: the new press.Press is the state object, this is the
// request value sent with one. The old name goes when the old
// path does - see garage.Pulse, which already describes it better.

/**
 * Locks, as far as this app can draw them - which is not far.
 *
 * Registered so that a bridge reporting a lock gets a button rather than
 * silence. It has no controller: the bridge has no lock family yet, and
 * the day it grows one this is where the real thing is wired in.
 */
class DoorLockKind(
    private val store: Preferences,
    private val watched: WatchedDevice
) : DeviceKind {

    override val kind: String = "lock"

    /** One picture, so no picker appears. See DeviceConfig.settings. */
    override val icons: List<IconChoice> = listOf(
        IconChoice("padlock", R.drawable.ic_lock_outline, R.string.icon_lock_padlock)
    )

    override fun configure(known: KnownDevice, defaultPosition: Int): DeviceConfig {
        return DoorLockConfig(
            known, store, icons, watched, defaultIcon(known).key, defaultPosition
        )
    }
}

/**
 * A lock's configuration.
 *
 * Its device-specific settings are deliberately about EXERCISING the
 * interface rather than about a lock: a fault you can turn on, and a
 * withhold-while-driving you can turn on. Both reach states the garage
 * door cannot be made to reach on a desk, which is the entire reason this
 * exists.
 */
class DoorLockConfig(
    known: KnownDevice,
    store: Preferences,
    icons: List<IconChoice>,
    watched: WatchedDevice,
    defaultIcon: String,
    defaultPosition: Int
) : DeviceConfig(known, store, icons, watched, defaultIcon, defaultPosition) {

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

    override fun deviceSettings(): List<Setting> {
        return listOf(locked, faulted, withheldWhileDriving)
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
}
