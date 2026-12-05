"""Draw the Play Store graphics from the same geometry the app uses.

Run from the repository root:  python store/make-graphics.py

The icon is NOT a second drawing of the app's icon - it is the same two
paths out of `ic_launcher_foreground.xml`, scaled. A hand-redrawn store
icon is how an app ends up with a listing that does not quite match the
thing on the phone, and nobody notices until both are in front of them.

What Play wants, and what this produces:

  icon-512.png             512x512, opaque. Shown everywhere.
  feature-1024x500.png     1024x500. Shown at the top of the listing.

Screenshots are NOT generated here. They are taken from a running
emulator by `store/take-screenshots.sh`, because a mocked-up screenshot
of a screen nobody has run is a promise rather than a picture.
"""

from PIL import Image, ImageDraw, ImageFont

# Straight out of the app's own resources.
BADGE_YELLOW = (250, 239, 69)
PAGE = (12, 14, 16)
TEXT = (238, 238, 240)
DIM = (138, 138, 140)

# ic_launcher_foreground.xml, in its 108-unit viewport.
ROOF = [(54, 30), (26, 52), (30, 58), (54, 39), (78, 58), (82, 52)]
BODY = [(36, 56), (54, 42), (72, 56), (72, 78), (60, 78),
        (60, 63), (48, 63), (48, 78), (36, 78)]


def house(draw, centre, scale, colour=(0, 0, 0)):
    """The app's house, centred on [centre] at [scale] units per viewport unit."""
    def at(points):
        return [((x - 54) * scale + centre[0], (y - 54) * scale + centre[1])
                for x, y in points]

    draw.polygon(at(ROOF), fill=colour)
    draw.polygon(at(BODY), fill=colour)


def rounded(size, radius, colour):
    image = Image.new("RGB", size, PAGE)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([(0, 0), (size[0] - 1, size[1] - 1)],
                           radius=radius, fill=colour)
    return image


def icon():
    """512x512, full bleed. Play masks the corners itself; a PNG with its
    own rounding ends up rounded twice."""
    image = Image.new("RGB", (512, 512), BADGE_YELLOW)
    house(ImageDraw.Draw(image), (256, 256), 6.4)
    image.save("store/icon-512.png")
    print("store/icon-512.png")


def font(size):
    for name in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def feature():
    """1024x500. Text kept well inside the middle, because this gets
    cropped on surfaces nobody can predict."""
    image = Image.new("RGB", (1024, 500), PAGE)
    draw = ImageDraw.Draw(image)

    badge = rounded((180, 180), 16, BADGE_YELLOW)
    house(ImageDraw.Draw(badge), (90, 90), 2.3)
    image.paste(badge, (150, 160))

    draw.text((380, 196), "Home bridge", font=font(66), fill=TEXT)
    draw.text((384, 286), "Your garage door, from the car",
              font=font(30), fill=DIM)
    image.save("store/feature-1024x500.png")
    print("store/feature-1024x500.png")


icon()
feature()
