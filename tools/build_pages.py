#!/usr/bin/env python3
"""Build crawlable static pages for nestisrael.com FROM index.html.

index.html is a single-page app: every view and guide lives in one file and is
shown by hash (#packages, #guide-health ...). Search engines ignore hash
fragments, so this script turns each view and guide into its own real URL,
in English and in Hebrew, with the text in the HTML (no JavaScript needed).

Run from the repo root after any copy edit to index.html:

    python3 tools/build_pages.py

It (re)writes:
  - one folder per page, e.g. guides/health-fund-bituach-leumi/index.html,
    and the Hebrew version under he/ (he/guides/.../index.html)
  - assets/site.css (the homepage's CSS in one cacheable file)
  - sitemap.xml, robots.txt, llms.txt, llms-full.txt, 404.html
  - two small, marked blocks inside index.html (the path map script and the
    links that point to the static pages), so the homepage links to real URLs
    while it keeps routing by hash exactly as before.

Only text that already exists in index.html is used for page content.
Page titles and meta descriptions are set in PAGES / GUIDES below.
"""
import ast
import datetime as dt
import hashlib
import html
import json
import os
import re
import subprocess
import sys
from copy import copy

from bs4 import BeautifulSoup, NavigableString, Tag

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://nestisrael.com"
BRAND = "NestIsrael"
PHONE = "+972545881225"

# ---------------------------------------------------------------- page map --
# key -> (path, English <title>, English meta description or None = from site)
# Titles may be tuned for search terms but must only state facts on the site.
PAGES = {
    "packages": ("/packages/",
                 "Relocation to Israel packages: Nest Solo and Nest Family", None),
    "yourhome": ("/your-home/",
                 "Renting or buying a home in Israel with a licensed broker", None),
    "taxes": ("/tax-benefits/",
              "Aliyah tax benefits in 2026: olim and returning residents", None),
    "how": ("/how-it-works/",
            "How our relocation concierge for moving to Israel works", None),
    "about": ("/about/",
              "About NestIsrael and founder Asaf Mimon, licensed real-estate broker",
              "NestIsrael is a relocation concierge in Tel Aviv for olim, returning "
              "residents and people moving to Israel for work, led by Asaf Mimon, "
              "a licensed real-estate broker in Israel."),
    "returning": ("/returning-residents/",
                  "Moving back to Israel: help for returning residents", None),
    "guides": ("/guides/",
               "Guides for moving to Israel: renting, buying, taxes, first week", None),
    "contact": ("/contact/",
                "Book a free 20-minute intro call", None),
}
# Hebrew <title> for the view pages (guides use their Hebrew H1)
HE_TITLES = {
    "packages": "חבילות ליווי למעבר לישראל: מסלול סולו ומסלול משפחות",
    "yourhome": "שכירות וקניית דירה בישראל עם מתווך נדל״ן מורשה",
    "taxes": "הטבות מס לעולים חדשים ולתושבים חוזרים ב-2026",
    "how": "איך עובד שירות הקונסיירז׳ למעבר לישראל",
    "about": "על NestIsrael ועל המייסד אסף מימון, מתווך נדל״ן מורשה",
    "returning": "חוזרים לישראל אחרי שנים בחו״ל: ליווי לתושבים חוזרים",
    "guides": "מדריכים למעבר לישראל: שכירות, קנייה, מסים והשבוע הראשון",
    "contact": "קבעו שיחת היכרות חינם של 20 דקות",
}
# guide id -> (slug, English <title> or None = the guide's H1)
GUIDES = {
    "guide-first-week": ("first-week-in-israel", None),
    "guide-schools": ("schools-for-olim", "Schools in Israel for olim: registering your kids"),
    "guide-returning": ("returning-residents", None),
    "guide-returning-tax": ("returning-residents-tax", "Tax for returning residents to Israel in 2026"),
    "guide-renting": ("renting-an-apartment-in-israel", None),
    "guide-fair-rental-law": ("fair-rental-law", "Israel's Fair Rental Law: 6 rules for tenants"),
    "guide-buying": ("buying-a-home-in-israel", None),
    "guide-purchase-tax": ("purchase-tax", "Purchase tax in Israel in 2026, and the olim benefit"),
    "guide-mortgage": ("mortgage-for-olim", "Mortgages in Israel for olim and foreign residents"),
    "guide-taxes-2026": ("olim-taxes-2026", "Olim tax benefits in Israel 2026: what changed"),
    "guide-arnona": ("arnona-discount-olim", None),
    "guide-health": ("health-fund-bituach-leumi", "Health funds and Bituach Leumi for new olim"),
    "guide-driving": ("driving-licence-conversion", "Converting your foreign driver's licence in Israel"),
    "guide-shipping": ("shipping-belongings-customs", "Shipping belongings to Israel: olim customs rules"),
    "guide-aliyah-numbers": ("aliyah-statistics", None),
    "guide-hebrew": ("hebrew-first-week", "Hebrew for your first week in Israel: 32 words"),
    "guide-glossary": ("hebrew-glossary", "Hebrew moving and real estate words, explained"),
    "guide-sal-klita": ("absorption-basket-sal-klita", "Sal klita: the absorption basket for new olim"),
    "guide-ulpan": ("ulpan-learning-hebrew", "Ulpan in Israel: free Hebrew classes for olim"),
    "guide-bank": ("opening-a-bank-account", "Opening a bank account in Israel as a new oleh"),
    "guide-passport": ("israeli-passport-for-olim", "Israeli passport for new olim: when and how"),
    "guide-degree": ("foreign-degree-recognition", "Getting your foreign degree recognised in Israel"),
    "guide-licensing": ("professional-licence-israel", "Professional licences in Israel for olim"),
    "guide-payslip": ("israeli-payslip-pension", "Israeli payslip explained: pension and tax"),
    "guide-work-rights": ("employee-rights-israel", "Employee rights in Israel 2026: wage, sick days"),
    "guide-students": ("student-authority-olim", "Student Authority: tuition help for olim in Israel"),
    "guide-car": ("buying-a-car-olim", "Buying a car in Israel with the olim benefit"),
    "guide-rent-assistance": ("rental-assistance-olim", "Rental assistance for olim in Israel"),
    "guide-child-allowance": ("child-allowance-olim", "Child allowance in Israel for olim families 2026"),
    "guide-vaad-bayit": ("vaad-bayit-tenant-payments", "Va'ad bayit in Israel: what tenants pay"),
    "guide-rental-tax": ("rental-income-tax-israel", "Tax on rental income in Israel 2026: 3 routes"),
    "guide-new-build": ("buying-new-from-a-developer", "Buying new from a developer in Israel: Sale Law"),
    "guide-tabu": ("land-registry-extract-nesach-tabu", "Nesach Tabu: checking an Israeli property"),
    "guide-pets": ("bringing-pets-to-israel", "Bringing a dog or cat to Israel: the rules"),
    "guide-electricity": ("electricity-supplier-utilities", "Electricity in Israel: choosing a private supplier"),
    "guide-safe-room": ("mamad-safe-room-alerts", "Mamad and alerts: home safety in Israel"),
    "guide-shaban": ("supplementary-health-insurance", "Supplementary health insurance in Israel (shaban)"),
    "guide-betterment-tax": ("betterment-tax-selling-home", "Betterment tax in Israel 2026: selling a home"),
    "guide-osek": ("osek-patur-murshe-self-employed", "Osek patur or osek murshe in Israel 2026"),
    "guide-cash": ("bringing-money-to-israel-cash", "Bringing money to Israel: declaring cash"),
    "guide-us-taxes": ("us-taxes-americans-in-israel", "US taxes for Americans in Israel: 2026 guide"),
    "guide-wills": ("wills-inheritance-israel", "Wills and inheritance in Israel: the basics"),
    "guide-renovation": ("renovation-building-permit-israel", "Renovating in Israel: when you need a permit"),
    "guide-mortgage-insurance": ("mortgage-insurance-israel", "Mortgage insurance in Israel: life and structure"),
    "guide-phone": ("mobile-phone-internet-israel", "Mobile and internet in Israel: switching freely"),
    "guide-car-insurance": ("car-insurance-israel", "Car insurance in Israel: the three types"),
    "guide-transport": ("public-transport-rav-kav", "Public transport in Israel: Rav-Kav and discounts"),
    "guide-emergency": ("emergency-numbers-israel", "Emergency numbers in Israel"),
    "guide-seniors": ("old-age-benefit-older-olim", "Old-age benefit for older olim in Israel"),
    "guide-daycare": ("daycare-subsidy-olim", "Daycare subsidies in Israel for olim parents"),
    "guide-jobs": ("finding-work-olim-employment-help", "Finding work in Israel: free help for olim"),
    "guide-olim-mortgage": ("housing-assistance-olim-buying", "Housing assistance for olim buying in Israel"),
}
# keys that stay on the homepage app (interactive): link to /#key
SPA_ONLY = {"home", "contact-form", "plan"}

