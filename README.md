# projectduskara.com

The website of Project Duskara, built with Quarto and published on GitHub Pages.

The texts are not here: they live in [projectduskara/projectduskara](https://github.com/projectduskara/projectduskara), which also makes the releases (PDF, EPUB, ODT, Markdown). The build clones that repo into `upstream/` and makes the pages from its `sources/`.

```
books.yml                which books go on the site, and how each one is cut into pages
scripts/build_pages.py   makes the chapter pages, the sidebars, the downloads and atlas pages
_quarto.yml, *.qmd       the site: home, about, license
assets/                  trade dress of the site (duskara.scss, fonts.html), logo
```

## When the site is rebuilt

- on every push to `main` of this repo;
- when the release workflow of the books repo ends (a `books-released` signal);
- every night at 03:17 UTC;
- by hand: Actions > Publish Website > Run workflow.

## Build locally

Needs Quarto, Python with `pyyaml` and `pillow`, and `pdftoppm` (poppler) for the atlas previews.

```bash
git clone --depth 1 https://github.com/projectduskara/projectduskara upstream
python3 scripts/build_pages.py
quarto preview
```

## Setup on GitHub

1. Settings > Pages > Build and deployment: source **GitHub Actions**.
2. Settings > Pages > Custom domain: `projectduskara.com`, then **Enforce HTTPS** when GitHub has issued the certificate.
3. In the DNS (Cloudflare, records set to "DNS only", not proxied): a `CNAME` record `www` to `projectduskara.github.io` (GitHub then redirects www to the apex), and the apex `projectduskara.com` to the GitHub Pages addresses (A records 185.199.108.153, 185.199.109.153, 185.199.110.153, 185.199.111.153).
4. For the signal from the books repo: in projectduskara/projectduskara, add the secret `SITE_DISPATCH_TOKEN`, a fine-grained token with **Contents: read and write** on this repo. Without it the site still updates every night.

## Illustrations and link previews

The landscape and courtyard in `assets/art/` are AI-assisted illustrations.
The scale diagram follows the alama positions in the Gazetteer. Keep the
homepage links in sync with the book slugs in `books.yml`.

After copying the fonts, `scripts/build_pages.py` calls `scripts/social.py`
to generate 1200 × 630 JPEGs in `assets/social/`. Add an entry in
`ART` to choose a different illustration for a new book. Chapters reuse
their book’s card, with their own title and description. Quarto writes the
Open Graph and Twitter tags using the production site URL. Run
`python3 scripts/check_social.py` after a full render to verify them.
