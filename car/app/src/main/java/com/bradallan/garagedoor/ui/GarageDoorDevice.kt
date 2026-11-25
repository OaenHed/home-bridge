package com.bradallan.garagedoor.ui

import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.DoorStatus
import com.bradallan.garagedoor.net.Interruption

/**
 * The garage door, as the Home section sees it.
 *
 * This is the only class in the UI that knows what a door is. It reads the
 * bridge's status and answers the questions HomeDevice asks; the tile and
 * the widget both render whatever it says without inspecting it.
 *
 * Built from a status rather than holding one that changes: a new status
 * means a new device. Nothing can set the condition, the colour or the
 * caption to something the status does not support.
 *
 * [status] is null when the bridge could not be reached at all.
 */
class GarageDoorDevice(
    private val status: DoorStatus?,
    override val name: String,
    override val glyph: Int,
    override val interruption: Interruption?,
    override val isBusy: Boolean,
    override val isHolding: Boolean,
    override val isReachable: Boolean,
    private val assumeClosedOnStart: Boolean,
    vehicle: VehicleState,
    private val onActivate: (Press) -> Unit
) : HomeDeviceBase(vehicle) {

    override val id: String = ID

    /**
     * What this button is currently OFFERING to do.
     *
     * Straight from the bridge's own nextAction - which is to say, the
     * thing the tile is showing. That is the app's expectation, and the
     * expectation is exactly what is worth checking: when it matches the
     * real door the press behaves like the wall button always has, and
     * only when it does not is the press held.
     *
     * So a door the app knows is open CLOSES ON ONE PRESS. This is not a
     * confirmation bolted onto closing. Closing is only ever delayed when
     * we were wrong about the door, and then by exactly one press.
     *
     * Before anything has been read the expectation comes from the
     * assumption instead: a garage door is usually shut, so the offer is
     * "open". That is what makes a car arriving home ask to OPEN, and it
     * is why a door standing open with somebody working under it is
     * caught rather than closed on them.
     *
     * Null only when there is no expectation at all - no reading and no
     * assumption - which the bridge reads as nothing to check.
     */
    override val intent: String?
        get() {
            val offering = status?.nextAction
            if (offering != null) {
                return offering
            }
            return if (assumeClosedOnStart) DoorStatus.ACTION_OPEN else null
        }

    override val badge: Int = R.drawable.ic_garage_badge

    /**
     * The interruption speaks over the door while it holds. "Already open"
     * is the only thing worth reading at that moment, and it is phrased as
     * the correction it is.
     */
    override val caption: String?
        get() {
            val held = interruption?.message
            if (held != null) {
                return held
            }
            if (!isReachable) {
                return OUT_OF_TOUCH
            }
            return status?.label
        }

    /**
     * Not withheld while driving, deliberately.
     *
     * Opening the garage on approach is the entire reason this exists, and
     * it is one tap on a tile - the same gesture the car already permits for
     * a seat heater. If Polestar's restriction manager disagrees it will
     * block the activity itself, which is its right; this is about what the
     * device asks for.
     */
    override val requiresParked: Boolean = false

    /**
     * Severity, in the order it has to be checked.
     *
     * Unreachable and a failed close are both faults. A close that did not
     * complete matters more than where the door currently reports being,
     * which is why it is tested before position.
     *
     * Stopped partway is ATTENTION, not a fault - the opener did as it was
     * told and nothing is broken, but the door is neither open nor shut.
     *
     * Everything that is not shut is ACTIVE, matching the car screen's own
     * use of orange two tiles over.
     */
    override val condition: DeviceCondition
        get() {
            if (!isReachable) {
                // Out of touch. Say so rather than keep drawing whatever
                // we last believed - this is the state the assumption
                // must not survive into.
                return DeviceCondition.FAULT
            }
            if (status == null) {
                // Nothing read yet. Assuming closed means looking closed,
                // rather than looking broken - an unread door is not a
                // faulty one. Nothing about safety rests on this: the
                // press declares "open" regardless of what is drawn, and
                // the bridge checks that against the real door.
                return if (assumeClosedOnStart) {
                    DeviceCondition.NORMAL
                } else {
                    DeviceCondition.FAULT
                }
            }
            if (!status.online) {
                return DeviceCondition.FAULT
            }
            if (status.closeFailed) {
                return DeviceCondition.FAULT
            }
            if (status.position == DoorStatus.POSITION_STOPPED) {
                return DeviceCondition.ATTENTION
            }
            return if (status.isClosed) {
                DeviceCondition.NORMAL
            } else {
                DeviceCondition.ACTIVE
            }
        }

    /**
     * Overridden, and the override is the whole point of the wall-button
     * model: a wall button does not refuse. The base class withholds
     * activation during a fault, which is right for a lock, but a door whose
     * close failed is exactly the door you most need to press again. Only
     * the bridge decides, and it says so in DoorStatus.canPress.
     *
     * Availability is still respected - a withheld control is withheld.
     */
    /**
     * Pressable before the first reading. Refusing until something had
     * been read would mean the app could not open the door until it had
     * made the network call the setting exists to avoid.
     */
    override val canActivate: Boolean
        get() {
            if (!isAvailable || isInterrupted || isBusy || isHolding) {
                return false
            }
            return status?.canPress ?: assumeClosedOnStart
        }

    /**
     * Orange, because the press is asking for an open door and an open
     * door is orange on this screen.
     *
     * Worth being exact about what is previewed: this is the colour of
     * what the press WANTS, not a prediction that it will get it. If the
     * door turns out to be open already the pulse is replaced by the
     * yellow warning flash a moment later, which is the contrast doing
     * its job.
     */
    /** Travelling, and which way. Flashed for as long as it takes. */
    override val isTransitioning: Boolean
        get() = status?.moving == true

    /**
     * Opening flashes the open colour, closing flashes the closed colour -
     * the colour it is heading toward, not the one it is leaving.
     */
    override fun transitionColour(): Int {
        return when {
            status?.isOpening == true -> R.color.polestar_accent
            status?.isClosing == true -> R.color.polestar_icon
            else -> restingColour()
        }
    }

    override fun intentColour(): Int {
        return when (intent) {
            DoorStatus.ACTION_OPEN -> R.color.polestar_accent
            DoorStatus.ACTION_CLOSE -> R.color.polestar_icon
            DoorStatus.ACTION_STOP -> R.color.polestar_warning
            else -> restingColour()
        }
    }

    /**
     * Two seconds off the floor before anything may reverse it, asked for
     * only when this device believes the door is shut.
     *
     * The opener's deceleration ramp is sized for a full travel. A close
     * starting a few inches up runs out of distance before it runs out of
     * speed, so instead of settling onto the concrete the door hits it.
     * Two seconds of acceleration is enough to be clear.
     *
     * A door already stopped partway is off the floor and has no such
     * problem, so a press this device reads as opening from partway asks
     * for nothing. That is the owner's instruction: the guard is for
     * opening FROM CLOSED, and this device's own view of the door is what
     * decides whether it asks.
     *
     * Before any reading the assumption stands in - an unread door is
     * taken to be shut, which is the same belief the first press is
     * checked against.
     *
     * Worth knowing: this makes the guard only as good as what the screen
     * believes. A device that has gone stale - and nothing polls, so
     * stale is ordinary - can think the door is partway when it is really
     * shut, ask for no guard, and open it unprotected. The bridge still
     * refuses to apply a guard to anything that was not a pulse from
     * closed, so the error only ever runs one way: a missing guard, never
     * a wrongly applied one.
     */
    override val openGuardSeconds: Double
        get() = if (status?.isClosed ?: assumeClosedOnStart) OPEN_GUARD_SECONDS else 0.0

    override fun activate() {
        onActivate(press())
    }

    companion object {
        const val ID = "garage"

        /** The opener's acceleration off the floor. See openGuardSeconds. */
        private const val OPEN_GUARD_SECONDS = 2.0

        /** Said by the device, so the grid and the widget word it alike. */
        private const val OUT_OF_TOUCH = "Not connected"
    }
}
