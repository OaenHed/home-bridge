package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.BuildConfig
import com.bradallan.garagedoor.R

/**
 * The section itself: what it is called, and what it talks to.
 *
 * Not a HomeConfigurable - it is not a button, has no slot and no geofence.
 * It is a Configurable, so the settings screen lists it alongside the
 * devices without caring about the difference.
 *
 * The bridge address and token default to BuildConfig, which is a
 * developer convenience only. A build meant for anyone else ships those
 * empty, the fields come up blank, and the owner enters their own. Nothing
 * about one house is compiled into the APK.
 */
class SectionConfig(
    store: Preferences,
    defaultTitle: String,
    override val heading: String
) : ConfigurableBase(ID, store) {

    override val glyph: Int = R.drawable.ic_house_badge

    private val titleSetting =
        TextSetting(key("title"), R.string.setting_section_title, store, defaultTitle)

    /**
     * The LAN and public addresses, kept apart. See BridgeAddresses for
     * why one comma-joined string could not express the difference.
     */
    val addresses = BridgeAddresses(store) { name -> key(name) }

    /**
     * Public so the settings screen can hang the Devices button off it:
     * asking the bridge what it controls is what this credential is
     * FOR, and a button floating below the group would read as applying
     * to the address above it. Same reasoning as the enrol button
     * sitting on the LAN address.
     */
    val tokenSetting = TextSetting(
        key = key("token"),
        label = R.string.setting_bridge_token,
        store = store,
        fallback = BuildConfig.BRIDGE_TOKEN,
        secret = true
    )

    /** What the badge says. "Home" until somebody decides otherwise. */
    val title: String
        get() = titleSetting.value

    /**
     * Every address worth trying, LAN first. BridgeClient reorders by
     * whatever answered last and never fails over on a refusal.
     */
    fun bridgeAddresses(): List<String> = addresses.ordered()

    val token: String
        get() = tokenSetting.value

    /** Nothing works until there is somewhere to call. */
    val isConfigured: Boolean
        get() = addresses.isConfigured

    private val ownerSetting = TextSetting(key("owner"), R.string.enrol_owner, store)

    /**
     * Who this install was enrolled as. Not a secret, and not editable
     * here: changing it would make the name shown disagree with the name
     * the bridge has on the token, and the bridge's copy is the one that
     * appears in the log. Re-enrol to change it.
     */
    val owner: String
        get() = ownerSetting.value

    /**
     * Whether this install can talk to the bridge at all.
     *
     * Keyed on the TOKEN, not on the owner's name. A device enrolled
     * before names were collected has a perfectly good credential and no
     * label, and telling it that it is not enrolled would send somebody to
     * re-enrol something that already works.
     */
    val isEnrolled: Boolean
        get() = token.isNotBlank()

    /**
     * Store a token this device was just given.
     *
     * Written through the same setting the field edits, so enrolling and
     * typing end up in exactly one place. The value is never returned,
     * logged or shown - it goes from the bridge into settings and stops
     * there.
     */
    fun adoptToken(token: String, owner: String) {
        tokenSetting.set(token)
        ownerSetting.set(owner)
    }

    /**
     * The token is NOT offered for editing, deliberately.
     *
     * Enrolling fetches one and stores it; there is no longer a reason for
     * anybody to type a 43-character secret into a form, and a box that
     * invites it is a standing suggestion to paste credentials into a
     * screen. It is still read on every request - see BridgeClient - it is
     * simply not something this screen lets you touch.
     */
    private val traceSetting = ToggleSetting(
        key("trace"),
        R.string.setting_trace,
        store,
        fallback = false
    )

    /**
     * Whether the Diagnostics panel is shown, and whether the trace is
     * echoed to logcat.
     *
     * NOT whether it is collected - that happens always, because it is
     * free and because the occurrence worth seeing is usually the first
     * one, before anybody thought to switch anything on.
     */
    val showsDiagnostics: Boolean
        get() = traceSetting.value

    private val offerSetting = TextSetting(
        key = key("offerSeconds"),
        label = R.string.setting_offer_seconds,
        store = store,
        fallback = DEFAULT_OFFER_SECONDS.toString()
    )

    /**
     * How long an arrival stands on the screen before the grid returns.
     *
     * The owner's, because the right answer is a fact about THEIR drive:
     * where the fence sits on the approach, how long the turn-in takes,
     * how long they sit in the car before getting out. 45 seconds is the
     * measured default for one house and nothing more than that.
     *
     * Bounded at both ends, for reasons that are not symmetrical. Too
     * short and it is a notification rather than an offer - four seconds
     * was the first attempt and the owner missed it while looking
     * straight at the screen. Too long and it becomes furniture: the
     * grid is hidden while an offer stands, so an offer nobody wanted
     * takes the other devices with it.
     *
     * Out of range reads as the default rather than as zero, the same
     * rule the geofence radius follows: a setting somebody half-typed
     * must not disable the feature silently.
     */
    val offerMillis: Long
        get() = (offerSetting.value.trim().toIntOrNull()
            ?.takeIf { it in MINIMUM_OFFER_SECONDS..MAXIMUM_OFFER_SECONDS }
            ?: DEFAULT_OFFER_SECONDS) * MILLIS_PER_SECOND

    override fun settings(): List<Setting> {
        // The public address sits directly beneath the LAN one, and is
        // read-only: it is the bridge's to report, not a person's to
        // type. Shown rather than hidden because "where would this
        // device try from away" is a reasonable question to be able to
        // answer without a laptop. See BridgeAddresses.
        return listOf(
            titleSetting,
            addresses.lanSetting,
            addresses.publicSetting,
            offerSetting,
            traceSetting
        )
    }

    private companion object {
        /** Measured for one house: the turn onto the street to the door. */
        const val DEFAULT_OFFER_SECONDS = 45

        /** Below this it is a notification nobody acts on. */
        const val MINIMUM_OFFER_SECONDS = 10

        /** Above this it is furniture, and it hides the other devices. */
        const val MAXIMUM_OFFER_SECONDS = 300

        const val MILLIS_PER_SECOND = 1_000L

        const val ID = "section"
    }
}
