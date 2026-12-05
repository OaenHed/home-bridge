package com.bradallan.garagedoor.net

import android.util.Log
import com.bradallan.garagedoor.ui.Press
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.util.concurrent.TimeUnit

/** What came back from the bridge, including the ways it can go wrong. */
sealed interface BridgeResult {
    /** The bridge answered and the door is in [status]. */
    data class Ok(val status: DoorStatus, val result: String) : BridgeResult

    /** The bridge answered but declined - bad token, or it cannot see the door. */
    data class Refused(val reason: String, val status: DoorStatus?) : BridgeResult

    /** No usable answer from any address. Out of coverage, or the bridge is down. */
    data class Unreachable(val message: String) : BridgeResult

    /**
     * The bridge understood the press and deliberately did not perform it,
     * because the device was not in a state that press made sense for.
     *
     * Distinct from Refused on purpose. Refused is something wrong -
     * a bad token, a bridge that cannot see the door. This is the system
     * working: nothing is broken, nothing moved, and pressing again will
     * go through.
     */
    data class Interrupted(
        val status: DoorStatus,
        val interruption: Interruption
    ) : BridgeResult

    /**
     * The press landed during the pause an earlier interruption opened,
     * and nothing was done with it.
     *
     * Distinct from Interrupted, because they answer different questions.
     * Interrupted means "the door is not what you think". This means "you
     * have been told that, and the pause is not over yet". Drawing the
     * same thing for both would make the second press look like a fresh
     * discovery rather than an answer to the first.
     *
     * [interruption] is the one that opened the pause, which this caller
     * may never have seen - the hold binds every client, so the phone
     * being refused here can easily be a different one from the phone
     * that caused it. Without the reason attached it would have a button
     * that did nothing and no way to explain why.
     *
     * [secondsRemaining] comes from the bridge rather than being counted
     * locally, for the same reason: this client may not know when the
     * pause started.
     */
    data class Held(
        val status: DoorStatus,
        val interruption: Interruption?,
        val secondsRemaining: Double
    ) : BridgeResult
}

/**
 * Talks to the garage bridge, over whichever address currently works.
 *
 * There is more than one way to reach the Pi and which one works depends on
 * where the phone is. On the home wifi the LAN address is direct and fast;
 * away from the house only the tailnet address resolves. Rather than make
 * somebody pick, this tries them in order and remembers which one answered,
 * so the common case costs one request.
 *
 * A refusal is NOT a reason to try the next address: a 401 means the token
 * is wrong, and it will be wrong everywhere. Only an unreachable address is
 * worth failing over.
 */
