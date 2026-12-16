package com.bradallan.garagedoor.press

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * The big surface, and who currently has it. One per section.
 *
 * There is exactly one of these because there is exactly one screen,
 * and that is the whole reason it is an object rather than a flag on
 * each control. Prominence is not something a control can possess
 * privately - it is a claim on a shared thing, and claims on a shared
 * thing have to be arbitrated somewhere. Nine controls each holding
 * "am I large?" is nine answers to one question.
 *
 * **Last to ask wins.** A doorbell ringing while the garage is still
 * showing its welcome takes the stage, because the newer event is the
 * one somebody needs to see - a call is happening now and the greeting
 * is already half a minute old. The displaced control is not told and
 * does not need to be: it goes on drawing to its own canvas, which is
 * simply no longer the thing filling the screen.
 *
 * **Nothing gives the stage up by accident, and that is the point.**
 * This replaces an `offering` field on Appearance, which every routine
 * reset by default - a fresh look defaults it off, so any routine
 * drawing any status silently surrendered a surface somebody else had
 * granted. Pressing the arrival offer collapsed the glyph mid-press,
 * and nothing had decided to do that. Here the only ways off the stage
 * are [release] by whoever claimed it, or being out-claimed. Drawing
 * cannot do it, because drawing cannot reach this.
 *
 * It is deliberately NOT reachable from [Canvas]. A Press draws; it
 * does not decide how much of the screen it occupies, any more than it
 * decides what colour the palette makes "open".
 */
class Stage {

    private val held = MutableStateFlow<Claim?>(null)

    /**
     * How many claims have been made, so that each one is distinct.
     *
     * Not decoration, and not a debugging aid. A view animating a
     * claim's remaining time has to know when a NEW claim starts, and
     * two arrivals produce otherwise identical claims - same device,
     * same extent, same 45 seconds. That is precisely how the offer
     * bug worked: a key built from equal values never changed, so the
     * effect watching it never re-ran and the second arrival drew
     * nothing. A claim is an event, not a value, and this is what
     * makes it one.
     */
    private var issued: Long = 0

    /** Who has the surface and how much of it, or null for nobody. */
    val claim: StateFlow<Claim?> = held.asStateFlow()

    /**
     * Take the stage, displacing whoever had it.
     *
     * No refusal and no queue. A claim is made because something
     * happened that a person needs to see, and the alternative to
     * displacing is making the newer thing wait behind the older one -
     * which for a doorbell means the call is over before it is shown.
     *
     * [Extent.GRID] is a claim like any other and is how a consumer
     * asks for the ordinary nine back - it displaces a large control
     * by winning, not by asking it to stand down. Whoever wants the
     * grid says so, and the usual rule settles it.
     */
    fun claim(who: String, extent: Extent, dwell: Dwell) {
        issued += 1
        held.value = Claim(who, extent, dwell, issued)
    }

    /**
     * Give it back, if it is still yours.
     *
     * The check is what makes a timer safe to run against a shared
     * thing. An arrival grants the stage for 45 seconds and releases
     * it when that is up - but if a doorbell took it at second 20, the
     * garage's timer firing at second 45 must not clear a call that is
     * still in progress. It releases nothing because it holds nothing.
     */
    fun release(who: String) {
        if (held.value?.who == who) {
            held.value = null
        }
    }
}

/**
 * Who is on the stage, how much of it they asked for, and for how
 * long.
 *
 * [issue] makes two otherwise identical claims distinguishable - see
 * Stage.issued. Compare claims by [who] and [extent] when asking what
 * is on screen; compare the whole thing when asking whether something
 * NEW happened.
 */
data class Claim(
    val who: String,
    val extent: Extent,
    val dwell: Dwell,
    val issue: Long
)

/**
 * How a claim ends.
 *
 * Two answers, because there are two genuinely different situations
 * and collapsing them would mean one of the two lying. A welcome is
 * over when its moment has passed whether or not anybody looked; a
 * video call is over when the person watching says so, and a timer on
 * it would cut them off mid-sentence.
 */
sealed interface Dwell {

    /**
     * Ends on its own after [millis], and says so while it waits.
     *
     * The number is the claimant's and is stated once: whoever holds
     * the stage counts it down and releases, and the surface draws the
     * same figure as a line that shortens. Two timers reading one
     * value, rather than two values nothing obliges to agree.
     */
    data class Timed(val millis: Long) : Dwell

    /**
     * Stays until somebody takes it down, or something out-claims it.
     *
     * No line, because there is nothing to show: a progress bar that
     * never progresses is furniture, and a bar that promised an end
     * which never came would be worse. The content is the signal that
     * it is still going.
     */
    data object UntilDismissed : Dwell
}

/**
 * How much room a consumer is asking for.
 *
 * A request, not an instruction. What nine slots' worth of space or
 * "everything available" actually measures is the surface's business -
 * see HomeSurface - exactly as the palette decides what "open" looks
 * like. The claimant says how much it needs and why; it does not say
 * in pixels.
 */
enum class Extent {

    /**
     * The ordinary nine. Nobody is large.
     *
     * A positive claim rather than the absence of one, so that a
     * consumer can ASK for normality - "put the grid back" is a thing
     * somebody may need to say while another control is still mid-way
     * through its own welcome, and saying it should not require
     * reaching into that control to cancel it.
     */
    GRID,

    /**
     * One control, filling the space the grid occupied.
     *
     * What arriving home asks for, and the garage wants nothing more
     * than this: one glyph at nine slots' size is already a target you
     * can hit from a driver's seat without looking for it. The heading
     * and the status line stay, because the words under it are part of
     * the offer.
     */
    SLOTS,

    /**
     * Everything available - the whole allocated section.
     *
     * For content where the size IS the point and furniture around it
     * is waste: a doorbell's video feed, where every pixel spent on a
     * heading is a pixel not spent on the face at the door. The
     * heading and the caption give way too, which is the difference
     * from [SLOTS] and the reason the two are not one setting with a
     * number.
     */
    SCREEN
}
