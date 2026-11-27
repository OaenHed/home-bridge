package com.bradallan.garagedoor

import com.bradallan.garagedoor.diag.Trace
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The trace is off unless the owner asks for it, and it reads the flag
 * every time rather than copying it.
 *
 * The supplier matters for the same reason BridgeClient takes its token
 * that way: this object outlives the screen that built it, so a flag
 * copied at construction would be whatever was set when the app started,
 * not what the owner just changed in Settings.
 */
class TraceTest {

    @Test
    fun `the flag is consulted per call, never cached`() {
        // It outlives the screen that built it, so a copied flag would
        // be whatever was set at launch rather than what the owner just
        // changed in Settings.
        var on = false
        var asked = 0
        val trace = Trace({ asked++; on })

        trace.note("before")
        on = true
        trace.note("after")

        assertEquals(2, asked)
        assertTrue("and the later value is the one in force", on)
    }

    @Test
    fun `a change that is not a change says nothing`() {
        var asked = 0
        val trace = Trace({ asked++; true })

        // No transition, so nothing to report - and a trace full of
        // non-events is what makes people stop reading one.
        trace.change("holding", true, true)

        assertEquals("must not even consult the flag", 0, asked)
    }

    @Test
    fun `a real change is reported with both ends of it`() {
        var asked = 0
        val trace = Trace({ asked++; true })

        trace.change("holding", false, true)

        assertEquals(1, asked)
    }
}