LANGS = ("en", "he")


def p_for(key, lang):
    """Path of a page key in a language."""
    if key in PAGES:
        path = PAGES[key][0]
    elif key in GUIDES:
        path = "/guides/%s/" % GUIDES[key][0]
    else:
        raise KeyError(key)
    return path if lang == "en" else "/he" + path


def all_keys():
    return list(PAGES) + list(GUIDES)


PATH_TO_KEY = {}
for _k in all_keys():
    PATH_TO_KEY[p_for(_k, "en")] = _k


# ------------------------------------------------------------------ helpers --
def read(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


def write(p, s):
    full = os.path.join(ROOT, p)
    os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(s)


def text_of(el):
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el else ""


def lang_text(el, lang):
    """Text of el keeping only one language's spans."""
    if el is None:
        return ""
    c = copy_el(el)
    strip_lang(c, lang)
    for br in c.find_all("br"):
        br.replace_with(" ")
    for blk in c.find_all(["p", "li", "h1", "h2", "h3", "h4", "div", "td", "summary"]):
        blk.append(" ")
    t = c.get_text("", strip=False)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def copy_el(el):
    return BeautifulSoup(str(el), "html.parser")


def has_class(el, c):
    return isinstance(el, Tag) and c in (el.get("class") or [])


def strip_lang(root, lang):
    other = "he" if lang == "en" else "en"
    for el in root.select("." + other):
        el.decompose()
    # placeholders/labels kept in data-en / data-he
    for el in root.select("[data-en]"):
        if el.get("data-" + lang):
            el["placeholder"] = el["data-" + lang]
        del el["data-en"]
        if el.has_attr("data-he"):
            del el["data-he"]
    # aria-labels and alt text kept in data-al-he / data-alt-he (the English is in the attribute)
    for el in root.select("[data-al-he]"):
        if lang == "he":
            el["aria-label"] = el["data-al-he"]
        del el["data-al-he"]
    for el in root.select("[data-alt-he]"):
        if lang == "he":
            el["alt"] = el["data-alt-he"]
        del el["data-alt-he"]
    for el in root.select("[data-title-he]"):
        del el["data-title-he"]


def git_date():
    """Last change of index.html: today if it has uncommitted changes."""
    try:
        dirty = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "index.html"],
                               cwd=ROOT).returncode != 0
        if not dirty:
            out = subprocess.check_output(["git", "log", "-1", "--format=%cs", "--", "index.html"],
                                          cwd=ROOT, text=True).strip()
            if out:
                return out
    except Exception:
        pass
    return dt.date.today().isoformat()


# first publication date of each guide (from git history); a new guide falls back to the build date
PUBLISHED = {
"guide-first-week": "2026-12-14",
"guide-schools": "2026-12-14",
"guide-returning": "2026-12-14",
"guide-returning-tax": "2026-12-14",
"guide-renting": "2026-12-14",
"guide-fair-rental-law": "2026-12-14",
"guide-buying": "2026-12-14",
"guide-purchase-tax": "2026-12-14",
"guide-mortgage": "2026-12-14",
"guide-taxes-2026": "2026-12-14",
"guide-arnona": "2026-12-14",
"guide-health": "2026-12-14",
"guide-driving": "2026-12-14",
"guide-shipping": "2026-12-14",
"guide-aliyah-numbers": "2026-12-14",
"guide-hebrew": "2026-12-14",
"guide-glossary": "2026-12-14",
"guide-sal-klita": "2026-12-19",
"guide-ulpan": "2026-12-19",
"guide-bank": "2026-12-19",
"guide-passport": "2026-12-19",
"guide-degree": "2026-12-19",
"guide-licensing": "2026-12-19",
"guide-payslip": "2026-12-19",
"guide-work-rights": "2026-12-19",
"guide-students": "2026-12-19",
"guide-car": "2026-12-19",
"guide-rent-assistance": "2026-12-19",
"guide-child-allowance": "2026-12-19",
"guide-vaad-bayit": "2026-12-19",
"guide-rental-tax": "2026-12-19",
"guide-new-build": "2026-12-19",
"guide-tabu": "2026-12-19",
"guide-pets": "2026-12-19",
"guide-electricity": "2026-12-19",
"guide-safe-room": "2026-12-19",
"guide-shaban": "2026-12-19",
"guide-betterment-tax": "2026-12-20",
"guide-osek": "2026-12-20",
"guide-cash": "2026-12-20",
"guide-us-taxes": "2026-12-20",
"guide-wills": "2026-12-20",
"guide-renovation": "2026-12-20",
"guide-mortgage-insurance": "2026-12-20",
"guide-phone": "2026-12-20",
"guide-car-insurance": "2026-12-20",
"guide-transport": "2026-12-20",
"guide-emergency": "2026-12-20",
"guide-seniors": "2026-12-20",
"guide-daycare": "2026-12-20",
"guide-jobs": "2026-12-20",
"guide-olim-mortgage": "2026-12-20"
}

