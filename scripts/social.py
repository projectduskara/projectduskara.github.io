"""Generate one share image per publication, reused by its chapters."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
ART = {
    "world": "court", "fiction": "road", "atlas": "valley",
    "daybook": "court", "gazetteer": "valley", "language": "court",
    "names": "road", "twilight-codex": "valley",
    "the-weight-of-wind": "valley", "the-shape-of-wings": "road",
}


def plate(slug):
    return f"assets/art/{ART.get(slug, 'edge')}.jpg"


def card(slug, title, artwork=None):
    target = ROOT / "assets" / "social" / f"{slug}.jpg"
    target.parent.mkdir(exist_ok=True)
    canvas = Image.new("RGB", (1200, 630), "#283d49")
    if slug == "fiction":
        for x, name in [(0, "the_weight_of_wind"), (600, "the_shape_of_wings")]:
            with Image.open(ROOT / "assets/covers" / f"{name}_cover.webp") as art:
                canvas.paste(ImageOps.fit(art, (600, 416), centering=(0.5, 0.65)), (x, 0))
    else:
        with Image.open(artwork or ROOT / plate(slug)) as art:
            canvas.paste(ImageOps.fit(art, (1200, 416), centering=(0.7, 0.4)))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 416, 1200, 421), fill="#c59350")
    fonts = ROOT / "fonts"
    face = "Pretoria Regular.ttf" if slug == "duskara" else "Rakkas-Regular.ttf"
    for size in range(80, 20, -2):
        font = ImageFont.truetype(str(fonts / face), size)
        if draw.textlength(title, font=font) < 1090:
            break
    draw.text((600, 500), title, font=font, anchor="mm", fill="#f8f5ef")
    label = "LIFE ON THE LIVING EDGE" if slug == "duskara" else "PROJECT DUSKARA"
    draw.text((600, 580), label, anchor="mm", fill="#ffcf90",
              font=ImageFont.truetype(str(fonts / "Maitree-Bold.ttf"), 26))
    canvas.save(target, quality=87, optimize=True)


def metadata(slug, description, title):
    return [f"image: /assets/social/{slug}.jpg", f"image-alt: {title}",
            f"description: {description}", "open-graph:", f"  image-alt: {title}", "  image-width: 1200", "  image-height: 630"]
