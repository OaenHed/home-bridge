package com.bradallan.garagedoor.config

import kotlin.math.asin
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * A spot on the earth, and the distance to another one.
 *
 * Stored as it is captured - a coordinate the owner produced by standing
 * somewhere and pressing a button. Never typed: an address needs a
 * geocoder, a postcode is a district rather than a point, and both are
 * things somebody can get wrong in a way that is invisible until the
 * fence does not fire.
 *
 * The distance is computed here rather than through
 * `Location.distanceBetween`, which is an Android static and therefore
 * absent from a unit test - the one place this arithmetic can actually
 * be checked. Haversine is good to well under a metre at the scale a
 * garage sits in, and the error that matters is in the fix, not here.
 */
data class Place(val latitude: Double, val longitude: Double) {

    /** Metres to [other], as the crow flies. */
    fun metresTo(other: Place): Double {
        val dLat = Math.toRadians(other.latitude - latitude)
        val dLon = Math.toRadians(other.longitude - longitude)
        val a = sin(dLat / 2) * sin(dLat / 2) +
            cos(Math.toRadians(latitude)) * cos(Math.toRadians(other.latitude)) *
            sin(dLon / 2) * sin(dLon / 2)
        return 2 * EARTH_METRES * asin(min(1.0, sqrt(a)))
    }

    /**
     * How it is kept: one string under one key.
     *
     * Two keys for one fact is two things that can be half-written, and
     * a latitude without its longitude is worse than nothing.
     */
    fun stored(): String = "$latitude,$longitude"

    companion object {
        private const val EARTH_METRES = 6_371_008.8

        /** Null for anything that is not a pair of numbers. */
        fun from(stored: String): Place? {
            val parts = stored.split(",")
            if (parts.size != 2) {
                return null
            }
            val latitude = parts[0].trim().toDoubleOrNull() ?: return null
            val longitude = parts[1].trim().toDoubleOrNull() ?: return null
            if (latitude !in -90.0..90.0 || longitude !in -180.0..180.0) {
                return null
            }
            return Place(latitude, longitude)
        }
    }
}