# ------------------------------------------------------------- read source --
SRC = read("index.html")
soup = BeautifulSoup(SRC, "html.parser")
LASTMOD = git_date()

JS = "\n".join(s.string or "" for s in soup.find_all("script") if not s.get("type"))


def js_const(name):
    m = re.search(r"const %s=(\[.*?\]);\n" % name, JS, re.S)
    assert m, name
    return ast.literal_eval(m.group(1))


GLOSS = js_const("G")
AY = js_const("AY")
CATS = {k: (a, b) for k, a, b in re.findall(r"(\w+):\['([^']*)','([^']*)'\]",
                                             re.search(r"const CATS=\{(.*?)\};", JS).group(1))}
assert set(CATS) >= {"arrive", "home", "money", "law", "data"}, CATS

VIEWS = {m["id"]: m for m in soup.select("main.view")}
POSTS = {a["id"]: a for a in soup.select("#posts > article.post")}
for k in PAGES:
    assert k == "about" or k in VIEWS, k
for k in GUIDES:
    assert k in POSTS, k
missing = set(POSTS) - set(GUIDES)
assert not missing, "new guide(s) in index.html, add them to GUIDES: %s" % missing

# CSS: the homepage's inline styles + refine.css, in cascade order
css_parts = []
for el in soup.head.children:
    if isinstance(el, Tag) and el.name == "style":
        css_parts.append(el.string or "")
    elif isinstance(el, Tag) and el.name == "link" and "refine.css" in (el.get("href") or ""):
        css_parts.append(read("refine.css"))
CSS = "\n".join(css_parts)
CSS_V = hashlib.sha1(CSS.encode()).hexdigest()[:10]
ICON = soup.head.find("link", rel="icon")["href"]
FONTS = soup.head.find("link", href=re.compile("fonts.googleapis.com/css2"))["href"]

SPRITE = soup.body.find("svg")
HEADER = soup.select_one("header.top")
MSHEET = soup.select_one("#msheet")
BAND = soup.select_one("#band")
BBAR = soup.select_one("#bbar")
LEAD_POP = soup.select_one("#lead-pop")
# the free guide popup script, shipped to the static pages as is
_m = re.search(r"/\* -+ free guide popup \(lead capture\) -+ \*/\n(\(function\(\)\{.*?\n\}\)\(\);)", JS, re.S)
assert _m and LEAD_POP, "free guide popup (#lead-pop and its script) not found in index.html"
LEAD_JS = _m.group(1)
# the homepage asks its router which view is open; a static page knows it at build time
LEAD_VIEW = "window.Nest&&Nest.view()"
assert LEAD_JS.count(LEAD_VIEW) == 1, LEAD_VIEW

ORG_LD = None
for s in soup.find_all("script", type="application/ld+json"):
    g = json.loads(s.string)
    for node in g.get("@graph", []):
        if "ProfessionalService" in (node.get("@type") or []):
            ORG_LD = node
assert ORG_LD, "Organization JSON-LD not found in index.html"

# ----------------------------------------------------------- id -> page map --
# so links to an element inside a view (e.g. #home-services) go to the right page
ID_PAGE = {}


def index_ids(key, el):
    for x in el.find_all(id=True):
        ID_PAGE.setdefault(x["id"], key)


for k in GUIDES:
    ID_PAGE[k] = k
for k, v in VIEWS.items():
    if k in PAGES:
        ID_PAGE[k] = k
about_sec = VIEWS["how"].find(id="about")
ID_PAGE["about"] = "about"
index_ids("about", about_sec)
for k, v in VIEWS.items():
    if k in PAGES:
        index_ids(k, v)
ID_PAGE["contact"] = "contact"


def map_href(href, lang, cur_key):
    """Rewrite a homepage link for a static page."""
    if not href:
        return href
    if href.startswith(("http:", "https:", "mailto:", "tel:", "data:")):
        return href
    if href.startswith("/"):
        path, _, frag = href.partition("#")
        k = PATH_TO_KEY.get(path)
        if k:
            return p_for(k, lang) + ("#" + frag if frag else "")
        return href
    if href.startswith("#"):
        frag = href[1:]
        if frag in ("", "home", "top"):
            return "/"
        if frag == "contact":
            return "/#contact"
        k = ID_PAGE.get(frag)
        if k is None:
            return "/#" + frag
        if k == cur_key:
            return "#" + frag if frag != k else p_for(k, lang)
        if frag == k:
            return p_for(k, lang)
        return p_for(k, lang) + "#" + frag
    # relative file (img/..., guide/..., privacy.html)
    return "/" + href


def fix_links(root, lang, cur_key):
    for a in root.find_all("a", href=True):
        a["href"] = map_href(a["href"], lang, cur_key)
        if lang == "he" and a["href"] in ("/accessibility.html", "/privacy.html"):
            a["href"] += "?lang=he"
    for el in root.find_all(["img", "source"], src=True):
        if not re.match(r"^(https?:|data:|/)", el["src"]):
            el["src"] = "/" + el["src"]


def drop_interactive(root):
    for sel in ["[data-open-ask]", "#an-launch", "#an-panel"]:
        for el in root.select(sel):
            el.decompose()


# ------------------------------------------------------------ guide helpers --
def minutes(post):
    b = post.select_one(".body.en")
    w = len(b.get_text().split()) if b else 500
    return max(2, round(w / 200))


def guide_meta_p(post, lang):
    c = CATS[post["data-cat"]]
    m = minutes(post)
    s = BeautifulSoup("", "html.parser")
    p = s.new_tag("p", attrs={"class": "meta"})
    b = s.new_tag("b")
    if lang == "en":
        b.string = c[0]
        p.append(b)
        p.append("Updated December 2026, %d-minute read" % m)
    else:
        b.string = c[1]
        p.append(b)
        p.append("עודכן בדצמבר 2026, %d דקות קריאה" % m)
    return p


def guide_h1_html(gid, lang):
    h = copy_el(POSTS[gid].h1)
    strip_lang(h, lang)
    return "".join(str(x) for x in h.h1.contents)


def guide_lede_html(gid, lang):
    h = copy_el(POSTS[gid].select_one(".lede"))
    strip_lang(h, lang)
    return "".join(str(x) for x in h.p.contents)


