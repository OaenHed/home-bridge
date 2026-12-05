package com.bradallan.garagedoor.net

import android.util.Log
import com.bradallan.garagedoor.diag.Trace
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException

/** What came back from asking the bridge for a token of our own. */
sealed interface EnrolmentResult {
    /**
     * The token, and the addresses the bridge knows itself by.
     *
     * [publicAddress] is the bridge's own answer to "where can I be
     * reached from away", confirmed at the moment it replied. Null when it
     * has no remote route to offer - no port forward configured, or it
     * could not confirm its address just then - which is an ordinary
     * state, not a failure. Only the bridge ever supplies this; nothing in
     * the app invents or edits one.
     */
    data class Enrolled(
        val token: String,
        val label: String,
        val publicAddress: String? = null
    ) : EnrolmentResult

    /** The bridge understood and said no - almost always "not on the LAN". */
    data class Refused(val reason: String) : EnrolmentResult

    data class Unreachable(val message: String) : EnrolmentResult
}

/**
 * Asks the bridge for a token belonging to this device alone.
 *
 * Deliberately carries NO Authorization header - the whole point is to get
 * a credential for a device that has none. What stands in for one is being
 * on the house network, which the bridge checks by looking at where the
 * connection came from. See EnrolmentPolicy on the bridge for why that
 * cannot be faked through a tunnel.
 *
 * It takes the LAN address specifically, not the failover list. Enrolment
 * only ever works from home, so falling back to a tunnel address would
 * produce a confusing 403 instead of an honest "you have to be at home".
 */
class DeviceEnrolment(
    private val baseUrl: String,
    private val http: OkHttpClient = BridgeClient.defaultHttpClient(),
    private val json: Json = Json { ignoreUnknownKeys = true },
    /**
     * Recorded where it crosses the wire, exactly as a press is - see
     * BridgeOpener. What is recorded is the ADDRESS and the outcome.
     * Never the phrase, which is typed once and not stored anywhere,
     * and never the token, which exists in the open for one instant on
     * its way into settings.
     */
    private val trace: Trace? = null
) {

    suspend fun enrol(
        label: String,
        challenge: String = "",
        owner: String = "",
        replaces: String = ""
    ): EnrolmentResult =
        withContext(Dispatchers.IO) {
        val address = BridgeClient.splitAddresses(baseUrl).firstOrNull()
            ?: return@withContext EnrolmentResult.Unreachable("No garage address configured")

        val fields = mutableListOf("\"label\":\"${clean(label)}\"")
        if (owner.isNotBlank()) {
            // The label says WHAT this is; the owner says WHO it belongs
            // to. The bridge logs both, so "who opened the garage at 3am"
            // has an answer.
            fields += "\"owner\":\"${clean(owner)}\""
        }
        if (challenge.isNotBlank()) {
            fields += "\"challenge\":\"${clean(challenge)}\""
        }
        if (replaces.isNotBlank()) {
            // Hand back the credential being replaced so the bridge can
            // retire it. Presenting it is the proof we own it - and if
            // the bridge no longer holds it, enrolling still succeeds.
            fields += "\"replaces\":\"${clean(replaces)}\""
        }
        val body = fields.joinToString(",", "{", "}")
            .toRequestBody("application/json".toMediaType())
        val request = Request.Builder()
            .url(address.trimEnd('/') + BridgeRoutes.CLIENTS)
            .post(body)
            .build()

        trace?.note("enrol: $address as ${owner.ifBlank { "nobody" }}")
        try {
            http.newCall(request).execute().use { response ->
                val payload = response.body?.string().orEmpty()
                trace?.note("enrol -> ${response.code}")
                when (response.code) {
                    201 -> parse(payload, label)
                    403 -> EnrolmentResult.Refused(
                        if (payload.contains("phrase")) {
                            "Wrong enrolment phrase"
                        } else {
                            "Enrolment only works on the home network"
                        }
                    )
                    404 -> EnrolmentResult.Refused(
                        "This bridge is too old to enrol devices"
                    )
                    else -> EnrolmentResult.Refused("Bridge returned ${response.code}")
                }
            }
        } catch (error: IOException) {
            // The exception's own words, not ours. "Can't reach the
            // garage" is what a driver needs; which IOException it was
            // is what somebody diagnosing it needs, and a release build
            // has no logcat to read it from.
            Log.w(TAG, "enrolment failed", error)
            trace?.note("enrol -> failed, ${error.javaClass.simpleName}: ${error.message}")
            EnrolmentResult.Unreachable("Can't reach the garage")
        }
    }

    /** Keeps hand-built JSON honest without pulling in a serialiser. */
    private fun clean(value: String): String {
        return value.replace("\\", "").replace("\"", "").trim()
    }

    private fun parse(payload: String, label: String): EnrolmentResult {
        return try {
            val minted = json.decodeFromString<MintedToken>(payload)
            EnrolmentResult.Enrolled(
                token = minted.token,
                label = minted.label.ifBlank { label },
                // Absent on an older bridge, and absent whenever this one
                // had no confirmed route to give. Both mean "nothing new
                // to store", not "forget what you had".
                publicAddress = minted.addresses?.external?.takeIf { it.isNotBlank() }
            )
        } catch (error: Exception) {
            Log.w(TAG, "unreadable enrolment reply", error)
            EnrolmentResult.Refused("Bridge sent a reply we could not read")
        }
    }

    private companion object {
        const val TAG = "DeviceEnrolment"
    }
}

@kotlinx.serialization.Serializable
private data class MintedToken(
    val id: String = "",
    val label: String = "",
    val token: String,
    val addresses: BridgeKnownAddresses? = null
)

/**
 * What the bridge reports about itself. `lan` is deliberately ignored: it
 * is the address our own request just arrived over, so it can only ever
 * repeat what we already had, and adopting it would let a hairpinned
 * enrolment overwrite a good LAN address. See BridgeAddresses.adopt.
 */
@kotlinx.serialization.Serializable
private data class BridgeKnownAddresses(
    val lan: String = "",
    val external: String = ""
)
