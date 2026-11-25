package com.bradallan.garagedoor.ui

import androidx.annotation.ColorRes
import androidx.annotation.DrawableRes
import com.bradallan.garagedoor.R
import com.bradallan.garagedoor.net.Interruption

/**
 * How serious a device's current state is.
 *
 * Deliberately about severity rather than about doors. A lock that failed to
 * throw and a camera that cannot be reached are both FAULT; what they mean
 * physically is the device's business, not the tile's.
 *
 * Declared in increasing order of severity, and callers rely on that: the
 * status line picks the device with the highest condition, so a fault is
 * reported ahead of ordinary news. Do not reorder these.
 *
 * Being withheld while driving is deliberately NOT one of these. It is not
 * something the device is; it is something being done to it, and it can
 * happen on top of any condition - a faulted door is still faulted while the
 * car is moving. See HomeDevice.isAvailable.
 */
enum class DeviceCondition {
    /** At rest and as it should be. Needs no comment. */
    NORMAL,

    /** Doing something, or away from rest. The car screen's orange. */
    ACTIVE,

    /** Not wrong, but somebody should know. A door stopped partway. */
    ATTENTION,

    /** Something is wrong: unreachable, or an action did not complete. */
    FAULT
}

/**
 * One thing in the Home section.
 *
 * The tile renders devices; it does not interpret them. A device answers for
 * its own name, badge, glyph, severity, caption and whether it can be acted
 * on, so adding a door lock or a doorbell camera means writing a new
 * implementation rather than editing a ladder of type checks inside a view.
 *
 * Nothing here mentions doors. That is the point.
 */
interface HomeDevice : HomeInterruptible {

    /** Stable key for settings and slot order. Never shown to anyone. */
    val id: String

    /**
     * What the owner calls it, and the word a toast opens with. A String
     * rather than a resource because it is settable - see DeviceConfig.
     *
     * Not to be confused with caption: name is "Garage", caption is
     * "Closed".
     */
    val name: String

    /** The small coloured badge, used when this device is shown on its own. */
    @get:DrawableRes
    val badge: Int

    @get:DrawableRes
    val glyph: Int

    /** How the device would describe itself right now, or null if it cannot. */
    val caption: String?

    val condition: DeviceCondition

    /**
     * Whether this device should be withheld while the car is moving.
     *
     * The device decides, because only it knows whether using it from a
     * moving car is reasonable. Nothing currently says true; the garage door
     * is precisely the thing you want on approach.
     */
    val requiresParked: Boolean

    /** False when the vehicle's state is withholding this device. */
    val isAvailable: Boolean

    /** Whether acting on it would do anything at all. */
    val canActivate: Boolean

    /**
     * Whether a press should be reported at all, which is a wider
     * question than whether it will act.
     *
     * The two came apart over the hold. A held button will not act, so
     * canActivate is false and the slot was left unclickable - which
     * means a press during the flashing produced no ripple, no sound and
     * no words. A control that gives no sign of having noticed reads as
     * broken, and the cure for a broken button is pressing it harder.
     *
     * So a device may accept a press in order to decline it out loud. The
     * device decides, because only it knows whether a refusal of its own
     * is worth hearing.
     */
    val acceptsPress: Boolean

    /**
     * True while a press is in flight and no answer has come back.
     *
     * Worth showing on this project specifically: the bridge address is a
     * list tried in order, so a press can legitimately sit for seconds
     * while a dead address times out. Without a sign of life that reads as
     * a button that did nothing, and the cure for a button that did
     * nothing is pressing it again.
     */
    val isBusy: Boolean

    /**
     * True while this device is deliberately out of use for a moment,
     * at this client's own request.
     *
     * NOT a fault and NOT an interruption. The last press worked; it
     * asked for a pause afterwards, because a door a few inches off the
     * floor must not be reversed into the concrete.
     *
     * It is drawn and answered differently from an interruption on
     * purpose. An interruption means "you were wrong about this", and it
     * flashes to be noticed. This means "not yet", and a control that is
     * not available right now should SAY SO before it is pressed rather
     * than swallow the press - which is what it used to do, and it read
     * as a broken button.
     */
    val isHolding: Boolean

    /** True while the real-world counterpart is mid-operation. */
    val isTransitioning: Boolean

    /**
     * Whether we are in touch with the thing at all.
     *
     * Distinct from "we have no reading": a device nobody has asked yet is
     * not unreachable, it is simply unasked. Only a failed attempt makes
     * this false, and when it does the device must stop drawing whatever
     * it was last assuming - a garage door that renders shut because the
     * bridge went away is the worst thing this screen can do.
     */
    val isReachable: Boolean

    /** Do the one thing this device does. */
    fun activate()

    /** The colour its glyph takes. */
    @ColorRes
    fun glyphColour(): Int

    /**
     * The colour this device would be IF the press in flight succeeds.
     *
     * Shown while busy, so the pulse previews the outcome instead of
     * merely reporting a wait. Pressing a shut garage door pulses orange
     * because orange is what an open door looks like.
     */
    @ColorRes
    fun intentColour(): Int
}

/**
 * The parts every device shares: severity to colour, and the driving rule.
 *
 * Kept here rather than in the views so a lock and a door cannot end up
 * disagreeing about what red means, and kept out of a static helper so it
 * arrives through a type that can be substituted and tested.
 */
