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
 * The bridge hands over its public address along with a token, so that
 * nobody ever types one.
 *
 * The cases that matter are all about ABSENCE: a bridge too old to report
 * addresses, one with no forward configured, and one that could not confirm
 * its own address just then all look the same to the client, and all mean
 * "nothing new to store" rather than "forget what you had".
 */
class EnrolmentAddressTest {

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

    private fun enrolment(): DeviceEnrolment =
        DeviceEnrolment(server.url("/").toString().trimEnd('/'))

    private fun reply(body: String) {
        server.enqueue(MockResponse().setResponseCode(201).setBody(body))
    }

    @Test
    fun `adopts the public address the bridge reports`() = runTest {
        reply(
            """
            {"id":"d1","label":"Polestar 4","token":"a-real-token",
             "addresses":{"lan":"http://192.168.1.126:8420",
                          "external":"http://198.51.100.7:45678"}}
            """.trimIndent()
        )

        val outcome = enrolment().enrol("Polestar 4")

        val enrolled = outcome as EnrolmentResult.Enrolled
        assertEquals("http://198.51.100.7:45678", enrolled.publicAddress)
    }

    @Test
    fun `an older bridge that reports no addresses still enrols`() = runTest {
        // The field did not exist before today. A client that refused to
        // enrol against a bridge without it would strand every install
        // whose Pi had not been updated yet.
        reply("""{"id":"d1","label":"Pixel 7","token":"a-real-token"}""")

        val outcome = enrolment().enrol("Pixel 7")

        val enrolled = outcome as EnrolmentResult.Enrolled
        assertEquals("a-real-token", enrolled.token)
        assertNull(enrolled.publicAddress)
    }

    @Test
    fun `no external route reported means nothing to adopt`() = runTest {
        // A bridge with no port forward configured, or one that could not
        // confirm its address. It sends the LAN entry only.
        reply(
            """
            {"id":"d1","label":"Pixel 7","token":"a-real-token",
             "addresses":{"lan":"http://192.168.1.126:8420"}}
            """.trimIndent()
        )

        val outcome = enrolment().enrol("Pixel 7")

        assertNull((outcome as EnrolmentResult.Enrolled).publicAddress)
    }

    @Test
    fun `a blank external address counts as none`() = runTest {
        reply(
            """
            {"id":"d1","label":"Pixel 7","token":"a-real-token",
             "addresses":{"lan":"http://192.168.1.126:8420","external":"  "}}
            """.trimIndent()
        )

        val outcome = enrolment().enrol("Pixel 7")

        assertNull((outcome as EnrolmentResult.Enrolled).publicAddress)
    }

    @Test
    fun `the lan address the bridge reports is ignored`() = runTest {
        // It can only repeat the address our own request arrived over, and
        // adopting it would let a hairpinned enrolment overwrite a good
        // LAN address with a public one. Enrolled carries no lan field at
        // all, which is the structural way to make that impossible.
        reply(
            """
            {"id":"d1","label":"Pixel 7","token":"a-real-token",
             "addresses":{"lan":"http://198.51.100.7:45678"}}
            """.trimIndent()
        )

        val outcome = enrolment().enrol("Pixel 7")

        val fields = EnrolmentResult.Enrolled::class.java.declaredFields.map { it.name }
        assertTrue(
            "Enrolled must not carry a lan address: $fields",
            fields.none { it.contains("lan", ignoreCase = true) }
        )
        assertNull((outcome as EnrolmentResult.Enrolled).publicAddress)
    }

    @Test
    fun `an unreadable reply is refused rather than half-adopted`() = runTest {
        reply("""{"addresses":{"external":"http://198.51.100.7:45678"}}""")

        val outcome = enrolment().enrol("Pixel 7")

        // No token means no enrolment, whatever else came back - a client
        // holding an address but no credential is worse than one holding
        // neither, because it looks configured.
        assertTrue(outcome is EnrolmentResult.Refused)
    }
}
