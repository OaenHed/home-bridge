package com.bradallan.garagedoor.net

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.IOException
import java.util.concurrent.TimeUnit

/**
 * Is this device at home right now?
 *
 * Answered by asking the bridge on its LAN addresses, which is the
 * cheapest presence signal there is: `/api/health` needs no credential,
 * no location permission and no wifi API. Reading the SSID would answer
 * a worse question - what matters is whether the Pi is reachable, not
 * what the network is called - and would need the very permission this
 * avoids.
 *
 * **Every LAN address, not the first.** A house can have two networks -
 * an ISP router and a mesh, a guest SSID, a subnet that only reaches
 * upstairs - and the bridge has a different address on each. Taking only
 * the first would measure which network the phone happened to join.
 *
 * **The public address is deliberately excluded.** It answers from
 * anywhere, which is the whole point of it and makes it useless here:
 * a bridge reachable through a port forward says nothing about where the
 * phone is.
 *
 * Two users and one implementation, which is why this is its own class:
 * the survey records where on a walk the LAN takes over, and the
 * geofence uses the same answer as a veto on arrivals (see
 * config.Homeward). Two copies of this would be two definitions of
 * being home.
 */
class Presence(
    /** Read fresh: the address list can change under a running watch. */
    private val lanAddresses: () -> String,
    private val http: OkHttpClient = quickClient()
) {

    /** True if any LAN address answered. */
    suspend fun atHome(): Boolean = withContext(Dispatchers.IO) {
        addresses().any { answers(it) }
    }

    /**
     * Blocking, and on purpose: the survey already probes from a
     * coroutine of its own and does not want a second dispatch.
     */
    fun answers(address: String): Boolean {
        return try {
            http.newCall(
                Request.Builder().url(address.trimEnd('/') + BridgeRoutes.HEALTH).get().build()
            ).execute().use { it.isSuccessful }
        } catch (unreachable: IOException) {
            false
        } catch (malformed: IllegalArgumentException) {
            // A typed address that is not a URL. Not reachable, and not
            // worth throwing over - the owner is already looking at the
            // field that is wrong.
            false
        }
    }

    fun addresses(): List<String> {
        return BridgeClient.splitAddresses(lanAddresses()).map { it.trimEnd('/') }
    }

    private companion object {
        /**
         * Shorter than the client's own timeouts, deliberately.
         *
         * This is asked at the moment a fence is crossed and nothing
         * waits on the answer, so a probe that takes six seconds to
         * fail delays an announcement by six seconds. Being told "not
         * home" too readily is the harmless direction: it permits an
         * arrival rather than suppressing one.
         */
        fun quickClient(): OkHttpClient {
            return OkHttpClient.Builder()
                .connectTimeout(2, TimeUnit.SECONDS)
                .readTimeout(2, TimeUnit.SECONDS)
                .build()
        }
    }
}
