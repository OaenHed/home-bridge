package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.R

/**
 * Where a device is, and how close you have to be for it to matter.
 *
 * SKELETON. The fields are real - they are edited, stored and survive a
 * restart - but nothing reads them yet. No location permission is requested,
 * no position is sampled, and no behaviour changes when you cross the
 * radius. It is here so the shape is settled before something depends on it,
 * not because it works.
 *
 * [location] is free text on purpose. An address, a postcode or a
 * "lat,long" all round-trip, and choosing which of those to demand is a
 * decision for whoever implements the actual fencing - probably by handing
 * the string to a geocoder. Forcing a format now would be guessing.
 *
 * Owned by the device rather than the section because two devices in one
 * home can reasonably want different radii: a garage door you want at a
 * hundred metres, a front door lock only when you are at it.
 *
 * [canOverride] decides what being out of range MEANS, and the two answers
 * are genuinely different features:
 *
 *   true   the fence is advice. Acting from outside it raises a challenge -
 *          "You are not within normal range. Continue?" - and a yes goes
 *          through. This is the sensible default: being wrong about where
 *          somebody is should never be the thing that strands them
 *   false  the fence is a rule. Out of range, the device is simply
 *          unavailable, the same way a withheld control is while driving
 *
 * The challenge is a confirmation, not a credential. It guards against a
 * pocket press from the far side of town, not against someone holding the
 * phone.
 */
class Geofence(
    private val locationSetting: TextSetting,
    private val distanceSetting: TextSetting,
    private val overrideSetting: ToggleSetting
) {

    val location: String
        get() = locationSetting.value

    /** Metres. Null when unset or not a number - never a silent zero. */
    val distanceMetres: Int?
        get() = distanceSetting.value.trim().toIntOrNull()

    /**
     * Whether the owner may proceed anyway, having been asked.
     *
     * Defaults to true. A fence that cannot be overridden turns a bad GPS
     * fix into a locked-out driver, which is a worse failure than an
     * unnecessary prompt.
     */
    val canOverride: Boolean
        get() = overrideSetting.value

    /** True once both halves are present. Nothing acts on it yet. */
    val isSet: Boolean
        get() = location.isNotBlank() && distanceMetres != null

    fun settings(): List<Setting> {
        return listOf(locationSetting, distanceSetting, overrideSetting)
    }

    /**
     * The same three, behind one line.
     *
     * A fence is set once, if ever, and three boxes belonging to it sat
     * above the settings somebody actually opened a device to change.
     * The store is only needed because a Setting has one; nothing here
     * is written.
     */
    fun folded(store: Preferences): Setting {
        return FoldedSettings(
            key = locationSetting.key + ".panel",
            label = R.string.setting_geofence_group,
            store = store,
            members = settings()
        )
    }

    /**
     * A constructor rather than a factory, so every geofence stores its two
     * halves under the same field names without anyone having to remember
     * to call something.
     */
    constructor(id: String, store: Preferences) : this(
        TextSetting(
            key = "$id.geofence.location",
            label = R.string.setting_geofence_location,
            store = store
        ),
        TextSetting(
            key = "$id.geofence.distance",
            label = R.string.setting_geofence_distance,
            store = store
        ),
        ToggleSetting(
            key = "$id.geofence.override",
            label = R.string.setting_geofence_override,
            store = store,
            fallback = true
        )
    )
}
