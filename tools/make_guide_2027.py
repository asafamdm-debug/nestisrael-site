"""Build the short olim guide PDFs, 2027 edition: NestIsrael EN + HE, and the community (Flying Home) EN version.

Usage: python3 make_guide.py <site_dir> <out_dir>
Every chapter is taken from src/index.html, so the guide always matches the site.
"""
import copy, io, os, re, sys, html
from pathlib import Path
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

SITE = Path(sys.argv[1]); OUT = Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
HERE = Path(__file__).resolve().parent
FONTS = HERE / "guide-fonts"
DOMAIN = "https://nestisrael.com"

src = (HERE / "guide-2027-source.html").read_text()
soup = BeautifulSoup(src, "html.parser")
bp = (SITE / "tools/build_pages.py").read_text()
GUIDE_SLUG = dict(re.findall(r"'(guide-[\w-]+)': dict\(slug='([\w-]+)'", bp))
VIEW_SLUG = {"how": "how-it-works", "packages": "packages", "taxes": "tax-benefits",
             "returning": "returning-residents", "yourhome": "your-home", "contact": "contact",
             "guides": "guides", "about": "about", "home": ""}

CHAPTERS = ["guide-first-week", "TAXES", "guide-health", "guide-arnona", "guide-renting",
            "guide-buying", "guide-purchase-tax", "guide-shipping", "guide-driving", "guide-hebrew"]

T = {
    "en": dict(
        title="The new oleh’s guide<br>to Israel, 2027",
        sub="The dates, bills and benefits new olim miss,<br>step by step.",
        bar_l="2027 edition", bar_r="nestisrael.com",
        how="How to use this guide",
        how_p="This guide collects what new olim ask us most: what to do in the first week, the tax benefits you are entitled to, renting and buying a home, health insurance, arnona, shipping and your driver’s license. Most chapters list their sources.",
        inguide="In this guide",
        disc="* 2027 edition, prepared just before the year began. General information, based on the rules published by then. Rules and amounts can change during the year. This is not legal or tax advice: check your own case with a lawyer or an accountant.",
        tax_t="Tax benefits for new olim", tax_l="What new olim can get, with an example of the saving for each benefit.",
        sources="Sources",
        cta_t="Prefer someone to do it with you?",
        cta_p="We’re a relocation concierge for olim, returning residents and people moving for work. One case manager looks after your whole move, and your home in Israel is our specialty. You make the decisions, and we do the running around.",
        pk=[("Nest Solo", "Mostly online, with a case manager on WhatsApp. 1 or 2 months: $990 or $1,490, VAT included."),
            ("Nest Family", "Personal, hands-on support for the whole household. 3 or 6 months: $3,490 or $4,990, VAT included."),
            ("Your home", "Renting or buying through our brokerage: one month’s rent + VAT to rent, 2% of the price + VAT to buy, only with a signed brokerage order.")],
        btn="Book a free 20-minute intro call, in English or Hebrew", btn_href=DOMAIN + "/contact/",
        wa_l="WhatsApp", wa_t="Message us on WhatsApp", web_l="Website",
        pdf_title="The new oleh’s guide to Israel, 2027 | NestIsrael",
    ),
    "he": dict(
        title="המדריך לעולה<br>החדש, 2027",
        sub="המועדים, החיובים וההטבות שעולים<br>חדשים מפספסים, צעד אחר צעד.",
        bar_l="מהדורת 2027", bar_r="nestisrael.com",
        how="איך להשתמש במדריך",
        how_p="במדריך הזה ריכזנו את מה שעולים חדשים שואלים אותנו הכי הרבה: מה עושים בשבוע הראשון, אילו הטבות מס מגיעות לכם, שכירות וקניית דירה, ביטוח בריאות, ארנונה, משלוח חפצים ורישיון נהיגה. ברוב הפרקים יש בסוף רשימת מקורות.",
        inguide="במדריך",
        disc="* מהדורת 2027, הוכנה ממש לפני תחילת השנה. מידע כללי, לפי הכללים שפורסמו עד אז. כללים וסכומים יכולים להשתנות במהלך השנה. אין כאן ייעוץ משפטי או ייעוץ מס: כדאי לבדוק את המקרה שלכם עם עורך דין או רואה חשבון.",
        tax_t="הטבות מס לעולים חדשים", tax_l="מה מגיע לעולים חדשים, עם דוגמה לחיסכון בכל הטבה.",
        sources="מקורות",
        cta_t="מעדיפים שמישהו יעשה את הדברים יחד איתכם?",
        cta_p="אנחנו שירות קונסיירז׳ למעבר לישראל: לעולים, לתושבים חוזרים ולמי שעובר לארץ בשביל עבודה. מנהל תיק אחד אחראי על כל המעבר, וההתמחות שלנו היא הבית בישראל. אתם מחליטים, ואנחנו עושים בשבילכם את הריצות.",
        pk=[("מסלול סולו", "בעיקר אונליין, עם מנהל תיק בוואטסאפ. חודש או חודשיים: $990 או $1,490, כולל מע״מ."),
            ("מסלול משפחות", "ליווי אישי וצמוד לכל בני הבית. 3 או 6 חודשים: $3,490 או $4,990, כולל מע״מ."),
            ("הבית", "שכירות או קנייה דרך התיווך שלנו: חודש שכירות + מע״מ בשכירות, 2% מהמחיר + מע״מ בקנייה, רק עם הזמנת שירותי תיווך חתומה.")],
        btn="קבעו שיחת היכרות חינם של 20 דקות, באנגלית או בעברית", btn_href=DOMAIN + "/he/contact/",
        wa_l="וואטסאפ", wa_t="כתבו לנו בוואטסאפ", web_l="אתר",
        pdf_title="המדריך לעולה החדש, 2027 | NestIsrael",
    ),
}


