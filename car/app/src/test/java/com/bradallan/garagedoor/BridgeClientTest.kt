package com.bradallan.garagedoor

import com.bradallan.garagedoor.net.BridgeClient
import com.bradallan.garagedoor.net.BridgeResult
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class BridgeClientTest {

    private lateinit var server: MockWebServer
    private lateinit var client: BridgeClient

    private val closedDoor = """
        {"position":"closed","moving":false,"nextAction":"open","direction":"down",
         "online":true,"sensorClosed":true,"label":"Closed","actionLabel":"Open",
         "canPress":true,"closeFailed":false,"secondsInPosition":4.0}
    """.trimIndent()

    @Before
    fun setUp() {
        server = MockWebServer()
        server.start()
        client = BridgeClient(server.url("/").toString(), "test-token")
    }

    @After
    fun tearDown() {
        server.shutdown()
    }

    @Test
    fun `read parses a bare status document`() = runTest {
        server.enqueue(MockResponse().setResponseCode(200).setBody(closedDoor))

        val result = client.readDoor()

        assertTrue(result is BridgeResult.Ok)
        val status = (result as BridgeResult.Ok).status
        assertEquals("closed", status.position)
        assertEquals("Closed", status.label)
        assertEquals("Open", status.actionLabel)
        assertTrue(status.canPress)
    }

    @Test
    fun `every request carries the bearer token`() = runTest {
        server.enqueue(MockResponse().setResponseCode(200).setBody(closedDoor))

        client.readDoor()

        assertEquals("Bearer test-token", server.takeRequest().getHeader("Authorization"))
    }

    @Test
    fun `press posts to the press endpoint`() = runTest {
        server.enqueue(MockResponse().setResponseCode(202).setBody(
            """{"result":"pressed","door":{"position":"opening","moving":true,
               "nextAction":"stop","direction":"up","online":true,"sensorClosed":false,
               "label":"Opening...","actionLabel":"Stop","canPress":true,
               "closeFailed":false,"secondsInPosition":0.0}}"""
        ))

        val result = client.press(garagePress("open"))

        val request = server.takeRequest()
        assertEquals("POST", request.method)
        assertEquals("/api/door/press", request.path)

        assertTrue(result is BridgeResult.Ok)
        assertEquals("pressed", (result as BridgeResult.Ok).result)
        assertEquals("Stop", result.status.actionLabel)
    }

    @Test
    fun `a stop is just another press`() = runTest {
        // The button says Stop while moving, but the request is identical.
        server.enqueue(MockResponse().setResponseCode(202).setBody(
            """{"result":"pressed","door":{"position":"stopped","moving":false,
               "nextAction":"close","direction":"up","online":true,"sensorClosed":false,
               "label":"Stopped partway","actionLabel":"Close","canPress":true,
               "closeFailed":false,"secondsInPosition":0.0}}"""
        ))

        val result = client.press(garagePress("open"))

        assertEquals("/api/door/press", server.takeRequest().path)
        assertEquals("Stopped partway", (result as BridgeResult.Ok).status.label)
        assertEquals("Close", result.status.actionLabel)
    }

    @Test
    fun `an unreachable garage is refused, not reported as a crash`() = runTest {
        server.enqueue(MockResponse().setResponseCode(503).setBody(
            """{"result":"offline","door":{"position":"unknown","moving":false,
               "nextAction":"unknown","direction":"none","online":false,"sensorClosed":false,
               "label":"Can't reach the garage","actionLabel":"Press","canPress":false,
               "closeFailed":false,"secondsInPosition":0.0}}"""
        ))

        val result = client.press(garagePress("open"))

        assertTrue(result is BridgeResult.Refused)
        assertEquals(false, (result as BridgeResult.Refused).status?.canPress)
    }

    @Test
    fun `a bad token is reported plainly`() = runTest {
        server.enqueue(MockResponse().setResponseCode(401).setBody("""{"detail":"nope"}"""))

        val result = client.readDoor()

        assertTrue(result is BridgeResult.Refused)
        assertTrue((result as BridgeResult.Refused).reason.contains("token"))
    }

    @Test
    fun `a dead bridge is unreachable, not a crash`() = runTest {
        server.shutdown()

        val result = client.readDoor()

        assertTrue(result is BridgeResult.Unreachable)
    }

    // -- finding the bridge across more than one address -------------------

    @Test
    fun `falls over to the next address when the first does not answer`() = runTest {
        val dead = MockWebServer()
        dead.start()
        val deadUrl = dead.url("/").toString()
        dead.shutdown()

        server.enqueue(MockResponse().setResponseCode(200).setBody(closedDoor))
        val failover = BridgeClient(
            listOf(deadUrl, server.url("/").toString()),
            "test-token"
        )

        val result = failover.readDoor()

        assertTrue("should have reached the live address", result is BridgeResult.Ok)
        assertEquals("closed", (result as BridgeResult.Ok).status.position)
    }

    @Test
    fun `remembers the address that answered`() = runTest {
        val dead = MockWebServer()
        dead.start()
        val deadUrl = dead.url("/").toString()
        dead.shutdown()

        server.enqueue(MockResponse().setResponseCode(200).setBody(closedDoor))
        server.enqueue(MockResponse().setResponseCode(200).setBody(closedDoor))
        val failover = BridgeClient(
            listOf(deadUrl, server.url("/").toString()),
            "test-token"
        )

        failover.readDoor()
        val before = System.currentTimeMillis()
        failover.readDoor()
        val elapsed = System.currentTimeMillis() - before

        assertEquals(2, server.requestCount)
        // The second call must not re-wait on the dead address first.
        assertTrue("second call took ${elapsed}ms - dead address retried?", elapsed < 2_000)
    }

    @Test
    fun `a rejected token does not trigger failover`() = runTest {
        // 401 means the token is wrong, and it is wrong everywhere. Trying
        // the next address would only hammer it with the same bad token.
        server.enqueue(MockResponse().setResponseCode(401).setBody("""{"detail":"nope"}"""))
        val second = MockWebServer()
        second.start()

        val failover = BridgeClient(
            listOf(server.url("/").toString(), second.url("/").toString()),
            "wrong-token"
        )

        val result = failover.readDoor()

        assertTrue(result is BridgeResult.Refused)
        assertEquals("second address should not have been tried", 0, second.requestCount)
        second.shutdown()
    }

    @Test
    fun `no configured address is reported, not crashed`() = runTest {
        val none = BridgeClient(emptyList(), "test-token")

        val result = none.readDoor()

        assertTrue(result is BridgeResult.Unreachable)
    }
}

