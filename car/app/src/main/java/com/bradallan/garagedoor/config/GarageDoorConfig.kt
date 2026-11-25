package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.ui.GarageDoorDevice
import com.bradallan.garagedoor.ui.HomeDevice
import com.bradallan.garagedoor.ui.VehicleState
import com.bradallan.garagedoor.ui.Press

/**
 * The garage door's configuration.
 *
 * Most of the opener's tuning - travel time, close grace - deliberately
 * lives on the bridge, where the state machine that uses it lives, because
 * duplicating it here would create two sources of truth for one fact.
 *
 * What belongs here instead is what this BUTTON believes, which is a
 * different thing from what the door is.
 */
class GarageDoorConfig(
    store: SettingsStore,
    defaultName: String
) : DeviceConfig(GarageDoorDevice.ID, store, defaultName, DEFAULT_POSITION) {

    /**
     * Whether a freshly started app draws the door shut without asking.
     *
     * On by default. What it buys is silence: the app makes no network
     * call at all until somebody presses something, which matters when
     * the thing at the other end is an MSG100 on a weak signal.
     *
     * What it does NOT buy is safety, and it is worth being exact about
     * that because an earlier version of this comment claimed otherwise.
     * A press declares "open" whatever is on screen, and the bridge
     * checks that against the door it reads itself - so a door standing
     * open is caught whether or not this is on. The setting only decides
     * whether the tile shows a guess or shows nothing until asked.
     *
     * Turn it off and the app reads once at startup, which is more honest
     * on screen at the cost of a call nobody asked for.
     */
    private val assumeClosed = ToggleSetting(
        key("assumeClosed"),
        R.string.setting_assume_closed,
        store,
        fallback = true
    )

    val assumesClosedOnStart: Boolean
        get() = assumeClosed.value

    override val glyph: Int = R.drawable.ic_garage_outline

    override fun deviceSettings(): List<Setting> {
        return listOf(assumeClosed)
    }

    override fun device(
        snapshot: HomeSnapshot,
        vehicle: VehicleState,
        onActivate: (Press) -> Unit
    ): HomeDevice {
        return GarageDoorDevice(
            status = snapshot.door,
            name = name,
            glyph = glyph,
            interruption = snapshot.interruptions[id],
            isBusy = snapshot.busy.contains(id),
            isHolding = snapshot.holding.contains(id),
            isReachable = snapshot.reachable,
            assumeClosedOnStart = assumesClosedOnStart,
            vehicle = vehicle,
            onActivate = onActivate
        )
    }

    private companion object {
        /** First slot: it was here first, and it is the one in daily use. */
        const val DEFAULT_POSITION = 0
    }
}
