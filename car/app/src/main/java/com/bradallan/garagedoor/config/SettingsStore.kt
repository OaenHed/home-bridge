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
class SettingsStore(context: Context) {

    private val prefs: SharedPreferences =
        context.applicationContext.getSharedPreferences(NAME, Context.MODE_PRIVATE)

    fun text(key: String, fallback: String): String {
        val stored = prefs.getString(key, null)
        if (stored.isNullOrBlank()) {
            return fallback
        }
        return stored
    }

    fun putText(key: String, value: String) {
        prefs.edit().putString(key, value).apply()
    }

    fun flag(key: String, fallback: Boolean): Boolean {
        return prefs.getBoolean(key, fallback)
    }

    fun putFlag(key: String, value: Boolean) {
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
