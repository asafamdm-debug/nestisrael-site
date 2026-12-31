#!/usr/bin/env python3
"""Build crawlable static pages for nestisrael.com FROM src/index.html.

src/index.html is the editable source: a single-page app where every view and
guide lives in one file and is shown by hash (#packages, #guide-health ...).
Search engines ignore hash fragments, so this script turns each view and guide
into its own real URL, in English and in Hebrew, with the text in the HTML (no
JavaScript needed).

Run from the repo root after any copy edit to src/index.html:

    python3 tools/build_pages.py

It (re)writes:
  - one hub page per guide category (HUBS), e.g. guides/renting-and-buying/
  - one folder per page, e.g. guides/health-fund-bituach-leumi/index.html,
    and the Hebrew version under he/ (he/guides/.../index.html), plus the
    Hebrew home page he/index.html and the editorial page about/editorial/
  - index.html: the public homepage, i.e. the app from src/index.html without
    the guide texts (each guide keeps its title and summary; the app loads the
    text from the guide's own page when it needs it)
  - assets/site.css (the homepage's CSS in one cacheable file)
  - sitemap.xml, robots.txt, llms.txt, llms-full.txt, llms-full-he.txt, 404.html
  - tools/guide_hashes.json (content hash per guide, so dateModified moves
    whenever a guide's text changes)
  - two small, marked blocks inside src/index.html (the path map script and the
    links that point to the static pages), so the homepage links to real URLs.

Only text that already exists in src/index.html is used for page content,
except the editorial page and the hub texts defined below.
Page titles and meta descriptions are set in PAGES / HE_TITLES / GUIDES below.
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
SRC_PATH = "src/index.html"   # the editable source (the public index.html is generated from it)
SITE = "https://nestisrael.com"
BRAND = "NestIsrael"
PHONE = "+972545881225"
TODAY = dt.date.today().isoformat()

# One definition of NestIsrael, used in the Organization schema, llms.txt and the footer/about text.
ORG_DESC_EN = ("Relocation concierge for olim (new immigrants), returning residents and people moving to Israel "
               "for work, based in Tel Aviv-Yafo and serving all of Israel. One case manager runs the move; "
               "renting and buying a home in Israel, through a licensed real-estate broker, is a specialty.")
ORG_DESC_HE = ("שירות קונסיירז׳ למעבר לישראל לעולים חדשים, לתושבים חוזרים ולמי שעובר לארץ בשביל עבודה. "
               "משרד אחד בתל אביב-יפו שעובד בכל הארץ. מנהל תיק אחד מוביל את המעבר, ושכירות או קנייה של דירה "
               "דרך מתווך נדל״ן מורשה היא אחת ההתמחויות.")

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
              "NestIsrael is a relocation concierge for olim, returning residents and people moving to Israel "
              "for work, based in Tel Aviv-Yafo and serving all of Israel, led by a licensed broker."),
    "editorial": ("/about/editorial/",
                  "How we write and check our guides",
                  "Where the facts in NestIsrael's guides come from, how every amount and date is checked "
                  "and dated, how often guides are re-checked, and how to report a mistake."),
    "returning": ("/returning-residents/",
                  "Moving back to Israel: help for returning residents", None),
    "guides": ("/guides/",
               "Guides for moving to Israel: renting, buying, taxes, first week", None),
    "contact": ("/contact/",
                "Book a free 20-minute intro call", None),
}
# Hebrew <title> for the view pages (guides: GUIDES[...]["title_he"])
HE_TITLES = {
    "packages": "חבילות ליווי למעבר לישראל: מסלול סולו ומסלול משפחות",
    "yourhome": "שכירות וקניית דירה בישראל עם מתווך נדל״ן מורשה",
    "taxes": "הטבות מס לעולים חדשים ולתושבים חוזרים ב-2026",
    "how": "איך עובד שירות הקונסיירז׳ למעבר לישראל",
    "about": "על NestIsrael ועל המייסד אסף מימון, מתווך נדל״ן מורשה",
    "editorial": "איך אנחנו כותבים ובודקים את המדריכים",
    "returning": "חוזרים לישראל אחרי שנים בחו״ל: ליווי לתושבים חוזרים",
    "guides": "מדריכים למעבר לישראל: שכירות, קנייה, מסים והשבוע הראשון",
    "contact": "קבעו שיחת היכרות חינם של 20 דקות",
}
HE_DESCS = {
    "contact": "שיחת היכרות חינם של 20 דקות, בעברית או באנגלית, כדי לבדוק איזה מסלול ליווי מתאים לכם, אם בכלל. "
               "אפשר גם להתקשר או לכתוב לנו בוואטסאפ.",
    "taxes": "מה מגיע ב-2026 לעולים חדשים, לתושבים חוזרים ולתושבים חוזרים ותיקים: פטורים ממס הכנסה, נקודות זיכוי, "
             "מס רכישה, ארנונה ומכס.",
    "yourhome": "ההתמחות שלנו: שכירות או קנייה של דירה בישראל. בדיקת שוק, עסקאות אחרונות, בתי ספר ושכונות, ואז "
                "מתווך מורשה שמנהל בשבילכם את המשא ומתן.",
    "editorial": "מאיפה מגיע המידע במדריכים של NestIsrael, איך בודקים כל סכום ותאריך, כל כמה זמן המדריכים "
                 "נבדקים מחדש, ואיך מדווחים לנו על טעות.",
}
# The Hebrew home page (/he/). The English home page (/) is the app itself.
HOME_HE = ("NestIsrael: ליווי במעבר לישראל לעולים ולתושבים חוזרים",
           "שירות קונסיירז׳ למעבר לישראל לעולים, לתושבים חוזרים ולמי שעובר לארץ בשביל עבודה. מנהל תיק אחד "
           "לכל המעבר, ודירה דרך מתווך נדל״ן מורשה. בעברית ובאנגלית.")

# guide id -> slug (URL), <title> (EN/HE, without " | NestIsrael") and meta description (EN/HE).
# Hand-written: titles up to ~60 characters, descriptions 110-158 characters (checked below).
GUIDES = {
    'guide-first-week': dict(slug='first-week-in-israel',
        title_en='Aliyah checklist: your first week in Israel',
        title_he='השבוע הראשון אחרי העלייה: רשימת משימות לעולים',
        desc_en='What to do after you land: Teudat Oleh and temporary ID, bank account, health fund (kupat cholim), Israeli phone number and the arnona discount, in order.',
        desc_he='מה עושים אחרי הנחיתה: תעודת עולה ות״ז זמנית, חשבון בנק, קופת חולים, מספר טלפון ישראלי והנחה בארנונה, לפי הסדר הנכון.'),
    'guide-schools': dict(slug='schools-for-olim',
        title_en='School and kindergarten registration in Israel for olim',
        title_he='רישום לגן ולבית ספר לילדים עולים: מועדים ומסמכים',
        desc_en='Your address decides the school. When registration opens, what to bring, registering mid-year, and Hebrew help and bagrut support for olim children.',
        desc_he='הכתובת קובעת את בית הספר. מתי נפתח הרישום, מה מביאים, איך נרשמים באמצע השנה, ואיזו עזרה יש בעברית ובבגרות לילדים עולים.'),
    'guide-returning': dict(slug='returning-residents',
        title_en='Returning residents to Israel: benefits and first steps',
        title_he='תושב חוזר: הזכויות, ההטבות ומה עושים לפני החזרה',
        desc_en='Who counts as a returning resident, what to file before you fly, the health waiting period and the 2026 fee that cancels it, and the 9-month customs window.',
        desc_he='מי נחשב תושב חוזר, מה מגישים עוד מחו״ל, תקופת ההמתנה בקופת חולים והתשלום שמבטל אותה ב-2026, וחלון של 9 חודשים למכס.'),
    'guide-returning-tax': dict(slug='returning-residents-tax',
        title_en='Returning resident tax benefits in Israel 2026',
        title_he='תושב חוזר ותיק: הטבות המס ב-2026 לפי שנים בחו״ל',
        desc_en='Under 6, 6–10 or 10+ years abroad: what each group gets, the 2026 reporting change and the new exemption on Israeli salary for veteran returning residents.',
        desc_he='פחות משש שנים, שש עד עשר או עשר ומעלה בחו״ל: מה מגיע לכל קבוצה, חובת הדיווח מ-2026 והפטור החדש על משכורת בישראל.'),
    'guide-renting': dict(slug='renting-an-apartment-in-israel',
        title_en='Renting an apartment in Israel as a new oleh',
        title_he='שכירת דירה בישראל לעולים חדשים: חוזה, מתווך וערבויות',
        desc_en='How renting works in Israel: one-year leases, the broker fee (only with a signed order), what tenants pay on top of rent, and signing before you land.',
        desc_he='איך שוכרים דירה בישראל: חוזה לשנה, דמי תיווך רק עם הזמנה חתומה, מה השוכר משלם מעבר לשכר הדירה, ואיך חותמים עוד מחו״ל.'),
    'guide-fair-rental-law': dict(slug='fair-rental-law',
        title_en="Israel's Fair Rental Law: tenant rights and deposits",
        title_he='חוק שכירות הוגנת: זכויות השוכר, ערבויות ותיקונים',
        desc_en="Guarantees capped at three months' rent, the deposit back within 60 days, defects fixed within 30 days (3 if urgent). The rights a lease can't take away.",
        desc_he='ערבות עד שלושה חודשי שכירות, החזר תוך 60 יום, תיקון ליקוי תוך 30 יום (3 ימים בדחוף). הזכויות ששום חוזה לא יכול לבטל.'),
    'guide-buying': dict(slug='buying-a-home-in-israel',
        title_en='Buying property in Israel as an oleh: step by step',
        title_he='קניית דירה בישראל לעולים: שלב אחרי שלב',
        desc_en='From mortgage approval to keys: lawyer and tabu checks, the warning note, olim purchase tax, and every cost on top of the price. Updated for 2026.',
        desc_he='מאישור עקרוני למשכנתא ועד המפתח: עורך דין, נסח טאבו, הערת אזהרה, מס רכישה לעולים וכל העלויות שמעבר למחיר. מעודכן ל-2026.'),
    'guide-purchase-tax': dict(slug='purchase-tax',
        title_en='Purchase tax in Israel 2026: brackets and the olim benefit',
        title_he='מס רכישה לעולים 2026: המדרגות וההקלה לעולים חדשים',
        desc_en='2026 brackets: a single home is exempt up to ₪1,978,745. Olim pay 0.5% up to ₪6,055,070, from a year before aliyah to seven after. Worked examples.',
        desc_he='מדרגות 2026: דירה יחידה פטורה עד 1,978,745 ₪. עולים משלמים 0.5% עד 6,055,070 ₪, משנה לפני העלייה ועד שבע שנים אחריה. דוגמאות ומועדים.'),
    'guide-mortgage': dict(slug='mortgage-for-olim',
        title_en='Mortgage in Israel for olim and foreign residents',
        title_he='משכנתא לעולים חדשים ולתושבי חוץ: כמה הבנק מלווה',
        desc_en="Banks lend up to 75% for an oleh's only home and 50% for foreign residents. Repayment limits, the one-third fixed-rate rule and the approval in principle.",
        desc_he='בנק מלווה עד 75% לעולה שקונה דירה יחידה ו-50% לתושב חוץ. תקרת ההחזר, הכלל של שליש בריבית קבועה, ואישור עקרוני לפני שחותמים.'),
    'guide-taxes-2026': dict(slug='olim-taxes-2026',
        title_en='Olim tax benefits 2026: the 10-year exemption, what changed',
        title_he='הטבות מס לעולים חדשים ב-2026: הפטור ל-10 שנים ומה השתנה',
        desc_en='Foreign income is still exempt for ten years. What changed: reporting from 1 January 2026, a new exemption on Israeli salary, and olim credit points.',
        desc_he='הכנסות מחו״ל עדיין פטורות לעשר שנים. מה השתנה: חובת דיווח מ-1 בינואר 2026, פטור חדש על משכורת בישראל ונקודות זיכוי לעולים.'),
    'guide-arnona': dict(slug='arnona-discount-olim',
        title_en='Arnona discount for olim: up to 90% off for 12 months',
        title_he='הנחה בארנונה לעולים חדשים: עד 90% ל-12 חודשים',
        desc_en='New olim can get up to 90% off arnona on up to 100 sqm for 12 months within their first 24. Who qualifies, how to apply, and how to appeal a wrong bill.',
        desc_he='עולים חדשים יכולים לקבל עד 90% הנחה בארנונה על עד 100 מ״ר, ל-12 חודשים מתוך 24 הראשונים. מי זכאי, איך מגישים ואיך מערערים על חשבון.'),
    'guide-health': dict(slug='health-fund-bituach-leumi',
        title_en='Kupat cholim and Bituach Leumi for new olim (2026)',
        title_he='קופת חולים וביטוח לאומי לעולים חדשים: מה חינם ומה משלמים',
        desc_en='Choose one of four health funds: Clalit, Maccabi, Meuhedet or Leumit. Olim with no income are exempt at first; after that the 2026 bill is ₪266 a month.',
        desc_he='בוחרים אחת מארבע קופות החולים. עולים בלי הכנסה פטורים בהתחלה, ואחר כך החיוב ב-2026 הוא 266 ₪ בחודש. מתי נרשמים ומה משלמים.'),
    'guide-driving': dict(slug='driving-licence-conversion',
        title_en="Converting a foreign driver's license in Israel (2026)",
        title_he='המרת רישיון נהיגה זר לישראלי: טסט, מועדים ומסמכים',
        desc_en='Drive on your foreign license for one year and convert within five. When you can skip the driving test, the steps, the documents and the 2026 cost.',
        desc_he='נוהגים ברישיון הזר שנה אחת וממירים תוך חמש שנים. מתי פטורים מטסט, איך ממירים, אילו מסמכים צריך ומה העלות ב-2026.'),
    'guide-shipping': dict(slug='shipping-belongings-customs',
        title_en='Shipping your lift to Israel: customs benefits for olim',
        title_he='פטור ממכס לעולים: העברת תכולת הבית לישראל',
        desc_en="Olim can bring household goods tax-free in up to three shipments within three years. What's covered, what customs asks for, and timing your container.",
        desc_he='עולים מביאים תכולת בית בלי מסים, בעד שלושה משלוחים ותוך שלוש שנים. מה כלול, מה המכס מבקש ואיך מתזמנים את הקונטיינר.'),
    'guide-aliyah-numbers': dict(slug='aliyah-statistics',
        title_en='Aliyah statistics 2025: how many olim came and from where',
        title_he='נתוני העלייה 2025: כמה עלו ומאיפה',
        desc_en='22,522 olim in 2025, about 10,000 fewer than in 2024, but Western olim rose from 21% to 38%. Numbers by year, country and age, and where olim settle.',
        desc_he='22,522 עולים ב-2025, כ-10,000 פחות מ-2024, אבל שיעור העולים מהמערב עלה מ-21% ל-38%. נתונים לפי שנה, מדינה, גיל ומקום מגורים.'),
    'guide-hebrew': dict(slug='hebrew-first-week',
        title_en='Basic Hebrew for new olim: 32 words for your first week',
        title_he='עברית לשבוע הראשון: 32 מילים לעולים חדשים',
        desc_en='Thirty-two Hebrew words for your first week, grouped by place: the street, the bank and offices, the clinic and home, with how to say each one.',
        desc_he='32 מילים בעברית לשבוע הראשון בארץ, מסודרות לפי המקום שבו תצטרכו אותן: ברחוב, בבנק ובמשרדים, במרפאה ובדירה החדשה.'),
    'guide-glossary': dict(slug='hebrew-glossary',
        title_en="Hebrew real estate terms: tabu, arnona, va'ad bayit and more",
        title_he='מילון מונחי נדל״ן ומעבר דירה: טאבו, ארנונה, ועד בית',
        desc_en="22 Hebrew words you'll hear when you rent, buy or move: nesach tabu, arnona, va'ad bayit, mas rechisha, pikadon and more, each explained in plain English.",
        desc_he='22 מונחים שתשמעו כששוכרים, קונים או עוברים דירה: נסח טאבו, ארנונה, ועד בית, מס רכישה, פיקדון ועוד, כל אחד עם הסבר קצר.'),
    'guide-sal-klita': dict(slug='absorption-basket-sal-klita',
        title_en='Sal klita 2026: absorption basket amounts and payments',
        title_he='סל קליטה 2026: כמה מקבלים ואיך זה משולם',
        desc_en="The Ministry's cash grant for your first 6 months: part at the airport, the rest monthly into your bank. Who's entitled, how much, and why travel stops it.",
        desc_he='המענק של משרד העלייה לששת החודשים הראשונים: חלק בנתב״ג והשאר בתשלומים חודשיים. מי זכאי, כמה מקבלים, ולמה נסיעה לחו״ל עוצרת אותו.'),
    'guide-ulpan': dict(slug='ulpan-learning-hebrew',
        title_en='Ulpan in Israel: free Hebrew classes for olim (2026)',
        title_he='אולפן לעולים חדשים: לומדים עברית בחינם',
        desc_en="Olim aged 17+ study Hebrew free in a state ulpan or with a voucher for a private course. Who's eligible, the start deadline, extensions and how to register.",
        desc_he='עולים מגיל 17 לומדים עברית בחינם באולפן ממלכתי או עם שובר לאולפן פרטי. מי זכאי, עד מתי מתחילים, הארכות ואיך נרשמים.'),
    'guide-bank': dict(slug='opening-a-bank-account',
        title_en='Opening a bank account in Israel as a new oleh',
        title_he='פתיחת חשבון בנק לעולים חדשים: מה מביאים ומה שואלים',
        desc_en='Open a shekel current account (osh) first: sal klita and benefits are paid into it. What to bring, US-citizen (FATCA) questions, 2026 fees, and refusals.',
        desc_he='פותחים חשבון עו״ש ראשון: סל הקליטה והקצבאות נכנסים אליו. מה מביאים, למה הבנק שואל על אזרחות אמריקאית, עמלות 2026 ומה עושים בסירוב.'),
    'guide-passport': dict(slug='israeli-passport-for-olim',
        title_en="Israeli passport for new olim: Teudat Ma'avar and year one",
        title_he='דרכון לעולים חדשים: תעודת מעבר והשנה הראשונה',
        desc_en="After three months you must travel on an Israeli document. In year one you get a Teudat Ma'avar, then a passport. The rules, 2026 prices and validity.",
        desc_he='אחרי שלושה חודשים בארץ יוצאים ונכנסים רק עם מסמך ישראלי. בשנה הראשונה מקבלים תעודת מעבר ואחר כך דרכון. הכללים, המחירים ב-2026 והתוקף.'),
    'guide-degree': dict(slug='foreign-degree-recognition',
        title_en='Foreign degree recognition in Israel for olim',
        title_he='הכרה בתואר אקדמי מחו״ל: הערכת תואר לעולים',
        desc_en='Since 2025 new olim apply to the Ministry of Aliyah; earlier olim to the Ministry of Education. Who evaluates your degree, how to apply online, and appeals.',
        desc_he='מ-2025 עולים חדשים מגישים למשרד העלייה, ומי שעלה קודם ממשיך מול משרד החינוך. מי מעריך את התואר, איך מגישים באינטרנט ואיך מערערים.'),
    'guide-licensing': dict(slug='professional-licence-israel',
        title_en='Professional licensing for olim in Israel: doctors, lawyers',
        title_he='רישוי מקצועי לעולים: רופאים, עורכי דין ומקצועות מוסדרים',
        desc_en='If your job needs a license, you need an Israeli one. Where to start, the 2025 reform that lets you begin before aliyah, and routes for doctors and lawyers.',
        desc_he='אם המקצוע שלכם דורש רישיון, צריך רישיון ישראלי. מאיפה מתחילים, הרפורמה של 2025 שמאפשרת להתחיל לפני העלייה, והמסלול לרופאים ולעורכי דין.'),
    'guide-payslip': dict(slug='israeli-payslip-pension',
        title_en='Israeli payslip explained: pension, tax and credit points',
        title_he='איך קוראים תלוש שכר: פנסיה, מס הכנסה ונקודות זיכוי',
        desc_en='What comes off your salary: income tax, Bituach Leumi and health, and pension (18.5% in total). Why olim credit points need Form 101, with a 2026 example.',
        desc_he='מה יורד מהמשכורת: מס הכנסה, ביטוח לאומי ובריאות ופנסיה (18.5% בסך הכול). למה נקודות הזיכוי לעולים דורשות טופס 101, עם דוגמה ל-2026.'),
    'guide-work-rights': dict(slug='employee-rights-israel',
        title_en='Employee rights in Israel 2026: minimum wage, sick days',
        title_he='זכויות עובדים 2026: שכר מינימום, ימי מחלה והבראה',
        desc_en='Minimum wage from April 2026 is ₪6,443.85 a month. Sick days, annual leave, recuperation pay, pension, notice and severance, with the 2026 numbers.',
        desc_he='שכר מינימום מאפריל 2026: 6,443.85 ₪ בחודש. ימי מחלה, חופשה, דמי הבראה, פנסיה, הודעה מוקדמת ופיצויים, עם המספרים של 2026.'),
    'guide-students': dict(slug='student-authority-olim',
        title_en='Tuition for olim in Israel: the Student Authority (2026)',
        title_he='מינהל הסטודנטים: מימון שכר לימוד לעולים',
        desc_en='The Student Authority pays up to 100% of standard tuition for olim. Age limits (27 for a BA, 30 for an MA), the 36-month rule and the 10 November deadline.',
        desc_he='מינהל הסטודנטים מממן עד 100% משכר הלימוד הרגיל לעולים. גיל עד 27 לתואר ראשון ועד 30 לשני, התחלה תוך 36 חודשים, והגשה עד 10 בנובמבר.'),
    'guide-car': dict(slug='buying-a-car-olim',
        title_en='Olim car benefit: buying a car in Israel with reduced tax',
        title_he='רכב לעולים חדשים: הטבת מס, תנאים ושלוש שנים',
        desc_en='New olim can buy or import a new car with reduced taxes within three years of aliyah. Who qualifies, the four-year personal-use rule and extensions.',
        desc_he='עולים חדשים יכולים לקנות או לייבא רכב חדש במס מופחת תוך שלוש שנים מהעלייה. מי זכאי, כלל ארבע השנים לשימוש אישי והארכות.'),
    'guide-rent-assistance': dict(slug='rental-assistance-olim',
        title_en='Rental assistance for olim in 2026: amounts and dates',
        title_he='סיוע בשכר דירה לעולים 2026: כמה ומתי',
        desc_en='Olim without a home get monthly rent help after the absorption basket: from month 7 for 24 months (status from March 2024). 2026 amounts and who to call.',
        desc_he='עולים בלי דירה מקבלים סיוע חודשי בשכר דירה אחרי סל הקליטה: מהחודש השביעי ל-24 חודשים. הסכומים ב-2026, מי זכאי ולמי פונים.'),
    'guide-child-allowance': dict(slug='child-allowance-olim',
        title_en='Child allowance in Israel 2026 for olim families',
        title_he='קצבת ילדים 2026 לעולים: הסכומים והחיסכון לכל ילד',
        desc_en='Paid from the day of aliyah, usually automatically: ₪173 for the first child in 2026 and ₪219 each for the second to fourth, plus ₪58 savings per child.',
        desc_he='משולמת מיום העלייה, לרוב בלי להגיש תביעה: 173 ₪ לילד הראשון ב-2026, 219 ₪ לשני עד הרביעי, ועוד 58 ₪ לחיסכון לכל ילד.'),
    'guide-vaad-bayit': dict(slug='vaad-bayit-tenant-payments',
        title_en="Va'ad bayit in Israel: what tenants and landlords pay",
        title_he='ועד בית: מה משלם השוכר ומה המשכיר',
        desc_en='The law lists the building payments a landlord can pass to a tenant; everything else stays with the owner. What the monthly fee covers and how it is set.',
        desc_he='החוק מפרט אילו תשלומים לבניין המשכיר יכול להעביר לשוכר, וכל השאר נשאר על הבעלים. מה דמי הוועד מכסים ואיך קובעים אותם.'),
    'guide-rental-tax': dict(slug='rental-income-tax-israel',
        title_en='Tax on rental income in Israel 2026: 3 routes',
        title_he='מס על הכנסה משכירות 2026: פטור, 10% או מסלול רגיל',
        desc_en='In 2026 rent up to ₪5,654 a month can be tax-free. Or pay a flat 10%, or the regular route with expenses. How to choose, deadlines, and the catch on sale.',
        desc_he='ב-2026 שכר דירה עד 5,654 ₪ בחודש יכול להיות פטור ממס. או 10% קבוע, או מסלול רגיל עם הוצאות. איך בוחרים, מועדים ומה קורה במכירה.'),
    'guide-new-build': dict(slug='buying-new-from-a-developer',
        title_en='Buying off-plan from a developer in Israel: Sale Law',
        title_he='קונים דירה מקבלן: ערבות חוק המכר ופנקס שוברים',
        desc_en='A developer may take only 7% before your money is secured. Bank guarantees and the voucher book, index linkage, compensation for late delivery and defects.',
        desc_he='קבלן רשאי לקבל רק 7% לפני שהכסף שלכם מובטח. ערבות בנקאית ופנקס שוברים, הצמדה למדד, פיצוי על איחור ואחריות לליקויים.'),
    'guide-tabu': dict(slug='land-registry-extract-nesach-tabu',
        title_en='Nesach Tabu: how to order and read the land registry',
        title_he='נסח טאבו: איך מזמינים באינטרנט ואיך קוראים אותו',
        desc_en='What the land registry extract shows, ordering it online from the Ministry of Justice, reading liens and warning notes, and homes registered elsewhere.',
        desc_he='מה רואים בנסח טאבו, איך מזמינים אותו באתר משרד המשפטים, איך קוראים שעבודים והערות אזהרה, ומה עושים כשהנכס רשום במקום אחר.'),
    'guide-pets': dict(slug='bringing-pets-to-israel',
        title_en='Bringing a dog or cat to Israel: rabies rules and timeline',
        title_he='מביאים כלב או חתול לישראל: חיסונים, בדיקת כלבת ולוח זמנים',
        desc_en='Microchip, a rabies vaccine 30 days to a year before arrival, an antibody test where required, a 10-day health certificate. No quarantine if all is in order.',
        desc_he='שבב, חיסון כלבת בין 30 יום לשנה לפני ההגעה, בדיקת נוגדנים כשנדרשת ותעודת בריאות ל-10 ימים. בלי הסגר כשהכול מסודר כמו שצריך.'),
    'guide-electricity': dict(slug='electricity-supplier-utilities',
        title_en='Electricity in Israel: switching to a private supplier',
        title_he='ספקי חשמל פרטיים: איך עוברים ספק ב-2026',
        desc_en='Households can buy from a private supplier at a discount, while the grid, meter and faults (103) stay with the IEC. Who can switch, how, and comparing offers.',
        desc_he='משקי בית יכולים לקנות חשמל מספק פרטי בהנחה, והרשת, המונה והתקלות (103) נשארים בחברת החשמל. מי יכול לעבור, איך, ואיך משווים הצעות.'),
    'guide-safe-room': dict(slug='mamad-safe-room-alerts',
        title_en='Rocket alerts in Israel: mamad, shelters and what to do',
        title_he='מה עושים באזעקה: ממ״ד, מקלט ואפליקציית פיקוד העורף',
        desc_en='Install the Home Front Command app, know your protection time, and where to go in order: mamad, mamak, shelter. What to keep inside and when to leave.',
        desc_he='מתקינים את אפליקציית פיקוד העורף, מכירים את זמן ההתגוננות ויודעים לאן הולכים: ממ״ד, ממ״ק, מקלט. מה מחזיקים בפנים ומתי יוצאים.'),
    'guide-shaban': dict(slug='supplementary-health-insurance',
        title_en='Supplementary health insurance in Israel (shaban) for olim',
        title_he='ביטוח משלים בקופת חולים (שב״ן): האם כדאי לעולים',
        desc_en='What each health fund adds on top of the basic basket, waiting periods (up to 24 months), the first-year window for olim, and shaban vs private insurance.',
        desc_he='מה כל קופה מוסיפה מעבר לסל הבסיסי, תקופות אכשרה (עד 24 חודשים), החלון לעולים בשנה הראשונה, והשוואה בין שב״ן לביטוח פרטי.'),
    'guide-betterment-tax': dict(slug='betterment-tax-selling-home',
        title_en='Betterment tax (mas shevach) 2026: selling a home in Israel',
        title_he='מס שבח 2026: הפטור לדירה יחידה ומכירת דירה',
        desc_en="The seller pays 25% of the real gain, but selling an only home is often exempt (18 months' holding, up to ₪5,008,000). The linear method and inheritance.",
        desc_he='המוכר משלם 25% מהשבח הריאלי, אבל מכירת דירה יחידה פטורה לרוב (18 חודשי החזקה, עד 5,008,000 ₪). החישוב הלינארי ודירה בירושה.'),
    'guide-osek': dict(slug='osek-patur-murshe-self-employed',
        title_en='Osek patur vs osek murshe 2026: ceiling, VAT and taxes',
        title_he='עוסק פטור או עוסק מורשה ב-2026: תקרה, מע״מ ומסים',
        desc_en='In 2026 osek patur is capped at ₪122,833 turnover. Who must be osek murshe, the small-business route, and the income tax and Bituach Leumi you still pay.',
        desc_he='ב-2026 תקרת העוסק הפטור היא 122,833 ₪ מחזור. מי חייב להיות עוסק מורשה, המסלול לעסק זעיר, ומס הכנסה וביטוח לאומי שמשלמים בכל מקרה.'),
    'guide-cash': dict(slug='bringing-money-to-israel-cash',
        title_en='How much cash can you bring into Israel? (2026 rules)',
        title_he='כמה כסף מותר להכניס לישראל: מתי חייבים להצהיר',
        desc_en='Declare ₪50,000 or more at airports (₪12,000 at land crossings), with cash and checks added together, even when split across a family. Form 84 and penalties.',
        desc_he='מצהירים על 50,000 ₪ ומעלה בשדה התעופה (12,000 ₪ במעברים יבשתיים), מזומן והמחאות יחד, גם כשהמשפחה מחלקת. טופס 84 והקנסות.'),
    'guide-us-taxes': dict(slug='us-taxes-americans-in-israel',
        title_en='US taxes for Americans in Israel 2026: FEIE, FTC and FBAR',
        title_he='אמריקאים בישראל: דיווח למס האמריקאי ב-2026',
        desc_en='US citizens file wherever they live. The 2026 foreign earned income exclusion, the foreign tax credit, FBAR and Form 8938, and the filing deadline abroad.',
        desc_he='אזרחים אמריקאים מגישים דוח בכל מקום שבו הם גרים. הפטור על הכנסה מעבודה ל-2026, זיכוי מס זר, דיווח FBAR וטופס 8938, ומועד ההגשה.'),
    'guide-wills': dict(slug='wills-inheritance-israel',
        title_en='Wills and inheritance in Israel: no inheritance tax',
        title_he='צוואה וירושה בישראל: צו ירושה וצו קיום צוואה',
        desc_en='Israel has no inheritance tax, but a will still matters. The ways to make a valid will, who inherits without one, probate costs in 2026 and foreign wills.',
        desc_he='בישראל אין מס ירושה, אבל צוואה עדיין חשובה. הדרכים לערוך צוואה תקפה, מי יורש בלי צוואה, עלות צו ירושה ב-2026 וצוואה מחו״ל.'),
    'guide-renovation': dict(slug='renovation-building-permit-israel',
        title_en='Renovating in Israel: what needs a building permit (2026)',
        title_he='שיפוץ דירה: מה דורש היתר בנייה ומה פטור',
        desc_en='Most building needs a permit. Some works, like pergolas or AC units, are exempt under conditions and must be reported within 45 days. Mamad, balconies, fines.',
        desc_he='רוב הבנייה דורשת היתר. חלק מהעבודות, כמו פרגולה או מזגן, פטורות בתנאים וצריך לדווח עליהן תוך 45 יום. ממ״ד, סגירת מרפסת וקנסות.'),
    'guide-mortgage-insurance': dict(slug='mortgage-insurance-israel',
        title_en='Mortgage insurance in Israel: life and structure cover',
        title_he='ביטוח משכנתא: לא חייבים לקנות אותו בבנק',
        desc_en="Banks can require life and structure insurance, but you choose where to buy it and can switch insurer at any time, free. What's covered and how to compare.",
        desc_he='הבנק יכול לדרוש ביטוח חיים וביטוח מבנה, אבל אתם בוחרים איפה לקנות ואפשר לעבור חברה בכל שלב בלי עמלה. מה מכוסה ואיך משווים.'),
    'guide-phone': dict(slug='mobile-phone-internet-israel',
        title_en='Mobile and internet in Israel: switching and your number',
        title_he='סלולר ואינטרנט: ניוד מספר ומעבר חברה בלי קנס',
        desc_en='No exit fees on new plans since 2011, keep your number when you switch, fiber vs copper at home, and canceling so billing stops within 3 business days.',
        desc_he='בלי קנס יציאה מ-2011, שומרים על המספר כשעוברים, סיבים מול נחושת באינטרנט ביתי, ואיך מבטלים כך שהחיוב נעצר תוך 3 ימי עסקים.'),
    'guide-car-insurance': dict(slug='car-insurance-israel',
        title_en='Car insurance in Israel: chova, third party, comprehensive',
        title_he='ביטוח רכב: חובה, צד ג׳ ומקיף',
        desc_en='Compulsory insurance (bituach chova) is required by law and covers injury; third party and comprehensive cover property. Pricing and claims history.',
        desc_he='ביטוח חובה מחויב בחוק ומכסה נזקי גוף, וצד ג׳ ומקיף מכסים רכוש. מה קובע את המחיר ואיך משתמשים בהיסטוריית תביעות מחו״ל.'),
    'guide-transport': dict(slug='public-transport-rav-kav',
        title_en='Rav-Kav in Israel: personal profile and transport discounts',
        title_he='רב-קו אישי: איך מקבלים הנחה בתחבורה ציבורית',
        desc_en='Pay for buses, trains and light rail with a Rav-Kav or an app. Set up a personal profile to get your discount: seniors, students, children and young adults.',
        desc_he='משלמים באוטובוס, ברכבת וברכבת הקלה ברב-קו או באפליקציה. מגדירים פרופיל אישי ומקבלים הנחה: אזרחים ותיקים, סטודנטים, ילדים וצעירים.'),
    'guide-emergency': dict(slug='emergency-numbers-israel',
        title_en='Emergency numbers in Israel: police 100, ambulance 101',
        title_he='מספרי חירום בישראל: 100, 101, 102 ועוד',
        desc_en='Police 100, ambulance 101 (Magen David Adom), fire 102, power cuts 103, Home Front Command 104, municipal hotline 106, and how to call without Hebrew.',
        desc_he='משטרה 100, מד״א 101, כבאות 102, חברת החשמל 103, פיקוד העורף 104, מוקד עירוני 106, ואיך מתקשרים כשלא מדברים עברית.'),
    'guide-seniors': dict(slug='old-age-benefit-older-olim',
        title_en='Old-age pension for olim: the special benefit (2026 amounts)',
        title_he='קצבת זקנה לעולים: הגמלה המיוחדת והסכומים ב-2026',
        desc_en='Olim who arrive too late for a regular Bituach Leumi pension may get a special income-tested benefit: ₪1,838 a month for a single person in 2026.',
        desc_he='עולים שמגיעים מאוחר מדי לקצבת זקנה רגילה עשויים לקבל גמלה מיוחדת לפי מבחן הכנסה: 1,838 ₪ בחודש ליחיד ב-2026. מי זכאי ואיך תובעים.'),
    'guide-daycare': dict(slug='daycare-subsidy-olim',
        title_en='Daycare subsidy in Israel for olim parents (2026)',
        title_he='סבסוד מעונות יום לעולים 2026: מי זכאי וכמה',
        desc_en='The state subsidizes recognized daycares. New olim can get level 3 without an income test for up to 2 years. How the levels work and applying for 2026–27.',
        desc_he='המדינה מסבסדת מעונות מוכרים. עולים חדשים יכולים לקבל דרגה 3 בלי מבחן הכנסה עד שנתיים. איך נקבעת הדרגה, כללי 2026–27 ואיך מגישים.'),
    'guide-jobs': dict(slug='finding-work-olim-employment-help',
        title_en='Finding a job in Israel as an oleh: free employment help',
        title_he='מחפשים עבודה: מרכזי תעסוקה ושוברי הכשרה לעולים',
        desc_en="What the Ministry of Aliyah's free employment centers offer olim and returning residents, whether they are open now, and training vouchers up to ₪7,000.",
        desc_he='מה מציעים מרכזי התעסוקה של משרד העלייה לעולים ולתושבים חוזרים, האם הם פועלים כרגע, ואיך עובדים שוברי ההכשרה של עד 7,000 ₪.'),
    'guide-olim-mortgage': dict(slug='housing-assistance-olim-buying',
        title_en='State mortgage for olim: eligibility certificate and points',
        title_he='משכנתא בזכאות לעולים: תעודת זכאות, ניקוד ותנאים',
        desc_en='Olim without a home can get a state-backed mortgage within 15 years of aliyah. Points, the 3% interest cap, the ₪70 eligibility certificate, Dira Behanacha.',
        desc_he='עולים בלי דירה יכולים לקבל משכנתא בזכאות תוך 15 שנה מהעלייה. ניקוד, ריבית עד 3%, תעודת זכאות ב-70 ₪ ודירה בהנחה.'),    'guide-tel-aviv': dict(slug='tel-aviv-neighbourhoods-olim',
        title_en='Tel Aviv neighborhoods for olim: where to live',
        title_he='שכונות בתל אביב לעולים: איפה גרות משפחות ואיפה צעירים',
        desc_en="Where families and young adults live in Tel Aviv-Yafo, quarter by quarter from the city's own data, plus 2026 rents by rooms and how school zones work.",
        desc_he='איפה גרות משפחות ואיפה צעירים בתל אביב-יפו, רובע אחרי רובע לפי נתוני העירייה, שכר הדירה ב-2026 לפי חדרים, ואיך נקבע אזור הרישום לבית הספר.'),
    'guide-cost-of-living': dict(slug='cost-of-living-israel',
        title_en='Cost of living in Israel: a monthly budget',
        title_he='יוקר המחיה בישראל: תקציב חודשי למשפחה וליחיד',
        desc_en='What an Israeli household spends a month, average rent by city in 2026, and the official prices of electricity, water, buses and health insurance.',
        desc_he='כמה מוציא משק בית בישראל בחודש, שכר דירה ממוצע לפי עיר ב-2026, והמחירים הרשמיים של חשמל, מים, תחבורה ציבורית וביטוח בריאות.'),
    'guide-rent-vs-buy': dict(slug='renting-vs-buying-israel-olim',
        title_en='Renting or buying a home in Israel as a new oleh',
        title_he='לשכור או לקנות דירה בישראל: מדריך לעולים חדשים',
        desc_en='Renting or buying as a new oleh: the equity a bank needs before and after aliyah, olim benefits with time limits, and what buying does to rental assistance.',
        desc_he='לשכור או לקנות כעולים חדשים: כמה הון עצמי צריך לפני העלייה ואחריה, ההטבות לעולים שהזמן שלהן מוגבל, ומה קורה לסיוע בשכר דירה כשקונים.'),
    'guide-buy-before-aliyah': dict(slug='buying-a-home-before-aliyah',
        title_en='Buying a home in Israel before aliyah, as a foreign resident',
        title_he='קניית דירה בישראל לפני העלייה, כתושבי חוץ',
        desc_en='Buying in Israel before aliyah: the 50% mortgage cap for foreign residents, purchase tax at 8% or at olim rates, and the deadlines that decide which.',
        desc_he='קונים דירה בישראל לפני העלייה? תקרת משכנתא של 50% לתושבי חוץ, מס רכישה של 8% או בשיעורי עולים, והמועדים שקובעים מה תשלמו.'),
    'guide-home-inspection': dict(slug='home-inspection-bedek-bayit',
        title_en='Home inspection (bedek bayit) in Israel',
        title_he='בדק בית לפני קנייה ובקבלת דירה מקבלן',
        desc_en='When to get a home inspection in Israel, what it cost in 2026, and how long a developer must repair defects in a new apartment: from 1 year to 20.',
        desc_he='מתי להזמין בדק בית, כמה זה עלה ב-2026, ועד מתי מודיעים לקבלן על ליקויים: שנה לליקויים גלויים, ותקופות בדק של עד 20 שנה לשלד.'),
}

for _g, _v in GUIDES.items():
    for _f in ("title_en", "title_he"):
        assert len(_v[_f]) <= 62, "%s %s is %d characters (max 62)" % (_g, _f, len(_v[_f]))
    for _f in ("desc_en", "desc_he"):
        assert 110 <= len(_v[_f]) <= 158, "%s %s is %d characters (110-158)" % (_g, _f, len(_v[_f]))

# Category order on the guides hub, with a one-line intro per category
CAT_ORDER = ["arrive", "home", "money", "work", "law", "data"]
CAT_INTRO = {
    "arrive": ("The first weeks and months: documents, health, banking, phones, getting around and safety.",
               "השבועות והחודשים הראשונים: מסמכים, בריאות, בנק, טלפון, תחבורה וביטחון."),
    "home": ("Renting, buying, building and running a home in Israel.",
             "שכירות, קנייה, שיפוץ ואחזקה של דירה בישראל."),
    "money": ("Benefits, allowances and taxes for olim and returning residents.",
              "קצבאות, הטבות ומסים לעולים ולתושבים חוזרים."),
    "work": ("Jobs, degrees, professional licenses, studies and working for yourself.",
             "עבודה, הכרה בתואר, רישוי מקצועי, לימודים ועבודה כעצמאים."),
    "law": ("The laws behind leases, buildings and inheritance.",
            "החוקים שמאחורי חוזה השכירות, הבניין והירושה."),
    "data": ("Aliyah numbers and the Hebrew words you'll need.",
             "נתוני העלייה והמילים בעברית שתצטרכו."),
}
# One hub page per category: /guides/<slug>/ and /he/guides/<slug>/, in this order on "Other topics".
# title/desc: <title> (up to ~60 characters) and meta description (110-158); h1; intro: 2-3 sentences, only facts
# that a guide in the category (or in "more") already states. "more": guides filed under another category that
# belong to the topic too, shown in a second list with its own heading.
HUBS = {
    "home": dict(slug="renting-and-buying",
        title_en="Renting and buying a home in Israel: guides for olim",
        title_he="שכירות וקניית דירה בישראל: כל המדריכים לעולים",
        desc_en="Our guides to renting or buying a home in Israel: leases, purchase tax, mortgages, nesach tabu, buying from a developer, building fees and renovation.",
        desc_he="כל המדריכים שלנו לשכירות ולקנייה של דירה בישראל: חוזה, מס רכישה, משכנתא, נסח טאבו, דירה מקבלן, ועד בית, ביטוח משכנתא ושיפוץ.",
        h1_en="Renting and buying a home in Israel",
        h1_he="שכירות וקנייה של דירה בישראל",
        intro_en="Most leases in Israel are for one year with an option to extend, and you owe a broker a fee only if you signed a written order. "
                 "Buying as an oleh comes down to six steps, from a mortgage approval in principle to registration. "
                 "These guides cover both, and what comes with the home: taxes, insurance, building fees and renovation.",
        intro_he="חוזה שכירות בישראל הוא בדרך כלל לשנה עם אופציה להארכה, ולמתווך משלמים רק אם חתמתם על הזמנה בכתב. "
                 "קניית דירה לעולים עוברת שישה שלבים, מאישור עקרוני למשכנתא ועד הרישום בטאבו. "
                 "כאן תמצאו מדריכים לשני המסלולים, וגם למה שמגיע עם הדירה: מסים, ביטוח, ועד בית ושיפוץ.",
        more=["guide-fair-rental-law", "guide-vaad-bayit", "guide-arnona", "guide-rent-assistance", "guide-mortgage",
              "guide-olim-mortgage", "guide-rental-tax", "guide-betterment-tax"],
        more_en="More on your home: law, money and tax", more_he="עוד על הדירה: חוק, כסף ומס"),
    "arrive": dict(slug="arriving-in-israel",
        title_en="Arriving in Israel: guides for your first months",
        title_he="מגיעים לישראל: מדריכים לחודשים הראשונים",
        desc_en="Guides for your first weeks and months in Israel: documents, bank account, health fund, ulpan, schools, driver’s license, shipping, phones and transport.",
        desc_he="מדריכים לשבועות ולחודשים הראשונים בישראל: מסמכים, חשבון בנק, קופת חולים, אולפן, בתי ספר, רישיון נהיגה, משלוח תכולה, טלפון ותחבורה.",
        h1_en="Arriving in Israel: the first weeks and months",
        h1_he="מגיעים לישראל: השבועות והחודשים הראשונים",
        intro_en="Some dates start running when you land. You can drive on a foreign license for one year from the day you enter, "
                 "and after three months in Israel you must use an Israeli travel document at the border. "
                 "These guides go through documents, health, banking, schools, phones, getting around and safety.",
        intro_he="יש מועדים שמתחילים לרוץ כבר מהנחיתה. ברישיון נהיגה זר מותר לנהוג שנה מיום הכניסה לארץ, "
                 "ואחרי שלושה חודשים בארץ עוברים את הגבול רק עם מסמך נסיעה ישראלי. "
                 "המדריכים כאן עוברים על מסמכים, בריאות, בנק, בתי ספר, טלפון, תחבורה וביטחון."),
    "money": dict(slug="money-and-tax",
        title_en="Money and tax in Israel: guides for olim",
        title_he="כסף ומסים בישראל: מדריכים לעולים ולתושבים חוזרים",
        desc_en="Guides to benefits and taxes for olim and returning residents: sal klita, arnona, rental assistance, child allowance, mortgages, income tax and US taxes.",
        desc_he="מדריכים להטבות ולמסים לעולים ולתושבים חוזרים: סל קליטה, ארנונה, סיוע בשכר דירה, קצבת ילדים, משכנתא, מס הכנסה ומסים בארה״ב.",
        h1_en="Money and tax for olim and returning residents",
        h1_he="כסף ומסים לעולים ולתושבים חוזרים",
        intro_en="New olim and veteran returning residents pay no Israeli tax on foreign income for ten years, "
                 "but anyone who became a resident from 1 January 2026 must report it. "
                 "These guides cover the taxes, and the benefits and allowances you can claim.",
        intro_he="עולים חדשים ותושבים חוזרים ותיקים לא משלמים מס בישראל על הכנסות מחו״ל במשך עשר שנים, "
                 "אבל מי שנעשה תושב מ-1 בינואר 2026 חייב לדווח עליהן. "
                 "המדריכים כאן מסבירים את המסים, ואת ההטבות והקצבאות שאפשר לקבל."),
    "work": dict(slug="work-and-study",
        title_en="Work and study in Israel: guides for olim",
        title_he="עבודה ולימודים בישראל: מדריכים לעולים",
        desc_en="Guides to working and studying in Israel: finding a job, foreign degree recognition, professional licenses, employee rights, tuition help and self-employment.",
        desc_he="מדריכים לעבודה וללימודים בישראל: חיפוש עבודה, הכרה בתואר מחו״ל, רישוי מקצועי, זכויות עובדים, מימון שכר לימוד ועבודה כעצמאים.",
        h1_en="Work and study in Israel",
        h1_he="עבודה ולימודים בישראל",
        intro_en="If your job needs a license, you need an Israeli one. Olim who arrived from 1 January 2025 apply to the Ministry of "
                 "Aliyah and Integration to have a foreign degree evaluated; olim who arrived earlier stay with the Ministry of Education. "
                 "These guides also cover finding work, your rights as an employee, tuition help and working for yourself.",
        intro_he="אם המקצוע שלכם דורש רישיון, צריך רישיון ישראלי. עולים שהגיעו מ-1 בינואר 2025 מגישים בקשה לשקילת תואר מחו״ל למשרד "
                 "העלייה והקליטה, ומי שעלה לפני כן ממשיך מול משרד החינוך. "
                 "יש כאן גם מדריכים לחיפוש עבודה, לזכויות העובדים, לסיוע בשכר לימוד ולעבודה כעצמאים."),
    "law": dict(slug="laws",
        title_en="Israeli laws on renting, buildings and inheritance",
        title_he="חוקים שכדאי להכיר: שכירות, ועד בית וירושה",
        desc_en="Plain guides to the Israeli laws olim meet at home: tenant rights under the Fair Rental Law, who pays which va'ad bayit costs, and wills and inheritance.",
        desc_he="מדריכים בשפה פשוטה לחוקים שפוגשים בבית: זכויות השוכר לפי חוק שכירות הוגנת, מה משלמים לוועד הבית ומי משלם, וצוואה וירושה.",
        h1_en="The laws behind your lease, your building and your will",
        h1_he="החוקים שמאחורי חוזה השכירות, הבניין והירושה",
        intro_en="The Fair Rental Law, passed in July 2017, gives tenants rights that a lease cannot take away, and the law also lists which building "
                 "payments a landlord can pass on to a tenant. Israel has no inheritance tax, but a will still matters.",
        intro_he="חוק שכירות הוגנת, שנחקק ביולי 2017, נותן לשוכרים זכויות ששום חוזה לא יכול לשלול, והחוק גם מפרט אילו תשלומים לבניין "
                 "המשכיר יכול להעביר לשוכר. בישראל אין מס ירושה, אבל צוואה עדיין חשובה."),
    "data": dict(slug="numbers-and-words",
        title_en="Aliyah numbers and Hebrew words for olim",
        title_he="נתוני עלייה ומילון עברית לעולים",
        desc_en="How many people made aliyah in 2025 and where they came from, 32 Hebrew words for your first week, and 22 terms you'll hear when you look for a home.",
        desc_he="כמה אנשים עלו לישראל ב-2025 ומאיפה הגיעו, 32 מילים בעברית לשבוע הראשון, ו-22 מונחים ששומעים במעבר, בחיפוש דירה, בבנק ובמשרדי הממשלה.",
        h1_en="Aliyah in numbers, and the Hebrew words you'll need",
        h1_he="העלייה במספרים, והמילים בעברית שתצטרכו",
        intro_en="In 2025, 22,522 people made aliyah to Israel, about 10,000 fewer than in 2024. "
                 "Here are the numbers by year, country and age, 32 Hebrew words for your first week, "
                 "and 22 terms that come up when you move and look for a home.",
        intro_he="ב-2025 עלו לישראל 22,522 איש, כ-10,000 פחות מאשר ב-2024. "
                 "כאן תמצאו את הנתונים לפי שנה, מדינה וגיל, 32 מילים בעברית לשבוע הראשון, "
                 "ו-22 מונחים ששומעים במעבר ובחיפוש דירה."),
}
assert set(HUBS) == set(CAT_ORDER)
HUB_KEY = {"hub-" + k: k for k in HUBS}   # page key -> category
for _k, _c in HUB_KEY.items():
    PAGES[_k] = ("/guides/%s/" % HUBS[_c]["slug"], HUBS[_c]["title_en"], HUBS[_c]["desc_en"])
    HE_TITLES[_k], HE_DESCS[_k] = HUBS[_c]["title_he"], HUBS[_c]["desc_he"]
    assert HUBS[_c]["slug"] not in {g["slug"] for g in GUIDES.values()}
    for _l in ("en", "he"):
        assert len(HUBS[_c]["title_" + _l]) <= 60 and 110 <= len(HUBS[_c]["desc_" + _l]) <= 158, \
            (_k, _l, len(HUBS[_c]["title_" + _l]), len(HUBS[_c]["desc_" + _l]))
# guides about a home: they also link to the "your home" page and the packages page, under "Related guides"
HOME_LINKS = ["guide-" + x for x in ("renting buying purchase-tax mortgage new-build tabu rental-tax vaad-bayit "
                                     "mortgage-insurance renovation betterment-tax olim-mortgage tel-aviv rent-vs-buy buy-before-aliyah home-inspection").split()]
assert all(x in GUIDES for x in HOME_LINKS)
# "Start here" on the guides hub, in reading order
START_HERE = ["guide-first-week", "guide-bank", "guide-health", "guide-sal-klita", "guide-ulpan",
              "guide-arnona", "guide-rent-assistance"]
# guide lists on the service pages (the app script in src/index.html fills the same lists)
PAGE_GUIDES = {
    "ret-guides": ["guide-returning", "guide-returning-tax", "guide-health", "guide-shaban", "guide-driving",
                   "guide-car", "guide-shipping", "guide-jobs"],
    "yh-guides": ["guide-renting", "guide-fair-rental-law", "guide-vaad-bayit", "guide-arnona", "guide-buying",
                  "guide-purchase-tax", "guide-mortgage", "guide-olim-mortgage", "guide-new-build", "guide-tabu",
                  "guide-mortgage-insurance", "guide-renovation"],
    "tax-guides": ["guide-taxes-2026", "guide-returning-tax", "guide-payslip", "guide-us-taxes", "guide-rental-tax",
                   "guide-betterment-tax", "guide-osek", "guide-arnona", "guide-car", "guide-shipping"],
    "home-guides": ["guide-first-week", "guide-returning", "guide-renting", "guide-purchase-tax"],
}
# "Related guides" at the end of each guide: 4 by topic (clusters from the SEO audit)
_REL = """
first-week: bank health sal-klita arnona
schools: daycare child-allowance renting ulpan
returning: returning-tax health shipping jobs
returning-tax: taxes-2026 returning payslip us-taxes
renting: fair-rental-law vaad-bayit arnona rent-assistance
fair-rental-law: renting vaad-bayit rent-assistance arnona
buying: purchase-tax mortgage tabu new-build
purchase-tax: buying olim-mortgage mortgage betterment-tax
mortgage: olim-mortgage mortgage-insurance buying purchase-tax
taxes-2026: returning-tax payslip us-taxes osek
arnona: first-week renting rent-assistance vaad-bayit
health: shaban first-week returning emergency
driving: car car-insurance transport first-week
shipping: car cash returning pets
aliyah-numbers: first-week sal-klita ulpan hebrew
hebrew: ulpan glossary first-week emergency
glossary: hebrew renting buying tabu
sal-klita: rent-assistance bank first-week ulpan
ulpan: hebrew sal-klita degree jobs
bank: first-week sal-klita cash us-taxes
passport: first-week sal-klita transport phone
degree: licensing jobs students ulpan
licensing: degree jobs work-rights osek
payslip: taxes-2026 work-rights osek returning-tax
work-rights: payslip jobs osek licensing
students: degree ulpan jobs sal-klita
car: driving car-insurance shipping transport
rent-assistance: renting sal-klita arnona fair-rental-law
child-allowance: daycare schools sal-klita health
vaad-bayit: renting fair-rental-law arnona buying
rental-tax: betterment-tax taxes-2026 purchase-tax osek
new-build: buying mortgage tabu purchase-tax
tabu: buying new-build glossary renovation
pets: shipping first-week renting returning
electricity: phone arnona renting vaad-bayit
safe-room: emergency renovation renting buying
shaban: health seniors returning first-week
betterment-tax: rental-tax wills purchase-tax buying
osek: taxes-2026 payslip us-taxes work-rights
cash: bank shipping us-taxes taxes-2026
us-taxes: taxes-2026 returning-tax bank osek
wills: betterment-tax buying us-taxes returning-tax
renovation: buying tabu safe-room new-build
mortgage-insurance: mortgage olim-mortgage buying car-insurance
phone: electricity bank first-week transport
car-insurance: car driving mortgage-insurance transport
transport: driving car students seniors
emergency: safe-room health first-week phone
seniors: health shaban transport sal-klita
daycare: child-allowance schools work-rights sal-klita
jobs: degree licensing work-rights ulpan
olim-mortgage: mortgage buying purchase-tax mortgage-insurance
tel-aviv: renting schools arnona buying
cost-of-living: renting electricity transport arnona
rent-vs-buy: renting buying purchase-tax olim-mortgage
buy-before-aliyah: buying purchase-tax mortgage tabu
home-inspection: buying new-build renovation vaad-bayit
"""
RELATED = {}
for _line in _REL.strip().splitlines():
    _k, _v = _line.split(":")
    RELATED["guide-" + _k.strip()] = ["guide-" + x for x in _v.split()]
assert set(RELATED) == set(GUIDES), set(GUIDES) ^ set(RELATED)
for _k, _v in RELATED.items():
    assert len(_v) == 4 and _k not in _v and all(x in GUIDES for x in _v), _k

# keys that stay on the homepage app (interactive): link to /#key
SPA_ONLY = {"home", "contact-form", "plan"}
# pages that exist only as static pages (the app has no view for them)
STATIC_ONLY = {"editorial"} | set(HUB_KEY)

LANGS = ("en", "he")


def p_for(key, lang):
    """Path of a page key in a language."""
    if key == "home":
        return "/" if lang == "en" else "/he/"
    if key in PAGES:
        path = PAGES[key][0]
    elif key in GUIDES:
        path = "/guides/%s/" % GUIDES[key]["slug"]
    else:
        raise KeyError(key)
    return path if lang == "en" else "/he" + path


def all_keys():
    return list(PAGES) + list(GUIDES)


PATH_TO_KEY = {"/": "home"}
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
    """Last change of the source: today if it has uncommitted changes."""
    try:
        dirty = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", SRC_PATH],
                               cwd=ROOT, capture_output=True).returncode != 0
        if not dirty:
            out = subprocess.check_output(["git", "log", "-1", "--format=%cs", "--", SRC_PATH],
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
"guide-olim-mortgage": "2026-12-20",
"guide-tel-aviv": "2026-12-22",
"guide-cost-of-living": "2026-12-24",
"guide-rent-vs-buy": "2026-12-27",
"guide-buy-before-aliyah": "2026-12-29",
"guide-home-inspection": "2026-12-31"
}

# ------------------------------------------------------------- read source --
SRC = read(SRC_PATH)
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
    assert k in ("about", "editorial") or k in HUB_KEY or k in VIEWS, k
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
        if k and not (k == "home" and frag):
            return p_for(k, lang) + ("#" + frag if frag else "")
        return href
    if href.startswith("#"):
        frag = href[1:]
        if frag in ("", "home", "top"):
            return p_for("home", lang)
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
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
             "October", "November", "December"]
MONTHS_HE = ["בינואר", "בפברואר", "במרץ", "באפריל", "במאי", "ביוני", "ביולי", "באוגוסט", "בספטמבר",
             "באוקטובר", "בנובמבר", "בדצמבר"]


def full_date(iso, lang):
    y, m, d = (int(x) for x in iso.split("-"))
    return ("%d %s %d" % (d, MONTHS_EN[m - 1], y)) if lang == "en" else ("%d %s %d" % (d, MONTHS_HE[m - 1], y))


def minutes(post):
    b = post.select_one(".body.en")
    w = len(b.get_text().split()) if b else 500
    return max(2, round(w / 200))


def chk_iso(gid):
    """The 'Checked on' date of a guide (ISO), or None."""
    chk = POSTS[gid].select_one(".chk")
    m = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", chk.get_text() if chk else "")
    return "%s-%s-%s" % (m.group(3), m.group(2), m.group(1)) if m else None


NO_DISC = {"guide-sal-klita", "guide-child-allowance", "guide-rent-assistance", "guide-seniors"}


def needs_disc(gid):
    """The 'not legal or tax advice' line: only on guides with legal, tax or money content."""
    chk = POSTS[gid].select_one(".chk .en")
    if gid in NO_DISC:
        return False
    return POSTS[gid]["data-cat"] in ("law", "money") or bool(chk and "advice" in chk.get_text())


# dateModified: the later of the 'Checked on' date and the day the guide's text last changed (content hash)
HASH_FILE = "tools/guide_hashes.json"
try:
    _HASHES = json.loads(read(HASH_FILE))
except (OSError, ValueError):
    _HASHES = {}
_HASHES_NEW = {}


def guide_dates(key):
    """(published, modified) for a guide."""
    pub = PUBLISHED.get(key, LASTMOD)
    chk = chk_iso(key)
    h = hashlib.sha1(str(POSTS[key]).encode()).hexdigest()
    old = _HASHES.get(key)
    if old and old.get("sha1") == h:
        changed = old["modified"]
    elif old:
        changed = TODAY          # the text changed since the last build
    else:
        changed = max(pub, chk or pub)   # first build with hashes: trust the guide's own dates
    _HASHES_NEW[key] = {"sha1": h, "modified": changed}
    mod = max(pub, chk or pub, changed)
    return pub, mod


def guide_meta_p(gid, lang):
    """Category, 'Checked on <full date>', reading time and a link to how guides are checked."""
    post = POSTS[gid]
    c = CATS[post["data-cat"]]
    m = minutes(post)
    pub, mod = guide_dates(gid)
    chk_el = post.select_one(".chk ." + lang)
    iso = chk_iso(gid) or mod
    if chk_el is not None:
        # the guide's own line, with the full date ("Checked on 20.12.2026 · General information")
        txt = html.escape(chk_el.get_text(" ", strip=True))
        txt = re.sub(r"\d{2}\.\d{2}\.\d{4}", lambda _: '<time datetime="%s">%s</time>' % (iso, full_date(iso, lang)), txt, count=1)
    else:
        txt = ('Checked on <time datetime="%s">%s</time>' if lang == "en" else 'נבדק ב-<time datetime="%s">%s</time>') % (iso, full_date(iso, lang))
    if mod > iso:
        txt += (" · updated %s" if lang == "en" else " · עודכן ב-%s") % full_date(mod, lang)
    rd = ("%d-minute read" % m) if lang == "en" else ("%d דקות קריאה" % m)
    how = ("How we check our guides" if lang == "en" else "איך אנחנו בודקים את המדריכים")
    return BeautifulSoup('<p class="meta"><b>%s</b>%s · %s · <a href="%s">%s</a></p>'
                         % (c[0] if lang == "en" else c[1], txt, rd, p_for("editorial", lang), how), "html.parser")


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
    for ul_id, ids in PAGE_GUIDES.items():
        for ul in root.select("#" + ul_id):
            ul.clear()
            ul.append(BeautifulSoup("".join(guide_row(g, lang) for g in ids), "html.parser"))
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


def guides_hub(lang):
    """/guides/: 'Start here', then one section per category."""
    en = lang == "en"
    parts = ['<section class="hub-start" id="start-here" aria-labelledby="start-h"><h2 id="start-h">%s</h2><p class="mute">%s</p>'
             '<ol class="rows glist hub-ol">%s</ol></section>'
             % ("Start here" if en else "מתחילים כאן",
                "Just arrived? Read these in this order." if en else "הגעתם עכשיו? כדאי לקרוא לפי הסדר הזה.",
                "".join(guide_row(g, lang) for g in START_HERE))]
    for k in CAT_ORDER:
        ids = [g for g in POSTS if POSTS[g]["data-cat"] == k]
        if not ids:
            continue
        parts.append('<section class="hub-cat" id="cat-%s" aria-labelledby="cat-%s-h"><h2 id="cat-%s-h">%s</h2><p class="mute">%s</p>'
                     '<div class="idx">%s</div></section>'
                     % (k, k, k, '<a href="%s">%s</a>' % (p_for("hub-" + k, lang), CATS[k][0 if en else 1]),
                        CAT_INTRO[k][0 if en else 1],
                        "".join(guide_card(g, lang) for g in ids)))
    return BeautifulSoup('<div class="hub">%s</div>' % "".join(parts), "html.parser")


def hub_guides(cat):
    """All guides on a category's hub page: the category's own, then the "more" list."""
    return [g for g in POSTS if POSTS[g]["data-cat"] == cat] + HUBS[cat].get("more", [])


def hub_main(key, lang):
    """/guides/<category>/: breadcrumb, intro, the category's guides, and links to the other categories."""
    cat = HUB_KEY[key]
    h, en, i = HUBS[cat], lang == "en", 0 if lang == "en" else 1
    more = h.get("more", [])
    assert all(g in POSTS and POSTS[g]["data-cat"] != cat for g in more), key
    cr = [(n, u.replace(SITE, "")) for n, u in hub_crumbs(key, lang)]
    secs = [("Guides" if en else "המדריכים", [g for g in POSTS if POSTS[g]["data-cat"] == cat])]
    if more:
        secs.append((h["more_" + lang], more))
    body = "".join('<section class="hub-cat"><h2>%s</h2><div class="idx">%s</div></section>'
                   % (t, "".join(guide_card(g, lang) for g in ids)) for t, ids in secs)
    others = "".join('<li><a href="%s"><h3>%s</h3><p>%s</p></a></li>'
                     % (p_for("hub-" + c, lang), CATS[c][i], CAT_INTRO[c][i]) for c in HUBS if c != cat)
    svc = ('<p class="hub-svc">%s</p>' % home_links(lang)) if cat == "home" else ""
    return BeautifulSoup(
        '<main class="view" id="%s"><section class="sec phead"><div class="in">%s<div class="g12"><div class="c7">'
        '<h1 class="title">%s</h1></div><div class="c5"><p class="lead">%s</p></div></div></div></section>'
        '<section class="sec" style="padding-top:0"><div class="in"><div class="hub">%s%s'
        '<section class="hub-cat"><h2>%s</h2><ul class="rows glist">%s</ul></section></div></div></section></main>'
        % (key, crumbs_html(cr[:-1] + [(cr[-1][0], None)], lang), h["h1_" + lang], h["intro_" + lang], body, svc,
           "Other topics" if en else "נושאים נוספים", others), "html.parser").main