def fix_links(node, lang, in_pdf):
    """Make every link absolute, or point it at its chapter inside the PDF."""
    pre = "/he" if lang == "he" else ""
    for a in node.select("a[href]"):
        h = a["href"]
        if h.startswith("#guide-"):
            gid = h[1:]
            a["href"] = "#ch-" + gid if gid in in_pdf else f"{DOMAIN}{pre}/guides/{GUIDE_SLUG.get(gid, '')}/"
        elif h.startswith("#"):
            v = h[1:]
            a["href"] = f"{DOMAIN}{pre}/{VIEW_SLUG[v]}/" if v in VIEW_SLUG and VIEW_SLUG[v] else DOMAIN + pre + "/"
        elif h.startswith("/guides/"):
            slug = h.strip("/").split("/")[-1]
            gid = next((g for g, s in GUIDE_SLUG.items() if s == slug), None)
            a["href"] = "#ch-" + gid if gid in in_pdf else DOMAIN + pre + h
        elif h.startswith("/"):
            a["href"] = DOMAIN + (pre if not h.startswith("/he/") else "") + h
        a.attrs.pop("target", None); a.attrs.pop("rel", None)
    return node


def sources_html(ols, lang):
    seen, items = set(), []
    for ol in ols:
        if ol is None:
            continue
        for a in ol.select("a[href]"):
            if a["href"] in seen:
                continue
            seen.add(a["href"])
            sp = a.select_one("span." + lang)
            txt = sp.get_text(" ", strip=True) if sp else a.get_text(" ", strip=True)
            items.append(f'<li><a href="{html.escape(a["href"])}" dir="auto">{html.escape(txt)}</a></li>')
    if not items:
        return ""
    return f'<div class="srcs"><p>{T[lang]["sources"]}</p><ol>{"".join(items)}</ol></div>'


def chapter(gid, n, lang, in_pdf):
    t = T[lang]
    if gid == "TAXES":
        v = soup.select_one('[data-view="taxes"]')
        grid0 = v.select_one("ul.txg")
        grid = copy.copy(grid0)
        note = grid0.find_next_sibling("p")
        g = soup.select_one("#guide-taxes-2026")
        body = copy.copy(g.select_one("div.body." + lang))
        parts = [str(fix_links(grid, lang, in_pdf))]
        if note is not None:
            parts.append(str(fix_links(copy.copy(note), lang, in_pdf)).replace('class="', 'class="cardnote '))
        parts.append(str(fix_links(body, lang, in_pdf)))
        title, lede = t["tax_t"], t["tax_l"]
        srcs = sources_html([g.select_one("ol.srcs")] + v.select("ol.srcs, ul.srcs, .srcs"), lang)
        anchor = "ch-TAXES"
    else:
        g = soup.select_one("#" + gid)
        title = g.select_one("h1 span." + lang).decode_contents()
        lede = g.select_one("p.lede span." + lang).decode_contents()
        body = fix_links(copy.copy(g.select_one("div.body." + lang)), lang, in_pdf)
        parts = [str(body)]
        srcs = sources_html([g.select_one("ol.srcs")], lang)
        anchor = "ch-" + gid
    return (title, f'''<section class="ch" id="{anchor}">
<p class="num">{n:02d}</p><h1>{title}</h1><p class="lede">{lede}</p>
{''.join(parts)}
{srcs}
</section>''')


