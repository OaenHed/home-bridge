package com.bradallan.garagedoor.config

import com.bradallan.garagedoor.garage.OpenerController
import com.bradallan.garagedoor.net.KnownDevice
import com.bradallan.garagedoor.R

/**
 * Where a door's controller comes from.
 *
 * An interface rather than a function handed around, so that the thing
 * which decides how a door is reached appears in a constructor and can
 * be read off it. Today there is one implementation and it dials a Pi;
 * an opener with its own cloud is a second one, and this is the only
 * line that would know.
 */
interface Openers {
    fun forDevice(known: KnownDevice): OpenerController
}

/**
 * Garage doors, as this app draws and drives them.
 *
 * [kind] matches what the bridge's GarageDoor family answers with. The
 * string is the contract between them: a device the bridge calls a door
 * is built by this, and anything else is left for whichever kind claims
 * it - or left out, honestly, if none does.
 */
class GarageDoorKind(
    private val store: Preferences,
    private val openers: Openers,
    private val watched: WatchedDevice
) : DeviceKind {

    override val kind: String = "door"

    /**
     * Which bay, mostly - because that is what tells two doors apart.
     *
     * A house with three openers has three tiles that are otherwise
     * identical, and "left" and "right" is how the people living there
     * already talk about them. The plain door and the carport say what
     * the structure IS, which the bay icons do not.
     *
     * The first is the default: one door, filling its opening, which is
     * what a garage is until somebody says otherwise. There used to be
     * a second full-width door above it, differing only in how many
     * lines it drew, and two pictures of the same thing is a choice
     * nobody can make.
     *
     * None of these say open or shut, which is deliberate: the glyph
     * says what the thing IS and the colour says what it is doing. An
     * icon that changed with the door would be a second, slower opinion
     * about something the tile already shows.
     */
    override val icons: List<IconChoice> = listOf(
        IconChoice(PLAIN, R.drawable.ic_garage_roller, R.string.icon_door_plain),
        IconChoice(LEFT, R.drawable.ic_garage_left, R.string.icon_door_left),
        IconChoice(MIDDLE, R.drawable.ic_garage_middle, R.string.icon_door_middle),
        IconChoice(RIGHT, R.drawable.ic_garage_right, R.string.icon_door_right),
        IconChoice(CARPORT, R.drawable.ic_carport, R.string.icon_door_carport)
    )

    /**
     * Read off the name, which is what somebody already wrote there.
     *
     * "Left bay" gets the left door without anybody choosing it, so a
     * garage with three openers stops being three identical tiles the
     * moment it is enrolled. Nothing is stored from this, so a rename
     * on the admin page re-reads it - until the owner picks one, after
     * which their pick wins.
     *
     * WHOLE WORDS, deliberately. A door called "Bright side" is not a
     * right-hand door, and substring matching is how it would become
     * one.
     */
    override fun defaultIcon(known: KnownDevice): IconChoice {
        val words = known.name.lowercase().split(NOT_LETTERS).toSet()
        val wanted = when {
            LEFT in words -> LEFT
            RIGHT in words -> RIGHT
            words.any { it in MIDDLE_WORDS } -> MIDDLE
            else -> PLAIN
        }
        return icons.first { it.key == wanted }
    }

    override fun configure(known: KnownDevice, defaultPosition: Int): DeviceConfig {
        return GarageDoorConfig(
            known = known,
            store = store,
            icons = icons,
            watched = watched,
            defaultIcon = defaultIcon(known).key,
            defaultPosition = defaultPosition,
            opener = openers.forDevice(known)
        )
    }

    private companion object {
        /** One door, no bay. The answer when the name says nothing. */
        const val PLAIN = "roller"
        const val LEFT = "left"
        const val MIDDLE = "middle"
        const val RIGHT = "right"
        const val CARPORT = "carport"

        /** Every spelling of the middle one somebody might reasonably use. */
        val MIDDLE_WORDS = setOf("middle", "centre", "center", "mid")

        val NOT_LETTERS = Regex("[^a-z]+")
    }
}