def home_links(lang):
    """Links to the 'your home' and packages pages, labelled with those pages' own headings."""
    return " · ".join('<a href="%s">%s</a>' % (p_for(k, lang), html.escape(lang_text(VIEWS[k].h1, lang)))
                      for k in ("yourhome", "packages"))


EDITORIAL = {
    "en": ("How we write and check our guides",
           "Our guides explain the practical side of moving to Israel: rights, benefits, taxes, renting and buying. "
           "This page explains where the information comes from and how we keep it current.",
           [("Where the facts come from",
             ["Every guide is based on official and reliable sources: government sites (gov.il), National Insurance "
              "(Bituach Leumi, btl.gov.il), the Israel Tax Authority, the Bank of Israel, municipalities, the relevant "
              "ministries and authorities, and Kol Zchut, the rights information site.",
              "Each guide lists its sources at the end, with links, so you can check them yourself."]),
            ("How every fact is checked",
             ["Every amount, date, deadline, phone number and eligibility rule is checked against a source before it "
              "is published, and amounts carry the year they apply to.",
              "If a fact can't be verified, it stays out. Where sources disagree, the guide says so and tells you to "
              "check with the authority instead of giving a number."]),
            ("Keeping guides current",
             ["Each guide shows the date it was last checked. Guides are checked again when a law, a rule or a "
              "yearly amount changes, and many amounts change every January."]),
            ("General information, not advice",
             ["The guides are general information. They are not legal, tax or financial advice. For your own case, "
              "check with a lawyer, an accountant or the relevant authority."]),
            ("Found a mistake?",
             ['Tell us on <a href="https://wa.me/972545881225" target="_blank" rel="noopener">WhatsApp</a> or through '
              'the <a href="/contact/">contact page</a>. We check every report against the source and correct the guide.']),
            ]),
    "he": ("איך אנחנו כותבים ובודקים את המדריכים",
           "המדריכים שלנו מסבירים את הצד המעשי של המעבר לישראל: זכויות, הטבות, מסים, שכירות וקנייה. "
           "כאן מוסבר מאיפה מגיע המידע ואיך אנחנו שומרים שהוא יהיה עדכני.",
           [("מאיפה מגיע המידע",
             ["כל מדריך מבוסס על מקורות רשמיים ואמינים: אתרי הממשלה (gov.il), ביטוח לאומי (btl.gov.il), רשות המסים, "
              "בנק ישראל, הרשויות המקומיות, המשרדים והרשויות הרלוונטיים, ואתר כל זכות.",
              "בסוף כל מדריך יש רשימת מקורות עם קישורים, כדי שתוכלו לבדוק בעצמכם."]),
            ("איך בודקים כל פרט",
             ["כל סכום, תאריך, מועד אחרון, מספר טלפון ותנאי זכאות נבדקים מול מקור לפני שהם עולים לאתר, ולצד כל סכום "
              "כתובה השנה שהוא נכון לה.",
              "מה שאי אפשר לאמת לא נכנס. כשמקורות סותרים זה את זה, אנחנו כותבים את זה ומפנים אתכם לבדוק מול הרשות, "
              "במקום לתת מספר."]),
            ("איך המדריכים נשארים עדכניים",
             ["בכל מדריך כתוב מתי הוא נבדק לאחרונה. מדריך נבדק שוב כשמשתנה חוק, כלל או סכום שנתי, והרבה סכומים "
              "מתעדכנים בכל ינואר."]),
            ("מידע כללי, לא ייעוץ",
             ["המדריכים הם מידע כללי, ולא ייעוץ משפטי, ייעוץ מס או ייעוץ פיננסי. את המקרה שלכם כדאי לבדוק עם עורך "
              "דין, רואה חשבון או הרשות הרלוונטית."]),
            ("מצאתם טעות?",
             ['כתבו לנו ב<a href="https://wa.me/972545881225" target="_blank" rel="noopener">וואטסאפ</a> או דרך '
              '<a href="/he/contact/">דף יצירת הקשר</a>. אנחנו בודקים כל פנייה מול המקור ומתקנים את המדריך.']),
            ]),
}


