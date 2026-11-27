package com.bradallan.garagedoor

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * This app offers exactly ONE way in, and it does not act on being started.
 *
 * It exists because of a real incident. The package briefly had a second
 * launcher activity that pulsed the door on start. `adb shell monkey`
 * picks a launcher entry AT RANDOM, hit that one, and opened the owner's
 * real garage door while nobody was there.
 *
 * The standing instruction that came out of it - never operate the door,
 * never use monkey - is a rule about how a person or an agent behaves,
 * and prose does not enforce itself. This is the half that can be
 * checked: if a second entry point ever appears, the build fails here
 * rather than in somebody's driveway.
 *
 * If you are adding an activity deliberately, do not give it LAUNCHER.
 * If you genuinely need a second launcher entry, that is a decision to
 * take with the owner, and it must not pulse anything on start.
 */
class OneLauncherEntryTest {

    private fun manifest(): String {
        // Read from source rather than the merged manifest: this is
        // about what the project declares, and it should fail the
        // moment it is written rather than after a build step.
        val file = File("src/main/AndroidManifest.xml")
        val fallback = File("app/src/main/AndroidManifest.xml")
        return (if (file.exists()) file else fallback).readText()
    }

    @Test
    fun `exactly one activity is offered on the launcher`() {
        val launchers = Regex("android\\.intent\\.category\\.LAUNCHER")
            .findAll(manifest())
            .count()

        assertEquals(
            "A second launcher entry is how the real garage door got " +
                "opened by a random tap: monkey chooses among them. If " +
                "this is deliberate, talk to the owner first.",
            1,
            launchers
        )
    }

    @Test
    fun `nothing is exported that could be started blind`() {
        // A widget provider is exported by necessity - the launcher has
        // to be able to reach it - but it answers a PendingIntent the
        // widget itself issued. Anything else exported and startable is
        // a second way to make the door move without the app's screen.
        val exported = Regex("""<activity[^>]*android:exported="true"""")
            .findAll(manifest())
            .count()

        assertEquals(
            "Only MainActivity may be exported. An exported activity " +
                "can be started by anything on the device.",
            1,
            exported
        )
    }
}
