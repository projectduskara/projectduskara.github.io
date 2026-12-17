"""Complete Quarto's static social tags and keep them near the start of the head."""
import re
from pathlib import Path
from urllib.parse import quote

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((ROOT / "_quarto.yml").read_text(encoding="utf-8"))
BASE = CONFIG["website"]["site-url"].rstrip("/")
OUTPUT = ROOT / CONFIG["project"]["output-dir"]
SOCIAL = re.compile(r'<meta (?:property="og:|name="twitter:)[^>]+>\n?')


def complete(page):
    html = page.read_text(encoding="utf-8")
    head, end, body = html.partition("</head>")
    tags = [tag.strip() for tag in SOCIAL.findall(head)]
    if not end or not tags:
        return
    path = page.relative_to(OUTPUT).as_posix()
    url = BASE + "/" + quote(path.removesuffix("index.html") if page.name == "index.html" else path)
    required = {"og:type": "website", "og:url": url, "og:image:type": "image/jpeg"}
    for key, value in required.items():
        if not any(f'property="{key}"' in tag for tag in tags):
            tags.append(f'<meta property="{key}" content="{value}">')
    cleaned = SOCIAL.sub("", head)
    position = cleaned.index("</title>") + len("</title>")
    result = cleaned[:position] + "\n" + "\n".join(tags) + "\n" + cleaned[position:].lstrip("\n")
    if result != head:
        page.write_text(result + end + body, encoding="utf-8")


if __name__ == "__main__":
    for page in OUTPUT.rglob("*.html"):
        complete(page)
