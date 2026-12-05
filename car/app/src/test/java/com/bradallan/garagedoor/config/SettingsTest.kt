package com.bradallan.garagedoor.config

import androidx.compose.runtime.snapshots.Snapshot
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * What something ELSE reading a setting sees.
 *
 * These exist because of a specific afternoon. The Enrol button is drawn
 * disabled until there is an address to enrol against; somebody typed a
 * perfectly good address and the button stayed grey, because the value
 * lived in the editor's own `remember` and was merely written through to
 * the store. The button's Row had composed once, while the box was
 * empty, and nothing it read had changed as far as Compose was
 * concerned.
 *
 * The bug is invisible to a test that only asks "what does the setting
 * say now" - the answer was right the whole time. What was wrong is that
 * reading it told the reader nothing. So that is what is asserted here:
 * a read has to REGISTER, which is what makes a screen redraw.
 */
class SettingsTest {

    /** Everything a snapshot observer saw being read. */
    private fun statesReadBy(block: () -> Unit): Int {
        var reads = 0
        Snapshot.observe(readObserver = { reads++ }, block = block)
        return reads
    }

    @Test
    fun `reading a text setting subscribes the reader`() {
        val setting = TextSetting("section.address", 0, Remembering())

        assertTrue(
            "reading a setting must register a snapshot read, or nothing " +
                "that depends on it will ever redraw",
            statesReadBy { setting.value } > 0
        )
    }

    @Test
    fun `reading a toggle subscribes the reader`() {
        val setting = ToggleSetting("device.enabled", 0, Remembering(), fallback = false)

        assertTrue(statesReadBy { setting.value } > 0)
    }

    @Test
    fun `a typed address reaches the thing that gates enrolment`() {
        // The actual regression, in the terms the screen uses: Enrol is
        // enabled on isConfigured, which hangs off the LAN address.
        val section = SectionConfig(Remembering(), defaultTitle = "Home", heading = "General")

        section.addresses.lanSetting.set("http://192.168.0.5:8420")

        assertEquals("http://192.168.0.5:8420", section.addresses.lan)
        assertTrue(section.isConfigured)
        assertTrue(
            "the button's condition has to see the box it depends on",
            statesReadBy { section.isConfigured } > 0
        )
        // There is deliberately no "before" assertion here. A DEBUG
        // build carries the developer's own address in BuildConfig, so
        // isConfigured starts true on this machine and false on a
        // release build - testing that would be testing
        // bridge.properties.
    }

    @Test
    fun `an address nobody has entered is not an address`() {
        // The release case, where BuildConfig supplies nothing.
        val setting = TextSetting("section.address", 0, Remembering(), fallback = "")

        assertTrue(setting.value.isBlank())

        setting.set("http://192.168.0.5:8420")

        assertTrue(setting.value.isNotBlank())
    }

    @Test
    fun `a value is live the moment it is set`() {
        val setting = TextSetting("section.title", 0, Remembering(), fallback = "Home")

        setting.set("Cottage")

        assertEquals("Cottage", setting.value)
    }

    @Test
    fun `clearing a box means absent, not empty`() {
        // Blank has always meant "nothing stored" - see SettingsStore.
        // Now that the value is live, a cleared box shows what it falls
        // back to straight away rather than waiting for a redraw. A
        // device name cleared to nothing IS the bridge's name.
        val setting = TextSetting("device.name", 0, Remembering(), fallback = "Right bay")

        setting.set("Side door")
        assertEquals("Side door", setting.value)

        setting.set("")
        assertEquals("Right bay", setting.value)
    }
}