CSS = """
@font-face{font-family:IS;src:url('%(f)s/IS-400.ttf');font-weight:400}
@font-face{font-family:IS;src:url('%(f)s/IS-500.ttf');font-weight:500}
@font-face{font-family:IS;src:url('%(f)s/IS-600.ttf');font-weight:600}
@font-face{font-family:Heebo;src:url('%(f)s/Heebo-400.ttf');font-weight:400}
@font-face{font-family:Heebo;src:url('%(f)s/Heebo-500.ttf');font-weight:500}
@font-face{font-family:Heebo;src:url('%(f)s/Heebo-600.ttf');font-weight:600}
@font-face{font-family:Heebo;src:url('%(f)s/Heebo-700.ttf');font-weight:700}
@font-face{font-family:Mar;src:url('%(f)s/Marcellus-Regular.ttf')}
@page{size:A4;margin:20mm 19mm 21mm}
@page :first{margin:0}
*{box-sizing:border-box}
html{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{margin:0;font-family:IS,Heebo,sans-serif;font-size:9.4pt;line-height:1.55;color:#0B3254}
html[lang=he] body{font-family:Heebo,IS,sans-serif;font-size:9.6pt}
html[lang=en] .he, html[lang=he] .en{display:none!important}
a{color:inherit}
.cover{position:relative;width:210mm;height:297mm;background:#FBFAF7;overflow:hidden;break-after:page}
.cover .in{position:absolute;inset:18mm 18mm auto 18mm}
.logo{font-family:Mar,serif;color:#0B3254;line-height:1;display:inline-block;text-align:center}
.logo b{display:block;font-weight:400;font-size:15pt;letter-spacing:.22em;margin-right:-.22em}
.logo i{display:block;font-style:normal;font-size:5.6pt;letter-spacing:.5em;margin-right:-.5em;margin-top:3px}
.cover h1{margin:17mm 0 0;font-size:31pt;line-height:1.08;font-weight:600;letter-spacing:-.02em;max-width:135mm}
html[lang=he] .cover h1{letter-spacing:0;font-weight:700}
.cover .sub{margin:6mm 0 0;font-size:12pt;line-height:1.6;color:#4A5E72}
.arch{position:absolute;left:17.5mm;width:168mm;top:154mm;bottom:20mm;border-radius:84mm 84mm 0 0;overflow:hidden;background:#dfe6ec}
.arch img{width:100%%;height:100%%;object-fit:cover;object-position:50%% 12%%;display:block}
.bar{position:absolute;left:0;right:0;bottom:0;height:20mm;background:#0B3254;color:#FBFAF7;display:flex;align-items:center;justify-content:space-between;padding:0 18mm;font-size:9pt}
.bar b{color:#E3AA3E;font-weight:500}
.toc{break-after:page}
h1,h2,h3{font-weight:600}
.toc h1{font-size:19pt;margin:0 0 5mm;letter-spacing:-.01em}
.toc>p{margin:0;color:#4A5E72;font-size:10pt;line-height:1.65}
.toc .k{margin:11mm 0 3mm;color:#B8801E;font-size:8.5pt;font-weight:600;letter-spacing:.04em}
.toc ol{list-style:none;margin:0;padding:0;border-top:1.4pt solid #0B3254}
.toc li{border-bottom:.6pt solid #D9E0E8}
.toc li a{display:flex;gap:9mm;padding:3.1mm 0;text-decoration:none;font-size:10.4pt}
.toc li a span:first-child{color:#B8801E;width:7mm;font-variant-numeric:tabular-nums}
.disc{margin-top:10mm;background:#EDF2F7;border-radius:4mm;padding:4.5mm 5mm;color:#4A5E72;font-size:8.6pt;line-height:1.6}
.ch{break-before:page}
.num{margin:0;color:#B8801E;font-size:8.5pt;font-weight:600}
.ch h1{margin:1.5mm 0 0;padding-bottom:3mm;border-bottom:1.6pt solid #0B3254;font-size:18pt;line-height:1.2;letter-spacing:-.01em}
html[lang=he] .ch h1,html[lang=he] .toc h1{letter-spacing:0;font-weight:700}
.lede{margin:3.5mm 0 2mm;color:#4A5E72;font-size:10.2pt;line-height:1.55}
.body h2{font-size:11.6pt;margin:6mm 0 1.6mm;break-after:avoid;line-height:1.3}
.body h3{font-size:10pt;margin:4mm 0 1mm;break-after:avoid}
.body p{margin:0 0 2.2mm}
.body ul,.body ol{margin:0 0 2.2mm;padding-inline-start:5mm}
.body li{margin:0 0 1.3mm;padding-inline-start:.6mm}
.body li::marker{color:#4A5E72}
.body b,.body strong{font-weight:600}
.body a{text-decoration:underline;text-decoration-color:#9fb0c1;text-underline-offset:1.5px}
.tw{margin:2mm 0 3mm;break-inside:auto}
table{width:100%%;border-collapse:collapse;font-size:8.8pt}
th{text-align:start;font-weight:500;color:#4A5E72;background:#EDF2F7;padding:1.8mm 2.4mm;font-size:8.2pt}
td{padding:1.8mm 2.4mm;border-bottom:.6pt solid #D9E0E8;vertical-align:top}
tr{break-inside:avoid}
td[lang=he]{font-family:Heebo,sans-serif}
.note,.mute{color:#4A5E72}
.txg{list-style:none;margin:5mm 0 0;padding:0;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:4mm;width:calc(100%% - 1.5pt)}
.txc{border:.7pt solid #D9E0E8;border-radius:3.5mm;padding:4.2mm 4.5mm;break-inside:avoid;display:flex;flex-direction:column;gap:1.4mm;background:#fff}
.txc h3{margin:0;font-size:8pt;font-weight:500;color:#4A5E72}
.txb{margin:0;font-size:11.2pt;font-weight:600;line-height:1.3}
.txc .mute{margin:0;font-size:8.7pt;line-height:1.55}
.txe{margin:1.6mm 0 0;padding:2.6mm 3mm;border-radius:2.4mm;background:#FBEFD6;font-size:8.5pt;line-height:1.5}
.txc a{font-size:8.6pt;margin-top:1mm}
.cardnote{margin:3mm 0 4mm;color:#4A5E72;font-size:8pt}
.srcs{margin-top:6mm;padding-top:2.6mm;border-top:.6pt solid #D9E0E8;font-size:7.6pt;color:#4A5E72;break-inside:avoid}
.srcs p{margin:0 0 1mm;font-weight:600;color:#0B3254}
.srcs ol{margin:0;padding-inline-start:4.5mm}
.srcs li{margin:0 0 .5mm}
.srcs a{text-decoration:none}
.cta{break-before:page}
.cta .box{background:#0B3254;color:#FBFAF7;border-radius:4.5mm;padding:8mm 8mm 8.5mm}
.cta h1{margin:0 0 3.5mm;font-size:18pt;font-weight:600}
.cta .box p{margin:0;color:#D7DFE7;font-size:10pt;line-height:1.65}
.pk{margin-top:5mm;border:.7pt solid #D9E0E8;border-radius:3.5mm;padding:4mm 5mm}
.pk b{display:block;font-size:10.4pt;font-weight:600;margin-bottom:1mm}
.pk span{color:#4A5E72;font-size:9pt}
.btn{display:inline-block;margin-top:8mm;background:#E3AA3E;color:#0B3254;text-decoration:none;font-weight:600;font-size:10pt;padding:3.4mm 6.5mm;border-radius:20mm}
.contact{margin-top:6mm;font-size:9.6pt;line-height:1.9}
.contact a{text-decoration:underline;text-underline-offset:1.5px}
.cta .disc{margin-top:9mm}
.ch img,.ch figure,.ch .figbars{display:none}
"""


