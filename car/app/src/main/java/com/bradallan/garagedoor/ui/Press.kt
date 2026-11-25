package com.bradallan.garagedoor.ui

/**
 * Everything a device wants said when it is pressed.
 *
 * It travels as one value rather than three arguments because the three
 * are decided together by the device and must arrive together. Splitting
 * them would let a caller send an intent with somebody else's pauses,
 * which is the shape of defect this project has paid for twice.
 *
 * The pauses are STANDING INSTRUCTIONS, not predictions. The device
 * cannot know what its press will turn out to do - whether it interrupts,
 * or whether it starts the door off the floor, is settled by a sensor
 * read on the bridge after the request arrives. So both are stated every
 * time and the bridge applies whichever fits. They are never both
 * relevant to one press.
 */
class Press(
    /**
     * What the press is FOR, in the bridge's vocabulary, or null to skip
     * the safety check entirely.
     */
    val intent: String?,

    /**
     * How long NOTHING should act if this press is interrupted.
     *
     * The beat that lets somebody who cannot see the door notice it did
     * something they did not expect. A human decision with nothing
     * physical governing it, which is why it belongs to the surface a
     * human is looking at rather than to the bridge.
     *
     * It is also the length this device flashes for, so sending it keeps
     * the lock on the door and the flash on the screen as one number
     * instead of two obliged to agree.
     */
    val holdSeconds: Double,

    /**
     * How long the door should be left alone if this press starts it
     * moving from fully shut.
     *
     * Mechanical, and nothing to do with attention: an opener's
     * deceleration ramp is sized for a full travel, so a reversal a few
     * inches off the floor runs out of distance before it runs out of
     * speed and drives the door into the concrete. Zero for anything
     * without that problem, which is everything that is not a door.
     */
    val openGuardSeconds: Double
)
