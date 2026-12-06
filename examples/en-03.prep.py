"""en-03 materials prepared in code. Keys in plan.json "layout" are in these images' pixels."""
import pathlib
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
M = pathlib.Path(__file__).parent / "materials"

ROOM_CROP = (180, 110, 3635, 2985)          # files_0 inside its black print border (3840 x 3103 -> 3455 x 2875)


def room():
    """the file room without the print border; toning (autocontrast + kit.tone) stays in scene.py, on the placed field."""
    return Image.open(M / "files_0.jpg").convert("RGB").crop(ROOM_CROP)


def images():
    return {"files_room": room()}
