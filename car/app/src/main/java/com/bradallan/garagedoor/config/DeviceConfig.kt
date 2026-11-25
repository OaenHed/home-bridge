package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.net.Interruption
import com.bradallan.garagedoor.ui.HomeDevice
import com.bradallan.garagedoor.ui.VehicleState
import com.bradallan.garagedoor.ui.Press

/**
 * Everything the bridge last told us, in one value.
 *
 * Devices read what they need and ignore the rest. One field today; a lock
 * and a camera will add their own rather than widening a single status
 * object that would then mean different things to different readers.
 */
class HomeSnapshot(
    val door: DoorStatus?,
    /**
     * Presses currently being held back, by device id.
     *
     * Keyed rather than carried on the device state because an
     * interruption is about a press, not about the device - the door is
     * perfectly fine, it is the press that was wrong.
     */
    val interruptions: Map<String, Interruption> = emptyMap(),
    /** Devices with a press in flight, by id. */
    val busy: Set<String> = emptySet(),
    /**
     * Devices the bridge is holding at this client's own request, by id.
     *
     * Distinct from an interruption: nothing is wrong and nothing was
     * refused. A press worked, and it asked the bridge to leave the
     * thing alone for a moment afterwards - a door lifting off the floor
     * must not be reversed into the concrete.
     *
     * The client knows the duration because it CHOSE it. It does not ask
     * the bridge whether the hold was applied; it only ever asks for one
     * in the case where it would be, and over-greying itself for two
     * seconds after a stale guess is harmless.
     */
    val holding: Set<String> = emptySet(),
    /**
     * Whether the bridge answered last time we tried.
     *
     * True before any attempt has been made - unasked is not unreachable -
     * and false only once a try has actually failed.
     */
    val reachable: Boolean = true
)

/**
 * The four settings every button has, plus the ability to build itself.
 *
 * Implements all of HomeConfigurable so a subclass never writes the
 * plumbing: it supplies a default name and position, says what else it
 * needs through [deviceSettings], and builds its live device. Everything a
 * camera and a door lock have in common is already here.
 *
 * Note the split from HomeDevice. A device is a snapshot - built from one
 * reading and thrown away on the next - while its configuration outlives
 * every reading. Keeping them apart is what lets the device stay immutable.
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

    /** Build the live device for one reading. */
    abstract fun device(
        snapshot: HomeSnapshot,
        vehicle: VehicleState,
        onActivate: (Press) -> Unit
    ): HomeDevice
}
