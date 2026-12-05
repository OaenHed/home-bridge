package com.bradallan.garagedoor.config

import android.content.Context
import com.bradallan.garagedoor.diag.Trace
import com.bradallan.garagedoor.diag.TraceLog
import com.bradallan.garagedoor.garage.BridgeOpeners
import com.bradallan.garagedoor.net.BridgeClient
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Control
import com.bradallan.garagedoor.press.ObservedCanvas
import com.bradallan.garagedoor.R

/**
 * The whole configuration: the section, and every button in it.
 *
 * **What exists comes from the bridge.** This used to be a list written
 * here - one garage door and a sample lock - which meant the app could
 * only ever drive the door it was compiled for. The bridge is asked
 * instead, its answer is cached (see [DeviceCatalogue]), and each entry
 * is handed to whichever [DeviceKind] claims its family. Adding a second
 * door is now something somebody does on the admin page.
 *
 * The composition root, and the one place that names concretes: the
 * kinds this build can drive are registered below, explicitly, in an
 * order you can read. Nothing is discovered by reflection and nothing
 * registers itself as a side effect of being imported.
 *
 * Ordering lives here rather than on the buttons. A device owns everything
 * about itself, but which slot it sits in relative to the others is a fact
 * about the set, and letting each one write its own index is how two of
 * them end up claiming slot three. [moveUp] and [moveDown] renumber the
 * whole list so that cannot happen.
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
    /**
     * Readable from outside, because setting up is the part that goes
     * wrong and it was the one part nothing recorded. A press has been
     * traced end to end since the beginning; enrolling, searching and
     * asking the bridge what it holds were logcat-only, which on a car
     * is the same as nowhere.
     */
    val trace = Trace(
        toLogcat = { section.showsDiagnostics },
        log = TraceLog(context.applicationContext)
    )

    val section: SectionConfig = SectionConfig(
        store = store,
        defaultTitle = context.getString(R.string.app_name),
        heading = context.getString(R.string.settings_section_heading)
    )

    /**
     * The one connection to the bridge, shared by everything that uses
     * it.
     *
     * Suppliers rather than values for the reason BridgeClient has
     * always taken them that way: this outlives the screen that made it,
     * and a copy taken at construction is the one that was current
     * before anybody enrolled.
     */
    private val client = BridgeClient(
        addresses = { section.bridgeAddresses() },
        token = { section.token }
    )

    /** What the bridge said it controls, as of the last refresh. */
    val catalogue = DeviceCatalogue(store, client, trace = trace)

    /**
     * Every family this build can drive.
     *
     * A device whose family is not in here is left out of the grid and
     * said so in the trace - which is the honest answer for a car app
     * that meets a camera it has never heard of. It is not an error and
     * it is not a crash; the bridge is allowed to be newer than this.
     */
    private val kinds = DeviceKinds(
        listOf(
            GarageDoorKind(store, BridgeOpeners(client, trace)),
            DoorLockKind(store)
        )
    )

    private val allDevices: List<DeviceConfig> =
        catalogue.devices.mapIndexedNotNull { index, known ->
            val device = kinds.configure(known, index)
            if (device == null) {
                trace.note("no driver for ${known.kind} (${known.id}) - not shown")
            }
            device
        }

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
     * Swap with the neighbour AMONG THE ENABLED ONES, then renumber.
     *
     * Position means one thing - which slot in the grid - and only the
     * enabled devices take a slot. So ordering is a question about that
     * set and nothing else: moving a door up past a device that is
     * switched off would be a press that appears to do nothing, because
     * on screen nothing moved.
     *
     * It was briefly done within a FAMILY instead, back when the
     * settings screen was grouped by kind all the way down. That was
     * wrong for the same reason in reverse: the grid is one flat list of
     * nine slots and does not care which family fills them, so a door
     * that could never be moved above a lock could never reach slot one.
     *
     * Renumbering the whole list afterwards rather than the two that
     * moved means the stored positions are always 0..n-1 with no gaps,
     * whatever state they were in beforehand - including the first run,
     * when nobody has a stored position at all.
     */
    private fun shift(device: DeviceConfig, delta: Int) {
        val shown = enabledDevices
        val from = shown.indexOf(device)
        val to = from + delta
        if (from < 0 || to < 0 || to >= shown.size) {
            return
        }
        val other = shown[to]
        val mine = device.position
        device.moveTo(other.position)
        other.moveTo(mine)
        devices.forEachIndexed { index, moved -> moved.moveTo(index) }
    }
}
