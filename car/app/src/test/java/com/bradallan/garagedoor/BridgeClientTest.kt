package com.bradallan.garagedoor

import com.bradallan.garagedoor.net.BridgeClient
import com.bradallan.garagedoor.net.BridgeResult
import com.bradallan.garagedoor.net.DirectoryResult
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class BridgeClientTest {

    /** Any id: what matters is that it reaches the path, not which. */
    private val DOOR = "garage"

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

        val result = client.readDoor(DOOR)

        assertTrue(result is BridgeResult.Ok)
        val status = (result as BridgeResult.Ok).status
        assertEquals("closed", status.position)
        assertEquals("Closed", status.label)
        assertEquals("Open", status.actionLabel)
        assertTrue(status.canPress)
    }

    @Test
    fun `the door asked for is the one in the path`() = runTest {
        // The whole point of the id: one bridge, several doors. A client
        // that dropped it would press whichever one the bridge guessed.
        server.enqueue(MockResponse().setResponseCode(200).setBody(closedDoor))

        client.readDoor("right-bay")

        assertEquals("/api/door/right-bay", server.takeRequest().path)
    }

    @Test
    fun `the device list is read out of the envelope`() = runTest {
        // Every entry also carries its family's own vocabulary - a door's
        // position, its labels - and none of it is read here. This is the
        // directory: who exists, not what they are doing.
        server.enqueue(MockResponse().setResponseCode(200).setBody(
            """{"devices":[
                 {"id":"garage","name":"Garage","kind":"door",
                  "groupLabel":"Garage doors","position":"closed","label":"Closed"},
                 {"id":"porch","name":"Porch camera","kind":"camera",
                  "groupLabel":"Cameras","streaming":false}]}"""
        ))

        val answer = client.list()

        assertTrue(answer is DirectoryResult.Ok)
        val devices = (answer as DirectoryResult.Ok).devices
        assertEquals(listOf("garage", "porch"), devices.map { it.id })
        assertEquals(listOf("Garage", "Porch camera"), devices.map { it.name })
        assertEquals(listOf("door", "camera"), devices.map { it.kind })
        assertEquals("Garage doors", devices.first().groupLabel)
        assertEquals("/api/devices", server.takeRequest().path)
    }

    @Test
    fun `a listing the bridge will not give is refused, not empty`() = runTest {
        // Empty would be indistinguishable from a bridge holding nothing,
        // and the catalogue would then throw away a perfectly good list.
        server.enqueue(MockResponse().setResponseCode(401))

        assertTrue(client.list() is DirectoryResult.Refused)
    }

    @Test
    fun `every request carries the bearer token`() = runTest {
        server.enqueue(MockResponse().setResponseCode(200).setBody(closedDoor))

        client.readDoor(DOOR)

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

        val result = client.press(DOOR, garagePress("open"))

        val request = server.takeRequest()
        assertEquals("POST", request.method)
        assertEquals("/api/door/garage/press", request.path)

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

        val result = client.press(DOOR, garagePress("open"))

        assertEquals("/api/door/garage/press", server.takeRequest().path)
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

        val result = client.press(DOOR, garagePress("open"))

        assertTrue(result is BridgeResult.Refused)
        assertEquals(false, (result as BridgeResult.Refused).status?.canPress)
    }

    @Test
    fun `a bad token is reported plainly`() = runTest {
        server.enqueue(MockResponse().setResponseCode(401).setBody("""{"detail":"nope"}"""))

        val result = client.readDoor(DOOR)

        assertTrue(result is BridgeResult.Refused)
        assertTrue((result as BridgeResult.Refused).reason.contains("token"))
    }

    @Test
    fun `a dead bridge is unreachable, not a crash`() = runTest {
        server.shutdown()

        val result = client.readDoor(DOOR)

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

        val result = failover.readDoor(DOOR)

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

        failover.readDoor(DOOR)
        val before = System.currentTimeMillis()
        failover.readDoor(DOOR)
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

        val result = failover.readDoor(DOOR)

        assertTrue(result is BridgeResult.Refused)
        assertEquals("second address should not have been tried", 0, second.requestCount)
        second.shutdown()
    }

    @Test
    fun `no configured address is reported, not crashed`() = runTest {
        val none = BridgeClient(emptyList(), "test-token")

        val result = none.readDoor(DOOR)

        assertTrue(result is BridgeResult.Unreachable)
    }
}

/**
 * The credentials must be read per request, not captured once.
 *
 * A Control outlives the screen that built it, so a client that
 * copied its token at construction kept presenting whatever was current at
 * first launch. After enrolling, that is a token the bridge has never seen.
 * The symptom was a 401 against a token that worked perfectly from curl,
 * and recreating the activity could not fix it.
 */
class BridgeClientCredentialsTest {

    /** Any id: these tests are about the credential, not the door. */
    private val DOOR = "garage"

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
        client.readDoor(DOOR)
        assertEquals("Bearer before-enrolment", server.takeRequest().getHeader("Authorization"))

        token = "after-enrolment"

        server.enqueue(MockResponse().setResponseCode(200).setBody(CLOSED_DOOR))
        client.readDoor(DOOR)
        assertEquals("Bearer after-enrolment", server.takeRequest().getHeader("Authorization"))
    }

    @Test
    fun `an address added after construction is tried`() = runTest {
        var addresses = emptyList<String>()
        val client = BridgeClient(addresses = { addresses }, token = { "t" })

        assertTrue(
            "no addresses should be unreachable, not a crash",
            client.readDoor(DOOR) is BridgeResult.Unreachable
        )

        addresses = listOf(server.url("/").toString())
        server.enqueue(MockResponse().setResponseCode(200).setBody(CLOSED_DOOR))

        assertTrue(client.readDoor(DOOR) is BridgeResult.Ok)
    }

    private companion object {
        const val CLOSED_DOOR = """{"position":"closed","moving":false,"nextAction":"open",
            "direction":"down","online":true,"sensorClosed":true,"label":"Closed",
            "actionLabel":"Open","canPress":true,"closeFailed":false,
            "secondsInPosition":1.0,"travelSeconds":15.0}"""
    }
}
