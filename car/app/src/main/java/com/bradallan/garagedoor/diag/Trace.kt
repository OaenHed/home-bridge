package com.bradallan.garagedoor.diag

import android.util.Log

/**
 * A record of what this app did to itself.
 *
 * ALWAYS COLLECTED. It was briefly opt-in, on the assumption it cost
 * something; it does not - three hundred lines capped at 64 KB, trimmed
 * on write, a handful of appends per press. About a fiftieth of one
 * photo. The only thing opt-in bought was that the first occurrence of
 * anything new went unrecorded, which is precisely the occurrence worth
 * having.
 *
 * The bridge logs every transition it makes, so any question about the
 * DOOR is answerable in seconds. The client logged none, so every
 * question about the TILE - did the pause re-trigger at the end, did the
 * interruption ever clear - became code-reading and argument. Twice in
 * one evening that produced a confident wrong answer before anybody
 * looked at evidence.
 *
 * [toLogcat] is what the setting controls, and it is a function rather
 * than a value for the same reason BridgeClient takes its token that
 * way: this outlives the screen that built it, so a flag copied at
 * construction would be the one set when the app started rather than the
 * one the owner just changed.
 */
class Trace(
    private val toLogcat: () -> Boolean,
    /**
     * Where the lines are kept so the car can show them. An interface
     * rather than the file itself, so this class knows nothing about
     * Android and a test can read back what was recorded. Null where
     * nothing needs keeping; logcat still gets them.
     */
    private val log: TraceSink? = null
) {

    fun note(message: String) {
        // Collected regardless. Only the echo to logcat is a choice, and
        // only because logcat is a developer's window that does not
        // exist on a Polestar anyway.
        log?.append(message)
        if (toLogcat()) {
            Log.d(TAG, message)
        }
    }

    /**
     * A state change worth seeing: what it was, what it became.
     *
     * Transitions rather than values, because the questions that have
     * actually come up are all of the form "did this happen twice" or
     * "did this ever clear" - which a stream of current values answers
     * badly and a list of changes answers immediately.
     */
    fun change(what: String, from: Any?, to: Any?) {
        if (from == to) {
            return
        }
        note("$what: $from -> $to")
    }

    private companion object {
        /** One tag, so `adb logcat -s HomeTrace` is the whole story. */
        const val TAG = "HomeTrace"
    }
}
