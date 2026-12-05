package com.bradallan.garagedoor.net

import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException

/** What came back from asking the bridge to replace our credential. */
sealed interface RotationResult {
    /**
     * A fresh token, and the public address that came with it.
     *
     * [publicAddress] is null when the bridge had no remote route to
     * offer - no forward configured, or it could not confirm its address
     * just then. That means "nothing new to store", never "forget what
     * you had". See BridgeAddresses.adopt.
     */
    data class Rotated(val token: String, val publicAddress: String?) : RotationResult

    /** The bridge understood and said no. Our token is probably dead. */
    data class Refused(val reason: String) : RotationResult

    data class Unreachable(val message: String) : RotationResult
}

/**
 * Trades the token we hold for a fresh one, and learns where the bridge
 * can be reached from away while we are at it.
 *
 * This is the ONLY automatic way a client finds out that the house's
 * public address changed. The coupling is deliberate: the one moment a
 * client is certainly on the house network is the one moment it can be
 * handed a remote address it has reason to trust, so the new credential
 * and the new address travel together.
 *
 * Unlike enrolment this needs no phrase - the token we already hold is the
 * proof, and a device that has one was admitted once already. It does
 * still have to be at home, which the bridge checks by where the
 * connection came from; see EnrolmentPolicy on the bridge for why a tunnel
 * cannot fake that.
 *
 * Takes the LAN address specifically, for the same reason enrolment does:
 * rotation only ever works from home, so trying a public address would
 * turn an honest "you have to be at home" into a confusing 403.
 */
class TokenRotation(
    private val lanAddress: String,
    private val http: OkHttpClient = BridgeClient.defaultHttpClient(),
    private val json: Json = Json { ignoreUnknownKeys = true }
) {

    suspend fun rotate(token: String): RotationResult = withContext(Dispatchers.IO) {
        val address = BridgeClient.splitAddresses(lanAddress).firstOrNull()
            ?: return@withContext RotationResult.Unreachable("No garage address configured")
        if (token.isBlank()) {
            // Nothing to trade. Not an error worth showing anybody: a
            // device that was never enrolled has nothing to rotate.
            return@withContext RotationResult.Refused("This device is not enrolled")
        }

        val request = Request.Builder()
            .url(address.trimEnd('/') + BridgeRoutes.CLIENTS_ROTATE)
            .header("Authorization", "Bearer $token")
            .post(ByteArray(0).toRequestBody(null, 0, 0))
            .build()

        try {
            http.newCall(request).execute().use { response ->
                val payload = response.body?.string().orEmpty()
                when (response.code) {
                    200 -> parse(payload)
                    401 -> RotationResult.Refused("Bridge rejected this app's token")
                    403 -> RotationResult.Refused("Rotation only works on the home network")
                    404 -> RotationResult.Refused("This bridge is too old to rotate tokens")
                    else -> RotationResult.Refused("Bridge returned ${response.code}")
                }
            }
        } catch (error: IOException) {
            Log.w(TAG, "rotation failed", error)
            RotationResult.Unreachable("Can't reach the garage")
        }
    }

    private fun parse(payload: String): RotationResult {
        return try {
            val minted = json.decodeFromString<RotatedToken>(payload)
            if (minted.token.isBlank()) {
                // A reply with no token must not be treated as success:
                // we would discard a working credential for nothing.
                return RotationResult.Refused("Bridge sent no replacement token")
            }
            RotationResult.Rotated(
                token = minted.token,
                publicAddress = minted.addresses?.external?.takeIf { it.isNotBlank() }
            )
        } catch (error: Exception) {
            Log.w(TAG, "unreadable rotation reply", error)
            RotationResult.Refused("Bridge sent a reply we could not read")
        }
    }

    private companion object {
        const val TAG = "TokenRotation"
    }
}

@kotlinx.serialization.Serializable
private data class RotatedToken(
    val id: String = "",
    val label: String = "",
    val token: String = "",
    val addresses: RotatedAddresses? = null
)

/** `lan` is ignored for the same reason it is at enrolment. */
@kotlinx.serialization.Serializable
private data class RotatedAddresses(
    val lan: String = "",
    val external: String = ""
)