def guide_row(gid, lang):
    c = CATS[POSTS[gid]["data-cat"]]
    m = minutes(POSTS[gid])
    meta = ("<b>%s</b>, %d-minute read" % (c[0], m)) if lang == "en" else ("<b>%s</b>, %d דקות קריאה" % (c[1], m))
    return ('<li><a href="%s"><span class="m">%s</span><h3>%s</h3><p>%s</p></a></li>'
            % (p_for(gid, lang), meta, guide_h1_html(gid, lang), guide_lede_html(gid, lang)))


def guide_card(gid, lang):
    c = CATS[POSTS[gid]["data-cat"]]
    m = minutes(POSTS[gid])
    meta = ("<b>%s</b>, %d-minute read" % (c[0], m)) if lang == "en" else ("<b>%s</b>, %d דקות קריאה" % (c[1], m))
    return ('<a class="it" href="%s" data-cat="%s"><h3>%s</h3><p>%s</p><span class="m">%s</span></a>'
            % (p_for(gid, lang), POSTS[gid]["data-cat"], guide_h1_html(gid, lang),
               guide_lede_html(gid, lang), meta))


def fill_generated(root, lang):
    """Fill the containers that the homepage script fills at run time."""
    for ul in root.select("#ret-guides"):
        ul.clear()
        ul.append(BeautifulSoup("".join(guide_row(g, lang) for g in ["guide-returning", "guide-returning-tax"]), "html.parser"))
    for ul in root.select("#home-guides"):
        ul.clear()
        ul.append(BeautifulSoup("".join(guide_row(g, lang) for g in ["guide-first-week", "guide-returning", "guide-renting", "guide-purchase-tax"]), "html.parser"))
    for d in root.select("#cards"):
        d.clear()
        d.append(BeautifulSoup("".join(guide_card(g, lang) for g in POSTS), "html.parser"))
    for tb in root.select("#gloss"):
        tb.clear()
        rows = "".join('<tr><td lang="he">%s</td><td>%s</td><td>%s</td></tr>'
                       % (html.escape(g[0]), html.escape(g[1]), html.escape(g[2] if lang == "en" else g[3]))
                       for g in GLOSS)
        tb.append(BeautifulSoup(rows, "html.parser"))
    for ab in root.select("#aliyah-bars"):
        amax = max(a[1] for a in AY)
        ab.clear()
        ab.append(BeautifulSoup("".join(
            '<div class="c%s"><span class="v">%dK</span><div class="b" style="height:%.1f%%"></div><span class="y">\'%s</span></div>'
            % (" pk" if a[0] == 2022 else "", round(a[1] / 1000), a[1] / amax * 78, str(a[0])[2:])
            for a in AY), "html.parser"))


# -------------------------------------------------------------- page bodies --
def view_main(key, lang):
    """The <main> element for a view page, ready for a static page."""
    if key == "about":
        sec = copy_el(about_sec)
        m = BeautifulSoup('<main class="view" id="about-page"></main>', "html.parser")
        sec.section["style"] = "padding-top:var(--sec)"
        m.main.append(sec)
        # the section has no h1: its h2 becomes the page heading
        h = m.find("h2")
        h.name = "h1"
        h["class"] = (h.get("class") or []) + ["title"]
        root = m
    else:
        root = copy_el(VIEWS[key])
    main = root.find("main")
    for attr in ("hidden", "data-title", "data-title-he", "data-desc", "data-view"):
        if main.has_attr(attr):
            del main[attr]
    main["id"] = main.get("id") or key

    if key == "how":
        # the founder story has its own page, /about/
        main.find(id="about").decompose()
        for el in main.select(".dctl"):
            el.decompose()
    if key == "packages":
        # interactive price builder -> the static price cards from the homepage
        pkb = main.select_one("#pk-builder")
        home_pk = copy_el(VIEWS["home"].select_one("#home-pk"))
        tr2 = home_pk.select_one(".tr2")
        hs = home_pk.select(".hsvc")
        box = BeautifulSoup('<div class="pk-static"></div>', "html.parser")
        h2 = home_pk.select_one(".shead h2")  # "Packages", for the outline only
        h2["class"] = ["vh"]
        box.div.append(h2)
        box.div.append(tr2)
        for h in hs:
            box.div.append(h)
        pkb.replace_with(box)
        # the home services are already in the static cards above
        for el in main.select("#pk-homesec"):
            el.decompose()
        # with that section gone, its links go to the home services page
        for el in main.select('a[href="#pk-homesec"]'):
            el["href"] = "/your-home/"
        for el in main.select(".itabs, .fitmark"):
            el.decompose()
        for p in main.select(".incp"):
            for a in ("role", "aria-labelledby", "hidden"):
                if p.has_attr(a):
                    del p[a]
            p["style"] = "margin-bottom:48px"
        for sec in main.select("section.incl"):
            sec["style"] = "margin-top:64px"
    if key == "returning":
        for el in main.select(".yseg"):
            el.decompose()
        for y in main.select(".yr"):
            if "act" not in y["class"]:
                y["class"].append("act")
    if key == "guides":
        for el in main.select(".gsearch, #filters, #gempty"):
            el.decompose()
    if key == "contact":
        form = main.select_one("form#form")
        cta = copy_el(HEADER.select_one("a.btn.cta"))
        a = cta.a
        a["class"] = ["btn"]
        a["href"] = "#contact"  # -> /#contact (the booking form on the homepage)
        note = copy_el(BAND.select_one("p.note"))
        box = BeautifulSoup('<div class="cform"><div class="acts"></div></div>', "html.parser")
        box.select_one(".acts").append(a)
        box.div.append(note)
        form.replace_with(box)
    for b in main.select("button.wcard, button.lchip"):
        b.name = "div"
        for a in ("type", "aria-pressed"):
            if b.has_attr(a):
                del b[a]
    fill_generated(main, lang)
    return main


def post_main(gid, lang):
    pv = BeautifulSoup('<main id="postview"><div class="pv"><div id="posts"></div></div></main>', "html.parser")
    back = copy_el(soup.select_one("#postview a.back"))
    pv.select_one(".pv").insert(0, back)
    art = copy_el(POSTS[gid])
    a = art.article
    del a["hidden"]
    a.select_one(".lede").insert_after(guide_meta_p(POSTS[gid], lang))
    # outline: a guide whose sections are <h3> with no <h2> above them
    for body in a.select(".body"):
        first = body.find(["h2", "h3"])
        if first is not None and first.name == "h3":
            for h in body.find_all("h3"):
                h.name = "h2"
                h["class"] = (h.get("class") or []) + ["h3r"]
    pv.select_one("#posts").append(a)
    ids = list(POSTS)
    i = ids.index(gid)
    nav = BeautifulSoup('<nav class="pn" aria-label="%s"></nav>' % ("More guides" if lang == "en" else "מדריכים נוספים"),
                        "html.parser")
    for el_id, other, lbl in (("prev", ids[i - 1] if i > 0 else None, ("Previous guide", "המדריך הקודם")),
                              ("next", ids[i + 1] if i + 1 < len(ids) else None, ("Next guide", "המדריך הבא"))):
        if other:
            nav.nav.append(BeautifulSoup('<a id="%s" href="#%s"><small>%s</small><span>%s</span></a>'
                                         % (el_id, other, lbl[0] if lang == "en" else lbl[1],
                                            guide_h1_html(other, lang)), "html.parser"))
    pv.select_one(".pv").append(nav)
    disc = soup.select_one("#postview p.disc")          # the legal/tax footnote, last on every guide
    if disc is not None:
        pv.select_one(".pv").append(copy_el(disc))
    fill_generated(pv, lang)
    return pv.main


