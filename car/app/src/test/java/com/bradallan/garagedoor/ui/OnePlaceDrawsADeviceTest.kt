package com.bradallan.garagedoor.ui

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * A device is drawn in one place, and this is what says so.
 *
 * WHY IT EXISTS. The mark showing which device greets you on arrival
 * was first drawn by the tile. The tile was correct and the settings
 * screen was not - one fact about a device with two places answering
 * it, and only one of them told. The fix was to put the mark on the
 * device and route every drawing through DeviceGlyph; the fix was then
 * applied to the tile and missed in settings, and the same fault came
 * straight back wearing the same clothes.
 *
 * Prose does not enforce itself. Configurable.glyph has carried the
 * rule in its own doc comment from the beginning - *"lives on the
 * configuration rather than on the device so that the settings screen
 * and the tile cannot end up showing different icons for the same
 * thing"* - and it was read, quoted, and then contradicted one field
 * over. So the checkable part becomes a test.
 *
 * It reads source, which is unusual here but not unprecedented: the
 * bridge's route contract test reads BridgeRoutes.kt for exactly this
 * reason - some constraints live between files and cannot be asserted
 * from inside one.
 */
class OnePlaceDrawsADeviceTest {

    /**
     * Where the screens live. Relative to the module, which is where
     * Gradle runs a unit test from.
     */
    private val ui = File("src/main/java/com/bradallan/garagedoor/ui")

    /** The one file entitled to turn a device into pixels. */
    private val painter = "DeviceGlyph.kt"

    private fun sources(): List<File> {
        assertTrue(
            "the ui package moved - this test is pointed at ${ui.absolutePath}",
            ui.isDirectory
        )
        return ui.listFiles { file -> file.extension == "kt" }!!.toList()
    }

    @Test
    fun `nothing but DeviceGlyph draws a device's glyph`() {
        val offenders = sources()
            .filter { it.name != painter }
            .flatMap { file ->
                file.readLines()
                    .withIndex()
                    .filter { (_, line) -> line.contains("painterResource(") }
                    .filter { (_, line) -> line.contains(".glyph") }
                    .map { (index, line) -> "${file.name}:${index + 1}  ${line.trim()}" }
            }

        assertEquals(
            "a device must be drawn through DeviceGlyph, or whatever it is " +
                "wearing is decided twice - see the class note",
            emptyList<String>(),
            offenders
        )
    }

    @Test
    fun `the one place that draws a device also draws its badge`() {
        // Otherwise the rule above is satisfied by a painter that
        // quietly ignores half of what a device said about itself.
        val text = File(ui, painter).readText()

        assertTrue("DeviceGlyph must draw the glyph", text.contains("painterResource(glyph)"))
        assertTrue("and the badge with it", text.contains("painterResource(badge)"))
    }
}
