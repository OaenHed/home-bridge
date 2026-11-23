package com.bradallan.garagedoor.config

import androidx.annotation.DrawableRes

/**
 * Anything with settings of its own.
 *
 * The settings screen walks a list of these and asks each for its heading
 * and its fields. It never asks what kind of thing it is holding, so a door
 * lock that wants a PIN length and a camera that wants a stream URL both
 * arrive without the screen being touched.
 */
interface Configurable {

    /** Stable key. Namespaces this thing's settings; never displayed. */
    val id: String

    /** The heading this group is shown under, as the owner has named it. */
    val heading: String

    /**
     * The glyph shown beside that heading.
     *
     * Lives on the configuration rather than on the device so that the
     * settings screen and the tile cannot end up showing different icons
     * for the same thing - the device is handed this one when it is built.
     */
    @get:DrawableRes
    val glyph: Int

    /** The fields to edit, in display order. */
    fun settings(): List<Setting>
}

/**
 * The part every configurable shares: a store, an id, and the rule that
 * its settings are namespaced by that id.
 *
 * Subclasses build fields through [key] rather than writing literals, so
 * two devices of the same kind cannot quietly write over each other.
 */
abstract class ConfigurableBase(
    override val id: String,
    protected val store: SettingsStore
) : Configurable {

    protected fun key(field: String): String {
        return "$id.$field"
    }
}