# ---------------------------------------------------------------- metadata --
def page_title_desc(key, lang):
    if key in GUIDES:
        post = POSTS[key]
        h1 = lang_text(post.h1, lang)
        lede = lang_text(post.select_one(".lede"), lang)
        if len(lede) < 110:
            # add the guide's opening paragraphs or list items, word for word, in whole sentences
            body = post.select_one(".body." + lang)
            more = []
            if body is not None:
                for el in body.find_all(["p", "li"])[:4]:
                    more.append(lang_text(el, lang))
            lede = sent_desc(lede + " " + " ".join(more))
        t = GUIDES[key][1] if (lang == "en" and GUIDES[key][1]) else h1
        return t, lede, h1
    path, t_en, d_en = PAGES[key]
    if key == "about":
        h1 = lang_text(about_sec.find("h2"), lang)
        if lang == "en":
            return t_en, d_en, h1
        foot = lang_text(BAND.select_one("footer.foot p"), "he")
        return HE_TITLES["about"], foot, h1
    v = VIEWS[key]
    h1 = lang_text(v.find("h1"), lang)
    if lang == "en":
        return t_en, d_en or v.get("data-desc"), h1
    lead = v.select_one("p.lead")
    return HE_TITLES.get(key, h1), lang_text(lead, "he"), h1


def clip(s, n=158):
    s = s.strip()
    if len(s) <= n:
        return s
    cut = s[:n].rsplit(" ", 1)[0].rstrip(",;:.")
    return cut + "…"

def guide_dates(key):
    """(published, modified) for a guide: modified is the 'Checked on' date on the guide, if later."""
    pub = PUBLISHED.get(key, LASTMOD)
    mod = pub
    chk = POSTS[key].select_one(".chk")
    m = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", chk.get_text() if chk else "")
    if m:
        mod = max(pub, "%s-%s-%s" % (m.group(3), m.group(2), m.group(1)))
    return pub, mod


def sent_desc(text, n=158):
    """Whole sentences that fit in n characters; no ellipsis."""
    text = " ".join(text.split())
    parts = re.split(r"(?<=[.!?])\s+", text)
    out = ""
    for p in parts:
        cand = (out + " " + p).strip()
        if len(cand) > n:
            if len(out) >= 110:
                break
            continue  # skip a sentence that doesn't fit, try the next whole one
        out = cand
    return out or clip(text, n)



def org_node():
    return json.loads(json.dumps(ORG_LD))


def person_node():
    return {
        "@type": "Person", "@id": SITE + "/#asaf", "name": "Asaf Mimon", "alternateName": "אסף מימון",
        "jobTitle": "Founder, licensed real-estate broker in Israel",
        "image": SITE + "/img/assaf.jpg", "url": SITE + "/about/",
        "worksFor": {"@id": SITE + "/#org"}, "knowsLanguage": ["en", "he"],
        "homeLocation": {"@type": "Place", "name": "Tel Aviv"},
    }


def answer_text(p):
    """FAQ answer without its trailing 'read more' link."""
    c = copy_el(p)
    for a in c.find_all("a"):
        a.decompose()
    return text_of(c)


def faq_node(main, lang, url):
    qs = []
    for d in main.select(".faq details"):
        q = text_of(d.summary)
        a = answer_text(d.find("p"))
        if q and a:
            qs.append({"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}})
    if not qs:
        return None
    return {"@type": "FAQPage", "@id": url + "#faq", "inLanguage": lang, "mainEntity": qs}


def jsonld(key, lang, title, desc, h1, main):
    url = SITE + p_for(key, lang)
    crumbs = [{"name": BRAND, "item": SITE + "/"}]
    if key in GUIDES:
        crumbs.append({"name": "Guides" if lang == "en" else "מדריכים", "item": SITE + p_for("guides", lang)})
    crumbs.append({"name": h1, "item": url})
    bc = {"@type": "BreadcrumbList", "@id": url + "#breadcrumb",
          "itemListElement": [dict(c, **{"@type": "ListItem", "position": i + 1}) for i, c in enumerate(crumbs)]}
    page_type = {"contact": "ContactPage", "about": "AboutPage", "guides": "CollectionPage"}.get(key, "WebPage")
    page = {"@type": page_type, "@id": url + "#webpage", "url": url, "name": title, "description": desc,
            "inLanguage": lang, "isPartOf": {"@id": SITE + "/#site"}, "breadcrumb": {"@id": url + "#breadcrumb"},
            "about": {"@id": SITE + "/#org"}, "dateModified": guide_dates(key)[1] if key in GUIDES else LASTMOD}
    graph = [org_node(), {"@type": "WebSite", "@id": SITE + "/#site", "url": SITE + "/", "name": BRAND,
                          "inLanguage": ["en", "he"], "publisher": {"@id": SITE + "/#org"}}, page, bc]
    if key in GUIDES:
        page["mainEntity"] = {"@id": url + "#article"}
        graph.append({"@type": "Article", "@id": url + "#article", "headline": h1[:110], "description": desc,
                      "inLanguage": lang, "url": url, "mainEntityOfPage": {"@id": url + "#webpage"},
                      "author": {"@id": SITE + "/#org"}, "publisher": {"@id": SITE + "/#org"},
                      "datePublished": guide_dates(key)[0], "dateModified": guide_dates(key)[1],
                      "image": SITE + "/img/og.jpg",
                      "articleSection": CATS[POSTS[key]["data-cat"]][0 if lang == "en" else 1]})
    if key == "about":
        page["mainEntity"] = {"@id": SITE + "/#asaf"}
        graph.append(person_node())
    if key == "packages" or key in GUIDES:
        f = faq_node(main, lang, url)
        if f:
            graph.append(f)
    if key == "guides":
        graph.append({"@type": "ItemList", "@id": url + "#list", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "url": SITE + p_for(g, lang), "name": lang_text(POSTS[g].h1, lang)}
            for i, g in enumerate(POSTS)]})
    return json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, separators=(",", ":"))


