#!/usr/bin/env python3
"""Make the pages of the site from the books of projectduskara/projectduskara.

The books repo must be checked out in upstream/ (see README). Run this script before
`quarto render`. It writes:

  world/<slug>/, fiction/<slug>/   one page for each chapter, and an index page for each book
  world/index.qmd, fiction/index.qmd
  gallery.qmd, assets/gallery/     illustrated gallery and WebP previews from gallery.yml
  downloads.qmd                    every book with its version and its files
  atlas/index.qmd                  Duskara Illustrated, with previews of some pages (needs pdftoppm)
  _sidebars.yml                    one sidebar for each book (merged into _quarto.yml)
  fonts/                           the fonts of the books, copied from upstream/fonts/

The generated files are not kept in git. The sources stay the only text of each book:
the same file makes the pages of the site and the PDF, EPUB and ODT of the release.
"""

import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

import yaml

import social
import gallery

ROOT = Path(__file__).resolve().parent.parent
REPO = "projectduskara/projectduskara"
RELEASES = f"https://github.com/{REPO}/releases"
FORMATS = [("pdf", "PDF"), ("epub", "EPUB"), ("odt", "ODT"), ("md", "Markdown")]

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*(\{[^}]*\})?\s*#*\s*$")
FENCE = re.compile(r"^(```|~~~)")
LINK = re.compile(r"\]\(#([^)\s]+)\)")


# ---------------------------------------------------------------- text helpers

def split_front_matter(text):
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end != -1:
            meta = yaml.safe_load(text[4:end]) or {}
            body = text[end + 4:].lstrip("\n")
            return meta, body
    return {}, text


