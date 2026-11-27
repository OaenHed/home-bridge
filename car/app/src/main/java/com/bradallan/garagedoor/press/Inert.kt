package com.bradallan.garagedoor.press

/**
 * A control that does nothing, and says so honestly.
 *
 * Draws its appearance and hands back itself, so pressing it forever
 * changes nothing. This is the no-op startup object, and it is also
 * what a shell device uses until it has a controller behind it - a door
 * lock with nothing wired to it should look like a door lock and refuse
 * to pretend, rather than being absent or throwing.
 *
 * It is not a placeholder for "unfinished". It is the correct behaviour
 * for a control with nothing on the other end.
 */
class Inert(
    private val canvas: Canvas,
    private val look: Appearance
) : Press {

    override suspend fun interrupt(): Press {
        canvas.show(look)
        return this
    }
}
