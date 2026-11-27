package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Press
// Aliased: the new press.Press is the state object, this is the
// request value sent with one. The old name goes when the old
// path does - see garage.Pulse, which already describes it better.


/**
 * The four settings every button has, plus the ability to build itself.
 *
 * Implements all of HomeConfigurable so a subclass never writes the
 * plumbing: it supplies a default name and position, says what else it
 * needs through [deviceSettings], and builds its live device. Everything a
 * camera and a door lock have in common is already here.
 *
 * Note the split from the live control. This is the PERSISTED half - what
 * the owner named it, whether it is switched on, which slot it sits in -
 * and it outlives every run of the app. A Control is the running half: it
 * is built once when the screen appears, holds whatever Press currently
 * speaks for the device, and goes away with the screen.
 *
 * The configuration is therefore the thing that may be read at any time,
 * and the Control is the thing that must never be rebuilt behind a press
 * that is still running.
 */
abstract class DeviceConfig(
    id: String,
    store: SettingsStore,
    defaultName: String,
    defaultPosition: Int
) : ConfigurableBase(id, store), HomeConfigurable {

    private val nameSetting =
        TextSetting(key("name"), R.string.setting_device_name, store, defaultName)

    private val enabledSetting =
        ToggleSetting(key("enabled"), R.string.setting_device_enabled, store, fallback = true)

    private val positionKey = key("position")

    private val defaultSlot = defaultPosition

    override val geofence: Geofence = Geofence(id, store)

    override val name: String
        get() = nameSetting.value

    override val isEnabled: Boolean
        get() = enabledSetting.value

    override val position: Int
        get() = store.text(positionKey, defaultSlot.toString()).toIntOrNull() ?: defaultSlot

    override val heading: String
        get() = name

    /**
     * Position is moved rather than edited as a field, because a slot number
     * typed into a box can collide with another device's and there is no
     * sensible thing to do when it does. The settings screen hands out
     * indices that are already consistent.
     */
    override fun moveTo(position: Int) {
        store.putText(positionKey, position.toString())
    }

    /**
     * Final on purpose: name, enabled and the geofence appear on every
     * device, in the same order, and a subclass cannot drop them.
     */
    final override fun settings(): List<Setting> {
        return listOf(nameSetting, enabledSetting) + deviceSettings() + geofence.settings()
    }

    /** Whatever this kind of device needs beyond the common four. */
    protected abstract fun deviceSettings(): List<Setting>

    /**
     * The Press this device starts out holding.
     *
     * Declared here because this class already builds its device from
     * the settings it owns, so it is the thing that knows whether the
     * garage is set to detect the door - and nothing outside needs to
     * tell a garage from a lock.
     *
     * The system issues ONE interrupt at startup. A device with nothing
     * to do draws its resting look and returns; a device with startup
     * work does it here, through a Press, rather than in a conditional
     * inside a screen.
     */
    abstract fun startup(canvas: Canvas): Press

}