def editorial_main(lang):
    h1, lead, secs = EDITORIAL[lang]
    body = "".join("<h2>%s</h2>%s" % (h, "".join("<p>%s</p>" % p for p in ps)) for h, ps in secs)
    return BeautifulSoup(
        '<main class="view" id="editorial"><section class="sec phead"><div class="in g12"><div class="c7">'
        '<h1 class="title">%s</h1></div><div class="c5"><p class="lead">%s</p></div></div></section>'
        '<section class="sec" style="padding-top:0"><div class="in"><div class="post ed">%s</div></div></section></main>'
        % (h1, lead, body), "html.parser").main


# -------------------------------------------------------------- page bodies --
def view_main(key, lang):
    """The <main> element for a view page, ready for a static page."""
    if key == "editorial":
        return editorial_main(lang)
    if key in HUB_KEY:
        return hub_main(key, lang)
    if key == "about":
        sec = copy_el(about_sec)
        m = BeautifulSoup('<main class="view" id="about-page"></main>', "html.parser")
        sec.section["style"] = "padding-top:var(--sec)"
        m.main.append(sec)
        # the section has no h1: its h2 becomes the page heading
        h = m.find("h2")
        h.name = "h1"
        h["class"] = (h.get("class") or []) + ["title"]
        # the definition of NestIsrael goes under the heading
        d = m.select_one(".about-def")
        if d is not None:
            h.insert_after(d.extract())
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
        for el in main.select(".gsearch, #filters, #gempty, #gcount"):
            el.decompose()
        cards = main.select_one("#cards")
        prev = cards.find_previous_sibling("h2")
        if prev is not None and "vh" in (prev.get("class") or []):
            prev.decompose()
        cards.replace_with(guides_hub(lang))
    if key == "home":
        # interactive bits of the app's home view that do nothing on a static page
        for el in main.select("#home-ready"):
            el.decompose()
    if key == "contact":
        form = main.select_one("form#form")
        cta = copy_el(HEADER.select_one("a.btn.cta"))
        a = cta.a
        a["class"] = ["btn"]
        a["href"] = "#contact"  # -> /#contact (the booking form on the homepage)
        note = BAND.select_one("p.note")
        box = BeautifulSoup('<div class="cform"><div class="acts"></div></div>', "html.parser")
        box.select_one(".acts").append(a)
        if note is not None:  # the band no longer has a note
            box.div.append(copy_el(note))
        form.replace_with(box)
    for b in main.select("button.wcard, button.lchip"):
        b.name = "div"
        for a in ("type", "aria-pressed"):
            if b.has_attr(a):
                del b[a]
    fill_generated(main, lang)
    return main


