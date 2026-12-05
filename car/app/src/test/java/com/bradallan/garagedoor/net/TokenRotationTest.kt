package com.bradallan.garagedoor.net

import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/**
 * Trading a token for a fresh one, and learning the public address with it.
 *
 * The failure cases matter more than the happy one here: this call
 * REPLACES a working credential, so any reply we cannot fully believe must
 * leave the old token in place rather than half-adopt a new one.
 */
class TokenRotationTest {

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

    private fun rotation(): TokenRotation =
        TokenRotation(server.url("/").toString().trimEnd('/'))

    private fun reply(code: Int, body: String) {
        server.enqueue(MockResponse().setResponseCode(code).setBody(body))
    }

    @Test
    fun `a fresh token and address come back together`() = runTest {
        reply(
            200,
            """
            {"id":"d2","label":"Polestar 4","token":"the-new-token",
             "addresses":{"lan":"http://192.168.1.126:8420",
                          "external":"http://99.250.1.7:45678"}}
            """.trimIndent()
        )

        val outcome = rotation().rotate("the-old-token")

        val rotated = outcome as RotationResult.Rotated
        assertEquals("the-new-token", rotated.token)
        assertEquals("http://99.250.1.7:45678", rotated.publicAddress)
    }

    @Test
    fun `the old token is what authenticates the call`() = runTest {
        reply(200, """{"token":"the-new-token"}""")

        rotation().rotate("the-old-token")

        val sent = server.takeRequest()
        assertEquals("Bearer the-old-token", sent.getHeader("Authorization"))
        assertEquals("POST", sent.method)
        assertEquals("/api/clients/rotate", sent.path)
    }

    @Test
    fun `no public address offered means nothing to store`() = runTest {
        // The bridge has no forward configured, or could not confirm its
        // address. The token still rotates.
        reply(
            200,
            """{"token":"the-new-token","addresses":{"lan":"http://192.168.1.126:8420"}}"""
        )

        val rotated = rotation().rotate("the-old-token") as RotationResult.Rotated

        assertEquals("the-new-token", rotated.token)
        assertNull(rotated.publicAddress)
    }

    @Test
    fun `a reply with no token is refused rather than adopted`() = runTest {
        // Adopting this would throw away a working credential for nothing.
        reply(200, """{"addresses":{"external":"http://99.250.1.7:45678"}}""")

        val outcome = rotation().rotate("the-old-token")

        assertTrue(outcome is RotationResult.Refused)
    }

    @Test
    fun `an unreadable reply keeps the old token`() = runTest {
        reply(200, "not json at all")

        val outcome = rotation().rotate("the-old-token")

        assertTrue(outcome is RotationResult.Refused)
    }

    @Test
    fun `a rejected token is reported as refused not unreachable`() = runTest {
        // The difference matters: unreachable invites a retry, refused
        // means this device needs enrolling again.
        reply(401, """{"detail":"bad or missing bearer token"}""")

        val outcome = rotation().rotate("a-dead-token")

        assertTrue(outcome is RotationResult.Refused)
    }

    @Test
    fun `being away is refused with an honest reason`() = runTest {
        reply(403, """{"detail":"only possible from the house network"}""")

        val outcome = rotation().rotate("the-old-token")

        val refused = outcome as RotationResult.Refused
        assertTrue(refused.reason.contains("home network"))
    }

    @Test
    fun `an older bridge without the endpoint is refused clearly`() = runTest {
        reply(404, "")

        val outcome = rotation().rotate("the-old-token")

        val refused = outcome as RotationResult.Refused
        assertTrue(refused.reason.contains("too old"))
    }

    @Test
    fun `an unenrolled device does not call the bridge at all`() = runTest {
        val outcome = rotation().rotate("")

        assertTrue(outcome is RotationResult.Refused)
        assertEquals("nothing should have been sent", 0, server.requestCount)
    }

    @Test
    fun `an unreachable bridge is distinguishable from a refusal`() = runTest {
        server.shutdown()

        val outcome = rotation().rotate("the-old-token")

        assertTrue(outcome is RotationResult.Unreachable)
    }
}
