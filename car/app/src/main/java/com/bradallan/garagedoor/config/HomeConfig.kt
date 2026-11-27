package com.bradallan.garagedoor.config

import android.content.Context
import com.bradallan.garagedoor.diag.Trace
import com.bradallan.garagedoor.diag.TraceLog
import com.bradallan.garagedoor.garage.BridgeOpener
import com.bradallan.garagedoor.garage.OpenerController
import com.bradallan.garagedoor.net.BridgeClient
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Control
import com.bradallan.garagedoor.press.ObservedCanvas
import com.bradallan.garagedoor.R

/**
 * The whole configuration: the section, and every button in it.
 *
 * Ordering lives here rather than on the buttons. A device owns everything
 * about itself, but which slot it sits in relative to the others is a fact
 * about the set, and letting each one write its own index is how two of
 * them end up claiming slot three. [moveUp] and [moveDown] renumber the
 * whole list so that cannot happen.
 *
 * Built from a Context because the shipped defaults - "Home", "Garage" -
 * are string resources. Nothing else here needs one.
 */
class HomeConfig(context: Context) {

    private val store = SettingsStore(context)

    /**
     * The client's record of what it did to itself.
     *
     * Collected always and written to a file, because the occurrence
     * worth having is usually the first one - before anybody thought to
     * switch anything on. The SETTING only controls the logcat echo and
     * whether the panel is shown, which is all it ever could control
     * usefully: there is no adb on a Polestar.
     *
     * The flag is read through a function, not copied, for the same
     * reason the token is: this outlives the screen that built it.
     */
    private val trace = Trace(
        toLogcat = { section.showsDiagnostics },
        log = TraceLog(context.applicationContext)
    )

    val section: SectionConfig = SectionConfig(
        store = store,
        defaultTitle = context.getString(R.string.app_name),
        heading = context.getString(R.string.settings_section_heading)
    )

    /**
     * Every button that exists, enabled or not, in slot order.
     *
     * A lock or a camera is added to this list and nowhere else.
     */
    /**
     * What the garage is reached through today.
     *
     * Built here because the address and the token belong to the
     * section, and suppliers rather than values for the reason
     * BridgeClient has always taken them that way: this outlives the
     * screen that made it, and a copy taken at construction is the one
     * that was current before anybody enrolled.
     *
     * It is a BridgeOpener only incidentally. A Nest, or an opener with
     * its own cloud, is a different OpenerController here and nothing
     * above this line changes.
     */
    private val opener: OpenerController = BridgeOpener(
        BridgeClient(
            addresses = { section.bridgeAddresses() },
            token = { section.token }
        ),
        trace = trace
    )

    private val allDevices: List<DeviceConfig> = listOf(
        GarageDoorConfig(store, context.getString(R.string.device_garage), opener),
        // A shell with nothing behind it, kept so the grid can be judged
        // with more than one button in it. Disable it in Settings.
        DoorLockConfig(store, context.getString(R.string.device_lock))
    )

    /**
     * One live control per enabled device, built once.
     *
     * Built HERE and remembered by the caller, never rebuilt per
     * composition: a Control holds the object that currently speaks for
     * its device, and rebuilding one mid-routine would throw away a
     * press that is still running.
     */
    fun controls(): List<Control> {
        return enabledDevices.map { device ->
            // Both chokepoints get the trace: the canvas records every
            // frame drawn, the control records every press and handover.
            // Between them that is the whole story of a press, and
            // nothing in the routines themselves has to know.
            val canvas = ObservedCanvas(
                initial = Appearance(colour = R.color.polestar_disabled),
                trace = trace,
                name = device.name
            )
            Control(
                id = device.id,
                name = device.name,
                glyph = device.glyph,
                canvas = canvas,
                startup = device.startup(canvas),
                trace = trace
            )
        }
    }

    /** In the order the grid will show them. */
    val devices: List<DeviceConfig>
        get() = allDevices.sortedBy { it.position }

    /** The ones that take a slot. */
    val enabledDevices: List<DeviceConfig>
        get() = devices.filter { it.isEnabled }

    /** Everything the settings screen lists, section first. */
    val groups: List<Configurable>
        get() = listOf(section) + devices

    /**
     * Whether the app should read anything before it is asked to act.
     *
     * False while any enabled device is content to draw an assumption
     * rather than ask. Reading would be strictly more truthful on screen
     * and strictly more traffic, and the safety check does not depend on
     * it either way.
     *
     * Note what this is NOT: a polling interval. Nothing polls the garage
     * door, by instruction. This is at most one read.
     */
    val readsOnStart: Boolean
        get() = enabledDevices.none { it is GarageDoorConfig && it.assumesClosedOnStart }

    fun moveUp(device: DeviceConfig) {
        shift(device, -1)
    }

    fun moveDown(device: DeviceConfig) {
        shift(device, 1)
    }

    /**
     * Swap with the neighbour, then renumber everything.
     *
     * Renumbering the whole list rather than the two that moved means the
     * stored positions are always 0..n-1 with no gaps, whatever state they
     * were in beforehand - including the first run, when nobody has a
     * stored position at all.
     */
    private fun shift(device: DeviceConfig, delta: Int) {
        val ordered = devices.toMutableList()
        val from = ordered.indexOf(device)
        val to = from + delta
        if (from < 0 || to < 0 || to >= ordered.size) {
            return
        }
        ordered.removeAt(from)
        ordered.add(to, device)
        ordered.forEachIndexed { index, moved -> moved.moveTo(index) }
    }
}