/**
 * The credentials must be read per request, not captured once.
 *
 * DoorViewModel is retained across activity recreation, so a client that
 * copied its token at construction kept presenting whatever was current at
 * first launch. After enrolling, that is a token the bridge has never seen.
 * The symptom was a 401 against a token that worked perfectly from curl,
 * and recreating the activity could not fix it.
 */
class BridgeClientCredentialsTest {

    private lateinit var server: MockWebServer

    @Before
    fun start() {
        server = MockWebServer()
        server.start()
    }

    @After
    fun stop() {
        server.shutdown()
    }

    @Test
    fun `a token changed after construction is used on the next request`() = runTest {
        var token = "before-enrolment"
        val client = BridgeClient(
            addresses = { listOf(server.url("/").toString()) },
            token = { token }
        )

        server.enqueue(MockResponse().setResponseCode(200).setBody(CLOSED_DOOR))
        client.readDoor()
        assertEquals("Bearer before-enrolment", server.takeRequest().getHeader("Authorization"))

        token = "after-enrolment"

        server.enqueue(MockResponse().setResponseCode(200).setBody(CLOSED_DOOR))
        client.readDoor()
        assertEquals("Bearer after-enrolment", server.takeRequest().getHeader("Authorization"))
    }

    @Test
    fun `an address added after construction is tried`() = runTest {
        var addresses = emptyList<String>()
        val client = BridgeClient(addresses = { addresses }, token = { "t" })

        assertTrue(
            "no addresses should be unreachable, not a crash",
            client.readDoor() is BridgeResult.Unreachable
        )

        addresses = listOf(server.url("/").toString())
        server.enqueue(MockResponse().setResponseCode(200).setBody(CLOSED_DOOR))

        assertTrue(client.readDoor() is BridgeResult.Ok)
    }

    private companion object {
        const val CLOSED_DOOR = """{"position":"closed","moving":false,"nextAction":"open",
            "direction":"down","online":true,"sensorClosed":true,"label":"Closed",
            "actionLabel":"Open","canPress":true,"closeFailed":false,
            "secondsInPosition":1.0,"travelSeconds":15.0}"""
    }
}
