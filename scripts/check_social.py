"""Check rendered share cards using the existing build dependencies."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urlparse

from PIL import Image


class Metadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = {}

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            data = dict(attrs)
            self.tags[data.get("property", data.get("name"))] = data.get("content")


def check(root):
    pages = list(root.rglob("*.html"))
    if not pages:
        raise SystemExit("Render the website before checking social cards.")
    images = set()
    for page in pages:
        parser = Metadata()
        parser.feed(page.read_text(encoding="utf-8").split("</head>", 1)[0])
        tags = parser.tags
        for key in ("og:type", "og:url", "og:image:type", "og:title", "og:description", "og:image", "og:image:alt",
                    "twitter:title", "twitter:description", "twitter:image"):
            if not tags.get(key):
                raise ValueError(f"{page}: missing {key}")
        url = urlparse(tags["og:image"])
        relative = page.relative_to(root).as_posix()
        if page.name == "index.html":
            relative = relative[:-len("index.html")]
        if (tags["og:url"] != "https://projectduskara.com/" + quote(relative)
                or tags["og:type"] != "website" or tags["og:image:type"] != "image/jpeg"):
            raise ValueError(f"{page}: invalid Open Graph page or image type")
        if (url.scheme != "https" or url.netloc != "projectduskara.com"
                or tags["twitter:image"] != tags["og:image"]
                or tags.get("twitter:card") != "summary_large_image"):
            raise ValueError(f"{page}: invalid share metadata")
        images.add(root / url.path.lstrip("/"))
    for path in images:
        with Image.open(path) as image:
            if image.size != (1200, 630):
                raise ValueError(f"{path}: unexpected card size")
            image.verify()
    print(f"Checked {len(pages)} pages and {len(images)} share images.")


if __name__ == "__main__":
    check(Path(__file__).resolve().parents[1] / "_site")