def build(lang, community=False):
    t = dict(T[lang])
    if community:
        t.update(bar_r="Prepared by NestIsrael", pdf_title="The new oleh’s guide to Israel, 2027")
    logo = ('<div style="font-size:11pt;font-weight:600">Flying Home <span style="font-weight:400;color:#4A5E72">· Planning your move to Israel</span></div>'
            if community else '<div class="logo"><b>NEST</b><i>ISRAEL</i></div>')
    in_pdf = set(CHAPTERS)
    chs = [chapter(g, i + 1, lang, in_pdf) for i, g in enumerate(CHAPTERS)]
    toc = "".join(f'<li><a href="#ch-{g}"><span>{i + 1:02d}</span><span>{c[0]}</span></a></li>'
                  for i, (g, c) in enumerate(zip(CHAPTERS, chs)))
    pk = "".join(f'<div class="pk"><b>{a}</b><span>{b}</span></div>' for a, b in t["pk"])
    img = (SITE / "img/telaviv.jpg").resolve().as_uri()
    cta = '' if community else f'''<section class="cta"><div class="box"><h1>{t["cta_t"]}</h1><p>{t["cta_p"]}</p></div>{pk}
<a class="btn" href="{t["btn_href"]}">{t["btn"]}</a>
<div class="contact">{t["wa_l"]}: <a href="https://wa.me/972545881225">{t["wa_t"]}</a><br>{t["web_l"]}: <a href="{DOMAIN}{'/he/' if lang == 'he' else '/'}">nestisrael.com</a></div>
<div class="disc">{t["disc"]}</div></section>'''
    doc = f'''<!DOCTYPE html><html lang="{lang}" dir="{'rtl' if lang == 'he' else 'ltr'}"><head><meta charset="utf-8">
<title>{html.escape(t["pdf_title"])}</title><style>{CSS % {"f": FONTS.resolve().as_uri()}}</style></head><body>
<div class="cover"><div class="in">{logo}
<h1>{t["title"]}</h1><p class="sub">{t["sub"]}</p></div>
<div class="arch"><img src="{img}" alt=""></div>
<div class="bar"><span>{t["bar_l"]}</span><b>{t["bar_r"]}</b></div></div>
<section class="toc"><h1>{t["how"]}</h1><p>{t["how_p"]}</p><p class="k">{t["inguide"]}</p><ol>{toc}</ol>
<div class="disc">{t["disc"]}</div></section>
{"".join(c[1] for c in chs)}
{cta}
</body></html>'''
    hp = OUT / f"guide-{lang}{'-community' if community else ''}.html"
    hp.write_text(doc)
    return hp