def plain(text):
    """Heading text without Markdown marks."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"[*_`]", "", text).strip()


def pandoc_id(text):
    """The identifier that pandoc gives a heading (auto_identifiers)."""
    s = plain(text).lower()
    s = "".join(c for c in s if c.isalnum() or c in " _-." or unicodedata.category(c) == "Mn")
    s = re.sub(r"\s+", "-", s.strip())
    s = re.sub(r"^[^a-zA-Z\u00C0-\uFFFF]+", "", s)
    return s or "section"


def slugify(text):
    s = unicodedata.normalize("NFKD", plain(text).lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("ŋ", "ng")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "page"


def q(value):
    """A YAML scalar for front matter."""
    return yaml.safe_dump(str(value), allow_unicode=True, default_flow_style=True, width=1000).strip().removesuffix("\n...").strip()


# ---------------------------------------------------------------- splitting

def scan(body):
    """Each heading of the body as (line index, level, text, id), outside code blocks."""
    lines = body.split("\n")
    out, fenced, seen = [], False, {}
    for i, line in enumerate(lines):
        if FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        m = HEADING.match(line)
        if not m:
            continue
        level, text, attrs = len(m.group(1)), m.group(2), m.group(3)
        explicit = re.search(r"#([\w\-.:]+)", attrs or "")
        ident = explicit.group(1) if explicit else pandoc_id(text)
        if not explicit:
            n = seen.get(ident, 0)
            seen[ident] = n + 1
            if n:
                ident = f"{ident}-{n}"
        out.append((i, level, text, ident))
    return lines, out


def cuts(headings, split):
    """The headings that start a page, each with its part (a sidebar section) or None."""
    result, part = [], None
    for idx, (i, level, text, ident) in enumerate(headings):
        if split == "parts":
            if level == 1:
                part = plain(text) if plain(text).lower().startswith("part ") else None
                if part is None:
                    result.append((idx, None))
            elif level == 2 and part is not None:
                result.append((idx, part))
        elif level == int(split):
            result.append((idx, None))
    return result


def split_book(meta, body, split):
    lines, headings = scan(body)
    starts = cuts(headings, split)
    if not starts:
        return "\n".join(lines).strip(), []

    first_line = headings[starts[0][0]][0]
    # In a novel the part headings sit between chapter pages: they become sidebar sections only.
    part_lines = {i for (i, level, text, _) in headings if split == "parts" and level == 1 and plain(text).lower().startswith("part ")}

    pages = []
    for n, (idx, part) in enumerate(starts):
        i, level, text, ident = headings[idx]
        end = headings[starts[n + 1][0]][0] if n + 1 < len(starts) else len(lines)
        chunk = [l for k, l in enumerate(lines[i + 1:end], start=i + 1) if k not in part_lines]
        pages.append({
            "title": plain(text),
            "anchor": ident,
            "level": level,
            "part": part,
            "lines": chunk,
            "ids": [h[3] for h in headings if i <= h[0] < end],
        })

    used = set()
    for n, page in enumerate(pages, start=1):
        base = f"{n:02d}-{slugify(re.sub(r'^\d+[.)]?\s*', '', page['title']))}"
        page["file"] = base + ".qmd"
        used.add(base)

    intro = "\n".join(l for k, l in enumerate(lines[:first_line]) if k not in part_lines).strip()
    return intro, pages


def relink(text, here, where, titles=()):
    """Point links to headings of other pages of the same book at those pages.
    A link to the heading that became the title of a page goes to the page itself."""
    def fix(m):
        target = m.group(1)
        page = where.get(target)
        if page is None or (page == here and target not in titles):
            return m.group(0)
        if target in titles:
            return f"]({page})"
        return f"]({page}#{target})"
    return LINK.sub(fix, text)


def shift_headings(lines, by):
    """Raise the headings of a page so that its first level below the title is level 2."""
    if by <= 0:
        return lines
    out, fenced = [], False
    for line in lines:
        if FENCE.match(line):
            fenced = not fenced
        elif not fenced:
            m = re.match(r"^(#{2,6})(\s)", line)
            if m:
                line = "#" * max(2, len(m.group(1)) - by) + line[len(m.group(1)):]
        out.append(line)
    return out


# ---------------------------------------------------------------- downloads

def version_of(meta):
    v = meta.get("version")
    return str(v).strip() if v is not None else None


def update_of(meta):
    return meta.get("latest_update") or meta.get("last_update") or ""


def files_of(pub_id, version):
    tag = f"{pub_id}-v{version}"
    return [(label, f"{RELEASES}/download/{tag}/{pub_id}_v{version}.{ext}") for ext, label in FORMATS]


def download_row(pub_id, version):
    if not version:
        return f"[Releases]({RELEASES})"
    return " · ".join(f"[{label}]({url})" for label, url in files_of(pub_id, version))


# ---------------------------------------------------------------- writing

def frontispiece(title, subtitle, version, date, up, slug, description):
    """The illustrated title page of a publication."""
    social.card(slug, title)
    fm = ["---", f"pagetitle: {q(title)}", *social.metadata(slug, q(description), q(title)), "title-block-style: none", "toc: false", "---", ""]
    body = ["::: {.frontispiece}", f"![]({up}{social.plate(slug)}){{.plate .nolightbox}}", "",
            f"[{title}]{{.fp-title}}", ""]
    if subtitle:
        body += [f"[{subtitle}]{{.fp-subtitle}}", ""]
    line = " · ".join(x for x in [str(version) if version else "", f"updated {date}" if date else ""] if x)
    if line:
        body += [f"[{line}]{{.fp-version}}", ""]
    body.append(":::\n")
    return "\n".join(fm + body)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.rstrip() + "\n", encoding="utf-8")


def build_book(book, section):
    src = ROOT / book["source"]
    shutil.rmtree(ROOT / section / book["slug"], ignore_errors=True)
    if not src.exists():
        return None
    meta, body = split_front_matter(src.read_text(encoding="utf-8"))
    title = plain(str(meta.get("title", book["id"])))
    version = version_of(meta)
    out = ROOT / section / book["slug"]
    shutil.rmtree(out, ignore_errors=True)

    intro, pages = split_book(meta, body, book["split"])
    where = {}
    for page in pages:
        for ident in page["ids"]:
            where.setdefault(ident, page["file"])

    titles = {page["anchor"] for page in pages}
    href = f"{section}/{book['slug']}"
    contents, current = [{"href": f"{href}/index.qmd", "text": "About this book"}], None
    for page in pages:
        item = f"{href}/{page['file']}"
        if page["part"]:
            if current is None or current["section"] != page["part"]:
                current = {"section": page["part"], "contents": []}
                contents.append(current)
            current["contents"].append(item)
        else:
            current = None
            contents.append(item)

    for n, page in enumerate(pages):
        lines = shift_headings(page["lines"], page["level"] - 1)
        text = relink("\n".join(lines).strip(), page["file"], where, titles)
        fm = [
            "---",
            f"title: {q(page['title'])}",
            f"subtitle: {q(title)}",
            *social.metadata(book["slug"], q(f"{page['title']} · {title}. {book['blurb']}"), q(title)),
        ]
        if book["split"] == "parts":
            fm.append("toc: false")  # novels: no table of contents in the margin
        fm += [
            "---",
        ]
        write(out / page["file"], "\n".join(fm) + "\n\n" + text)

    # The index page of the book: the frontispiece of the printed book, then the contents
    subtitle = plain(str(meta["subtitle"])) if meta.get("subtitle") else ""
    parts = [frontispiece(title, subtitle, version, meta.get("date"), "../../", book["slug"], book["blurb"])]
    if update_of(meta):
        parts.append(f"::: {{.latest-change}}\nLatest change: {plain(str(update_of(meta)))}\n:::\n")
    parts.append(f"::: {{.book-downloads}}\nDownload the whole book: {download_row(book['id'], version)}\n:::\n")
    if intro:
        parts.append(relink(intro, "index.qmd", where, titles) + "\n")
    if pages:
        parts.append("## Contents\n")
        part = None
        for page in pages:
            if page["part"] and page["part"] != part:
                part = page["part"]
                parts.append(f"\n**{part}**\n")
            parts.append(f"- [{page['title']}]({page['file']})")
    write(out / "index.qmd", "\n".join(parts))

    sidebar = {"id": book["slug"], "title": title, "style": "docked", "contents": contents}
    return {"book": book, "meta": meta, "title": title, "version": version, "href": href, "sidebar": sidebar}


def drawn_pages(pdf, total, count):
    """Pages with drawings (much ink), spread over the book; text-only pages are left out."""
    from PIL import Image, ImageStat
    tmp = Path("/tmp/duskara_atlas_scan")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    subprocess.run(["pdftoppm", "-r", "10", "-gray", "-png", str(pdf), str(tmp / "p")], check=False)
    ink = {}
    for f in sorted(tmp.glob("p-*.png")):
        n = int(f.stem.split("-")[1])
        ink[n] = ImageStat.Stat(Image.open(f)).stddev[0]
    shutil.rmtree(tmp, ignore_errors=True)
    drawn = [n for n, v in sorted(ink.items()) if v >= 18 and n > 2]
    if len(drawn) <= count:
        return drawn
    step = len(drawn) / count
    return [drawn[int(i * step + step / 2)] for i in range(count)]


def build_atlas(cfg):
    folder = ROOT / cfg["folder"]
    out = ROOT / cfg["slug"]
    shutil.rmtree(out, ignore_errors=True)
    meta_file = folder / "book.yml"
    if not meta_file.exists():
        return None
    meta = yaml.safe_load(meta_file.read_text(encoding="utf-8")) or {}
    version = version_of(meta)
    pub = cfg["id"]
    tag = f"{pub}-v{version}"
    screen = f"{RELEASES}/download/{tag}/{pub}_v{version}.pdf"
    printed = f"{RELEASES}/download/{tag}/{pub}_print_v{version}.pdf"

    previews = []
    pdf = folder / f"{pub}.pdf"
    if pdf.exists() and shutil.which("pdftoppm"):
        img = out / "img"
        img.mkdir(parents=True, exist_ok=True)
        info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
        m = re.search(r"Pages:\s+(\d+)", info)
        total = int(m.group(1)) if m else 1
        picks = drawn_pages(pdf, total, 8)
        for p in picks:
            stem = img / f"page-{p:03d}"
            subprocess.run(["pdftoppm", "-f", str(p), "-l", str(p), "-r", "60", "-jpeg",
                            "-jpegopt", "quality=82", "-singlefile", str(pdf), str(stem)], check=False)
            if stem.with_suffix(".jpg").exists():
                previews.append((p, f"img/{stem.name}.jpg"))

    text = [
        frontispiece("Duskara Illustrated", "The Atlas and the Plates", version, meta.get("latest_update"), "../", "atlas", "Maps of the Living Edge and drawings of the houses, settlements and terrain of Duskara."),
        "Follow the main Whisper Road from Cheŋ-Jiwe to Bwawa-Isha. The maps use distances from the [Gazetteer](../world/gazetteer/index.qmd). "
        "The plates take you closer, from the shape of a settlement to the slope of a roof.\n",
        "::: {.book-downloads}",
        f"Download: [screen edition (PDF)]({screen}) · [print edition, for black and white printers (PDF)]({printed})",
        ":::",
        "",
    ]
    if previews:
        text.append("::: {.atlas-previews}")
        for number, p in previews:
            text += [f"![Duskara Illustrated · p. {number}]({p}){{group=\"atlas\"}}", ""]
        text.append(":::")
    write(out / "index.qmd", "\n".join(text))
    return {"title": "Duskara Illustrated", "version": version, "screen": screen, "print": printed, "meta": meta}


def build_list(section, title, intro, built, empty):
    social.card(section, title)
    lines = ["---", f"title: {q(title)}", *social.metadata(section, q(intro), q(title)),
             "---", "", f"![](../{social.plate(section)}){{.plate .nolightbox}}", ""]
    if not built:
        lines.append(empty)
    for b in built:
        lines.append(f"## [{b['title']}]({b['book']['slug']}/index.qmd)\n")
        lines.append(b["book"].get("blurb", "") + "\n")
    write(ROOT / section / "index.qmd", "\n".join(lines))


def build_fiction(catalogue, published):
    """Keep the introductions visible before and after each book ships."""
    releases = {item["book"]["id"]: item for item in published}
    sections = []
    for number, book in enumerate(catalogue, 1):
        slug = book["slug"]
        cover = f"../assets/covers/{book['id']}_cover.webp"
        status = book["status"]
        links = ""
        if book["id"] in releases:
            status = "Published"
            version = releases[book["id"]]["version"]
            links = f"[Read online]({slug}/index.qmd){{.read-novel}}"
            if version:
                files = dict(files_of(book["id"], version))
                links += f" · [EPUB]({files['EPUB']}) · [PDF]({files['PDF']})"
        elif book.get("preview"):
            status = "Preview available"
            links = f"[Read the first chapter]({book['preview']}){{.read-novel}}"
        sections.extend([
            f":::: {{.novel .{'reverse' if number % 2 == 0 else 'forward'}}}", "",
            f'![]({cover}){{.lightbox fig-alt="{book["cover_alt"]}"}}', "",
            "::: {.synopsis}", "", f"[Book {number} · {status}]{{.edition}}", "",
            f"## {book['title']} {{#{slug}}}", "", book["synopsis"].strip(), "",
            links, "", ":::", "", "::::", "",
        ])
    template = (ROOT / "_fiction.qmd").read_text(encoding="utf-8")
    write(ROOT / "fiction/index.qmd", template.replace("<!-- novels -->", "\n".join(sections)))
    social.card("fiction", "Fiction")


def build_downloads(world, fiction, atlas):
    lines = [
        "---",
        "title: Downloads",
        "css: assets/downloads.css",
        "description: Read offline or adapt the books of Project Duskara. Find current editions and earlier releases.",
        "---",
        "",
        "Every book comes as PDF, EPUB, ODT and Markdown. All past versions are on the "
        f"[releases page]({RELEASES}).",
        "",
        "| Book | Version | Updated | Files |",
        "|---|---|---|---|",
    ]
    for b in world + fiction:
        when = b["meta"].get("date", "")
        lines.append(f"| [{b['title']}]({b['href'].split('/', 1)[0]}/{b['book']['slug']}/index.qmd) | {b['version'] or ''} | {when} | {download_row(b['book']['id'], b['version'])} |")
    if atlas:
        lines.append(f"| [Duskara Illustrated](atlas/index.qmd) | {atlas['version']} | {atlas['meta'].get('latest_update', '')} | "
                     f"[PDF screen]({atlas['screen']}) · [PDF print]({atlas['print']}) |")
    write(ROOT / "downloads.qmd", "\n".join(lines))


def copy_fonts():
    src, dst = ROOT / "upstream" / "fonts", ROOT / "fonts"
    if not src.is_dir():
        sys.exit("upstream/ is missing: clone projectduskara/projectduskara there first (see README).")
    dst.mkdir(exist_ok=True)
    for f in src.glob("*.ttf"):
        shutil.copy2(f, dst / f.name)


def main():
    copy_fonts()
    social.card("duskara", "Project Duskara")
    gallery.build()
    cfg = yaml.safe_load((ROOT / "books.yml").read_text(encoding="utf-8"))
    world = [b for b in (build_book(x, "world") for x in cfg.get("world", [])) if b]
    fiction = [b for b in (build_book(x, "fiction") for x in cfg.get("fiction", [])) if b]
    atlas = build_atlas(cfg["illustrated"]) if cfg.get("illustrated") else None

    build_list("world", "The World",
               "Start with the Daybook for a meal in a family courtyard, the Gazetteer for a journey or the Compendium for the planet as a whole.",
               world, "")
    build_fiction(cfg.get("fiction", []), fiction)
    build_downloads(world, fiction, atlas)

    sidebars = {"website": {"sidebar": [b["sidebar"] for b in world + fiction]}}
    write(ROOT / "_sidebars.yml", "# Generated by scripts/build_pages.py. Do not edit.\n"
          + yaml.safe_dump(sidebars, allow_unicode=True, sort_keys=False))
    print(f"{len(world)} reference books, {len(fiction)} novels, atlas {'yes' if atlas else 'no'}.")


if __name__ == "__main__":
    sys.exit(main())
