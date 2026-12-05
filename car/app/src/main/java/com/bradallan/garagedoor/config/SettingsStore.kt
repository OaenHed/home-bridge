package com.bradallan.garagedoor.config

import android.content.Context
import android.content.SharedPreferences

/**
 * Where configuration actually lives.
 *
 * App-private SharedPreferences. Nothing here ships in the APK, which is the
 * point: the bridge address and the token are the owner's, entered on their
 * device, and must not be baked into anything that reaches a store listing.
 * BuildConfig still supplies DEFAULTS for a developer build; a published
 * build ships them empty and the app asks on first run.
 *
 * Private storage is not encryption. Anyone with a rooted device or a
 * backup extraction can read it. That is an accepted trade for a token that
 * opens one garage door on one home network - but it is the reason the
 * bridge token is worth rotating, not a secret worth reusing anywhere else.
 */
/**
 * Somewhere values are kept under a key. Four calls, and no more.
 *
 * It exists so the configuration can be exercised without an Android
 * runtime. SharedPreferences needs one; the rules worth testing do not -
 * what a catalogue does with a failed refresh (nothing, on purpose), or
 * whether a typed address is visible to the button that depends on it.
 *
 * Widened from strings alone when the settings themselves started
 * taking it: a toggle is as much a stored value as an address, and an
 * interface that stopped short of flags would have forced half the
 * configuration to keep depending on Android for no reason.
 */
interface Preferences {
    fun text(key: String, fallback: String): String
    fun putText(key: String, value: String)
    fun flag(key: String, fallback: Boolean): Boolean
    fun putFlag(key: String, value: Boolean)
}

class SettingsStore(context: Context) : Preferences {

    private val prefs: SharedPreferences =
        context.applicationContext.getSharedPreferences(NAME, Context.MODE_PRIVATE)

    override fun text(key: String, fallback: String): String {
        val stored = prefs.getString(key, null)
        if (stored.isNullOrBlank()) {
            return fallback
        }
        return stored
    }

    override fun putText(key: String, value: String) {
        prefs.edit().putString(key, value).apply()
    }

    override fun flag(key: String, fallback: Boolean): Boolean {
        return prefs.getBoolean(key, fallback)
    }

    override fun putFlag(key: String, value: Boolean) {
        prefs.edit().putBoolean(key, value).apply()
    }

    /** True once the owner has told us where the bridge is. */
    fun isConfigured(baseUrlKey: String): Boolean {
        return text(baseUrlKey, "").isNotBlank()
    }

    private companion object {
        const val NAME = "home-settings"
    }
}