def crumbs_html(items, lang):
    """Visible breadcrumb: [(name, href or None)]."""
    lis = []
    for name, href in items:
        if href:
            lis.append('<li><a href="%s">%s</a></li>' % (href, html.escape(name)))
        else:
            lis.append('<li aria-current="page">%s</li>' % html.escape(name))
    return ('<nav class="crumbs" aria-label="%s"><ol>%s</ol></nav>'
            % ("Breadcrumb" if lang == "en" else "פירורי לחם", "".join(lis)))


def guide_crumbs(gid, lang):
    cat = POSTS[gid]["data-cat"]
    return [(BRAND if lang == "en" else "ראשי", SITE + p_for("home", lang)),
            ("Guides" if lang == "en" else "מדריכים", SITE + p_for("guides", lang)),
            (CATS[cat][0 if lang == "en" else 1], SITE + p_for("hub-" + cat, lang)),
            (lang_text(POSTS[gid].h1, lang), SITE + p_for(gid, lang))]


def hub_crumbs(key, lang):
    return [(BRAND if lang == "en" else "ראשי", SITE + p_for("home", lang)),
            ("Guides" if lang == "en" else "מדריכים", SITE + p_for("guides", lang)),
            (CATS[HUB_KEY[key]][0 if lang == "en" else 1], SITE + p_for(key, lang))]