abstract class HomeDeviceBase(private val vehicle: VehicleState) : HomeDevice {

    /**
     * No purpose declared, so no check performed.
     *
     * The honest default. A lamp that is already on has no dangerous
     * reading of "turn it on", and inventing a premise for it would cost a
     * confirmation tap in exchange for nothing. A device that CAN be caught
     * out by habit overrides this - see GarageDoorDevice.
     */
    override val intent: String?
        get() = null

    /** Nothing in flight unless a device says otherwise. */
    override val isBusy: Boolean
        get() = false

    override val isTransitioning: Boolean
        get() = false

    override val isReachable: Boolean
        get() = true

    /** The colour a device in motion is heading toward. */
    @ColorRes
    protected open fun transitionColour(): Int {
        return restingColour()
    }

    override val interruption: Interruption?
        get() = null

    override val isInterrupted: Boolean
        get() = interruption != null

    /**
     * Three seconds, for everything.
     *
     * Long enough that a second press cannot be part of the same reflex
     * as the first, which is the whole point - the press being guarded
     * against is a habitual one. A device wanting a different beat
     * overrides it; a device that never interrupts never spends it.
     */
    override val holdSeconds: Double
        get() = DEFAULT_HOLD_SECONDS

    /**
     * None. Only something with moving parts and a slow-down ramp has a
     * reason to be left alone after it starts, and a lamp has neither.
     */
    override val openGuardSeconds: Double
        get() = 0.0

    override fun press(): Press {
        return Press(intent, holdSeconds, openGuardSeconds)
    }

    /** Most things are fine to use on the move. Override to opt in. */
    override val requiresParked: Boolean
        get() = false

    /**
     * Availability is about POLICY, not about contact.
     *
     * Being out of touch deliberately does NOT make a device unavailable.
     * It greys the glyph, because the screen must stop pretending to know
     * anything - but the button stays live, because pressing it is how
     * you retry. Nothing polls, so a control disabled on first failure can
     * never recover; it just sits there dim until the app is restarted.
     * That was tested and it is exactly as useless as it sounds.
     */
    override val isAvailable: Boolean
        get() = !(requiresParked && vehicle.isDriving)

    /**
     * Withheld outranks everything, including a fault: a greyed control that
     * were also red would be claiming the driver can do something about it.
     *
     * An interruption outranks the device's own condition for the opposite
     * reason - it is the one thing on screen the driver must read, and it
     * is yellow because the tile pulses it, which only reads as a warning
     * against a colour that is not already saying something else.
     *
     * A press in flight shows the colour of what it is trying to achieve,
     * not of what the device currently is. Both the flash and the colour
     * carry meaning, and they must not be the same flash and the same
     * colour as a warning or neither will be read as one.
     */
    @ColorRes
    override fun glyphColour(): Int {
        if (!isAvailable || !isReachable) {
            // Withheld by the car, or out of touch. Dim either way: both
            // mean "present, but not something to rely on", and the
            // caption says which. Deliberately NOT red - red is for a
            // device reporting a problem with itself, and a bridge we
            // cannot reach is telling us nothing at all.
            return R.color.polestar_disabled
        }
        if (isInterrupted) {
            return R.color.polestar_warning
        }
        if (isHolding) {
            // Greyed, like anything else not available right now. The
            // door may well be moving underneath, but what this control
            // is saying for these two seconds is "not yet", and that is
            // the more useful of the two things it could say.
            return R.color.polestar_disabled
        }
        if (isBusy) {
            return intentColour()
        }
        if (isTransitioning) {
            return transitionColour()
        }
        return restingColour()
    }

    /**
     * By default a device has no idea what its press is for, so it has no
     * outcome colour to preview and simply keeps the one it has.
     */
    @ColorRes
    override fun intentColour(): Int {
        return restingColour()
    }

    /** The colour owed to the device's own condition, free of any overlay. */
    @ColorRes
    protected fun restingColour(): Int {
        return when (condition) {
            DeviceCondition.FAULT -> R.color.polestar_fault
            DeviceCondition.ATTENTION -> R.color.polestar_warning
            DeviceCondition.ACTIVE -> R.color.polestar_accent
            DeviceCondition.NORMAL -> R.color.polestar_icon
        }
    }

    /** Nothing holds unless something says so. */
    override val isHolding: Boolean
        get() = false

    /** Most devices should not be driven while unreachable, or withheld. */
    override val canActivate: Boolean
        get() = isAvailable && !isInterrupted && !isHolding &&
            condition != DeviceCondition.FAULT

    /**
     * Wider than canActivate by exactly one case: the hold.
     *
     * A held press is the one refusal worth saying out loud, because the
     * driver pressed on purpose and is owed an answer. A press on a
     * device withheld while driving gets nothing, and rightly - the
     * dimmed tile has already explained itself, and there is nothing a
     * reply could offer that would not amount to arguing with the car.
     */
    override val acceptsPress: Boolean
        get() = canActivate || (isAvailable && isInterrupted && !isHolding)

    private companion object {
        /** Specified, not tuned. See HomeInterruptible.holdSeconds. */
        const val DEFAULT_HOLD_SECONDS = 3.0
    }
}
