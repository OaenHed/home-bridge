package com.bradallan.garagedoor.press

/**
 * A control sitting still, with its next routine already loaded.
 *
 * The generic base every configured device starts out holding. It is not
 * a no-op and it is not device-specific: the device-specific part is
 * [next], the object saying "this is what happens when this control is
 * pressed". So the first press is queued up before anyone touches
 * anything, and this class never learns what a garage is.
 *
 * Startup uses the same mechanism rather than a path of its own. The
 * system issues ONE interrupt at startup: a device with nothing to do is
 * given a [next] that draws its resting state and returns, and a device
 * with startup work - the garage, when it is set to detect the door -
 * does that work through one of these rather than in a conditional
 * somewhere inside a screen.
 */
class AtRest(
    private val canvas: Canvas,
    private val look: Appearance,
    /**
     * What this control does when pressed.
     *
     * A factory rather than an instance, so the routine is built fresh
     * every time. A Press accumulates what happened while it ran, so
     * handing the same object out twice would replay one press's history
     * into the next one.
     */
    private val next: () -> Press,
    /**
     * What this control does when the screen returns, or null to do
     * nothing - which is the right answer for a device that chose not
     * to ask in the first place, and the reason a quiet install stays
     * quiet.
     *
     * A factory, like [next], and for the same reason. Whatever it
     * builds must not be able to act: see [Press.refresh].
     */
    private val reread: (() -> Press)? = null
) : Press {

    /** Say what this control looks like while it waits. */
    fun settle() {
        canvas.show(look)
    }

    /**
     * Hand over to the loaded routine and return whatever it leaves
     * behind.
     *
     * Nothing is decided here. This class exists so that "what happens
     * on a press" is a constructor argument rather than a branch, which
     * is what keeps it device-agnostic.
     */
    override suspend fun interrupt(): Press {
        return next().interrupt()
    }

    /**
     * The routine, which takes over the moment it begins.
     *
     * Built here rather than in [interrupt] so the handler can publish
     * it BEFORE the work starts. The same instance then does the work -
     * publishing one object and running another would be worse than
     * publishing nothing.
     */
    override fun inCharge(): Press = next()

    /**
     * Re-check, if this control was given a way to.
     *
     * Note which factory is used. [next] is the press and is not
     * reachable from here at all, which is what makes it impossible for
     * a return to the foreground to move anything.
     */
    override suspend fun refresh(): Press {
        val asking = reread ?: return this
        return asking().interrupt()
    }
}
