package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.R

/**
 * The radius nothing smaller than is worth drawing.
 *
 * Measured rather than guessed - see docs/GEOFENCE.md. GPS at a
 * suburban house runs to a median of 4m, so 30m would clear the error
 * easily; what it would NOT clear is the house wifi, which reaches
 * 35-40m. A fence crossed inside the wifi footprint has its arrivals
 * eaten by the veto that only counts an arrival if the bridge was
 * unreachable beforehand.
 *
 * 75m is the settled figure for one more reason, and the best one: it
 * is where the car turns onto the street.
 */
const val DEFAULT_METRES = 75

/** Below this a fence is noise with a number on it. */
const val MINIMUM_METRES = 50

/**
 * Where a device is, and how close you have to be for it to matter.
 *
 * This is the stored half - a centre, a radius, and what being outside
 * means. It knows nothing about where the device is now: hand [watcher]
 * a fix and it will tell you about crossings. What a crossing MEANS is
 * the instance's to decide, which is the split docs/GEOFENCE.md is
 * about.
 *
 * [centre] is captured, never typed. An address needs a geocoder, a
 * postcode names a district rather than a point, and a pair of typed
 * decimals cannot be checked by eye - all three fail silently, with the
 * fence simply never firing. Standing in the spot and pressing a button
 * cannot be mistyped.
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
    private val centreSetting: PlaceSetting,
    private val distanceSetting: TextSetting,
    private val overrideSetting: ToggleSetting
) {

    /** Where it is centred, or null until somebody stood there. */
    val centre: Place?
        get() = centreSetting.place

    /**
     * Metres. Falls back to the default rather than to nothing, because
     * a fence with a centre and no radius is a fence somebody started
     * setting up and could not finish.
     */
    val radiusMetres: Int
        get() = distanceSetting.value.trim().toIntOrNull()?.takeIf { it >= MINIMUM_METRES }
            ?: DEFAULT_METRES

    /**
     * Whether the owner may proceed anyway, having been asked.
     *
     * Defaults to true. A fence that cannot be overridden turns a bad GPS
     * fix into a locked-out driver, which is a worse failure than an
     * unnecessary prompt.
     */
    val canOverride: Boolean
        get() = overrideSetting.value

    /** True once there is somewhere to measure from. */
    val isSet: Boolean
        get() = centre != null

    /**
     * The watcher for this fence, or null when there is nothing to
     * watch.
     *
     * A new one each time it is asked for, and deliberately: a Fence
     * remembers which side it was last on, and a fence whose centre or
     * radius has just been edited has no business remembering anything
     * about the old one.
     */
    fun watcher(): Fence? {
        return centre?.let { Fence(it, radiusMetres) }
    }

    fun settings(): List<Setting> {
        return listOf(centreSetting, distanceSetting, overrideSetting)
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
            key = centreSetting.key + ".panel",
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
        PlaceSetting(
            key = "$id.geofence.centre",
            label = R.string.setting_geofence_centre,
            store = store
        ),
        TextSetting(
            key = "$id.geofence.distance",
            label = R.string.setting_geofence_distance,
            store = store,
            fallback = DEFAULT_METRES.toString()
        ),
        ToggleSetting(
            key = "$id.geofence.override",
            label = R.string.setting_geofence_override,
            store = store,
            fallback = true
        )
    )
}
