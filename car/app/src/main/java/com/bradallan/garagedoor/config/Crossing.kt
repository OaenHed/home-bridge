package com.bradallan.garagedoor.config

/**
 * What just happened at the edge of a fence, if anything.
 *
 * ARRIVED is the one the product is about, and it is deliberately not
 * "is inside": a device sitting at home is inside the fence all day and
 * has not arrived once. Arriving is a crossing, which means the state
 * before it is part of the fact.
 */
enum class Crossing {
    ARRIVED,
    LEFT,
}

/**
 * Watches one fence and reports crossings.
 *
 * **The accuracy is part of the test, not a footnote to it.** A fix is
 * a circle, not a point - `Location.getAccuracy()` is a 68% radius - so
 * a device standing still at the boundary produces readings that fall
 * on both sides of it, and a naive `distance < radius` flaps between
 * arrived and left for as long as somebody stands there. Asking instead
 * that the WHOLE circle be inside before arriving, and wholly outside
 * before leaving, gives hysteresis sized by the thing causing the
 * problem rather than by a margin somebody guessed.
 *
 * The cost is honest: a fix too vague to place on either side moves
 * nothing, and a 50 m fence learns nothing at all from a fix accurate
 * to 60 m. That is the correct answer to a reading that does not know
 * where it is.
 *
 * Nothing here is told the time. A crossing is about geometry and the
 * state before it; how long to wait before believing one, and what to
 * do about it, belong to whoever is watching.
 */
class Fence(
    private val centre: Place,
    private val radiusMetres: Int
) {

    /**
     * Null until a fix has been definite about one side or the other.
     *
     * Starting as "outside" would announce an arrival to somebody who
     * had been home all along, the first time they opened the app.
     */
    var inside: Boolean? = null
        private set

    /**
     * Feed it a fix. Returns the crossing, or null for everything else -
     * which is most readings.
     */
    fun sees(where: Place, accuracyMetres: Float): Crossing? {
        val distance = centre.metresTo(where)
        val nowInside = when {
            distance + accuracyMetres <= radiusMetres -> true
            distance - accuracyMetres >= radiusMetres -> false
            // Straddling the line. Says nothing, and in particular does
            // not overwrite what was known before it.
            else -> return null
        }

        val before = inside
        inside = nowInside
        return when {
            before == null -> null      // first word on the subject, not a crossing
            before == nowInside -> null
            nowInside -> Crossing.ARRIVED
            else -> Crossing.LEFT
        }
    }

    /** For a fence whose centre or radius was edited under it. */
    fun forget() {
        inside = null
    }
}
