package com.bradallan.garagedoor.config

import android.content.Context
import com.bradallan.garagedoor.diag.Trace
import com.bradallan.garagedoor.diag.TraceLog
import com.bradallan.garagedoor.garage.BridgeOpeners
import com.bradallan.garagedoor.net.BridgeClient
import com.bradallan.garagedoor.net.Presence
import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Control
import com.bradallan.garagedoor.press.ObservedCanvas
import com.bradallan.garagedoor.press.Stage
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

    /**
     * Kept, because things built here outlive the activity that asked
     * for them - the watcher runs while the screen is up and the
     * application context is the one that is still valid when it stops.
     */
    private val app: Context = context.applicationContext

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
    /**
     * The file the trace is kept in, held so it can be erased.
     *
     * Named rather than built inline because "forget everything" has to
     * reach it. The record of what this app did is as much a thing left
     * behind on a handed-back car as the credential is.
     */
    private val traceLog = TraceLog(context.applicationContext)

    val trace = Trace(
        toLogcat = { section.showsDiagnostics },
        log = traceLog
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
     * Whether this device is at the house, by whether the bridge answers
     * on a LAN address.
     *
     * One of these, shared: the survey measures where on a walk the LAN
     * takes over, and the geofence vetoes arrivals with the same answer.
     * Two copies would be two definitions of being home, and the fence
     * was sized from what the survey measured.
     */
    val presence = Presence(lanAddresses = { section.addresses.lan })

    /**
     * The one big surface, and whoever currently has it.
     *
     * Built here because it belongs to the SECTION rather than to any
     * device - there is one screen, and nine controls each holding
     * their own answer to "am I large" would be nine answers to one
     * question. Every Control is handed this same instance, so the
     * newest claim wins without anybody arbitrating.
     */
    val stage = Stage()

    /**
     * Every family this build can drive.
     *
     * A device whose family is not in here is left out of the grid and
     * said so in the trace - which is the honest answer for a car app
     * that meets a camera it has never heard of. It is not an error and
     * it is not a crash; the bridge is allowed to be newer than this.
     */
    /**
     * Which device watches for arriving home. One object, shared by
     * every geofence, because at most one of them may be on and the
     * switches have to agree about which.
     */
    private val watched = WatchedDevice(store)

    private val kinds = DeviceKinds(
        listOf(
            GarageDoorKind(store, BridgeOpeners(client, trace), watched),
            DoorLockKind(store, watched)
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
                badge = device.badge,
                canvas = canvas,
                // One stage, shared by every control in the section,
                // because there is one screen. Handing each its own
                // would be nine answers to "who is large right now".
                theStage = stage,
                startup = device.startup(canvas),
                trace = trace
            )
        }
    }

    /**
     * Watches the fences of whatever is on the screen.
     *
     * Built FROM the controls rather than beside them: a crossing is
     * delivered to the live half, and the live half is built once and
     * remembered by the screen. Only enabled devices with a fence
     * actually set are watched, so a house that has never set one costs
     * nothing at all - [Homecoming] does not even ask for a fix.
     *
     * Matched by id rather than by position. The two lists are built
     * from the same one today, which is exactly the sort of thing that
     * stays true until somebody filters one of them.
     */
    fun homecoming(controls: List<Control>): Homecoming {
        val welcome = app.getString(R.string.arrived_home)
        val watching = enabledDevices.mapNotNull { device ->
            val fence = device.geofence.watcher() ?: return@mapNotNull null
            val control = controls.firstOrNull { it.id == device.id }
                ?: return@mapNotNull null
            Homeward(control, fence, device.arrival(welcome), trace)
        }
        return Homecoming(app, watching, presence, trace)
    }

    /**
     * How long this control holds the screen when it arrives.
     *
     * Asked per control rather than carried on one, so the answer is
     * read fresh from the device's settings: changing it takes effect
     * without rebuilding a Control, and a Control is built once and
     * must not be rebuilt behind a press that is still running.
     */
    fun highlightMillis(control: Control): Long {
        return devices.firstOrNull { it.id == control.id }?.geofence?.highlightMillis
            ?: (DEFAULT_HIGHLIGHT_SECONDS * 1_000L)
    }

    /**
     * Forget this house entirely.
     *
     * Everything the app has ever written on this device: the bridge
     * addresses, the credential, every device's name, slot, icon and
     * fence, and the record of what the app did. For handing a car back
     * at the end of a lease, or selling a phone.
     *
     * What it CANNOT do is revoke the credential at the other end. The
     * bridge requires the enrolment phrase to forget a client, and this
     * app deliberately never stores the phrase - so the token is dead
     * here and still listed there until somebody removes it on the
     * admin page. The confirmation says so, because finding out later
     * is worse.
     *
     * Nothing here tries to tidy up afterwards. Every Setting holds its
     * value in observable state read once at construction, so the only
     * honest thing after this is to build them all again - which is why
     * the caller recreates the screen rather than this trying to reset
     * objects one by one.
     */
    fun forgetEverything() {
        traceLog.clear()
        store.clear()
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
