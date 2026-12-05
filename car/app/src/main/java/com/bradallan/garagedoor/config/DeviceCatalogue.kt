package com.bradallan.garagedoor.config

import android.util.Log
import com.bradallan.garagedoor.net.DeviceDirectory
import com.bradallan.garagedoor.net.DirectoryResult
import com.bradallan.garagedoor.diag.Trace
import com.bradallan.garagedoor.net.KnownDevice
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json

/**
 * What the bridge said it controls, the last time anybody asked.
 *
 * The buttons used to be a list written into [HomeConfig] - one garage
 * door, one sample lock - which meant the app could only ever drive the
 * door the APK was built for. They come from the bridge now, and this is
 * where the answer is kept between runs.
 *
 * **Cached on purpose, not fetched on launch.** Nothing in this app makes
 * a network call until somebody presses something, and a grid that
 * couldn't draw until a Pi answered would break that in the worst place:
 * a car at the end of a driveway with no coverage would show no buttons
 * at all. The stored list draws instantly and is refreshed when the owner
 * asks, and at enrolment, when the bridge is by definition reachable.
 *
 * **It is a cache and nothing more.** No setting hangs off it. Every
 * per-device preference is keyed by the device's own id, so a device that
 * disappears from here and comes back later finds its name, its slot and
 * its icon exactly where it left them - and a bridge that cannot be
 * reached costs nobody their configuration.
 */
class DeviceCatalogue(
    private val store: Preferences,
    private val directory: DeviceDirectory,
    private val json: Json = Json { ignoreUnknownKeys = true },
    /**
     * What it asked and what came back, at the one place that asks.
     * Null in tests, which care about the answer rather than the
     * record of it.
     */
    private val trace: Trace? = null
) {

    /**
     * In the bridge's own order, which is the order they were declared.
     *
     * Not the display order - [HomeConfig] sorts by the slot the owner
     * put each one in. This order is only the tie-break for a device
     * nobody has moved yet.
     */
    val devices: List<KnownDevice>
        get() {
            val stored = store.text(KEY, "")
            if (stored.isBlank()) {
                return emptyList()
            }
            return try {
                json.decodeFromString(ListSerializer(KnownDevice.serializer()), stored)
            } catch (error: Exception) {
                // A cache that cannot be read is a cache, not a crisis:
                // say so and show nothing until the next refresh, which
                // is one button away.
                Log.w(TAG, "stored device list is unreadable", error)
                emptyList()
            }
        }

    /** True before anybody has ever asked the bridge. */
    val isEmpty: Boolean
        get() = devices.isEmpty()

    /**
     * Ask the bridge, and keep the answer if it gave one.
     *
     * A refusal or an unreachable bridge changes NOTHING. The alternative
     * - emptying the list when a call fails - would mean a car out of
     * coverage losing its buttons, and the owner being unable to get them
     * back from the one place that cannot reach the bridge either.
     */
    suspend fun refresh(): DirectoryResult {
        val answer = directory.list()
        trace?.note(
            "devices: " + when (answer) {
                is DirectoryResult.Ok ->
                    "${answer.devices.size} - " +
                        answer.devices.joinToString(", ") { it.id }
                is DirectoryResult.Refused -> "refused, ${answer.reason}"
                is DirectoryResult.Unreachable -> "unreachable, ${answer.message}"
            }
        )
        if (answer is DirectoryResult.Ok) {
            store.putText(
                KEY,
                json.encodeToString(ListSerializer(KnownDevice.serializer()), answer.devices)
            )
        }
        return answer
    }

    private companion object {
        /**
         * Under the section, because it belongs to the bridge rather
         * than to any device. The prefix matches what SectionConfig
         * writes, so everything about one bridge sits together.
         */
        const val KEY = "section.catalogue"
        const val TAG = "DeviceCatalogue"
    }
}
