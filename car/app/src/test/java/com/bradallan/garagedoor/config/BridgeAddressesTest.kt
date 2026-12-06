package com.bradallan.garagedoor.config

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * More than one way home.
 *
 * A house can have more than one network - an ISP router and a mesh, a
 * guest SSID, a subnet that only reaches upstairs - and the bridge
 * answers on a different address from each. Whichever the phone joins,
 * one of them should work, and finding the bridge on one network must
 * not forget the address that works on another.
 */
class BridgeAddressesTest {

    private fun addresses(store: Preferences = Remembering()) =
        BridgeAddresses(store) { name -> "section.$name" }

    @Test
    fun `a found bridge is added, not substituted`() {
        val book = addresses()
        book.lanSetting.set("http://192.168.1.10:8420")

        book.alsoKnow("http://10.0.0.10:8420")

        assertEquals(
            listOf("http://10.0.0.10:8420", "http://192.168.1.10:8420"),
            BridgeClientSplit(book.lan)
        )
    }

    @Test
    fun `the newest is tried first`() {
        // It is the one on the network this device is on NOW, so it is
        // the one most likely to answer.
        val book = addresses()
        book.lanSetting.set("http://192.168.1.10:8420")

        book.alsoKnow("http://10.0.0.10:8420")

        assertTrue(book.ordered().first() == "http://10.0.0.10:8420")
    }

    @Test
    fun `the same address twice stays once`() {
        val book = addresses()
        book.lanSetting.set("http://192.168.1.10:8420")

        book.alsoKnow("http://192.168.1.10:8420")
        book.alsoKnow("http://192.168.1.10:8420/")

        assertEquals(listOf("http://192.168.1.10:8420"), BridgeClientSplit(book.lan))
    }

    @Test
    fun `nothing is not an address`() {
        val book = addresses()
        book.lanSetting.set("http://192.168.1.10:8420")

        book.alsoKnow("   ")

        assertEquals(listOf("http://192.168.1.10:8420"), BridgeClientSplit(book.lan))
    }

    @Test
    fun `every known way home is offered to the client`() {
        val book = addresses()
        book.lanSetting.set("http://192.168.1.10:8420")
        book.alsoKnow("http://10.0.0.10:8420")
        book.publicSetting.set("http://198.51.100.7:45678")

        // LAN first, both of them, then the way in from away.
        assertEquals(
            listOf(
                "http://10.0.0.10:8420",
                "http://192.168.1.10:8420",
                "http://198.51.100.7:45678"
            ),
            book.ordered()
        )
    }
}

/** The client's own splitting rule, so the test cannot drift from it. */
private fun BridgeClientSplit(value: String): List<String> =
    com.bradallan.garagedoor.net.BridgeClient.splitAddresses(value)