# ------------------------------------------------------------------- chrome --
def chrome(lang, key):
    """Header, menu, band+footer, guide popup and bottom bar for a static page."""
    hdr = copy_el(HEADER)
    ms = copy_el(MSHEET)
    band = copy_el(BAND)
    pop = copy_el(LEAD_POP)
    bbar = copy_el(BBAR)
    for part in (hdr, ms, band, pop, bbar):
        strip_lang(part, lang)
        drop_interactive(part)
        fix_links(part, lang, key)
    # language switch: links to the same page in the other language
    g = hdr.select_one(".lang")
    for b in g.find_all("button"):
        l = b["data-l"]
        a = hdr.new_tag("a", href=p_for(key, l) if key else ("/" if l == "en" else p_for("guides", "he")))
        a["lang"] = l
        a["hreflang"] = l
        a["data-l"] = l
        a["class"] = ["lsw"]
        if l == lang:
            a["aria-current"] = "true"
        for c in list(b.contents):
            a.append(c.extract())
        b.replace_with(a)
    # mark the current section in the nav
    navkey = "guides" if key in GUIDES else key
    for a in hdr.select("[data-nav]") + ms.select("[data-nav]"):
        if a["data-nav"] == navkey:
            a["class"] = (a.get("class") or []) + ["on"]
            a["aria-current"] = "page"
    return hdr, ms, band, pop, bbar


STATIC_CSS = (".lang a.lsw{color:var(--mute);text-decoration:none;padding:0 4px;min-width:40px;min-height:36px;border-radius:999px;"
              "font-size:14px;font-weight:500;display:inline-flex;align-items:center;justify-content:center}"
              ".lang a.lsw[aria-current]{background:var(--raise);color:var(--ink);box-shadow:0 1px 3px rgb(11 50 84/.15),inset 0 0 0 1px var(--soft)}"
              ".pk-static{margin-bottom:64px}.pk-static .hsvc{margin-top:40px}"
              ".pk-static .tcard{text-decoration:none;color:inherit}"
              # same look as the <h3> these were promoted from
              ".post .body h2.h3r{font-size:clamp(20px,1.7vw,24px);line-height:1.22;font-weight:600;letter-spacing:-.015em;margin:0}"
              ".post .rules h2.h3r{font-size:21px;margin-bottom:8px}"
              "html[lang=he] .post .body h2.h3r{line-height:1.3;letter-spacing:-.01em}")

STATIC_JS = ("(function(){var d=document,l=d.documentElement.lang;try{localStorage.setItem('kg-lang',l)}catch(e){}"
             "var b=d.getElementById('menu-b'),m=d.getElementById('msheet'),x=d.getElementById('menu-x');"
             "function t(o){if(!m)return;m.hidden=!o;d.body.classList.toggle('menu-open',o);if(b)b.setAttribute('aria-expanded',o?'true':'false');if(o&&x)x.focus();else if(b)b.focus()}"
             "if(b)b.addEventListener('click',function(){t(true)});if(x)x.addEventListener('click',function(){t(false)});"
             "d.addEventListener('keydown',function(e){if(!m||m.hidden)return;if(e.key==='Escape'){t(false);return}"
             "if(e.key==='Tab'){var f=[].filter.call(m.querySelectorAll('a[href],button'),function(x){return x.offsetParent});if(!f.length)return;"
             "var a=f[0],z=f[f.length-1],c=d.activeElement;if(e.shiftKey&&(c===a||!m.contains(c))){e.preventDefault();z.focus()}"
             "else if(!e.shiftKey&&(c===z||!m.contains(c))){e.preventDefault();a.focus()}}});"
             "d.querySelectorAll('a.lsw').forEach(function(a){a.addEventListener('click',function(){try{localStorage.setItem('kg-lang',a.dataset.l)}catch(e){}})})})();"
             "(function(){var D=document.getElementById('doors');if(!D||!('IntersectionObserver' in window))return;function go(){var b=D.getBoundingClientRect(),cx=b.left+b.width/2,cy=b.top+b.height/2;D.querySelectorAll('.door').forEach(function(d){var r=d.getBoundingClientRect();d.style.setProperty('--dx',Math.round(cx-(r.left+r.width/2))+'px');d.style.setProperty('--dy',Math.round(cy-(r.top+r.height/2))+'px')});D.classList.add('one')}var io=new IntersectionObserver(function(es){if(es[0].isIntersecting){io.disconnect();setTimeout(go,2400)}},{threshold:.6});io.observe(D)})();")


def head_html(lang, title, desc, canonical, alternates, ld, og_type="website", robots="index,follow,max-image-preview:large"):
    full_title = "%s | %s" % (title, BRAND)
    alt = "".join('<link rel="alternate" hreflang="%s" href="%s">\n' % (h, u) for h, u in alternates)
    return """<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{t}</title>
<meta name="description" content="{d}">
<meta name="robots" content="{robots}">
{canon}{alt}<meta property="og:type" content="{ogt}">
<meta property="og:site_name" content="NestIsrael">
<meta property="og:title" content="{t}">
<meta property="og:description" content="{d}">
{ogurl}<meta property="og:image" content="{site}/img/og.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="NestIsrael, relocation concierge and guides for moving to Israel, beside an illustration of a white Bauhaus building in Tel Aviv">
<meta property="og:locale" content="{loc}">
<meta property="og:locale:alternate" content="{loc2}">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{icon}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="{fonts}" rel="stylesheet">
<link rel="stylesheet" href="/assets/site.css?v={cv}">
<style>{scss}</style>
<script src="/assets/pixel.js" defer></script>
<script src="/assets/source.js" defer></script>
{ld}</head>""".format(
        t=html.escape(full_title, quote=True), d=html.escape(desc, quote=True), robots=robots,
        canon=('<link rel="canonical" href="%s">\n' % canonical) if canonical else "",
        alt=alt, ogt=og_type, ogurl=('<meta property="og:url" content="%s">\n' % canonical) if canonical else "",
        site=SITE, loc="en_US" if lang == "en" else "he_IL", loc2="he_IL" if lang == "en" else "en_US",
        icon=ICON, fonts=FONTS, cv=CSS_V, scss=STATIC_CSS,
        ld=('<script type="application/ld+json">%s</script>\n' % ld.replace("</", "<\\/")) if ld else "")


