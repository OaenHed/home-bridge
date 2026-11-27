package com.bradallan.garagedoor.widget

import com.bradallan.garagedoor.press.Appearance

/**
 * One control, as a launcher tile needs it.
 *
 * Every field comes straight from somewhere that already owned it - the
 * name and glyph from the device's configuration, the look from whatever
 * [com.bradallan.garagedoor.press.Press] last drew. Nothing here is
 * computed, so this cannot become a second opinion about what a door is
 * doing; it is a shape to hand a renderer, not a decision.
 *
 * It exists because a widget has no StateFlow to watch. A
 * [com.bradallan.garagedoor.press.Control] carries exactly these three
 * things plus the ability to be observed, and the observing is the part
 * RemoteViews cannot do.
 */
class WidgetSlot(
    val name: String,
    @androidx.annotation.DrawableRes val glyph: Int,
    val look: Appearance
)