def post_main(gid, lang):
    pv = BeautifulSoup('<main id="postview"><div class="pv"><div id="posts"></div></div></main>', "html.parser")
    cr = guide_crumbs(gid, lang)
    pv.select_one(".pv").insert(0, BeautifulSoup(
        crumbs_html([(n, u.replace(SITE, "")) for n, u in cr[:-1]] + [(cr[-1][0], None)], lang), "html.parser"))
    art = copy_el(POSTS[gid])
    a = art.article
    del a["hidden"]
    # the 'Checked on' line moves into the meta line, with the full date
    for el in a.select(".chk"):
        el.decompose()
    a.select_one(".lede").insert_after(guide_meta_p(gid, lang))
    # outline: a guide whose sections are <h3> with no <h2> above them
    for body in a.select(".body"):
        first = body.find(["h2", "h3"])
        if first is not None and first.name == "h3":
            for h in body.find_all("h3"):
                h.name = "h2"
                h["class"] = (h.get("class") or []) + ["h3r"]
    # a real heading for the sources (it used to be a CSS label)
    srcs = a.select_one("ol.srcs")
    if srcs is not None:
        srcs.insert_before(BeautifulSoup('<h2 class="srcs-h">%s</h2>' % ("Sources" if lang == "en" else "מקורות"),
                                         "html.parser"))
    pv.select_one("#posts").append(a)
    more = [home_links(lang)] if gid in HOME_LINKS else []
    rel = ('<nav class="rel" aria-labelledby="rel-h"><h2 id="rel-h">%s</h2><ul class="rows glist">%s</ul>%s</nav>'
           % ("Related guides" if lang == "en" else "מדריכים קשורים",
              "".join(guide_row(g, lang) for g in RELATED[gid]),
              "".join('<p class="hub-svc">%s</p>' % x for x in more)))
    pv.select_one(".pv").append(BeautifulSoup(rel, "html.parser"))
    disc = soup.select_one("#postview p.disc")          # the legal/tax footnote, only where it applies
    if disc is not None and needs_disc(gid):
        pv.select_one(".pv").append(copy_el(disc))
    fill_generated(pv, lang)
    return pv.main


