package com.bradallan.garagedoor.ui

import com.bradallan.garagedoor.config.HomeConfig
import com.bradallan.garagedoor.config.HomeSnapshot

/**
 * A passing message, and the device it came from.
 *
 * Carrying the device id rather than a finished string is what lets the
 * section put the name on the front. "Push again to close" is ambiguous
 * the moment two things in the grid could have said it, and a toast that
 * has to be traced back to a button is worse than no toast.
 */
class Toast(
    val deviceId: String,
    val text: String,
    /**
     * How long it should stand, decided by whoever had something to say.
     *
     * Carried rather than assumed, because the status line used to fade
     * every passing remark after a flat four seconds whatever it was.
     * That made three numbers out of one interaction - the bridge's
     * window, the app's hold, and this fade - and the offer to press
     * again vanished long before the window it described had shut.
     *
     * A message that must be acted on lives as long as the action is
     * good for. A message that is merely acknowledging a press can go as
     * soon as it has been read.
     */
    val millis: Long
)

/**
 * The section as it stands right now: its title, and who is in it.
 *
 * Both surfaces ask this rather than each assembling a list of their own.
 * The in-app tile and the home-screen widget must agree about which devices
 * exist, what they are called and which slot each sits in, and the only way
 * to guarantee that is to have one object answer.
 *
 * It is a snapshot over a configuration: [config] is the long-lived
 * settings, [snapshot] is the last reading from the bridge, and the devices
 * it hands out are rebuilt from both every time. Nothing is cached, so
 * nothing can be stale.
 *
 * [onActivate] is given the device's id and the purpose that device
 * declares for a press, rather than a per-device callback: the widget
 * cannot hold callbacks at all, only a PendingIntent carrying an id.
 */
class HomeSection(
    private val config: HomeConfig,
    private val snapshot: HomeSnapshot,
    private val vehicle: VehicleState,
    private val onActivate: (String, Press) -> Unit
) {

    val title: String
        get() = config.section.title

    val devices: List<HomeDevice>
        get() = config.enabledDevices.map { device ->
            device.device(snapshot, vehicle) { press -> onActivate(device.id, press) }
        }

    /**
     * The device with the most to say.
     *
     * DeviceCondition is declared in increasing severity, so a fault
     * outranks ordinary news rather than queueing behind it.
     */
    val loudest: HomeDevice?
        get() = devices.maxByOrNull { it.condition }

    /**
     * What the status line reads, decided here so the app and the widget
     * cannot word it differently.
     *
     * It names the device. "Open" is ambiguous the moment a front door
     * moves in next to the garage; "Garage - Open" is not - and that
     * ambiguity is the whole reason the name is settable.
     *
     * [notice] is the app's own trouble rather than a device's, and
     * outranks everything: while it is set, the devices are reporting
     * stale state.
     *
     * [toast] is the way forward offered after a held press - "Push again
     * to close" - and like everything else a device says, it goes out
     * under that device's name. It outranks the devices' own captions
     * because it is the only thing on screen the driver has to act on,
     * and it stands for as long as it says it does rather than for the
     * glance a caption gets.
     *
     * [notice] is NOT prefixed: it is the app's own trouble, not any
     * button's, and putting a device name on "Enter the bridge address"
     * would blame the garage door for it.
     *
     * Null means there is nothing worth saying yet.
     */
    fun statusLine(notice: String?, toast: Toast? = null): String? {
        if (notice != null) {
            return notice
        }
        if (toast != null) {
            return named(toast.deviceId, toast.text)
        }
        val device = loudest ?: return null
        val caption = device.caption ?: return null
        return device.name + SEPARATOR + caption
    }

    /**
     * Everything a device says is said in its name.
     *
     * The name is looked up rather than passed along with the message, so
     * a device renamed in Settings is renamed in its toasts too, including
     * ones already in flight.
     */
    private fun named(deviceId: String, text: String): String {
        val device = devices.firstOrNull { it.id == deviceId } ?: return text
        return device.name + SEPARATOR + text
    }

    /** Whether that line is reporting a problem, and so should not fade. */
    fun isFault(notice: String?): Boolean {
        if (notice != null) {
            return true
        }
        val device = loudest ?: return true
        return device.condition == DeviceCondition.FAULT
    }

    private companion object {
        /** Spaced hyphen, matching the car's own caption style. */
        const val SEPARATOR = "  -  "
    }
}
