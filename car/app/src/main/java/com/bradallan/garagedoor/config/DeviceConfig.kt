package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.KnownDevice
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Press
// Aliased: the new press.Press is the state object, this is the
// request value sent with one. The old name goes when the old
// path does - see garage.Pulse, which already describes it better.


/**
 * The settings every button has, plus the ability to build itself.
 *
 * Implements all of HomeConfigurable so a subclass never writes the
 * plumbing: it says what else it needs through [deviceSettings], and
 * builds its live device. Everything a camera and a door lock have in
 * common is already here.
 *
 * Note the split from the live control. This is the PERSISTED half -
 * whether it is switched on, which slot it sits in, which icon it wears -
 * and it outlives every run of the app. A Control is the running half: it
 * is built once when the screen appears, holds whatever Press currently
 * speaks for the device, and goes away with the screen.
 *
 * The configuration is therefore the thing that may be read at any time,
 * and the Control is the thing that must never be rebuilt behind a press
 * that is still running.
 *
 * **The device itself comes from the bridge.** [known] is what the bridge
 * said exists - an id, a name, a family - and this class holds only what
 * is local to THIS screen: the slot, the icon, the geofence. Which is the
 * right split, because a slot in a car's grid is nobody else's business
 * and a door's name is not this app's to decide.
 */
abstract class DeviceConfig(
    private val known: KnownDevice,
    store: Preferences,
    icons: List<IconChoice>,
    /** Which device the house watches for. At most one; see WatchedDevice. */
    watched: WatchedDevice,
    /**
     * Which icon this one starts with, read off its name by its kind -
     * see DeviceKind.defaultIcon. A default and not a decision: the
     * owner's pick is stored and wins from then on.
     */
    defaultIcon: String,
    defaultPosition: Int
) : ConfigurableBase(known.id, store), HomeConfigurable {

    /**
     * OFF until somebody says otherwise.
     *
     * The bridge's list is everything it CAN drive, which is not the
     * same as everything this screen should hold - a house with four
     * doors does not put all four in a car, and a simulated door used
     * for testing has no business appearing in one at all. So a device
     * that turns up is listed and not switched on, and the grid only
     * ever holds what was chosen.
     */
    private val enabledSetting =
        ToggleSetting(key("enabled"), R.string.setting_device_enabled, store, fallback = false)

    /**
     * What this client calls it - the bridge's name until told otherwise.
     *
     * The fallback IS the bridge's name, which makes the two agree by
     * default and keeps the renaming done on the admin page flowing
     * through to every client that never disagreed. Type something here
     * and this client uses it; clear the box and it goes back to
     * following the bridge, because a blank stored value reads as
     * absent (see SettingsStore.text).
     *
     * Editable because this is the word spoken on every press - "Garage
     * - Closed" - and the thing somebody wants to change is usually how
     * their own car addresses them, not what the house calls the door.
     * Nothing is keyed on it, here or anywhere: the id does that, which
     * is exactly what makes a label safe to edit in two places.
     */
    private val nameSetting = TextSetting(
        key = key("name"),
        label = R.string.setting_device_name,
        store = store,
        fallback = known.name.ifBlank { known.id }
    )

    private val iconSetting =
        IconSetting(key("icon"), R.string.setting_device_icon, store, icons, defaultIcon)

    private val positionKey = key("position")

    private val defaultSlot = defaultPosition

    override val geofence: Geofence = Geofence(known.id, store, watched)

    override val name: String
        get() = nameSetting.value

    override val isEnabled: Boolean
        get() = enabledSetting.value

    override val position: Int
        get() = store.text(positionKey, defaultSlot.toString()).toIntOrNull() ?: defaultSlot

    override val heading: String
        get() = name

    /**
     * How the bridge refers to this device, for somebody who has to
     * match it against something outside this app.
     *
     * The id first, because that is the name in the journal
     * (`garagebridge.door.garage`), in the API path and on the admin
     * page - the one thing about a device that never changes and is
     * never translated. The bridge's own NAME follows it when the owner
     * has renamed the device locally, which is the case this exists
     * for: three doors called Garage Left, Middle and Right on the
     * client are unmatchable to garage, test and right on the Pi, and
     * renaming them was something the app invited.
     *
     * The device answers this itself rather than the screen assembling
     * it, because the screen would have to reach in for the id, the
     * local name and the bridge's name to do it - three facts about one
     * device, held together nowhere.
     */
    val bridgeLabel: String
        get() = if (name == known.name) id else "$id  ·  ${known.name}"

    /**
     * The heading this device sits under, in the BRIDGE's words.
     *
     * Not derived from the kind here: the bridge already answers this
     * (see IoTDevice.group_label) and deriving it a second time is two
     * answers to one question, with this one being the stale half the
     * day a family is renamed.
     */
    val groupLabel: String
        get() = known.groupLabel.ifBlank { known.kind }

    /** Whichever of its kind's icons the owner picked. */
    override val glyph: Int
        get() = iconSetting.glyph

    /**
     * The globe, when this is the device that greets you on arrival.
     *
     * Both conditions, and the second is the interesting one: a device
     * that is switched OFF takes no slot and answers no press, so it
     * cannot greet anybody either. Its geofence settings are untouched
     * - centre, radius, highlight and the title of being the watched
     * one all survive - so switching the device back on restores the
     * greeting without anything to set up again.
     */
    override val badge: Int?
        get() = if (isEnabled && geofence.isEnabled) R.drawable.ic_watching else null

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
     * Final on purpose: the name, enabled, the icon and the geofence
     * appear on every device, in the same order, and a subclass cannot
     * drop them.
     *
     * The icon appears only where there is a choice to make. A kind that
     * offers one picture would draw a picker with a single option in it,
     * which is a row of screen saying "this is the only one".
     */
    final override fun settings(): List<Setting> {
        val icon = if (iconSetting.isWorthOffering) listOf(iconSetting) else emptyList()
        return listOf(nameSetting, enabledSetting) + icon +
            deviceSettings() + geofence.folded(store)
    }

    /** Whatever this kind of device needs beyond the common ones. */
    protected abstract fun deviceSettings(): List<Setting>

    /**
     * What this device does about having arrived home.
     *
     * The fence is the same for every device and is already here; what a
     * crossing MEANS is the device's own business, and this is where it
     * says so. Every device gets the announcement unless it overrides -
     * see [Arrival] for the other answer, and docs/GEOFENCE.md for why
     * neither of them acts.
     *
     * [words] is handed in rather than looked up because a localised
     * string needs a Context and a configuration does not have one. It
     * is a label and nothing else: a device that picks [Event] ignores
     * it entirely.
     */
    open fun arrival(words: String): Arrival {
        // The hold comes from this device's OWN fence, which is where
        // the owner set it, rather than being passed down from whoever
        // is building the watch. A device that answers for how it
        // greets you should answer for how long, too.
        return Announce(words, geofence.highlightMillis)
    }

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