# ---------------------------------------------------------------- metadata --
def page_title_desc(key, lang):
    if key == "home":
        return HOME_HE[0], HOME_HE[1], lang_text(VIEWS["home"].find("h1"), lang)
    if key in GUIDES:
        g = GUIDES[key]
        return g["title_" + lang], g["desc_" + lang], lang_text(POSTS[key].h1, lang)
    path, t_en, d_en = PAGES[key]
    if key in HUB_KEY:
        return (t_en if lang == "en" else HE_TITLES[key], d_en if lang == "en" else HE_DESCS[key],
                HUBS[HUB_KEY[key]]["h1_" + lang])
    if key == "editorial":
        return (t_en, d_en, EDITORIAL["en"][0]) if lang == "en" else (HE_TITLES[key], HE_DESCS[key], EDITORIAL["he"][0])
    if key == "about":
        h1 = lang_text(about_sec.find("h2"), lang)
        if lang == "en":
            return t_en, d_en, h1
        return HE_TITLES["about"], lang_text(about_sec.select_one(".about-def"), "he"), h1
    v = VIEWS[key]
    h1 = lang_text(v.find("h1"), lang)
    if lang == "en":
        return t_en, d_en or v.get("data-desc"), h1
    lead = v.select_one("p.lead")
    return HE_TITLES.get(key, h1), HE_DESCS.get(key) or lang_text(lead, "he"), h1


