package com.bradallan.garagedoor.net

import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.util.Log
import com.bradallan.garagedoor.diag.Trace
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.util.concurrent.atomic.AtomicReference
import kotlin.coroutines.resume

/** The name the bridge announces itself under. See announce.py. */
const val BRIDGE_SERVICE_TYPE = "_garagebridge._tcp"

/**
 * A bridge that answered a search.
 *
 * [name] is the Pi's own host name, which is what goes in the list -
 * somebody with two bridges knows which is which, and somebody with one
 * never reads it. Either way it beats an address, which is the thing
 * this whole feature exists to stop people reading off a screen and
 * typing into a car.
 */
data class FoundBridge(val name: String, val host: String, val port: Int) {
    val baseUrl: String
        get() = "http://$host:$port"
}

/** What came back from looking. */
sealed interface SearchResult {

    /**
     * The search ran. The list may be empty, and that is an ANSWER:
     * nothing on this network is announcing itself, which usually means
     * the phone is not on the house wifi.
     */
    data class Ok(val bridges: List<FoundBridge>) : SearchResult

    /** The search could not run at all. */
    data class Failed(val message: String) : SearchResult
}

/**
 * Looking for a bridge on the network this device is on.
 *
 * An interface because the settings screen should not depend on
 * NsdManager to be readable or testable, and because a second way of
 * finding one - a sweep, a cloud lookup - would be another
 * implementation rather than an edit here.
 */
interface BridgeSearch {
    suspend fun search(): SearchResult
}

/**
 * mDNS, through the platform's own responder.
 *
 * Nothing is scanned and nothing is guessed: the bridge publishes a
 * record (see announce.py) and this asks for it. One multicast query
 * rather than a connection attempt per address, which matters on a
 * phone's radio and matters more on a network bigger than a /24.
 *
 * It only ever finds a bridge on the SAME network segment, which is
 * exactly right: this is for first contact, and first contact has to
 * happen at home. Enrolment is refused from anywhere else in any case.
 */
class NsdBridgeSearch(
    private val nsd: NsdManager,
    /** What it looked for and what answered. Null in tests. */
    private val trace: Trace? = null,
    /**
     * How long to listen before answering.
     *
     * A fixed window rather than "until something turns up", because
     * finding NOTHING is the answer that needs reporting promptly - it
     * is what a phone on mobile data sees, and leaving somebody looking
     * at a spinner is the worst way to say it.
     */
    private val windowMillis: Long = 4_000L
) : BridgeSearch {

    override suspend fun search(): SearchResult = withContext(Dispatchers.IO) {
        val announced = Channel<NsdServiceInfo>(Channel.UNLIMITED)
        // Written by the platform's callback thread and read by this
        // one, so it needs a memory barrier rather than a plain local.
        val refused = AtomicReference<String?>(null)
        val listener = object : NsdManager.DiscoveryListener {
            override fun onStartDiscoveryFailed(type: String, code: Int) {
                refused.set("This network cannot be searched")
            }

            override fun onStopDiscoveryFailed(type: String, code: Int) {}

            override fun onDiscoveryStarted(type: String) {}

            override fun onDiscoveryStopped(type: String) {
                announced.close()
            }

            override fun onServiceFound(info: NsdServiceInfo) {
                announced.trySend(info)
            }

            override fun onServiceLost(info: NsdServiceInfo) {}
        }

        try {
            nsd.discoverServices(
                BRIDGE_SERVICE_TYPE, NsdManager.PROTOCOL_DNS_SD, listener
            )
        } catch (error: Exception) {
            Log.w(TAG, "could not start a search", error)
            return@withContext SearchResult.Failed("This network cannot be searched")
        }

        // Keyed by service name so a bridge announcing on two interfaces
        // is one row rather than two that look like two Pis.
        val seen = LinkedHashMap<String, NsdServiceInfo>()
        try {
            withTimeoutOrNull(windowMillis) {
                while (true) {
                    val info = announced.receive()
                    seen[info.serviceName] = info
                }
            }
        } catch (error: Exception) {
            Log.w(TAG, "search ended early", error)
        } finally {
            try {
                nsd.stopServiceDiscovery(listener)
            } catch (error: Exception) {
                Log.w(TAG, "search did not stop cleanly", error)
            }
        }

        val refusal = refused.get()
        if (refusal != null) {
            return@withContext SearchResult.Failed(refusal)
        }

        trace?.note("search: ${seen.size} announcing")
        // Resolved one at a time, deliberately. The platform resolver
        // handles a single request at a time and answers concurrent ones
        // with FAILURE_ALREADY_ACTIVE, which would drop whichever bridge
        // asked second - on a two-bridge network, at random.
        val bridges = seen.values.mapNotNull { resolve(it) }
        trace?.note(
            "search -> " + if (bridges.isEmpty()) {
                "nothing"
            } else {
                bridges.joinToString(", ") { "${it.name} at ${it.baseUrl}" }
            }
        )
        SearchResult.Ok(bridges)
    }

    @Suppress("DEPRECATION")
    private suspend fun resolve(info: NsdServiceInfo): FoundBridge? =
        suspendCancellableCoroutine { waiting ->
            nsd.resolveService(info, object : NsdManager.ResolveListener {
                override fun onResolveFailed(failed: NsdServiceInfo, code: Int) {
                    // One that will not resolve is left out rather than
                    // shown as a row that cannot be picked. It is still
                    // announcing, so the next search will find it.
                    Log.w(TAG, "could not resolve ${failed.serviceName} ($code)")
                    if (waiting.isActive) {
                        waiting.resume(null)
                    }
                }

                override fun onServiceResolved(resolved: NsdServiceInfo) {
                    val host = resolved.host?.hostAddress
                    if (waiting.isActive) {
                        waiting.resume(
                            if (host.isNullOrBlank()) {
                                null
                            } else {
                                FoundBridge(resolved.serviceName, host, resolved.port)
                            }
                        )
                    }
                }
            })
        }

    private companion object {
        const val TAG = "BridgeSearch"
    }
}