def stamp(raw, final, title, lang, foot="NestIsrael"):
    pdfmetrics.registerFont(TTFont("IS", str(FONTS / "InstrumentSans-Regular-static.ttf")))
    r = PdfReader(io.BytesIO(raw)); w = PdfWriter()
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=A4)
    for i in range(len(r.pages)):
        if i > 0:
            c.setFont("IS", 7); c.setFillColorRGB(0.37, 0.44, 0.51)
            c.drawString(19 * mm, 10.5 * mm, foot)
            c.drawRightString(A4[0] - 19 * mm, 10.5 * mm, str(i + 1))
        c.showPage()
    c.save(); buf.seek(0)
    ov = PdfReader(buf)
    for i, p in enumerate(r.pages):
        if i > 0:
            p.merge_page(ov.pages[i])
        w.add_page(p)
    for p in w.pages:
        p.compress_content_streams(level=9)
    w.compress_identical_objects(remove_identicals=True, remove_orphans=True)
    w.add_metadata({"/Title": title, "/Author": "NestIsrael", "/Subject": "Guide for new olim, 2027 edition"})
    with open(final, "wb") as f:
        w.write(f)
    return len(r.pages)


with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=os.environ.get("CHROME") or None, args=["--no-sandbox"])
    for lang, name, com in [("en", "NestIsrael-Olim-Guide-2027-EN.pdf", False), ("he", "NestIsrael-Olim-Guide-2027-HE.pdf", False),
                            ("en", "New-Oleh-Guide-2027-EN.pdf", True)]:
        hp = build(lang, com)
        pg = b.new_page()
        pg.goto(hp.resolve().as_uri()); pg.wait_for_timeout(400)
        pg.evaluate("document.fonts.ready")
        raw = pg.pdf(format="A4", print_background=True, prefer_css_page_size=True)
        n = (stamp(raw, OUT / name, "The new oleh’s guide to Israel, 2027", lang, "The new oleh's guide to Israel") if com
             else stamp(raw, OUT / name, T[lang]["pdf_title"], lang))
        print(name, n, "pages")
    b.close()
