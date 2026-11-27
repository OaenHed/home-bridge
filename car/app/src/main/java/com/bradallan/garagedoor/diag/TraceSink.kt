package com.bradallan.garagedoor.diag

/**
 * Somewhere trace lines go.
 *
 * [Trace] needs nothing but this, so it does not depend on a file, a
 * Context, or Android at all - which is why the trace can be asserted in
 * an ordinary unit test. A diagnostic nobody can test is one that stops
 * recording silently, and the whole value of this one is that it is
 * trustworthy the first time something goes wrong.
 */
interface TraceSink {
    fun append(line: String)
}
