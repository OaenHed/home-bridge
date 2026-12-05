package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.press.Appearance
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Press
import com.bradallan.garagedoor.press.Reply

/**
 * One press, for a surface that gets exactly one frame.
 *
 * [Pulsing] is mostly waiting - flash, guard, travel, then look - and a
 * launcher tile can do none of it. It is handed a snapshot by a process
 * that is about to stop running, cannot animate, cannot grey a button
 * for three seconds, and is given roughly ten seconds before the system
 * considers the broadcast hung. A twelve-second traverse does not fit,
 * and following the door would be polling, which is out by instruction.
 *
 * So this is the same decisions without the theatre: ask, then draw the
 * single most useful thing about the answer. The door is shown as it was
 * when the press landed, and the tile does not watch it travel. That is
 * honest rather than hidden - the alternative was a tile repainting
 * itself six times after one tap.
 *
 * It is a [Press] like any other, which is the point: the appearance
 * rules still come from [DoorLook] and the pauses still come from
 * [Pulses], so a launcher tile and the in-app tile cannot drift into
 * describing one door two ways. Only the frame COUNT differs, and that
 * is this object's own business.
 *
 * It returns itself. There is no successor worth building - the process
 * will not be alive to receive another press, and the next broadcast
 * constructs everything fresh.
 */
class SinglePress(
    private val canvas: Canvas,
    private val opener: OpenerController,
    private val look: DoorLook,
    private val pulses: Pulses,
    private val pulse: Pulse?
) : Press {

    override suspend fun interrupt(): Press {
        if (pulse == null) {
            glance()
            return this
        }
        canvas.show(frame(opener.pulse(pulse)))
        return this
    }

    /**
     * The one frame worth showing.
     *
     * Which frame is the choice a non-animating surface has to make, and
     * it is made here rather than in [DoorLook] because it follows from
     * the SURFACE's limits, not the door's state. DoorLook still decides
     * what each of these looks like.
     */
    private fun frame(reply: Reply<Pulsed>): Appearance {
        return when (reply) {
            is Reply.Ok -> frameOf(reply.value)
            // Pressable, deliberately. Pressing IS the retry here -
            // nothing polls, and a tile left dead would be a garage that
            // could not be reopened without going to find a phone.
            is Reply.Refused -> look.unavailable(reply.reason, pressable = true)
            is Reply.Unreachable -> look.unavailable(reply.reason, pressable = true)
        }
    }

    private fun frameOf(said: Pulsed): Appearance {
        return when (said) {
            is Pulsed.Moved -> look.showing(said.door)

            // The offer, not the flash. Pulsing shows the correction and
            // THEN what a second press would do; with one frame the
            // offer is the one that carries both - it names the door's
            // real state and the way forward in a line somebody can
            // read without having been watching.
            is Pulsed.Interrupted -> look.showing(said.door, caption = said.offer)

            // Greyed with the reason, which may be the first this tile
            // has heard of it: the pause belongs to the door, so the
            // press that opened it can have come from another phone
            // entirely. A tile that just said "wait" would be a button
            // that stopped working for no visible cause.
            is Pulsed.Held -> look.unavailable(heldNotice(said))
        }
    }

    /** "Already open. Holding 3s" - the reason, then how much is left. */
    private fun heldNotice(held: Pulsed.Held): String {
        val wait = "Holding ${Math.ceil(held.secondsLeft).toInt()}s"
        val because = held.because ?: return wait
        return "$because. $wait"
    }

    /** What a surface shows before anything has been asked. */
    fun pending(): Appearance =
        if (pulse == null) look.unavailable(null) else look.asking(pulse.intent)

    /**
     * A look with no press, for a refresh rather than a tap.
     *
     * Draws to the same canvas through the same rules, so a tile that
     * was merely refreshed and one that was pressed cannot disagree
     * about what the door is.
     */
    suspend fun glance(): Appearance {
        val seen = when (val reply = opener.look()) {
            is Reply.Ok -> look.showing(reply.value)
            is Reply.Refused -> look.unavailable(reply.reason, pressable = true)
            is Reply.Unreachable -> look.unavailable(reply.reason, pressable = true)
        }
        canvas.show(seen)
        return seen
    }
}