def page_html(lang, key, main, title, desc, ld, og_type="website", canonical=True, robots=None):
    hdr, ms, band, pop, bbar = chrome(lang, key)
    # NESTR: links in the popup are root-absolute; the view drives the popup's timed opening
    view = "post" if key in GUIDES else key
    lead_js = "window.NESTR=1;\n" + LEAD_JS.replace(LEAD_VIEW, json.dumps(view))
    strip_lang(main, lang)
    drop_interactive(main)
    fix_links(main, lang, key)
    # skip link targets the page's <main>
    main["id"] = main.get("id") or "main"
    main["tabindex"] = "-1"  # so the skip link moves focus, not only the scroll position
    skip = '<a class="skip" href="#%s">%s</a>' % (main["id"], "Skip to content" if lang == "en" else "דלגו לתוכן")
    sprite = str(SPRITE)
    if key:
        alternates = [("en", SITE + p_for(key, "en")), ("he", SITE + p_for(key, "he")),
                      ("x-default", SITE + p_for(key, "en"))]
        canon = SITE + p_for(key, lang)
    else:
        alternates, canon = [], None
    head = head_html(lang, title, desc, canon if canonical else None, alternates if canonical else [], ld, og_type,
                     robots or "index,follow,max-image-preview:large")
    return ("<!DOCTYPE html>\n<!-- Generated by tools/build_pages.py from index.html. Do not edit by hand. -->\n"
            '<html lang="{l}" dir="{d}">\n{head}\n<body>\n{skip}\n{sprite}\n{hdr}\n{ms}\n{main}\n{band}\n{pop}\n{bbar}\n'
            "<script>{js}</script>\n<script>\n{lead_js}\n</script>\n</body>\n</html>\n").format(
        l=lang, d="rtl" if lang == "he" else "ltr", head=head, skip=skip, sprite=sprite, hdr=hdr, ms=ms,
        main=main, band=band, pop=pop, bbar=bbar, js=STATIC_JS, lead_js=lead_js)


# ------------------------------------------------------------- llms (text) --
def md_text(el):
    """Very small HTML -> Markdown-ish text for llms-full.txt."""
    out = []

    def walk(n):
        if isinstance(n, NavigableString):
            out.append(str(n))
            return
        if not isinstance(n, Tag) or n.name in ("script", "style", "svg", "button", "form", "nav"):
            return
        if n.get("aria-hidden") == "true" or "vh" in (n.get("class") or []):
            return
        if "hrow" in (n.get("class") or []) or n.name == "bdi":
            out.append(" " + text_of(n) + " ")
            return
        if n.name in ("h1", "h2", "h3", "h4"):
            out.append("\n\n" + "#" * (int(n.name[1]) + 1) + " " + text_of(n) + "\n\n")
            return
        if n.name == "li":
            out.append("\n- ")
        if n.name in ("p", "div", "section", "ul", "ol", "table", "details", "summary", "tr", "figure"):
            out.append("\n")
        if n.name == "a" and n.get("href", "").startswith(("http", "/")):
            t = text_of(n)
            href = n["href"] if n["href"].startswith("http") else SITE + n["href"]
            if t:
                out.append("[%s](%s)" % (t, href))
            return
        if n.name in ("td", "th"):
            out.append(" | ")
        for c in n.children:
            walk(c)
        if n.name in ("p", "div", "li", "tr", "summary"):
            out.append("\n")

    walk(el)
    s = "".join(out)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r" *\n *", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


# -------------------------------------------------------------------- build --
def build():
    write("assets/site.css", "/* Generated by tools/build_pages.py from index.html + refine.css. Do not edit. */\n" + CSS)
    urls = []  # (key, lang)
    full_txt = []
    summaries = {}
    for key in all_keys():
        for lang in LANGS:
            if key in GUIDES:
                main = post_main(key, lang)
                og = "article"
            else:
                main = view_main(key, lang)
                og = "website"
            title, desc, h1 = page_title_desc(key, lang)
            desc = clip(desc)
            # JSON-LD from the language-stripped content
            tmp = copy_el(main)
            strip_lang(tmp, lang)
            ld = jsonld(key, lang, title, desc, h1, tmp)
            doc = page_html(lang, key, main, title, desc, ld, og)
            out = p_for(key, lang).strip("/") + "/index.html"
            write(out, doc)
            urls.append((key, lang))
            if lang == "en":
                summaries[key] = (title, desc)
                txt = md_text(BeautifulSoup(doc, "html.parser").find(id=main["id"]) or main)
                full_txt.append("\n\n---\n\n# %s\nURL: %s%s\n\n%s" % (title, SITE, p_for(key, "en"), txt))

    # 404 page (any unknown URL on GitHub Pages)
    nf = BeautifulSoup(
        '<main class="view" id="nf"><section class="sec phead"><div class="in g12"><div class="c7">'
        '<h1 class="title">Page not found</h1><p class="lead" lang="he" dir="rtl" style="margin-top:16px">הדף לא נמצא</p>'
        '</div><div class="c5"><ul class="rows glist" id="nf-links"></ul></div></div></section></main>', "html.parser")
    links = nf.select_one("#nf-links")
    for href, lbl in [("/", BRAND), (p_for("guides", "en"), lang_text(VIEWS["guides"].h1, "en")),
                      (p_for("guides", "he"), lang_text(VIEWS["guides"].h1, "he")),
                      (p_for("packages", "en"), lang_text(VIEWS["packages"].h1, "en")),
                      ("/#contact", lang_text(HEADER.select_one("a.btn.cta"), "en"))]:
        links.append(BeautifulSoup('<li><a href="%s">%s</a></li>' % (href, html.escape(lbl)), "html.parser"))
    write("404.html", page_html("en", None, nf.main, "Page not found", "Page not found.", None,
                                canonical=False, robots="noindex"))

    # sitemap
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">',
          "<url><loc>%s/</loc><lastmod>%s</lastmod></url>" % (SITE, LASTMOD)]
    for key, lang in urls:
        alts = "".join('<xhtml:link rel="alternate" hreflang="%s" href="%s%s"/>' % (h, SITE, p_for(key, l))
                       for h, l in (("en", "en"), ("he", "he"), ("x-default", "en")))
        lm = guide_dates(key)[1] if key in GUIDES else LASTMOD
        sm.append("<url><loc>%s%s</loc><lastmod>%s</lastmod>%s</url>" % (SITE, p_for(key, lang), lm, alts))
    priv = subprocess.run(["git", "log", "-1", "--format=%cs", "--", "privacy.html"], cwd=ROOT,
                          capture_output=True, text=True).stdout.strip() or LASTMOD
    sm.append("<url><loc>%s/privacy.html</loc><lastmod>%s</lastmod></url>" % (SITE, priv))
    if os.path.exists(os.path.join(ROOT, "accessibility.html")):
        acc = subprocess.run(["git", "log", "-1", "--format=%cs", "--", "accessibility.html"], cwd=ROOT,
                             capture_output=True, text=True).stdout.strip() or LASTMOD
        sm.append("<url><loc>%s/accessibility.html</loc><lastmod>%s</lastmod></url>" % (SITE, acc))
    sm.append("</urlset>")
    write("sitemap.xml", "\n".join(sm) + "\n")

    # robots.txt
    bots = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-User", "Claude-SearchBot",
            "anthropic-ai", "PerplexityBot", "Perplexity-User", "Google-Extended", "Googlebot", "Bingbot",
            "Applebot", "Applebot-Extended", "CCBot", "meta-externalagent", "DuckAssistBot", "MistralAI-User"]
    rb = ["# nestisrael.com: everything public may be crawled, including by AI search and assistants."]
    for b in bots:
        rb += ["", "User-agent: %s" % b, "Allow: /"]
    rb += ["", "User-agent: *", "Allow: /", "", "Sitemap: %s/sitemap.xml" % SITE]
    write("robots.txt", "\n".join(rb) + "\n")

    # llms.txt
    foot = BAND.select_one("footer.foot p")
    lines = ["# NestIsrael", "",
             "> " + ORG_LD["description"], "",
             lang_text(foot, "en"), "",
             "Website: %s/ (English and Hebrew). Free 20-minute intro call: %s/#contact. WhatsApp: %s." % (SITE, SITE, PHONE),
             "Address: %s, %s, Israel." % (ORG_LD["address"]["streetAddress"], ORG_LD["address"]["addressLocality"]),
             "",
             "## Key facts", ""]
    for li in KEY_FACTS():
        lines.append("- " + li)
    lines += ["", "## Pages", ""]
    for k in PAGES:
        t, d = summaries[k]
        lines.append("- [%s](%s%s): %s" % (t, SITE, p_for(k, "en"), d))
    lines += ["", "## Guides", ""]
    for k in GUIDES:
        t, d = summaries[k]
        lines.append("- [%s](%s%s): %s" % (lang_text(POSTS[k].h1, "en"), SITE, p_for(k, "en"), d))
    lines += ["", "## Hebrew", "",
              "Every page above also exists in Hebrew under %s/he/ (for example %s%s)." % (SITE, SITE, p_for("guides", "he")),
              "", "## Optional", "",
              "- [Full text of all pages](%s/llms-full.txt)" % SITE,
              "- [Privacy policy](%s/privacy.html)" % SITE,
              "- [Accessibility statement](%s/accessibility.html)" % SITE]
    write("llms.txt", "\n".join(lines) + "\n")
    write("llms-full.txt", "# NestIsrael: full text of the website (English)\n\n> "
          + ORG_LD["description"] + "\n" + "".join(full_txt) + "\n")

    update_index()
    print("built %d pages, lastmod %s" % (len(urls), LASTMOD))


