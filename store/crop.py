"""Trim a screenshot to something Play will accept.

    python store/crop.py <source> <target> <top>

Play refuses a screenshot taller than 2:1, and a phone is 1:2.22, so
every raw capture needs trimming whatever else is done to it. [top] is
where the frame starts - the status bar by default, and lower where
something on the page should not be in the picture.
"""

import sys

from PIL import Image

source, target, top = sys.argv[1], sys.argv[2], int(sys.argv[3])
shot = Image.open(source)
width, height = shot.size
bottom = min(height, top + width * 2)
shot.crop((0, top, width, bottom)).save(target)
print(target, Image.open(target).size)
