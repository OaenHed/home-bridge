package com.bradallan.garagedoor.config

import androidx.annotation.DrawableRes
import androidx.annotation.StringRes
import com.bradallan.garagedoor.net.KnownDevice

/**
 * One icon a device may be drawn with.
 *
 * [key] is what gets stored, NOT the drawable. A resource id is a number
 * the build generates and it moves whenever the resources change, so a
 * stored one would quietly become a different picture - or nothing - on
 * the next release. The key is ours and never moves.
 */
class IconChoice(
    val key: String,
    @get:DrawableRes val drawable: Int,
    /** For the picker's content description. Nobody reads it; a screen
     *  reader does, and an icon with no name is unusable with one. */
    @get:StringRes val label: Int
)

/**
 * A family of device, as this app can drive it.
 *
 * The client's half of what the bridge calls a family - the same string
 * in [kind], so the two cannot drift. A bridge that reports a lock finds
 * a lock here or it finds nothing; it is never guessed at from a name.
 *
 * Registered in [HomeConfig], explicitly and in one place, rather than
 * discovered by reflection or by an import somewhere having a side
 * effect. The composition root is the thing entitled to name concretes,
 * and a registry you can read top to bottom is the whole point.
 */
interface DeviceKind {

    /** The bridge's word for this family: "door", "lock", "camera". */
    val kind: String

    /**
     * Every icon this kind offers, the first being its default.
     *
     * The choice is the owner's and the SET is the kind's - a door is
     * offered doors, and nothing can put a padlock on one. That is the
     * same split as everywhere else here: the object owns what it can
     * be, the owner picks among those.
     */
    val icons: List<IconChoice>

    /**
     * The configuration for one such device the bridge reported.
     *
     * [defaultPosition] is only a tie-break for a device nobody has
     * moved yet - the bridge's own order. Once the owner moves one, the
     * stored slot wins and this is never consulted again.
     */
    fun configure(known: KnownDevice, defaultPosition: Int): DeviceConfig

    /**
     * Which of [icons] a device starts out wearing.
     *
     * The kind decides, because the kind is the thing that knows what
     * the names mean: a door called "Left bay" is drawn as the left
     * door, and that reading is a garage door's business and nobody
     * else's. A family with nothing to infer from answers with its
     * first icon and is done.
     *
     * It is a DEFAULT and not a decision. The owner's pick is stored
     * under the device's own key and wins from then on, so a guess that
     * reads a name wrongly costs one tap rather than being wrong
     * forever.
     */
    fun defaultIcon(known: KnownDevice): IconChoice {
        return icons.first()
    }
}

/**
 * Every family this build can drive, and the one place that decides
 * whether it can drive a given one.
 *
 * Order is kept as given: it is the order a device falls back to when
 * nobody has arranged the grid, and the composition root is entitled to
 * decide that doors come before locks.
 */
class DeviceKinds(kinds: List<DeviceKind>) {

    private val byKind: Map<String, DeviceKind> = kinds.associateBy { it.kind }

    /**
     * Null when this build has no such family.
     *
     * Not an error and not a crash. A bridge can perfectly well hold a
     * camera that an older car app has never heard of; the honest answer
     * is to leave it out of the grid rather than draw a button that
     * cannot do anything. The caller says so in the trace.
     */
    fun configure(known: KnownDevice, defaultPosition: Int): DeviceConfig? {
        val kind = byKind[known.kind] ?: return null
        return kind.configure(known, defaultPosition)
    }
}
