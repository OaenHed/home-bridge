package com.bradallan.garagedoor.diag

import android.content.Context
import android.util.Log
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Where the client's own trace is kept so it can be read on the car.
 *
 * A file rather than memory, for two reasons that both come from the
 * Polestar rather than from tidiness. Settings is a separate activity, so
 * anything held in the screen that recorded it is invisible to the screen
 * that would show it. And the interesting events are the ones just before
 * something went wrong, which is often just before a process died.
 *
 * logcat is the usual answer to all of this and it is not available here:
 * the car gets the app from Play and there is no shell on it. A trace you
 * can only read with a cable is a trace for the emulator, which is the one
 * place the behaviour is never in doubt.
 *
 * Bounded hard. This sits in a car for years and nothing prunes it but
 * this class.
 */
class TraceLog(context: Context) : TraceSink {

    private val file = File(context.filesDir, "trace.log")

    /**
     * Append one line, stamped.
     *
     * Failures are swallowed deliberately. A diagnostic that can break
     * the thing it is diagnosing is worse than no diagnostic, and a full
     * disk must not stop the garage door opening.
     */
    override fun append(line: String) {
        try {
            file.appendText(stamp() + "  " + line + "\n")
            if (file.length() > MAX_BYTES) {
                trim()
            }
        } catch (error: Exception) {
            Log.w(TAG, "could not write trace", error)
        }
    }

    /** Newest first, because the question is always "what just happened". */
    fun recent(limit: Int = MAX_LINES): List<String> {
        return try {
            if (!file.exists()) {
                emptyList()
            } else {
                file.readLines().takeLast(limit).asReversed()
            }
        } catch (error: Exception) {
            listOf("trace unreadable: ${error.message}")
        }
    }

    fun clear() {
        try {
            file.delete()
        } catch (error: Exception) {
            Log.w(TAG, "could not clear trace", error)
        }
    }

    val isEmpty: Boolean
        get() = !file.exists() || file.length() == 0L

    private fun trim() {
        val kept = file.readLines().takeLast(MAX_LINES)
        file.writeText(kept.joinToString("\n", postfix = "\n"))
    }

    /**
     * Wall clock, not elapsed time. Whoever reads this is comparing it
     * against the bridge's journal, and the only thing the two share is
     * the time of day.
     */
    private fun stamp(): String {
        return SimpleDateFormat("HH:mm:ss.SSS", Locale.US).format(Date())
    }

    private companion object {
        const val TAG = "HomeTrace"

        /** Enough to cover a press and everything it set off. */
        const val MAX_LINES = 300

        /** Checked on write so the file cannot grow between trims. */
        const val MAX_BYTES = 64L * 1024L
    }
}
