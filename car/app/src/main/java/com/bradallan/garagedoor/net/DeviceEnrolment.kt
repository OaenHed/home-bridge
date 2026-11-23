package com.bradallan.garagedoor.net

import android.util.Log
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
    /** The token. Written straight to settings; never shown to anybody. */
    data class Enrolled(val token: String, val label: String) : EnrolmentResult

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
    private val json: Json = Json { ignoreUnknownKeys = true }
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
            .url(address.trimEnd('/') + "/api/devices")
            .post(body)
            .build()

        try {
            http.newCall(request).execute().use { response ->
                val payload = response.body?.string().orEmpty()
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
            Log.w(TAG, "enrolment failed", error)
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
            EnrolmentResult.Enrolled(minted.token, minted.label.ifBlank { label })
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
    val token: String
)
