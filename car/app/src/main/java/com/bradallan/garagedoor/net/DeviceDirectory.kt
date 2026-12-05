package com.bradallan.garagedoor.net

import kotlinx.serialization.Serializable

/**
 * One device the bridge says it controls.
 *
 * The three fields are the ones every device answers with, whatever
 * family it belongs to - see IoTDevice.identify on the bridge, which
 * builds exactly this. Everything else in the reply is the family's own
 * vocabulary (a door's position, a camera's stream) and is deliberately
 * not read here: this is the DIRECTORY, not a reading.
 *
 * [id] is the key and never changes. [name] is a label and changes
 * whenever somebody edits it on the admin page, which is precisely why
 * nothing is keyed off it - settings, slots and geofences all hang off
 * the id, so renaming a door in one place renames it everywhere and
 * orphans nothing.
 *
 * [groupLabel] is the heading a list of these sits under, in the bridge's
 * words. The client does not derive it from [kind], because then there
 * would be two answers and the bridge's would be the one that was right.
 */
@Serializable
data class KnownDevice(
    val id: String,
    val name: String = "",
    val kind: String = "",
    val groupLabel: String = ""
)

/** What came back from asking the bridge what it controls. */
sealed interface DirectoryResult {

    /** The bridge answered. This is everything it has, in its own order. */
    data class Ok(val devices: List<KnownDevice>) : DirectoryResult

    /** It answered and said no - almost always a token it does not hold. */
    data class Refused(val reason: String) : DirectoryResult

    /** No usable answer from any address. Out of coverage, or it is down. */
    data class Unreachable(val message: String) : DirectoryResult
}

/**
 * Asking the bridge what exists.
 *
 * Separate from [GarageBridge] on purpose. That interface is a door's -
 * it reads and it presses - and a listing is neither, nor is it a
 * door's at all: the same call answers for locks and cameras. An opener
 * that gained a devices() it never calls would be the first crack in a
 * seam whose whole value is that it is door-shaped.
 *
 * [BridgeClient] implements both, because they share one thing that is
 * genuinely common and worth not duplicating: which of several addresses
 * is currently answering.
 */
interface DeviceDirectory {
    suspend fun list(): DirectoryResult
}

/**
 * The listing's envelope. The bridge wraps the array so it has somewhere
 * to put anything it learns to say about the set as a whole.
 */
@Serializable
internal data class DeviceListing(val devices: List<KnownDevice> = emptyList())