class BridgeClient(
    /**
     * Read fresh on every request, never captured.
     *
     * These are functions rather than values because this object outlives
     * the settings it was built from. A Control is remembered across
     * recomposition and outlives the screen that made it, so a client
     * holding a copied token kept presenting the one that was current
     * when the app first started - which, after enrolling, is the one
     * that no longer exists. The symptom was a 401 against a token that
     * worked perfectly from curl.
     */
    private val addresses: () -> List<String>,
    private val token: () -> String,
    private val http: OkHttpClient = defaultHttpClient(),
    private val json: Json = Json { ignoreUnknownKeys = true }
) : GarageBridge, DeviceDirectory {

    constructor(baseUrl: String, token: String) : this({ splitAddresses(baseUrl) }, { token })

    /** Fixed addresses and a fixed token. Convenience for tests. */
    constructor(baseUrls: List<String>, token: String) : this({ baseUrls }, { token })

    private fun endpoints(): List<String> = addresses()
        .map { it.trim().trimEnd('/') }
        .filter { it.isNotEmpty() }

    /** The address that answered last. Tried first next time. */
    @Volatile
    private var lastGood: String? = null

    override suspend fun readDoor(deviceId: String): BridgeResult =
        send(BridgeRoutes.door(deviceId), post = false)

    override suspend fun press(deviceId: String, press: Press?): BridgeResult =
        send(BridgeRoutes.press(deviceId), post = true, press = press)

    /**
     * What the bridge controls, over whichever address answers.
     *
     * The same address ordering as everything else - that is the reason
     * this lives on the client rather than in a class of its own. The
     * PARSING has nothing in common with a press, so it does not go
     * through send(): a listing has no door in it and squashing the two
     * would mean a result type that is sometimes a door and sometimes a
     * list, which is how a sealed type stops being worth having.
     */
    override suspend fun list(): DirectoryResult {
        val available = endpoints()
        if (available.isEmpty()) {
            return DirectoryResult.Unreachable("No garage address configured")
        }
        var lastFailure: DirectoryResult = DirectoryResult.Unreachable(CANNOT_REACH)
        for (base in ordered(available)) {
            val result = asking(base)
            if (result !is DirectoryResult.Unreachable) {
                lastGood = base
                return result
            }
            lastFailure = result
        }
        lastGood = null
        return lastFailure
    }

    private suspend fun asking(base: String): DirectoryResult =
        withContext(Dispatchers.IO) {
            val request = Request.Builder()
                .url(base + BridgeRoutes.DEVICES)
                .header("Authorization", "Bearer " + token())
                .get()
                .build()
            try {
                http.newCall(request).execute().use { response ->
                    val body = response.body?.string().orEmpty()
                    when (response.code) {
                        200 -> DirectoryResult.Ok(
                            json.decodeFromString<DeviceListing>(body).devices
                        )
                        401, 403 -> DirectoryResult.Refused(
                            "Bridge rejected this app's token"
                        )
                        else -> DirectoryResult.Unreachable(
                            "Bridge returned " + response.code
                        )
                    }
                }
            } catch (error: IOException) {
                Log.w(TAG, "no answer from " + base, error)
                DirectoryResult.Unreachable(CANNOT_REACH)
            } catch (error: Exception) {
                Log.w(TAG, "unreadable device list from " + base, error)
                DirectoryResult.Unreachable("Unexpected reply from the garage")
            }
        }

    private suspend fun send(
        path: String,
        post: Boolean,
        press: Press? = null
    ): BridgeResult {
        val available = endpoints()
        if (available.isEmpty()) {
            return BridgeResult.Unreachable("No garage address configured")
        }

        var lastFailure: BridgeResult = BridgeResult.Unreachable(CANNOT_REACH)
        for (base in ordered(available)) {
            val result = attempt(base, path, post, press)
            if (result !is BridgeResult.Unreachable) {
                lastGood = base
                return result
            }
            lastFailure = result
        }
        // Nothing answered; stop favouring whatever used to work.
        lastGood = null
        return lastFailure
    }

    private fun ordered(available: List<String>): List<String> {
        val preferred = lastGood ?: return available
        if (preferred !in available) {
            return available
        }
        return listOf(preferred) + available.filterNot { it == preferred }
    }

    private suspend fun attempt(
        base: String,
        path: String,
        post: Boolean,
        press: Press?
    ): BridgeResult =
        withContext(Dispatchers.IO) {
            val builder = Request.Builder()
                .url(base + path)
                .header("Authorization", "Bearer ${token()}")
            val request = if (post) {
                builder.post(pressBody(press)).build()
            } else {
                builder.get().build()
            }

            try {
                http.newCall(request).execute().use { response ->
                    val body = response.body?.string().orEmpty()
                    if (body.isEmpty()) {
                        return@use BridgeResult.Unreachable("Bridge sent an empty reply")
                    }
                    when (response.code) {
                        200, 202 -> parseSuccess(body)
                        401 -> BridgeResult.Refused("Bridge rejected this app's token", null)
                        409 -> parseInterruption(body)
                        429 -> parseHold(body)
                        503 -> parseRefusal(body, "Bridge cannot reach the garage")
                        else -> BridgeResult.Unreachable("Bridge returned ${response.code}")
                    }
                }
            } catch (error: IOException) {
                // The driver gets a sentence; the address goes to logcat.
                Log.w(TAG, "no answer from $base", error)
                BridgeResult.Unreachable(CANNOT_REACH)
            } catch (error: Exception) {
                Log.w(TAG, "unexpected reply from $base", error)
                BridgeResult.Unreachable("Unexpected reply from the garage")
            }
        }

    /** GET returns a bare status; a press wraps it. Accept either. */
    private fun parseSuccess(body: String): BridgeResult {
        return if (body.contains("\"door\"")) {
            val command = json.decodeFromString<CommandResponse>(body)
            BridgeResult.Ok(command.door, command.result)
        } else {
            BridgeResult.Ok(json.decodeFromString<DoorStatus>(body), "read")
        }
    }

    /**
     * A held-back press. Falls back to a plain refusal rather than throwing
     * if the body is not what we expect - an unreadable 409 still means the
     * door did not move, and saying nothing happened is better than
     * reporting an error that implies it might have.
     */
    private fun parseInterruption(body: String): BridgeResult {
        return try {
            val command = json.decodeFromString<CommandResponse>(body)
            val interruption = command.interrupt
            if (interruption == null) {
                BridgeResult.Refused(command.door.label, command.door)
            } else {
                BridgeResult.Interrupted(command.door, interruption)
            }
        } catch (error: Exception) {
            Log.w(TAG, "unreadable interrupt", error)
            BridgeResult.Refused("Press was held back", null)
        }
    }

    /**
     * A press that arrived inside the pause. Like an unreadable 409, an
     * unreadable 429 still means the door did not move, so the fallback
     * reports nothing happening rather than an error that implies it
     * might have.
     */
    private fun parseHold(body: String): BridgeResult {
        return try {
            val command = json.decodeFromString<CommandResponse>(body)
            BridgeResult.Held(
                status = command.door,
                interruption = command.interrupt,
                secondsRemaining = command.secondsRemaining
            )
        } catch (error: Exception) {
            Log.w(TAG, "unreadable hold", error)
            BridgeResult.Refused("Press was held back", null)
        }
    }

    private fun parseRefusal(body: String, fallback: String): BridgeResult {
        return try {
            val command = json.decodeFromString<CommandResponse>(body)
            BridgeResult.Refused(command.door.label, command.door)
        } catch (error: Exception) {
            BridgeResult.Refused(fallback, null)
        }
    }

    companion object {
        private const val TAG = "BridgeClient"

        /**
         * Says how to retry, because nothing retries on its own.
         *
         * The app reads when it comes to the foreground and at no other
         * time - there is no polling, by instruction - so a driver
         * parked with the screen already open has exactly one way to
         * find out the garage is back, and it is the button in front of
         * them. Leaving that unsaid is how this sat on "Can't reach the
         * garage" over a bridge that had been answering for an hour.
         *
         * Deliberately "try again" rather than "retry": a press that
         * connects is a PRESS, and the door will do what a press makes
         * it do. This is not a connectivity test with no consequences
         * and should not read like one.
         */
        private const val CANNOT_REACH = "Can't reach the garage. Press to try again"
        private const val EMPTY_BODY = ""
        private val JSON_MEDIA_TYPE = "application/json".toMediaType()

        /**
         * What the press is for. Hand-built rather than serialised: one
         * optional string does not earn a model class, and the value is an
         * enum name from the bridge's own vocabulary, so there is nothing
         * here to escape.
         *
         * Omitted entirely when there is nothing to declare, which the
         * bridge reads as "do not check" rather than as an error.
         */
        private fun pressBody(press: Press?): RequestBody {
            if (press == null) {
                return EMPTY_BODY.toRequestBody(null)
            }
            val fields = mutableListOf<String>()
            if (press.intent != null) {
                fields += "\"intent\":\"${press.intent}\""
            }
            if (press.holdSeconds > 0.0) {
                fields += "\"holdSeconds\":${press.holdSeconds}"
            }
            if (press.openGuardSeconds > 0.0) {
                fields += "\"openGuardSeconds\":${press.openGuardSeconds}"
            }
            if (fields.isEmpty()) {
                return EMPTY_BODY.toRequestBody(null)
            }
            return fields.joinToString(",", "{", "}").toRequestBody(JSON_MEDIA_TYPE)
        }

        /** `bridge.baseUrl` may hold several addresses, comma separated. */
        fun splitAddresses(configured: String): List<String> {
            return configured.split(",").map { it.trim() }.filter { it.isNotEmpty() }
        }

        fun defaultHttpClient(): OkHttpClient {
            // Deliberately short. With more than one address to try, a long
            // connect timeout turns a failover into a wait, and somebody at
            // the end of a driveway would rather be told in three seconds.
            return OkHttpClient.Builder()
                .connectTimeout(3, TimeUnit.SECONDS)
                .readTimeout(6, TimeUnit.SECONDS)
                .retryOnConnectionFailure(true)
                .build()
        }
    }
}
