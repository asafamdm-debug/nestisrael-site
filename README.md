# nestisrael-site
NestIsrael website

## How the site is built

`src/index.html` is the editable source of the whole site: a single page
(inline CSS and JS) that shows each view and guide by hash (`#packages`,
`#guide-health` ...), in English or Hebrew. Edit copy there, never in the
generated files.

Search engines ignore hash fragments, so every view and guide is also published
as its own static page, generated from `src/index.html`:

| Content | English | Hebrew |
|---|---|---|
| Home | `/` (the app) | `/he/` (static) |
| Views | `/packages/`, `/your-home/`, `/tax-benefits/`, `/how-it-works/`, `/about/`, `/about/editorial/`, `/returning-residents/`, `/guides/`, `/contact/` | same under `/he/` |
| Guide categories | `/guides/<category>/` (6 pages, `HUBS` in `tools/build_pages.py`) | `/he/guides/<category>/` |
| Guides | `/guides/<slug>/` (52 guides) | `/he/guides/<slug>/` |

The public `index.html` is generated too: it is the app from `src/index.html`
without the guide texts (each guide keeps its title and summary). Clicking a
guide opens its static page; if Ask Nest opens a guide inside the app, the app
loads the text from the guide's static page.

## After editing src/index.html

```
python3 tools/build_pages.py
```

Then commit everything it changed. The script (needs `beautifulsoup4`):

- writes each static page (title, meta description, canonical, hreflang
  en/he/x-default, Open Graph, JSON-LD) with the text in the HTML, styled like
  the homepage; English pages keep only the English text, Hebrew pages
  (`lang="he" dir="rtl"`) only the Hebrew text
- guide pages get breadcrumbs, a meta line with the full "Checked on" date and
  a link to `/about/editorial/`, a "Sources" heading, four "Related guides"
  (`RELATED`), and the legal/tax footnote only on law and money guides and on
  guides whose "Checked on" line says "not legal or tax advice"
- guides about a home (`HOME_LINKS`) also link to `/your-home/` and `/packages/`
  under "Related guides"
- copies the free guide popup (`#lead-pop` and its script) from the source
  into every page, so the PDF guide can be requested there too
- writes `index.html`, `he/index.html`, `assets/site.css` (the homepage CSS +
  `refine.css`), `sitemap.xml`, `robots.txt`, `llms.txt`, `llms-full.txt`,
  `llms-full-he.txt` and `404.html`
- keeps `tools/guide_hashes.json`: a content hash per guide, so a guide's
  `dateModified` and sitemap `lastmod` move on the day its text changes
- updates two things in `src/index.html`: links to views and guides point to
  the real URLs, and a small script (between the `static-paths` markers) turns
  a click on a view link back into the usual hash route, so the app works as
  before

Page titles and meta descriptions live in `PAGES`, `HE_TITLES`, `HE_DESCS` and
`GUIDES` at the top of `tools/build_pages.py` (guide titles up to ~60
characters, descriptions 110-158; the script checks). A new guide
(`<article class="post">` in `src/index.html`) must be added to `GUIDES` and
`RELATED`; the script stops and says so. The guide lists on the service pages
are in `PAGE_GUIDES` (the app script in `src/index.html` has the same lists).

Do not edit the generated folders or `index.html` by hand; they are
overwritten on every run. `robots.txt` keeps `/src/` and `/tools/` out of
search. `_config.yml` keeps both folders off the published site (GitHub Pages);
do not add a `.nojekyll` file, it would publish them again.
