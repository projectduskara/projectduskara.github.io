"""Build the gallery and its lightweight previews alongside the books."""
from pathlib import Path
from urllib.parse import quote

import yaml
from PIL import Image

import social

ROOT = Path(__file__).resolve().parents[1]


def build():
    sections = yaml.safe_load((ROOT / "gallery.yml").read_text(encoding="utf-8"))
    previews = ROOT / "assets/gallery"
    previews.mkdir(exist_ok=True)
    social.card("gallery", "Gallery", ROOT / "assets/art/The Wind Caravan.png")
    lines = [
        "---", "title: Gallery", "page-layout: full", "toc: false", "lightbox: true",
        *social.metadata("gallery", "Everyday life on Duskara, the Gifts and the Weatherworkers’ Guild of Bantay-Hanga in sixteen illustrations.", "A wind caravan crossing the salt flats"),
        "---", "", "::: {.art-gallery}",
        " · ".join(f"[{s['heading']}](#{key})" for key, s in sections.items()),
        "", "Select an illustration to see it in full detail.", "",
    ]
    number = 0
    for key, section in sections.items():
        lines.extend([f"## {section['heading']} {{#{key}}}", ""])
        if sum(section["rows"]) != len(section["works"]):
            raise ValueError(f"Check the gallery row lengths in {key}")
        works = iter(section["works"])
        for count in section["rows"]:
            lines.extend([":::: {.art-row}", ""])
            for _ in range(count):
                number += 1
                work = next(works)
                title = work["title"]
                caption = work["caption"]
                source = Path("assets/art") / f"{title}.png"
                preview = previews / f"{number:02}.webp"
                with Image.open(ROOT / source) as image:
                    orientation = "portrait" if image.height > image.width else "landscape"
                    image.thumbnail((960, 960), Image.Resampling.LANCZOS)
                    image.save(preview, quality=84)
                # Quarto uses src as the lightbox target. Browsers use srcset for the grid.
                lines.extend([
                    f"::: {{.art-print .{orientation}}}", "",
                    f'![{number:02} · {title}]({quote(str(source))})'
                    f'{{.lightbox group="duskara" fig-alt="{work["alt"]}" description="{caption}" '
                    f'srcset="assets/gallery/{preview.name} 1x" loading="lazy"}}',
                    "", caption, "", ":::", "",
                ])
            lines.extend(["::::", ""])
    lines.append(":::")
    (ROOT / "gallery.qmd").write_text("\n".join(lines) + "\n", encoding="utf-8")