def ORG_SUMMARY_EL():
    return VIEWS["home"].select_one(".hero p.lead")


def KEY_FACTS():
    """Facts quoted from the site (homepage package cards, home services, FAQ)."""
    facts = []
    pk = VIEWS["home"].select_one("#home-pk")
    for c in pk.select(".tcard"):
        facts.append("%s (%s): %s. %s." % (lang_text(c.h3, "en"), lang_text(c.select_one("p.mute"), "en"),
                                          lang_text(c.select_one(".tprice"), "en"),
                                          lang_text(c.select_one("p.small"), "en")))
    for r in pk.select(".hrow"):
        s = r.find_all("span", recursive=False)
        facts.append("%s: %s." % (lang_text(s[0], "en"), lang_text(s[1], "en")))
    for d in VIEWS["packages"].select(".faq details")[:5]:
        c = copy_el(d.find("p"))
        for a in c.find_all("a"):
            a.decompose()
        facts.append("%s %s" % (lang_text(d.summary, "en"), lang_text(c, "en")))
    facts.append(lang_text(VIEWS["how"].select_one("#how-we-work .lines p"), "en"))
    facts.append(lang_text(pk.select_one(".pfoot p"), "en"))
    return [re.sub(r"\s+([,.])", r"\1", f) for f in facts]


# ------------------------------------------------------- index.html update --
INDEX_KEEP_HASH = {"contact"}
MARK_A = "<!-- static-paths:start (generated by tools/build_pages.py) -->"
MARK_B = "<!-- static-paths:end -->"


def update_index():
    """Give the homepage real links to the static pages, keeping hash routing.

    - every <a href="#key"> for a page key becomes <a href="/path/">
    - a small script (between the markers) maps those paths back to #key on
      click, so the app still routes by hash exactly as before
    - the three places where the script builds guide links use the same map
    """
    s = read("index.html")
    orig = s
    en_map = {k: p_for(k, "en") for k in all_keys()}
    # CTAs to #contact keep opening the booking form on the homepage
    link_map = {k: v for k, v in en_map.items() if k not in INDEX_KEEP_HASH}
    block = (MARK_A + "\n<script>window.NESTP=%s;\n"
             "document.addEventListener('click',function(e){if(e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;"
             "var a=e.target.closest&&e.target.closest('a[href^=\"/\"]');if(!a||a.target||a.hasAttribute('download'))return;"
             "var u=new URL(a.href,location.href);if(u.origin!==location.origin)return;var k=null;"
             "for(var x in NESTP){if(NESTP[x]===u.pathname){k=x;break;}}if(!k)return;"
             "e.preventDefault();var h='#'+(u.hash?u.hash.slice(1):k);if(window.Nest&&Nest.go)Nest.go(h);else location.hash=h;});</script>\n"
             + MARK_B) % json.dumps(en_map, separators=(",", ":"))
    if MARK_A in s:
        s = re.sub(re.escape(MARK_A) + r".*?" + re.escape(MARK_B), lambda m: block, s, count=1, flags=re.S)
    else:
        anchor = "<script>\n{\n/* ---------- language ---------- */"
        assert s.count(anchor) == 1, "main script anchor not found"
        s = s.replace(anchor, block + "\n" + anchor, 1)

    # static <a href="#key"> in the markup (not inside <script>)
    head_end = s.index("</head>")
    body_start = s.index("<body")
    script_start = s.index(MARK_A)
    part = s[body_start:script_start]

    def rep(m):
        k = m.group(2)
        return m.group(1) + en_map[k] + m.group(3)

    keys = "|".join(re.escape(k) for k in sorted(link_map, key=len, reverse=True))
    part2 = re.sub(r'(<a\b[^>]*?\bhref=")#(%s)(")' % keys, rep, part)
    s = s[:body_start] + part2 + s[script_start:]

    # links the script builds for guides
    js_reps = [
        ("'<a class=\"it\" href=\"#'+a.id+'\"", "'<a class=\"it\" href=\"'+(window.NESTP&&NESTP[a.id]||'#'+a.id)+'\""),
        ("return '<li><a href=\"#'+id+'\">", "return '<li><a href=\"'+(window.NESTP&&NESTP[id]||'#'+id)+'\">"),
        ("el.href='#'+a.id;", "el.href=window.NESTP&&NESTP[a.id]||'#'+a.id;"),
    ]
    for old, new in js_reps:
        if new in s:
            continue
        assert s.count(old) == 1, "expected exactly one: %s" % old
        s = s.replace(old, new, 1)
    if s != orig:
        write("index.html", s)
        print("index.html: links and path map updated")


if __name__ == "__main__":
    build()
