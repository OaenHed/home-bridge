package com.bradallan.garagedoor.press

/**
 * How long anything said on the status line stands.
 *
 * One figure, read by two things that must agree: the surface fades a
 * remark after it, and a routine that has just failed stays unpressable
 * for it. If those were separate numbers the button would come back
 * before the explanation had gone, or stay dead after it - and this
 * project has already paid twice for two numbers describing one
 * interaction.
 *
 * The pairing is the point. A grey control that can be hammered gets
 * hammered, because a press that does nothing looks like a press that
 * was missed. Holding it for exactly as long as the reason is on screen
 * means the only moment you can retry is a moment after you were told
 * why it failed.
 *
 * Nothing on the line is permanent, deliberately. There is one line and
 * there will be nine devices; a standing condition lives in the glyph's
 * colour, where every device can hold its own at once.
 */
const val REMARK_MILLIS = 6_000L
