package com.bradallan.garagedoor.press

/**
 * Something a device is wired to, out in the world.
 *
 * Today there is one: a Raspberry Pi with a garage door on the end of
 * it. It is not special, and nothing here is shaped like it. A Nest, a
 * lock's own hub, a camera's cloud API are the same kind of thing, and
 * the Pi becomes one controller among several rather than the thing the
 * app is built around.
 *
 * **Deliberately almost empty.** The temptation is a universal interface
 * with act() and read() on it, and that interface is always secretly
 * shaped like whichever device was written first - which here would mean
 * every future controller pretending to be a garage door. What is
 * genuinely common between a door, a lock and a doorbell is only this:
 * you can name it, and a call to it can end three ways (see [Reply]).
 *
 * The verbs belong to each family. A garage controller offers a pulse
 * and a reading; a camera offers a stream; neither has any business
 * appearing in the other's vocabulary. Routines are written against the
 * family they are for, and against [Reply] for the parts that are the
 * same everywhere.
 *
 * If this interface ever grows a method that only one family uses, that
 * is the signal it has started being shaped like that family.
 */
interface IoTController {

    /**
     * What to call it when something has to be said about it.
     *
     * For people, not for addressing - "the garage bridge", not a host
     * name. A message reading "can't reach 192.168.1.126" tells a
     * driver nothing they can act on, and publishes the layout of a home
     * network onto a screen in a car park.
     */
    val name: String
}
