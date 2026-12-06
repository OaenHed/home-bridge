package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.BuildConfig
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.BridgeClient

/**
 * The ways this device knows to reach the bridge.
 *
 * Two addresses, kept APART rather than as one comma-separated string,
 * because they have different owners and different lifetimes:
 *
 *  - The LAN address belongs to a person. It is typed once, during first
 *    contact, before any enrolment exists - there is no other way to find
 *    the bridge the first time.
 *  - The public address belongs to the BRIDGE. It comes back with a token
 *    and is never typed, because a public address somebody typed is a
 *    public address somebody can get wrong, and the failure shows up as
 *    "the garage is unreachable" from the far side of town.
 *
 * Held as one string they could not be told apart afterwards. Replacing a
 * public address that the ISP had changed would mean parsing the blob to
 * work out which element used to be the public one, and getting that wrong
 * silently discards the hand-entered LAN address - the one thing that
 * cannot be recovered automatically. Two settings, two owners, no
 * guessing.
 *
 * The ordering handed to BridgeClient puts the LAN address first: at home,
 * which is most of the time, it is direct and immediate. BridgeClient then
 * remembers whichever actually answered, so the cold order only matters
 * once. See its own notes on why a refusal never fails over.
 */
class BridgeAddresses(store: Preferences, keyOf: (String) -> String) {

    /**
     * Still `section.address`, deliberately.
     *
     * The key does not change, so an install that already has an address
     * typed into it keeps working untouched - the value means the same
     * thing it always did, it simply has a narrower name for it now.
     */
    val lanSetting = TextSetting(
        key = keyOf("address"),
        label = R.string.setting_bridge_address,
        store = store,
        fallback = BuildConfig.BRIDGE_BASE_URL
    )

    /**
     * Written only by enrolment or rotation, and READ-ONLY wherever it
     * is shown. It sits in the settings list beside the LAN address so
     * the owner can see what this device would try from away - but
     * there is no editor for it, anywhere, deliberately: a public
     * address somebody typed is a public address somebody can get
     * wrong, and the failure surfaces as an unreachable garage from the
     * far side of town rather than as a bad value in a box.
     *
     * Empty is a perfectly ordinary state: a bridge with no port forward
     * configured has no remote route to give out, and one that could not
     * confirm its address declines to guess. Either way this stays as it
     * was and the client simply has nothing to try from away - which is
     * why the empty field says "Enrol to set" rather than looking broken.
     */
    val publicSetting = TextSetting(
        key = keyOf("publicAddress"),
        label = R.string.setting_bridge_public_address,
        store = store,
        readOnly = true,
        placeholder = R.string.setting_bridge_public_address_empty
    )

    val lan: String
        get() = lanSetting.value

    val public: String
        get() = publicSetting.value

    /** Nothing works until there is somewhere to call. */
    val isConfigured: Boolean
        get() = lan.isNotBlank()

    /**
     * What BridgeClient should try, in order, with duplicates removed.
     *
     * The LAN field is still split on commas: it was a list before this
     * class existed and somebody may well have two addresses in there.
     * Honouring that costs nothing and silently dropping it would be a
     * regression for exactly the people who use the feature.
     */
    /**
     * Add one without losing the others.
     *
     * A house can have more than one network - an ISP router and a mesh,
     * a guest SSID, a subnet that only exists upstairs - and the bridge
     * answers on a different address from each. Whichever the phone
     * happens to join, one of them should work, which it will not if
     * finding a bridge on one network forgets the address that worked
     * on another.
     *
     * The LAN field has always been a comma-separated list: BridgeClient
     * splits it, tries them in order and remembers which answered. What
     * was missing was a way to GROW it that did not involve typing
     * commas into a box on a car's keyboard.
     */
    fun alsoKnow(address: String) {
        val tidy = address.trim().trimEnd('/')
        if (tidy.isEmpty()) {
            return
        }
        val known = BridgeClient.splitAddresses(lan).map { it.trimEnd('/') }
        if (tidy in known) {
            return
        }
        // Newest first: the one just found is the one on the network
        // this device is on now, so it is the one worth trying first.
        lanSetting.set((listOf(tidy) + known).joinToString(","))
    }

    fun ordered(): List<String> {
        val candidates =
            BridgeClient.splitAddresses(lan) + BridgeClient.splitAddresses(public)
        return candidates.distinct()
    }

    /**
     * Take the addresses the bridge just handed over with a token.
     *
     * The public address is adopted whenever the bridge names one. When it
     * names none - no forward configured, or it could not confirm its own
     * address - what we already had is LEFT ALONE rather than cleared: the
     * bridge saying "I cannot prove this right now" is not the same as
     * saying "that route is gone", and a client that forgets a working
     * remote address every time the internet hiccups would be worse than
     * one that keeps a slightly stale one and finds out on use.
     *
     * The LAN address is never overwritten here. The bridge reports the
     * address our own request arrived over, which is correct but no better
     * than what we already have - it IS what we already have, by
     * definition - and taking it back would let a hairpinned enrolment
     * replace a good LAN address with a public one.
     */
    fun adopt(publicAddress: String?) {
        val offered = publicAddress?.trim().orEmpty()
        if (offered.isEmpty()) {
            return
        }
        publicSetting.set(offered)
    }
}
