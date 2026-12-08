package com.bradallan.garagedoor.config

/**
 * Preferences with no Android under them.
 *
 * SharedPreferences needs a runtime these tests deliberately do not
 * have, and the rules worth pinning have nothing to do with storage:
 * what a catalogue does with a failed refresh, whether a typed address
 * is visible to the button that depends on it.
 *
 * It keeps the real one's one subtle rule - blank means absent, so a
 * cleared value reads as its fallback - because that rule is the one
 * the tests are about.
 */
class Remembering : Preferences {

    private val values = mutableMapOf<String, Any>()

    override fun text(key: String, fallback: String): String {
        val stored = values[key] as? String
        return if (stored.isNullOrBlank()) fallback else stored
    }

    override fun putText(key: String, value: String) {
        values[key] = value
    }

    override fun flag(key: String, fallback: Boolean): Boolean {
        return values[key] as? Boolean ?: fallback
    }

    override fun putFlag(key: String, value: Boolean) {
        values[key] = value
    }

    override fun clear() {
        values.clear()
    }

    /** Puts something in that is not JSON, the way a bad write would. */
    fun corrupt(key: String) {
        values[key] = "{not json at all"
    }

    val keys: Set<String>
        get() = values.keys
}
