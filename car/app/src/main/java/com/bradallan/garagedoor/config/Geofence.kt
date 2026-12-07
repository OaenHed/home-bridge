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
 * How long an arriving device holds the screen, by default.
 *
 * Measured against one house and one drive: the fence is crossed at the
 * turn onto the street, which is well under a minute from standing at
 * the door. Every part of that is somebody's own - where the fence
 * sits, how long the turn-in takes, how long they sit in the car - so
 * it is a default and not a decision.
 */
const val DEFAULT_HIGHLIGHT_SECONDS = 45

/**
 * Below this it is a notification rather than an offer.
 *
 * Four seconds was the first attempt at this and the owner missed it
 * while looking straight at the screen it appeared on.
 */
const val MINIMUM_HIGHLIGHT_SECONDS = 10

/**
 * Above this it is furniture, and worse: an arriving device takes the
 * whole grid, so an offer nobody wanted hides the other eight.
 */
const val MAXIMUM_HIGHLIGHT_SECONDS = 300

private const val MILLIS_PER_SECOND = 1_000L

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
    /** Which device the whole house is watching, if any. At most one. */
    private val watched: WatchedDevice,
    private val id: String,
    private val centreSetting: PlaceSetting,
    private val distanceSetting: TextSetting,
    private val highlightSetting: TextSetting,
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
     * How long this device holds the screen when it notices arriving.
     *
     * Per device, and in the geofence panel rather than in the general
     * settings, for two reasons that point the same way. It is only
     * meaningful if this device has a fence at all, so beside the fence
     * is where somebody looking for it will look - and a setting under
     * General would need a sentence explaining what highlighting has to
     * do with anything, which is the kind of permanent explanatory text
     * this screen does not carry.
     *
     * Out of range reads as the default rather than as zero, the same
     * rule the radius follows: a half-typed number must not switch a
     * feature off in silence.
     */
    val highlightMillis: Long
        get() = (highlightSetting.value.trim().toIntOrNull()
            ?.takeIf { it in MINIMUM_HIGHLIGHT_SECONDS..MAXIMUM_HIGHLIGHT_SECONDS }
            ?: DEFAULT_HIGHLIGHT_SECONDS) * MILLIS_PER_SECOND

    /**
     * Whether the owner may proceed anyway, having been asked.
     *
     * Defaults to true. A fence that cannot be overridden turns a bad GPS
     * fix into a locked-out driver, which is a worse failure than an
     * unnecessary prompt.
     */
    val canOverride: Boolean
        get() = overrideSetting.value

    /**
     * Whether this device is the one watching for an arrival.
     *
     * Off until somebody says so, exclusive across devices, and
     * VISIBLE - which is the point. A fence used to be live merely
     * because a coordinate had been captured, so a panel looked
     * identical whether or not it did anything.
     *
     * Every device keeps its own centre, radius and highlight whether
     * or not it is the chosen one, so switching from the garage to the
     * lock and back loses nothing.
     */
    val isEnabled: Boolean
        get() = watched.watches(id)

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
        if (!isEnabled) {
            return null
        }
        return centre?.let { Fence(it, radiusMetres) }
    }

    fun settings(): List<Setting> {
        return listOf(centreSetting, distanceSetting, highlightSetting, overrideSetting)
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
            members = settings(),
            gate = watched.switchFor(id),
            isOpen = { isEnabled }
        )
    }

    /**
     * A constructor rather than a factory, so every geofence stores its two
     * halves under the same field names without anyone having to remember
     * to call something.
     */
    constructor(id: String, store: Preferences, watched: WatchedDevice) : this(
        watched,
        id,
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
        TextSetting(
            key = "$id.geofence.highlight",
            label = R.string.setting_geofence_highlight,
            store = store,
            fallback = DEFAULT_HIGHLIGHT_SECONDS.toString()
        ),
        ToggleSetting(
            key = "$id.geofence.override",
            label = R.string.setting_geofence_override,
            store = store,
            fallback = true
        )
    )
}
