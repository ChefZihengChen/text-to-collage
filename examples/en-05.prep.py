"""en-05 materials as the scene and the layout program use them (same preparation as the hand version)."""
import pathlib
from PIL import Image, ImageOps
from collage import kit
Image.MAX_IMAGE_PIXELS = None
M = pathlib.Path(__file__).parent / "materials"
S = 2400


def ice():
    """the largest square inside the tondo (no round edge, no monogram), at full resolution (2611 x 2612)."""
    v = 3.84                                                  # full-res px per px of the 1000px preview
    im = Image.open(M / "ice.jpg").convert("RGB")             # 3840 x 3799
    return im.crop((int(160 * v), int(170 * v), int(840 * v), int(850 * v)))


def sea(st):
    """dark sea from a top-down harbour photo, turned upright, a little toned, stretched to the canvas."""
    im = Image.open(M / "water.jpg").convert("RGB").crop((0, 1955, 1150, 2549)).rotate(90, expand=True)
    im = ImageOps.autocontrast(im, cutoff=0.5).resize((S, S), Image.LANCZOS)
    return kit.tone(im, st, 0.35).convert("RGB")


def images(st):
    return {"ice": ice(), "sea": sea(st)}