def clip(s, n=158):
    s = s.strip()
    if len(s) <= n:
        return s
    cut = s[:n].rsplit(" ", 1)[0].rstrip(",;:.")
    return cut + "…"


def org_node(lang="en"):
    n = json.loads(json.dumps(ORG_LD))
    n["description"] = ORG_DESC_EN if lang == "en" else ORG_DESC_HE
    return n


def person_node():
    return {
        "@type": "Person", "@id": SITE + "/#asaf", "name": "Asaf Mimon", "alternateName": "אסף מימון",
        "jobTitle": "Founder, licensed real-estate broker in Israel",
        "image": SITE + "/img/assaf.jpg", "url": SITE + "/about/",
        "worksFor": {"@id": SITE + "/#org"}, "knowsLanguage": ["en", "he"],
        "homeLocation": {"@type": "Place", "name": "Tel Aviv-Yafo"},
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
    home = SITE + p_for("home", lang)
    if key in GUIDES:
        crumbs = [{"name": n, "item": u} for n, u in guide_crumbs(key, lang)]
    elif key in HUB_KEY:
        crumbs = [{"name": n, "item": u} for n, u in hub_crumbs(key, lang)]
    elif key == "home":
        crumbs = [{"name": BRAND, "item": home}]
    else:
        crumbs = [{"name": BRAND if lang == "en" else "ראשי", "item": home}]
        if key == "editorial":
            crumbs.append({"name": "About" if lang == "en" else "עלינו", "item": SITE + p_for("about", lang)})
        crumbs.append({"name": h1, "item": url})
    bc = {"@type": "BreadcrumbList", "@id": url + "#breadcrumb",
          "itemListElement": [dict(c, **{"@type": "ListItem", "position": i + 1}) for i, c in enumerate(crumbs)]}
    page_type = {"contact": "ContactPage", "about": "AboutPage", "guides": "CollectionPage"}.get(
        key, "CollectionPage" if key in HUB_KEY else "WebPage")
    page = {"@type": page_type, "@id": url + "#webpage", "url": url, "name": title, "description": desc,
            "inLanguage": lang, "isPartOf": {"@id": SITE + "/#site"}, "breadcrumb": {"@id": url + "#breadcrumb"},
            "about": {"@id": SITE + "/#org"}, "dateModified": guide_dates(key)[1] if key in GUIDES else LASTMOD}
    graph = [org_node(lang), {"@type": "WebSite", "@id": SITE + "/#site", "url": SITE + "/", "name": BRAND,
                              "alternateName": ["Nest Israel", "נסט ישראל"],
                              "inLanguage": ["en", "he"], "publisher": {"@id": SITE + "/#org"}}, page, bc]
    if key in GUIDES:
        pub, mod = guide_dates(key)
        page["mainEntity"] = {"@id": url + "#article"}
        page["lastReviewed"] = chk_iso(key) or mod
        body = main.select_one(".body." + lang)
        words = len((body or main).get_text(" ").split())
        cites = []
        for a_ in main.select("ol.srcs a[href]"):
            if a_["href"].startswith("http"):
                cites.append({"@type": "CreativeWork", "name": text_of(a_), "url": a_["href"]})
        art = {"@type": "Article", "@id": url + "#article", "headline": h1[:110], "description": desc,
               "inLanguage": lang, "url": url, "mainEntityOfPage": {"@id": url + "#webpage"},
               "author": {"@id": SITE + "/#org"}, "publisher": {"@id": SITE + "/#org"},
               "datePublished": pub, "dateModified": mod, "image": SITE + "/img/og.jpg",
               "wordCount": words, "isAccessibleForFree": True,
               "articleSection": CATS[POSTS[key]["data-cat"]][0 if lang == "en" else 1]}
        if cites:
            art["citation"] = cites
        graph.append(art)
    if key == "about":
        page["mainEntity"] = {"@id": SITE + "/#asaf"}
        graph.append(person_node())
    if key == "packages" or key in GUIDES:
        f = faq_node(main, lang, url)
        if f:
            graph.append(f)
    if key == "guides" or key in HUB_KEY:
        page["mainEntity"] = {"@id": url + "#list"}
        graph.append({"@type": "ItemList", "@id": url + "#list", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "url": SITE + p_for(g, lang), "name": lang_text(POSTS[g].h1, lang)}
            for i, g in enumerate(hub_guides(HUB_KEY[key]) if key in HUB_KEY else
                                  [g for k in CAT_ORDER for g in POSTS if POSTS[g]["data-cat"] == k])]})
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
    # the popup's text is not page content: keep it out of search snippets
    pop.find(id="lead-pop")["data-nosnippet"] = ""
    # language switch: links to the same page in the other language
    g = hdr.select_one(".lang")
    for b in g.find_all("button"):
        l = b["data-l"]
        a = hdr.new_tag("a", href=p_for(key, l) if key else p_for("home", l))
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
    navkey = "guides" if key in GUIDES or key in HUB_KEY else key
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
              "html[lang=he] .post .body h2.h3r{line-height:1.3;letter-spacing:-.01em}"
              # breadcrumbs, meta line, related guides, guides hub, editorial page
              ".crumbs ol{list-style:none;margin:0 0 8px;padding:0;display:flex;flex-wrap:wrap;gap:4px 0;font-size:14px;color:var(--mute)}"
              ".crumbs li+li::before{content:'›';margin:0 8px;opacity:.6}"
              ".crumbs a{color:var(--mute)}.crumbs [aria-current]{color:var(--ink)}"
              ".post .meta a{color:var(--mute)}"
              ".rel{margin-top:56px}.rel h2{font-size:clamp(22px,2.2vw,28px);margin:0 0 8px}"
              ".hub-start,.hub-cat{margin:0 0 64px;scroll-margin-top:110px}.hub h2{margin:0 0 6px}.hub>section>p.mute{margin:0 0 18px}"
              ".hub h2>a{color:inherit;text-decoration:none}.hub h2>a:hover{text-decoration:underline}"
              ".hub h2+.idx{margin-top:18px}"
              ".hub-svc{margin:20px 0 0;color:var(--mute)}.hub>.hub-svc{margin:-32px 0 64px}.hub-svc a{color:var(--ink)}"
              ".hub-ol{counter-reset:hs}.hub-ol>li{counter-increment:hs}"
              ".hub-ol>li>a .m::before{content:counter(hs) '. ';font-weight:600;color:var(--ink)}"
              ".post.ed{max-width:72ch;font-size:18px;line-height:1.7}.post.ed h2{margin:40px 0 12px;font-size:clamp(22px,2.2vw,28px)}"
              ".post.ed p{margin:0 0 14px}")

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


def fonts_for(lang):
    """Google Fonts URL with only the families a page in this language uses.
    English: Instrument Sans (text), Heebo (Hebrew words on English pages), Marcellus (logo), Cormorant (headings).
    Hebrew: Heebo (text, also Latin), Marcellus (logo), Frank Ruhl Libre (headings)."""
    fams = re.findall(r"family=([^&]+)", FONTS)
    keep = (("Instrument", "Heebo", "Marcellus", "Cormorant") if lang == "en" else ("Heebo", "Marcellus", "Frank"))
    out = [f for f in fams if f.startswith(keep)]
    return "https://fonts.googleapis.com/css2?" + "&".join("family=" + f for f in out) + "&display=swap"


def head_html(lang, title, desc, canonical, alternates, ld, og_type="website", robots="index,follow,max-image-preview:large",
              full_title=None):
    full_title = full_title or "%s | %s" % (title, BRAND)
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
<meta property="og:image:alt" content="{ogalt}">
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
        ogalt=("NestIsrael, relocation concierge and guides for moving to Israel, beside an illustration of a white Bauhaus building"
               if lang == "en" else "NestIsrael, ליווי ומדריכים למעבר לישראל, לצד איור של בניין באוהאוס לבן"),
        site=SITE, loc="en_US" if lang == "en" else "he_IL", loc2="he_IL" if lang == "en" else "en_US",
        icon=ICON, fonts=fonts_for(lang), cv=CSS_V, scss=STATIC_CSS,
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
                     robots or "index,follow,max-image-preview:large",
                     full_title=title if key == "home" else None)
    return ("<!DOCTYPE html>\n<!-- Generated by tools/build_pages.py from src/index.html. Do not edit by hand. -->\n"
            '<html lang="{l}" dir="{d}">\n{head}\n<body>\n{skip}\n{sprite}\n{hdr}\n{ms}\n{main}\n{band}\n{pop}\n{bbar}\n'
            "<script>{js}</script>\n<script>\n{lead_js}\n</script>\n</body>\n</html>\n").format(
        l=lang, d="rtl" if lang == "he" else "ltr", head=head, skip=skip, sprite=sprite, hdr=hdr, ms=ms,
        main=main, band=band, pop=pop, bbar=bbar, js=STATIC_JS, lead_js=lead_js)


# ------------------------------------------------------------- llms (text) --
def md_table(t):
    rows = []
    for tr in t.find_all("tr"):
        cells = [text_of(c).replace("|", "/") for c in tr.find_all(["th", "td"])]
        if cells:
            rows.append(cells)
    if not rows:
        return ""
    n = max(len(r) for r in rows)
    rows = [r + [""] * (n - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * n]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n\n" + "\n".join(out) + "\n\n"


def md_text(el, base=1):
    """Small HTML -> Markdown for llms-full.txt. Headings are shifted so h1 -> '#' * (1 + base)."""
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
        if n.name == "table":
            out.append(md_table(n))
            return
        if n.name in ("h1", "h2", "h3", "h4"):
            out.append("\n\n" + "#" * min(6, int(n.name[1]) + base) + " " + text_of(n) + "\n\n")
            return
        if n.name == "summary":
            out.append("\n\n### " + text_of(n) + "\n\n")
            return
        if n.name == "li":
            out.append("\n- ")
        if n.name in ("p", "div", "section", "ul", "ol", "details", "figure"):
            out.append("\n")
        if n.name == "a" and n.get("href", "").startswith(("http", "/")):
            t = text_of(n)
            href = n["href"] if n["href"].startswith("http") else SITE + n["href"]
            if t:
                out.append("[%s](%s)" % (t, href))
            return
        for c in n.children:
            walk(c)
        if n.name in ("p", "div", "li"):
            out.append("\n")

    walk(el)
    s = "".join(out)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r" *\n *", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    # list items one per line, not separated by blank lines
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"(\n- [^\n]*)\n\n(?=- )", r"\1\n", s)
    return s.strip()


def md_guide(gid, lang, main):
    """One guide as Markdown: one H1, a Category/Checked line, the text, FAQ as ### and #### Sources."""
    art = copy_el(main.select_one("article.post"))
    for el in art.select("h1, .lede, .meta, .srcs-h, ol.srcs"):
        el.decompose()
    pub, mod = guide_dates(gid)
    cat = CATS[POSTS[gid]["data-cat"]][0 if lang == "en" else 1]
    lines = ["# " + lang_text(POSTS[gid].h1, lang), "",
             "URL: %s%s" % (SITE, p_for(gid, lang)),
             ("Category: %s · Checked on: %s · Updated: %s" if lang == "en" else "קטגוריה: %s · נבדק: %s · עודכן: %s")
             % (cat, chk_iso(gid) or mod, mod), "",
             "> " + lang_text(POSTS[gid].select_one(".lede"), lang), "",
             md_text(art, base=0)]
    src = main.select("ol.srcs li a[href]")
    if src:
        lines += ["", "#### Sources" if lang == "en" else "#### מקורות", ""]
        lines += ["- [%s](%s)" % (text_of(a), a["href"]) for a in src]
    return "\n".join(lines)


