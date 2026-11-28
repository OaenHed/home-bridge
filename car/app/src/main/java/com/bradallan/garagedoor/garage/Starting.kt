package com.bradallan.garagedoor.garage

import com.bradallan.garagedoor.press.AtRest
import kotlinx.coroutines.delay
import com.bradallan.garagedoor.press.Canvas
import com.bradallan.garagedoor.press.Press
import com.bradallan.garagedoor.press.Reply

/**
 * What a garage door does when the app first shows it.
 *
 * Two shapes, chosen by the owner's setting, and both are routines
 * rather than a conditional in a screen. The read is not a special path
 * with its own timer and its own two conditions - it is a press like
 * any other, issued once by the system.
 */
class Looking(
    private val canvas: Canvas,
    private val opener: OpenerController,
    private val look: DoorLook,
    private val pulses: Pulses,
    private val flashMillis: Long
) : Press {

    /**
     * Ask the door where it is, then settle on the answer.
     *
     * One read. Nothing is scheduled, nothing repeats, and if it fails
     * the control still works - pressing is how you retry, and that is
     * said on the tile rather than left for somebody to guess.
     */
    override suspend fun interrupt(): Press {
        // ONE call, held. Asking twice - once to draw and once to decide
        // what the next press should declare - would be two round trips
        // to an unreliable radio for one question, and the two answers
        // could disagree.
        val seen = opener.look()
        val believed = (seen as? Reply.Ok)?.value

        // A failed read holds the control for as long as its reason is
        // on screen, for the same reason a failed press does: a grey
        // button that can be hammered gets hammered. The SAME beat as
        // every other hold-then-release - flashMillis, doubling here as
        // the attention duration rather than a separate constant, so
        // this cannot quietly drift from Pulsing's own failure hold.
        //
        // No flash: nothing was shown before this ran, so there is
        // nothing for the owner to have anticipated wrongly. Announcing
        // is for contradicting a belief; a cold start has none yet.
        if (seen !is Reply.Ok) {
            val reason = when (seen) {
                is Reply.Refused -> seen.reason
                is Reply.Unreachable -> seen.reason
                else -> ""
            }
            canvas.show(look.unavailable(reason, pressable = false))
            delay(flashMillis)
        }

        val settled = when (seen) {
            is Reply.Ok -> look.showing(seen.value)
            is Reply.Refused -> look.unavailable(seen.reason, pressable = true)
            is Reply.Unreachable -> look.unavailable(seen.reason, pressable = true)
        }
        canvas.show(settled)
        return AtRest(
            canvas,
            settled,
            next = {
                Pulsing(canvas, opener, look, pulses, pulses.next(believed), flashMillis)
            },
            // This install asked for a read on startup, so it wants one
            // on return too. A read that FAILED also wants one - that is
            // the latch this exists to break - and both are covered by
            // the same factory.
            reread = { Looking(canvas, opener, look, pulses, flashMillis) }
        )
    }
}

/**
 * Draw what we assume and ask nobody.
 *
 * The default, and it is the safety check that makes it affordable: a
 * garage door is usually shut, the press declares "open" on that basis,
 * and the controller checks that against the door it reads itself. So
 * the assumption costs nothing to be wrong about, and buys not calling
 * an unreliable radio to answer a question nobody asked.
 */
class Assuming(
    private val canvas: Canvas,
    private val opener: OpenerController,
    private val look: DoorLook,
    private val pulses: Pulses,
    private val assumed: com.bradallan.garagedoor.press.Appearance,
    private val flashMillis: Long
) : Press {

    override suspend fun interrupt(): Press {
        canvas.show(assumed)
        // No reread. An install that assumes rather than asks stays
        // silent on return as well; it has made no call and has nothing
        // on screen that a read would correct.
        //
        // `next` is named deliberately. It is no longer the last
        // parameter, so a trailing lambda here would bind to `reread`
        // instead - turning this control's press into a read. The
        // compiler catches that today only because `next` has no
        // default; naming it means nobody has to rely on that.
        return AtRest(
            canvas,
            assumed,
            next = {
                Pulsing(canvas, opener, look, pulses, pulses.next(null), flashMillis)
            }
        )
    }
}
