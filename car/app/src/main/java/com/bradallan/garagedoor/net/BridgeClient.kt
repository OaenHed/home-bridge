package com.bradallan.garagedoor.net

import android.util.Log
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
     * the settings it was built from. A DoorViewModel survives activity
     * recreation, so a client holding a copied token kept presenting the
     * one that was current when the app first started - which, after
     * enrolling, is the one that no longer exists. The symptom was a 401
     * against a token that worked perfectly from curl.
     */
    private val addresses: () -> List<String>,
    private val token: () -> String,
    private val http: OkHttpClient = defaultHttpClient(),
    private val json: Json = Json { ignoreUnknownKeys = true }
) : GarageBridge {

    constructor(baseUrl: String, token: String) : this({ splitAddresses(baseUrl) }, { token })

    /** Fixed addresses and a fixed token. Convenience for tests. */
    constructor(baseUrls: List<String>, token: String) : this({ baseUrls }, { token })

    private fun endpoints(): List<String> = addresses()
        .map { it.trim().trimEnd('/') }
        .filter { it.isNotEmpty() }

    /** The address that answered last. Tried first next time. */
    @Volatile
    private var lastGood: String? = null

    override suspend fun readDoor(): BridgeResult = send("/api/door", post = false)

    override suspend fun press(intent: String?): BridgeResult =
        send("/api/door/press", post = true, intent = intent)

    private suspend fun send(path: String, post: Boolean, intent: String? = null): BridgeResult {
        val available = endpoints()
        if (available.isEmpty()) {
            return BridgeResult.Unreachable("No garage address configured")
        }

        var lastFailure: BridgeResult = BridgeResult.Unreachable("Can't reach the garage")
        for (base in ordered(available)) {
            val result = attempt(base, path, post, intent)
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
        intent: String?
    ): BridgeResult =
        withContext(Dispatchers.IO) {
            val builder = Request.Builder()
                .url(base + path)
                .header("Authorization", "Bearer ${token()}")
            val request = if (post) {
                builder.post(pressBody(intent)).build()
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
                        503 -> parseRefusal(body, "Bridge cannot reach the garage")
                        else -> BridgeResult.Unreachable("Bridge returned ${response.code}")
                    }
                }
            } catch (error: IOException) {
                // The driver gets a sentence; the address goes to logcat.
                Log.w(TAG, "no answer from $base", error)
                BridgeResult.Unreachable("Can't reach the garage")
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
        private fun pressBody(intent: String?): RequestBody {
            if (intent == null) {
                return EMPTY_BODY.toRequestBody(null)
            }
            return "{\"intent\":\"$intent\"}".toRequestBody(JSON_MEDIA_TYPE)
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
