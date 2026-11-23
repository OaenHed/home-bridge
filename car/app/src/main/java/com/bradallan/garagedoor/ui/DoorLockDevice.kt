package com.bradallan.garagedoor.ui

import com.bradallan.garagedoor.R

/**
 * A door lock that is not wired to a door lock.
 *
 * A SHELL, on purpose. It implements every contract a real device does -
 * HomeDevice, HomeInterruptible, and a DeviceConfig behind it - and does
 * nothing beyond remembering whether somebody said it was locked. There is
 * no bridge endpoint, no hardware, and no intention of pretending there is.
 *
 * It exists because nine empty slots are a poor way to judge a grid built
 * for nine devices. With a second button in it you can see what the layout
 * actually does: whether two glyphs read as a set, whether the status line
 * picks the right one to report, whether severity ordering works when two
 * devices disagree about how worried to be.
 *
 * It also reaches states the garage cannot. The door deliberately declares
 * `requiresParked = false`, so nothing else in the section ever exercises
 * the withheld-while-driving path; this does, on request. Same for a
 * standing fault, which a real door only reaches by actually failing.
 *
 * When a real lock arrives, this is the file it replaces - the shape is
 * already right, only the behaviour is missing.
 */
class DoorLockDevice(
    override val name: String,
    override val glyph: Int,
    private val locked: Boolean,
    private val faulted: Boolean,
    requiresParkedSetting: Boolean,
    vehicle: VehicleState,
    private val onToggle: () -> Unit,
    private val onActivate: (String?) -> Unit
) : HomeDeviceBase(vehicle) {

    override val id: String = ID

    override val badge: Int = R.drawable.ic_lock_badge

    override val caption: String
        get() = if (locked) LOCKED else UNLOCKED

    /**
     * A lock is the obvious candidate for withholding on the move, and it
     * is a setting rather than a constant so the greyed state can actually
     * be looked at without finding a moving car.
     */
    override val requiresParked: Boolean = requiresParkedSetting

    override val condition: DeviceCondition
        get() {
            if (faulted) {
                return DeviceCondition.FAULT
            }
            // Unlocked is not a fault and not an error. It is the state
            // worth noticing, which is what ACTIVE means on the car screen.
            return if (locked) DeviceCondition.NORMAL else DeviceCondition.ACTIVE
        }

    /**
     * Null, and that is the honest answer rather than a gap.
     *
     * A press here cannot be a habitual mistake the way the garage button
     * can: nobody drives up to the house and locks the front door out of
     * reflex. Declaring a purpose would buy a confirmation tap in exchange
     * for nothing, which is exactly what HomeDeviceBase's default says.
     */
    override val intent: String?
        get() = null

    override fun activate() {
        onToggle()
        onActivate(intent)
    }

    companion object {
        const val ID = "frontdoor"
        private const val LOCKED = "Locked"
        private const val UNLOCKED = "Unlocked"
    }
}
