# nestisrael-site
NestIsrael website

## How the site is built

`index.html` is the whole site: a single page (inline CSS and JS) that shows
each view and guide by hash (`#packages`, `#guide-health` ...), in English or
Hebrew. Edit copy there.

Search engines ignore hash fragments, so every view and guide is also published
as its own static page, generated from `index.html`:

| Content | English | Hebrew |
|---|---|---|
| Views | `/packages/`, `/your-home/`, `/tax-benefits/`, `/how-it-works/`, `/about/`, `/returning-residents/`, `/guides/`, `/contact/` | same under `/he/` |
| Guides | `/guides/<slug>/` (37 guides) | `/he/guides/<slug>/` |

## After editing index.html

```
python3 tools/build_pages.py
```

Then commit everything it changed. The script (needs `beautifulsoup4`):

- writes each static page (title, meta description, canonical, hreflang
  en/he/x-default, Open Graph, JSON-LD) with the text in the HTML, styled like
  the homepage; English pages keep only the English text, Hebrew pages
  (`lang="he" dir="rtl"`) only the Hebrew text
- copies the free guide popup (`#lead-pop` and its script) from `index.html`
  into every page, so the PDF guide can be requested there too
- writes `assets/site.css` (the homepage CSS + `refine.css`), `sitemap.xml`,
  `robots.txt`, `llms.txt`, `llms-full.txt` and `404.html`
- updates two things in `index.html`: links to views and guides point to the
  real URLs, and a small script (between the `static-paths` markers) turns a
  click on those links back into the usual hash route, so the homepage works
  exactly as before

Page titles and meta descriptions live in `PAGES`, `HE_TITLES` and `GUIDES` at
the top of `tools/build_pages.py`. A new guide (`<article class="post">` in
`index.html`) must be added to `GUIDES`; the script stops and says so.

Do not edit the generated folders by hand; they are overwritten on every run.