def md_view(key, lang, main):
    m = copy_el(main)
    h1 = m.find("h1")
    title = text_of(h1) if h1 else key
    if h1:
        h1.decompose()
    return "# %s\n\nURL: %s%s\n\n%s" % (title, SITE, p_for(key, lang), md_text(m, base=0))


# -------------------------------------------------------------------- build --
def build():
    write("assets/site.css", "/* Generated by tools/build_pages.py from src/index.html + refine.css. Do not edit. */\n" + CSS)
    urls = []  # (key, lang)
    full_txt = {"en": [], "he": []}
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
            summaries[(key, lang)] = (title, desc)
            built = BeautifulSoup(doc, "html.parser").find(id=main["id"]) or main
            full_txt[lang].append(md_guide(key, lang, built) if key in GUIDES else md_view(key, lang, built))

    # the Hebrew home page (the English home page is the app, index.html)
    main = view_main("home", "he")
    title, desc, h1 = page_title_desc("home", "he")
    tmp = copy_el(main)
    strip_lang(tmp, "he")
    write("he/index.html", page_html("he", "home", main, title, desc, jsonld("home", "he", title, desc, h1, tmp)))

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
    def alts(key):
        return "".join('<xhtml:link rel="alternate" hreflang="%s" href="%s%s"/>' % (h, SITE, p_for(key, l))
                       for h, l in (("en", "en"), ("he", "he"), ("x-default", "en")))
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for lang in LANGS:
        sm.append("<url><loc>%s%s</loc><lastmod>%s</lastmod>%s</url>" % (SITE, p_for("home", lang), LASTMOD, alts("home")))
    for key, lang in urls:
        lm = guide_dates(key)[1] if key in GUIDES else LASTMOD
        sm.append("<url><loc>%s%s</loc><lastmod>%s</lastmod>%s</url>" % (SITE, p_for(key, lang), lm, alts(key)))
    priv = subprocess.run(["git", "log", "-1", "--format=%cs", "--", "privacy.html"], cwd=ROOT,
                          capture_output=True, text=True).stdout.strip() or LASTMOD
    sm.append("<url><loc>%s/privacy.html</loc><lastmod>%s</lastmod></url>" % (SITE, priv))
    if os.path.exists(os.path.join(ROOT, "accessibility.html")):
        acc = subprocess.run(["git", "log", "-1", "--format=%cs", "--", "accessibility.html"], cwd=ROOT,
                             capture_output=True, text=True).stdout.strip() or LASTMOD
        sm.append("<url><loc>%s/accessibility.html</loc><lastmod>%s</lastmod></url>" % (SITE, acc))
    sm.append("</urlset>")
    write("sitemap.xml", "\n".join(sm) + "\n")

    # robots.txt (src/ holds the editable copy of the homepage: not for search)
    bots = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-User", "Claude-SearchBot",
            "anthropic-ai", "PerplexityBot", "Perplexity-User", "Google-Extended", "Googlebot", "Bingbot",
            "Applebot", "Applebot-Extended", "CCBot", "meta-externalagent", "DuckAssistBot", "MistralAI-User"]
    rb = ["# nestisrael.com: everything public may be crawled, including by AI search and assistants.",
          "# /src/ and /tools/ hold the site's source files, not pages."]
    for b in bots + ["*"]:
        rb += ["", "User-agent: %s" % b, "Allow: /", "Disallow: /src/", "Disallow: /tools/"]
    rb += ["", "Sitemap: %s/sitemap.xml" % SITE]
    write("robots.txt", "\n".join(rb) + "\n")

    # llms.txt
    def_en = lang_text(BAND.select_one("footer.foot .foot-def"), "en")
    lines = ["# NestIsrael", "",
             "> " + def_en, "",
             "Website: %s/ (English) and %s/he/ (Hebrew). Free 20-minute intro call: %s/#contact. WhatsApp: %s."
             % (SITE, SITE, SITE, PHONE),
             "Address: %s, %s, Israel. Serves all of Israel." % (ORG_LD["address"]["streetAddress"], ORG_LD["address"]["addressLocality"]),
             "Also known as: Nest Israel, נסט ישראל.",
             "",
             "## Editorial policy", "",
             "Guides are based on official sources (gov.il, Bituach Leumi, the Israel Tax Authority, the Bank of Israel, "
             "municipalities, Kol Zchut), list their sources, and show the date each was last checked. They are general "
             "information, not legal or tax advice. Details: %s%s" % (SITE, p_for("editorial", "en")),
             "", "## Services and prices", ""]
    services, faq = KEY_FACTS()
    lines += ["- " + f for f in services]
    lines += ["", "## FAQ", ""]
    lines += ["- " + f for f in faq]
    lines += ["", "## Pages", ""]
    for k in PAGES:
        t, d = summaries[(k, "en")]
        lines.append("- [%s](%s%s): %s" % (t, SITE, p_for(k, "en"), d))
    lines += ["", "## Guides", ""]
    for k in GUIDES:
        lines.append("- [%s](%s%s): %s" % (GUIDES[k]["title_en"], SITE, p_for(k, "en"), GUIDES[k]["desc_en"]))
    lines += ["", "## Hebrew guides (מדריכים בעברית)", "",
              "- [דף הבית](%s/he/)" % SITE,
              "- [כל המדריכים](%s%s)" % (SITE, p_for("guides", "he"))]
    for k in GUIDES:
        lines.append("- [%s](%s%s): %s" % (GUIDES[k]["title_he"], SITE, p_for(k, "he"), GUIDES[k]["desc_he"]))
    lines += ["", "## Optional", "",
              "- [Full text of all pages, English](%s/llms-full.txt)" % SITE,
              "- [Full text of all pages, Hebrew](%s/llms-full-he.txt)" % SITE,
              "- [Privacy policy](%s/privacy.html)" % SITE,
              "- [Accessibility statement](%s/accessibility.html)" % SITE]
    write("llms.txt", "\n".join(lines) + "\n")
    write("llms-full.txt", "# NestIsrael: full text of the website (English)\n\n> " + def_en
          + "\n\n" + "\n\n---\n\n".join(full_txt["en"]) + "\n")
    def_he = lang_text(BAND.select_one("footer.foot .foot-def"), "he")
    write("llms-full-he.txt", "# NestIsrael: כל הטקסט באתר (עברית)\n\n> " + def_he
          + "\n\n" + "\n\n---\n\n".join(full_txt["he"]) + "\n")

    if _HASHES_NEW != _HASHES:
        write(HASH_FILE, json.dumps(_HASHES_NEW, indent=1, sort_keys=True) + "\n")
    update_index()
    print("built %d pages + he/index.html, lastmod %s" % (len(urls), LASTMOD))


def KEY_FACTS():
    """(services and prices, FAQ): quoted from the site (homepage package cards, home services, FAQ)."""
    services, faq = [], []
    pk = VIEWS["home"].select_one("#home-pk")
    for c in pk.select(".tcard"):
        services.append("%s (%s): %s. %s." % (lang_text(c.h3, "en"), lang_text(c.select_one("p.mute"), "en"),
                                             lang_text(c.select_one(".tprice"), "en"),
                                             lang_text(c.select_one("p.small"), "en")))
    for r in pk.select(".hrow"):
        s = r.find_all("span", recursive=False)
        services.append("%s: %s." % (lang_text(s[0], "en"), lang_text(s[1], "en")))
    services.append(lang_text(VIEWS["how"].select_one("#how-we-work .lines p"), "en"))
    services.append(lang_text(pk.select_one(".pfoot p"), "en"))
    for d in VIEWS["packages"].select(".faq details")[:5]:
        c = copy_el(d.find("p"))
        for a in c.find_all("a"):
            a.decompose()
        faq.append("%s %s" % (lang_text(d.summary, "en"), lang_text(c, "en")))
    clean = lambda l: [re.sub(r"\s+([,.])", r"\1", f) for f in l]
    return clean(services), clean(faq)


# ------------------------------------------------------- index.html update --
INDEX_KEEP_HASH = {"contact"}
MARK_A = "<!-- static-paths:start (generated by tools/build_pages.py) -->"
MARK_B = "<!-- static-paths:end -->"


def lean_index(s):
    """The public index.html: the app from src/index.html without the guide texts.

    Each <article class="post"> keeps its h1 and lede (the cards, rows, search and Ask Nest use them) and gets
    data-min (reading time), data-lean (the app loads the text from the guide's page) and data-disc (show the
    legal/tax footnote). The glossary has no body text (its table is filled by the script) and stays whole.
    """
    def one(m):
        art = m.group(0)
        gid = m.group(1)
        post = POSTS[gid]
        attrs = ' data-min="%d"' % minutes(post) + (' data-disc="1"' if needs_disc(gid) else "")
        if '<div class="body' not in art:
            return art.replace('id="%s"' % gid, 'id="%s"%s' % (gid, attrs), 1)
        h1 = re.search(r"<h1>.*?</h1>", art, re.S).group(0)
        lede = re.search(r'<p class="lede">.*?</p>', art, re.S).group(0)
        tag = re.match(r"<article[^>]*>", art).group(0)
        tag = tag.replace('id="%s"' % gid, 'id="%s"%s data-lean="1"' % (gid, attrs), 1)
        return "%s\n%s\n%s\n</article>" % (tag, h1, lede)
    out, n = re.subn(r'<article class="post" id="([^"]+)"[^>]*>.*?</article>', one, s, flags=re.S)
    assert n == len(POSTS), (n, len(POSTS))
    out = out.replace("<!-- static-paths:start", "<!-- Generated by tools/build_pages.py from src/index.html: edit src/index.html, not this file. -->\n<!-- static-paths:start", 1)
    return out


def update_index():
    """Give the homepage real links to the static pages, and write the public index.html.

    - every <a href="#key"> for a page key becomes <a href="/path/">
    - a small script (between the markers) maps those paths back to #key on
      click, so the app still routes by hash; guide and editorial links load
      their own page (in Hebrew when the app is in Hebrew), and an old
      /#guide-... link is sent to the guide's page
    - the three places where the script builds guide links use the same map
    - src/index.html keeps the full guides; index.html gets lean_index()
    """
    s = read(SRC_PATH)
    orig = s
    en_map = {k: p_for(k, "en") for k in all_keys()}
    real_pages = [k for k in en_map if k in GUIDES or k in STATIC_ONLY]
    # CTAs to #contact keep opening the booking form on the homepage
    link_map = {k: v for k, v in en_map.items() if k not in INDEX_KEEP_HASH and k not in STATIC_ONLY}
    block = (MARK_A + "\n<script>window.NESTP=%s;window.NESTX=%s;\n"
             "(function(){var h='';try{h=decodeURIComponent(location.hash.slice(1))}catch(e){}"
             "if(/^guide-/.test(h)&&NESTP[h]){var l='en';try{l=localStorage.getItem('kg-lang')||'en'}catch(e){}"
             "location.replace((l==='he'?'/he':'')+NESTP[h]);}})();\n"
             "document.addEventListener('click',function(e){if(e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;"
             "var a=e.target.closest&&e.target.closest('a[href^=\"/\"]');if(!a||a.target||a.hasAttribute('download'))return;"
             "var u=new URL(a.href,location.href);if(u.origin!==location.origin)return;var k=null;"
             "for(var x in NESTP){if(NESTP[x]===u.pathname){k=x;break;}}if(!k)return;"
             "if(NESTX.indexOf(k)>=0){if(document.documentElement.lang==='he'){e.preventDefault();location.href='/he'+u.pathname+u.hash;}return;}"
             "e.preventDefault();var h='#'+(u.hash?u.hash.slice(1):k);if(window.Nest&&Nest.go)Nest.go(h);else location.hash=h;});</script>\n"
             + MARK_B) % (json.dumps(en_map, separators=(",", ":")), json.dumps(real_pages, separators=(",", ":")))
    if MARK_A in s:
        s = re.sub(re.escape(MARK_A) + r".*?" + re.escape(MARK_B), lambda m: block, s, count=1, flags=re.S)
    else:
        anchor = "<script>\n{\n/* ---------- language ---------- */"
        assert s.count(anchor) == 1, "main script anchor not found"
        s = s.replace(anchor, block + "\n" + anchor, 1)

    # static <a href="#key"> in the markup (not inside <script>)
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
        write(SRC_PATH, s)
        print("%s: links and path map updated" % SRC_PATH)
    pub = lean_index(s)
    try:
        cur = read("index.html")
    except OSError:
        cur = None
    if pub != cur:
        write("index.html", pub)
        print("index.html written (%d KB, source %d KB)" % (len(pub.encode()) // 1024, len(s.encode()) // 1024))


if __name__ == "__main__":
    build()
