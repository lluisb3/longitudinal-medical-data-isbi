"""Structural, content and link checks for the workshop website (issue #1).

Standard library only. Run from the repo root with:

    python3 -m unittest discover -s tests

The page is parsed lazily: if index.html (or another required file) is
missing, every test that needs it fails individually with a clear message
instead of the whole module erroring at import time.
"""

import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "index.html"
CSS = ROOT / "css" / "style.css"

ISBI_URL = "https://biomedicalimaging.org/2027/"
ISBI_WORKSHOPS_URL = "https://biomedicalimaging.org/2027/workshops/"
ISBI_PAPERS_URL = "https://biomedicalimaging.org/2027/papers/"

SECTION_IDS = ["top", "intro", "cfp", "speakers", "schedule", "organizers", "contact"]

NAV_BRAND = ("Longitudinal Medical Data @ ISBI 2027", "#top")
NAV_LINKS = [
    ("Home", "#top"),
    ("Call for Papers", "#cfp"),
    ("Speakers", "#speakers"),
    ("Schedule", "#schedule"),
    ("Organizers", "#organizers"),
    ("Contact", "#contact"),
]

TITLE = "Longitudinal Medical Data Analysis @ ISBI 2027"
H1 = "Longitudinal Medical Data Analysis"
SUBTITLE = "Workshop at IEEE ISBI 2027 · May 25, 2027 · Lausanne, Switzerland"

INTRO_P1 = (
    "Understanding disease as a dynamic process requires models that capture how "
    "biological, clinical, and behavioral variables evolve over time. The natural "
    "process of clinical data capture is longitudinal where each patient will undergo "
    "successive medical exams at irregular time intervals. Longitudinal imaging "
    "follow-up is key to robustly assess response to treatment in diseases such as "
    "oncological, neurodegenerative or cardiovascular. Yet, few AI-based medical data "
    "analysis models were proposed to adequately leverage the wealth of such "
    "longitudinal data."
)
INTRO_P2 = (
    "This workshop aims to bridge the gap between advanced computational engineering "
    "and clinical translation in temporal data analysis, with a strong focus on "
    "longitudinal bioimaging such as MRI, CT, PET or microscopy. We will invite "
    "contributions focusing on novel temporal representation learning, predictive "
    "modeling of disease trajectories, segmentation and lesion tracking, "
    "self-supervised representation learning for serial data, continuous-time "
    "modeling (e.g. state-space, neural ODEs), generative disease progression "
    "modeling, and the translation of AI-derived insights into clinical practice."
)

DEADLINE_HEAD = "Submission Deadline: January 26, 2027, 23:59 AoE"
DEADLINE_NOTE = "Set by ISBI 2027 for all workshops. No extensions."
DATES = [
    "Submission Portal Opens: December 1, 2026",
    DEADLINE_HEAD,  # followed by DEADLINE_NOTE
    "Review Period: January 27 – February 16, 2027",
    "Paper Acceptance Notification: February 23, 2027",
    "Camera Ready: March 9, 2027, 23:59 AoE",
    "Workshop: May 25, 2027, Lausanne",
]

GUIDELINE_1 = (
    "Submissions and reviews are managed through OpenReview. The submission link "
    "will be posted here when the portal opens."
)
GUIDELINE_2 = (
    "We welcome original research papers of up to 4 pages in the official IEEE ISBI "
    "format, plus one page for references. Formatting instructions and templates: "
    "ISBI 2027 author instructions."
)
GUIDELINE_2_SUB = [
    "Papers must be anonymized and uploaded as a single PDF.",
    "Posting papers on preprint servers such as arXiv is permitted.",
]
GUIDELINE_3 = (
    "Accepted papers will be presented as orals or posters. At least one author must "
    "register for ISBI 2027 and present in person."
)
GUIDELINE_4 = "Accepted papers will be published in the ISBI 2027 conference proceedings."

TOPICS_LEAD = (
    "We invite submissions on topics related to longitudinal medical image analysis, "
    "including machine learning algorithms, clinical applications, and open datasets. "
    "Topics include, but are not limited to:"
)
TOPICS = [
    ("Spatiotemporal quantification",
     "longitudinal lesion detection, semantic segmentation, differential morphometry, "
     "and automated tracking of structural anomalies over time."),
    ("Temporal representation learning",
     "self-supervised paradigms for serial data, contrastive learning tailored for "
     "patient-specific baselines, and robust architectures for handling missing or "
     "sparse time-points."),
    ("Continuous-time and dynamical systems",
     "neural ODEs, state-space models, flow-matching techniques, and flexible "
     "time-aware architectures for prognostic trajectory prediction and dynamic "
     "survival analysis."),
    ("Generative progression modeling",
     "GANs, diffusion models, and VAEs for synthesizing future disease states and "
     "counterfactual therapeutic simulations."),
    ("Clinical trustworthiness and XAI",
     "post-hoc and intrinsic explainability methods tailored for longitudinal shifts, "
     "quantifying predictive uncertainty, and mitigating dataset bias to ensure "
     "generalizability across clinical workflows."),
    ("Open science ecosystems",
     "standardized benchmarking protocols, reproducibility studies, and the release of "
     "curated, multi-center longitudinal medical imaging datasets."),
]

ORGANIZERS = [
    {
        "name": "Adrien Depeursinge",
        "slug": "adrien-depeursinge",
        "initials": "AD",
        "role_parts": ["Full Professor", "HES-SO Valais-Wallis / CHUV"],
        "bio": (
            "Full professor at the Institute of Informatics of HES-SO Valais-Wallis, "
            "Switzerland, since 2014 and group leader at the Department of Nuclear "
            "Medicine and Molecular Imaging, CHUV, since 2018. More than 85 journal "
            "publications on artificial intelligence for image-based personalized "
            "medicine."
        ),
    },
    {
        "name": "Dorina Thanou",
        "slug": "dorina-thanou",
        "initials": "DT",
        "role_parts": ["Senior Scientist and Lecturer", "EPFL"],
        "bio": (
            "Senior Scientist and Lecturer at EPFL, where she leads strategic initiatives "
            "on AI for Health within the EPFL AI Center, and Executive Director of the "
            "National AI Initiative for Precision Oncology (NAIPO). ELLIS Scholar and "
            "IEEE Senior Member."
        ),
    },
]

# partner logo stem -> substring the alt text must contain (case-insensitive)
PARTNER_LOGOS = {"hes-so-valais": "HES-SO", "chuv": "CHUV", "epfl": "EPFL"}

CONTACT_EMAIL = "adrien.depeursinge@hevs.ch"

FOOTER_TEXT = "© 2027 Longitudinal Medical Data Analysis Workshop @ IEEE ISBI 2027"


# --------------------------------------------------------------------------
# Minimal DOM built on html.parser
# --------------------------------------------------------------------------

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
        "meta", "param", "source", "track", "wbr"}
# Elements whose end tag may legally be omitted (not flagged as unclosed).
OPTIONAL_END = {"html", "head", "body", "p", "li", "dt", "dd", "option",
                "thead", "tbody", "tfoot", "tr", "td", "th", "colgroup"}
# Start of these closes an open <p> (HTML parsing rules, simplified).
CLOSES_P = {"address", "article", "aside", "blockquote", "div", "dl", "fieldset",
            "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6",
            "header", "hr", "main", "nav", "ol", "p", "pre", "section", "table", "ul"}
# Boundaries of these produce whitespace in extracted text.
BLOCK = CLOSES_P | {"br", "li", "dt", "dd", "td", "th", "tr", "figcaption",
                    "html", "body", "head", "title"}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}


def norm(text):
    """Collapse all whitespace (including NBSP) to single spaces."""
    return " ".join(text.split())


class Node:
    def __init__(self, tag, attrs, parent, index):
        self.tag = tag
        self.attrs = {k: (v if v is not None else "") for k, v in attrs}
        self.parent = parent
        self.children = []  # Node or str
        self.index = index  # document order

    # -- tree helpers -----------------------------------------------------
    def iter(self):
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.iter()

    def find_all(self, tag=None, cls=None, pred=None):
        out = []
        for n in self.iter():
            if tag is not None and n.tag != tag and not (
                    isinstance(tag, (set, tuple, list)) and n.tag in tag):
                continue
            if cls is not None and cls not in n.classes:
                continue
            if pred is not None and not pred(n):
                continue
            out.append(n)
        return out

    def find(self, tag=None, cls=None, pred=None):
        found = self.find_all(tag, cls, pred)
        return found[0] if found else None

    def ancestors(self):
        node = self.parent
        while node is not None:
            yield node
            node = node.parent

    def is_inside(self, other):
        return any(a is other for a in self.ancestors())

    @property
    def classes(self):
        return self.attrs.get("class", "").split()

    def _raw_text(self, skip=()):
        parts = []
        for child in self.children:
            if isinstance(child, str):
                parts.append(child)
            elif child.tag in skip:
                continue
            else:
                sep = " " if child.tag in BLOCK else ""
                parts.append(sep + child._raw_text(skip) + sep)
        return "".join(parts)

    def text(self, skip=()):
        """Normalized text content; descendants whose tag is in `skip` are omitted."""
        return norm(self._raw_text(skip))

    def __repr__(self):
        return "<%s %r>" % (self.tag, self.attrs)


class DomBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.counter = 0
        self.root = Node("#document", [], None, 0)
        self.stack = [self.root]
        self.comments = []  # (text, parent Node)
        self.doctype = None
        self.problems = []  # markup balance problems

    def _new(self, tag, attrs):
        self.counter += 1
        node = Node(tag, attrs, self.stack[-1], self.counter)
        self.stack[-1].children.append(node)
        return node

    def _open_tags(self):
        return [n.tag for n in self.stack]

    def handle_decl(self, decl):
        self.doctype = decl

    def handle_starttag(self, tag, attrs):
        if tag in CLOSES_P and "p" in self._open_tags():
            # implicitly close the innermost open <p>
            while self.stack[-1].tag != "p":
                self.stack.pop()
            self.stack.pop()
        if tag == "li":
            for n in reversed(self.stack):
                if n.tag in ("ul", "ol"):
                    break
                if n.tag == "li":
                    while self.stack[-1] is not n:
                        self.stack.pop()
                    self.stack.pop()
                    break
        node = self._new(tag, attrs)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self._new(tag, attrs)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        tags = self._open_tags()
        if tag not in tags:
            if tag != "p":
                self.problems.append("stray end tag </%s>" % tag)
            return
        while self.stack[-1].tag != tag:
            unclosed = self.stack.pop()
            if unclosed.tag not in OPTIONAL_END:
                self.problems.append("<%s> closed implicitly by </%s>" % (unclosed.tag, tag))
        self.stack.pop()

    def handle_data(self, data):
        self.stack[-1].children.append(data)

    def handle_comment(self, data):
        self.comments.append((data, self.stack[-1]))

    def close(self):
        super().close()
        for n in self.stack[1:]:
            if n.tag not in OPTIONAL_END:
                self.problems.append("<%s> never closed" % n.tag)


class Site:
    def __init__(self, raw):
        self.raw = raw
        builder = DomBuilder()
        builder.feed(raw)
        builder.close()
        self.root = builder.root
        self.comments = builder.comments
        self.doctype = builder.doctype
        self.problems = builder.problems
        self.ids = {}
        for n in self.root.iter():
            if "id" in n.attrs:
                self.ids.setdefault(n.attrs["id"], []).append(n)

    def by_id(self, ident):
        nodes = self.ids.get(ident, [])
        return nodes[0] if nodes else None

    def comments_in(self, node):
        return [norm(text) for text, parent in self.comments
                if parent is node or parent.is_inside(node)]


_SITE_CACHE = {}


def load_site():
    if "site" not in _SITE_CACHE:
        _SITE_CACHE["site"] = Site(INDEX.read_text(encoding="utf-8")) if INDEX.is_file() else None
    return _SITE_CACHE["site"]


def is_external(url):
    return url.lower().startswith(("http://", "https://", "//"))


def is_local_ref(url):
    url = url.strip()
    if not url or url.startswith("#"):
        return False
    scheme = urlsplit(url).scheme.lower()
    return scheme == "" and not url.startswith("//")


def local_path(url):
    path = unquote(urlsplit(url.strip()).path)
    target = (ROOT / path.lstrip("/"))
    if path.endswith("/") or path == "":
        target = target / "index.html"
    return target


def existing_partner_logos():
    """{stem: filename} for partner logo files present in img/logos/."""
    found = {}
    logos_dir = ROOT / "img" / "logos"
    if logos_dir.is_dir():
        for f in sorted(logos_dir.iterdir()):
            if f.is_file() and not f.name.startswith("."):
                stem = f.name.split(".", 1)[0]
                if stem in PARTNER_LOGOS and "." in f.name:
                    found.setdefault(stem, f.name)
    return found


class SiteTestCase(unittest.TestCase):
    """Base class: provides self.site / self.css, failing clearly if missing."""

    def setUp(self):
        if not INDEX.is_file():
            self.fail("index.html missing at repo root (%s)" % INDEX)
        self.site = load_site()

    def css(self):
        if not CSS.is_file():
            self.fail("css/style.css missing (%s)" % CSS)
        text = CSS.read_text(encoding="utf-8")
        return re.sub(r"/\*.*?\*/", "", text, flags=re.S)  # drop comments

    def section(self, ident):
        node = self.site.by_id(ident)
        self.assertIsNotNone(node, 'no element with id="%s"' % ident)
        return node


# --------------------------------------------------------------------------
# AC: valid standalone HTML5 page, no build step, no JavaScript
# --------------------------------------------------------------------------

class TestDocument(SiteTestCase):

    def test_starts_with_html5_doctype(self):
        self.assertIsNotNone(self.site.doctype, "missing <!DOCTYPE html>")
        self.assertEqual(self.site.doctype.strip().lower(), "doctype html")
        self.assertTrue(self.site.raw.lstrip("﻿").lstrip().lower().startswith("<!doctype html>"),
                        "<!DOCTYPE html> must be the first thing in index.html")

    def test_html_lang_is_en(self):
        htmls = self.site.root.find_all("html")
        self.assertEqual(len(htmls), 1, "expected exactly one <html> element")
        self.assertEqual(htmls[0].attrs.get("lang"), "en")

    def test_has_single_head_and_body(self):
        self.assertEqual(len(self.site.root.find_all("head")), 1)
        self.assertEqual(len(self.site.root.find_all("body")), 1)

    def test_declares_utf8_charset(self):
        metas = self.site.root.find_all("meta")
        charset = [m for m in metas if m.attrs.get("charset", "").lower() == "utf-8"]
        self.assertTrue(charset, 'missing <meta charset="utf-8"> (page uses non-ASCII text)')

    def test_title_is_exact(self):
        titles = self.site.root.find_all("title")
        self.assertEqual(len(titles), 1, "expected exactly one <title>")
        self.assertEqual(titles[0].text(), TITLE)

    def test_viewport_meta_for_mobile(self):
        vp = self.site.root.find("meta", pred=lambda n: n.attrs.get("name") == "viewport")
        self.assertIsNotNone(vp, "missing viewport meta")
        content = vp.attrs.get("content", "").replace(" ", "")
        self.assertIn("width=device-width", content)
        self.assertIn("initial-scale=1", content)

    def test_meta_description_is_meaningful(self):
        desc = self.site.root.find("meta", pred=lambda n: n.attrs.get("name") == "description")
        self.assertIsNotNone(desc, "missing meta description")
        content = norm(desc.attrs.get("content", ""))
        self.assertGreaterEqual(len(content), 30, "meta description too short: %r" % content)
        self.assertIn("ISBI", content)

    def test_links_external_stylesheet(self):
        sheets = self.site.root.find_all(
            "link", pred=lambda n: "stylesheet" in n.attrs.get("rel", "").lower().split())
        hrefs = [s.attrs.get("href", "") for s in sheets]
        self.assertIn("css/style.css", hrefs)
        self.assertTrue(CSS.is_file(), "css/style.css missing")

    def test_no_javascript_anywhere(self):
        self.assertEqual(self.site.root.find_all("script"), [], "<script> is not allowed")
        handlers = [(n.tag, k) for n in self.site.root.iter() for k in n.attrs
                    if k.lower().startswith("on")]
        self.assertEqual(handlers, [], "inline event handlers are not allowed")
        js_urls = [n for n in self.site.root.iter()
                   for k in ("href", "src", "action")
                   if n.attrs.get(k, "").strip().lower().startswith("javascript:")]
        self.assertEqual(js_urls, [], "javascript: URLs are not allowed")

    def test_markup_is_balanced(self):
        self.assertEqual(self.site.problems, [], "unbalanced markup")

    def test_ids_are_unique(self):
        dups = {k: len(v) for k, v in self.site.ids.items() if len(v) > 1}
        self.assertEqual(dups, {}, "duplicate ids")

    def test_all_section_ids_exist(self):
        missing = [i for i in SECTION_IDS if i not in self.site.ids]
        self.assertEqual(missing, [], "missing stable section ids")

    def test_sections_appear_in_page_order(self):
        positions = [self.section(i).index for i in SECTION_IDS]
        self.assertEqual(positions, sorted(positions),
                         "sections must appear in order %s" % SECTION_IDS)


# --------------------------------------------------------------------------
# AC: sticky nav with brand and ordered links that resolve
# --------------------------------------------------------------------------

class TestNav(SiteTestCase):

    def nav(self):
        navs = self.site.root.find_all("nav")
        self.assertEqual(len(navs), 1, "expected exactly one <nav>")
        return navs[0]

    def test_nav_brand_then_links_in_order(self):
        links = [(a.text(), a.attrs.get("href")) for a in self.nav().find_all("a")]
        self.assertEqual(links, [NAV_BRAND] + NAV_LINKS)

    def test_every_nav_anchor_resolves(self):
        for a in self.nav().find_all("a"):
            href = a.attrs.get("href", "")
            self.assertTrue(href.startswith("#"), "nav link %r is not an anchor" % href)
            self.assertIn(href[1:], self.site.ids, "nav anchor %s has no target" % href)

    def test_nav_is_sticky(self):
        self.assertRegex(self.css(), r"position\s*:\s*sticky", "nav must be sticky")


# --------------------------------------------------------------------------
# AC: banner
# --------------------------------------------------------------------------

class TestBanner(SiteTestCase):

    def banner(self):
        top = self.section("top")
        self.assertTrue("banner" in top.classes or top.find(cls="banner") is not None,
                        'id="top" must be (or contain) the .banner element')
        return top

    def test_banner_has_local_isbi_logo_linked_to_isbi(self):
        top = self.banner()
        imgs = top.find_all("img", pred=lambda n: n.attrs.get("src") == "img/isbi2027-logo.png")
        self.assertEqual(len(imgs), 1, "banner must show img/isbi2027-logo.png")
        img = imgs[0]
        self.assertTrue(norm(img.attrs.get("alt", "")), "ISBI logo needs alt text")
        self.assertIn("ISBI", img.attrs.get("alt", ""))
        link = next((a for a in img.ancestors() if a.tag == "a"), None)
        self.assertIsNotNone(link, "ISBI logo must be wrapped in a link")
        self.assertEqual(link.attrs.get("href"), ISBI_URL)

    def test_isbi_logo_file_is_a_real_png(self):
        logo = ROOT / "img" / "isbi2027-logo.png"
        self.assertTrue(logo.is_file(), "img/isbi2027-logo.png missing")
        self.assertEqual(logo.read_bytes()[:8], b"\x89PNG\r\n\x1a\n", "logo is not a PNG")

    def test_banner_h1_is_exact(self):
        h1s = self.site.root.find_all("h1")
        self.assertEqual(len(h1s), 1, "page must have exactly one <h1>")
        self.assertTrue(h1s[0].is_inside(self.banner()), "<h1> must be in the banner")
        self.assertEqual(h1s[0].text(), H1)

    def test_banner_subtitle_is_exact(self):
        texts = [n.text() for n in self.banner().iter()]
        self.assertIn(SUBTITLE, texts, "banner must contain an element with exactly the subtitle")

    def test_banner_links_to_isbi_workshops_page(self):
        hrefs = [a.attrs.get("href") for a in self.banner().find_all("a")]
        self.assertIn(ISBI_WORKSHOPS_URL, hrefs)


# --------------------------------------------------------------------------
# AC: partner logos row (consistency with img/logos/ at test time)
# --------------------------------------------------------------------------

class TestPartners(SiteTestCase):

    def test_partner_row_matches_logo_files(self):
        logos = existing_partner_logos()
        partners = self.site.root.find_all(cls="partners")
        logo_imgs = self.site.root.find_all(
            "img", pred=lambda n: n.attrs.get("src", "").lstrip("./").startswith("img/logos/"))
        if not logos:
            self.assertEqual(partners, [], "no logo files exist: .partners row must be left out")
            self.assertEqual(logo_imgs, [], "no logo files exist: no <img> may point to img/logos/")
            self.assertIn("<!-- TODO: partner logos -->", self.site.raw)
            return
        self.assertEqual(len(partners), 1, "expected one .partners row")
        row = partners[0]
        shown = {}
        for img in row.find_all("img"):
            src = img.attrs.get("src", "")
            self.assertTrue(local_path(src).is_file(), "partner logo %r does not exist" % src)
            shown[src] = img
        for stem, filename in logos.items():
            src = "img/logos/" + filename
            self.assertIn(src, shown, "logo file %s exists but is not shown" % src)
            alt = norm(shown[src].attrs.get("alt", ""))
            self.assertIn(PARTNER_LOGOS[stem].lower(), alt.lower(),
                          "alt for %s must name the institution, got %r" % (src, alt))
        for img in logo_imgs:
            self.assertTrue(img.is_inside(row), "partner logo outside the .partners row")


# --------------------------------------------------------------------------
# AC: introduction
# --------------------------------------------------------------------------

class TestIntro(SiteTestCase):

    def test_intro_has_two_paragraph_abstract_in_order(self):
        paras = [p.text() for p in self.section("intro").find_all("p")]
        self.assertIn(INTRO_P1, paras)
        self.assertIn(INTRO_P2, paras)
        i = paras.index(INTRO_P1)
        self.assertEqual(paras[i + 1:i + 2], [INTRO_P2],
                         "the two abstract paragraphs must be consecutive and in order")


# --------------------------------------------------------------------------
# AC: call for papers
# --------------------------------------------------------------------------

def _heading(section, text):
    return section.find(HEADINGS, pred=lambda n: n.text() == text)


def _list_after(section, heading):
    return section.find(("ul", "ol"), pred=lambda n: n.index > heading.index)


def _top_items(lst):
    return [c for c in lst.children if isinstance(c, Node) and c.tag == "li"]


class TestCallForPapers(SiteTestCase):

    def cfp(self):
        return self.section("cfp")

    def dates_box(self):
        boxes = self.cfp().find_all(cls="dates-box")
        self.assertEqual(len(boxes), 1, "#cfp must contain exactly one .dates-box")
        return boxes[0]

    def test_cfp_order_dates_then_guidelines_then_topics(self):
        cfp = self.cfp()
        box = self.dates_box()
        guide = _heading(cfp, "Guidelines")
        topics = _heading(cfp, "Topics of Interest")
        self.assertIsNotNone(guide, 'missing heading "Guidelines" in #cfp')
        self.assertIsNotNone(topics, 'missing heading "Topics of Interest" in #cfp')
        self.assertLess(box.index, guide.index, "dates box must come before Guidelines")
        self.assertLess(guide.index, topics.index, "Guidelines must come before Topics")
        self.assertFalse(guide.is_inside(box), "Guidelines must not be inside the dates box")

    def test_important_dates_heading_precedes_guidelines(self):
        heading = _heading(self.cfp(), "Important Dates")
        self.assertIsNotNone(heading, 'missing heading "Important Dates" in #cfp')
        guide = _heading(self.cfp(), "Guidelines")
        self.assertIsNotNone(guide)
        self.assertLess(heading.index, guide.index)

    def test_dates_list_exact_and_in_order(self):
        items = self.dates_box().find_all("li")
        self.assertEqual(len(items), len(DATES), "dates box must list exactly 6 dates")
        texts = [li.text() for li in items]
        for i, expected in enumerate(DATES):
            if expected == DEADLINE_HEAD:
                self.assertTrue(texts[i].startswith(DEADLINE_HEAD), texts[i])
                rest = texts[i][len(DEADLINE_HEAD):].strip()
                self.assertEqual(rest, DEADLINE_NOTE, "deadline sub-note mismatch")
            else:
                self.assertEqual(texts[i], expected)

    def test_dates_are_bold(self):
        for li in self.dates_box().find_all("li"):
            bold = li.find(("strong", "b"))
            self.assertIsNotNone(bold, "date item not bold: %r" % li.text())
            self.assertTrue(bold.text(), "empty bold element in %r" % li.text())

    def test_guidelines_content_exact(self):
        cfp = self.cfp()
        guide = _heading(cfp, "Guidelines")
        self.assertIsNotNone(guide, 'missing heading "Guidelines" in #cfp')
        lst = _list_after(cfp, guide)
        self.assertIsNotNone(lst, "no list after Guidelines")
        items = _top_items(lst)
        self.assertEqual(len(items), 4, "Guidelines must have 4 top-level items")
        texts = [li.text(skip=("ul", "ol")) for li in items]
        self.assertEqual(texts, [GUIDELINE_1, GUIDELINE_2, GUIDELINE_3, GUIDELINE_4])
        sub = items[1].find(("ul", "ol"))
        self.assertIsNotNone(sub, "second guideline must have a nested list")
        self.assertEqual([li.text() for li in _top_items(sub)], GUIDELINE_2_SUB)
        for other in (items[0], items[2], items[3]):
            self.assertIsNone(other.find(("ul", "ol")), "unexpected nested list")

    def test_guidelines_link_to_isbi_author_instructions(self):
        cfp = self.cfp()
        guide = _heading(cfp, "Guidelines")
        self.assertIsNotNone(guide)
        item = _top_items(_list_after(cfp, guide))[1]
        links = [(a.text(), a.attrs.get("href")) for a in item.find_all("a")]
        self.assertIn(("ISBI 2027 author instructions", ISBI_PAPERS_URL), links)

    def test_openreview_placeholder_marked_with_todo(self):
        self.assertIn("<!-- TODO: OpenReview URL -->", self.site.raw)
        self.assertIn("TODO: OpenReview URL", self.site.comments_in(self.cfp()),
                      "OpenReview TODO comment must be inside #cfp")
        hrefs = [a.attrs.get("href", "") for a in self.site.root.find_all("a")]
        self.assertFalse([h for h in hrefs if "openreview.net" in h.lower()],
                         "no OpenReview URL is known yet; do not invent one")

    def test_topics_lead_and_six_bold_topics(self):
        cfp = self.cfp()
        topics = _heading(cfp, "Topics of Interest")
        self.assertIsNotNone(topics, 'missing heading "Topics of Interest" in #cfp')
        lead = cfp.find("p", pred=lambda n: n.index > topics.index)
        self.assertIsNotNone(lead, "missing lead paragraph after Topics of Interest")
        self.assertEqual(lead.text(), TOPICS_LEAD)
        lst = _list_after(cfp, topics)
        self.assertIsNotNone(lst, "no list after Topics of Interest")
        self.assertGreater(lst.index, lead.index, "lead paragraph must precede the list")
        items = _top_items(lst)
        self.assertEqual(len(items), 6, "Topics must have exactly 6 items")
        for li, (head, body) in zip(items, TOPICS):
            self.assertEqual(li.text(), "%s: %s" % (head, body))
            bold = li.find(("strong", "b"))
            self.assertIsNotNone(bold, "topic %r must start with a bold heading" % head)
            self.assertEqual(bold.text().rstrip(":").strip(), head)
            first = next(c for c in li.children
                         if not (isinstance(c, str) and not c.strip()))
            self.assertIs(first, bold, "bold heading must start the item %r" % head)


# --------------------------------------------------------------------------
# AC: speakers and schedule
# --------------------------------------------------------------------------

class TestSpeakersAndSchedule(SiteTestCase):

    def test_speakers_announces_two_keynotes_soon(self):
        text = self.section("speakers").text().lower()
        self.assertRegex(text, r"\b(two|2)\b.*keynote", "must mention two keynote speakers")
        self.assertIn("announced soon", text)

    def test_schedule_gives_date_place_and_program_tbd(self):
        text = self.section("schedule").text()
        self.assertIn("May 25, 2027", text)
        self.assertIn("Lausanne", text)
        self.assertRegex(text.lower(), r"program.*announced|announced.*program",
                         "must say the detailed program will be announced")
        self.assertIn("detailed program", text.lower())


# --------------------------------------------------------------------------
# AC: organizers
# --------------------------------------------------------------------------

class TestOrganizers(SiteTestCase):

    def members(self):
        org = self.section("organizers")
        containers = org.find_all(cls="team-container")
        self.assertEqual(len(containers), 1, "#organizers needs one .team-container")
        members = containers[0].find_all(cls="team-member")
        self.assertEqual(len(members), 2, "expected exactly 2 .team-member cards")
        return members

    def card_for(self, person):
        cards = [m for m in self.members() if person["name"] in m.text()]
        self.assertEqual(len(cards), 1, "expected one card for %s" % person["name"])
        return cards[0]

    def test_organizer_names_roles_and_bios(self):
        for person in ORGANIZERS:
            with self.subTest(person=person["name"]):
                card = self.card_for(person)
                name_el = card.find(pred=lambda n: n.text() == person["name"])
                self.assertIsNotNone(name_el, "name must be its own element")
                text = card.text()
                for part in person["role_parts"]:
                    self.assertIn(part, text)
                self.assertIn(person["bio"], text)

    def test_organizer_photo_or_initials_matches_files(self):
        for person in ORGANIZERS:
            with self.subTest(person=person["name"]):
                card = self.card_for(person)
                photo_file = ROOT / "img" / "organizers" / (person["slug"] + ".jpg")
                photo_el = card.find(cls="photo")
                self.assertIsNotNone(photo_el, "card needs a .photo element")
                imgs = card.find_all("img")
                if photo_file.is_file():
                    srcs = [i.attrs.get("src") for i in imgs]
                    self.assertEqual(srcs, ["img/organizers/%s.jpg" % person["slug"]])
                    self.assertTrue(imgs[0] is photo_el or imgs[0].is_inside(photo_el),
                                    "photo <img> must be (inside) the .photo element")
                    self.assertIn(person["name"], imgs[0].attrs.get("alt", ""))
                else:
                    self.assertEqual(imgs, [], "photo missing: no <img> allowed in card")
                    self.assertEqual(photo_el.text(), person["initials"])

    def test_photos_are_circular(self):
        css = self.css()
        self.assertRegex(css, r"\.photo\b[^{]*\{[^}]*border-radius\s*:\s*50%",
                         ".photo must be circular (border-radius: 50%)")


# --------------------------------------------------------------------------
# AC: contact
# --------------------------------------------------------------------------

class TestContact(SiteTestCase):

    def test_contact_invites_questions(self):
        self.assertIn("question", self.section("contact").text().lower())

    def test_contact_shows_the_workshop_email_as_mailto_link(self):
        contact = self.section("contact")
        links = [(a.text(), a.attrs.get("href")) for a in contact.find_all("a")
                 if a.attrs.get("href", "").lower().startswith("mailto:")]
        self.assertEqual(links, [(CONTACT_EMAIL, "mailto:" + CONTACT_EMAIL)])

    def test_contact_placeholder_is_gone(self):
        contact = self.section("contact")
        self.assertNotIn("coming soon", contact.text().lower())
        self.assertNotIn("TODO: contact email", self.site.raw)

    def test_only_the_contact_email_appears_on_the_page(self):
        emails = re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[a-zA-Z]{2,}", self.site.root.text())
        self.assertEqual(emails, [CONTACT_EMAIL], "exactly one email, the public contact address")
        mailtos = [a.attrs.get("href") for a in self.site.root.find_all("a")
                   if a.attrs.get("href", "").lower().startswith("mailto:")]
        self.assertEqual(mailtos, ["mailto:" + CONTACT_EMAIL])


# --------------------------------------------------------------------------
# AC: footer
# --------------------------------------------------------------------------

class TestFooter(SiteTestCase):

    def footer(self):
        footers = self.site.root.find_all("footer")
        self.assertEqual(len(footers), 1, "expected one <footer>")
        return footers[0]

    def test_footer_copyright_text(self):
        self.assertIn(FOOTER_TEXT, self.footer().text())

    def test_footer_links_to_isbi_site(self):
        hrefs = [a.attrs.get("href") for a in self.footer().find_all("a")]
        self.assertIn(ISBI_URL, hrefs)


# --------------------------------------------------------------------------
# AC: links, images, local references
# --------------------------------------------------------------------------

class TestLinksAndImages(SiteTestCase):

    def test_external_links_open_in_new_tab_with_noopener(self):
        bad = []
        for a in self.site.root.find_all("a"):
            href = a.attrs.get("href", "")
            if is_external(href):
                rel = a.attrs.get("rel", "").lower().split()
                if a.attrs.get("target") != "_blank" or "noopener" not in rel:
                    bad.append(href)
        self.assertEqual(bad, [], 'external links need target="_blank" rel="noopener"')

    def test_external_links_use_https(self):
        insecure = [a.attrs.get("href") for a in self.site.root.find_all("a")
                    if a.attrs.get("href", "").lower().startswith("http://")]
        self.assertEqual(insecure, [])

    def test_every_img_has_nonempty_alt(self):
        bad = [i.attrs.get("src") for i in self.site.root.find_all("img")
               if not norm(i.attrs.get("alt", ""))]
        self.assertEqual(bad, [], "images without alt text")

    def test_every_local_reference_exists(self):
        missing = []
        for n in self.site.root.iter():
            for attr in ("href", "src", "poster"):
                url = n.attrs.get(attr)
                if url is not None and is_local_ref(url) and not local_path(url).is_file():
                    missing.append("%s[%s]=%s" % (n.tag, attr, url))
            for attr in ("srcset",):
                for candidate in n.attrs.get(attr, "").split(","):
                    url = candidate.strip().split(" ")[0]
                    if url and is_local_ref(url) and not local_path(url).is_file():
                        missing.append("%s[%s]=%s" % (n.tag, attr, url))
        self.assertEqual(missing, [], "local references to missing files (broken links/images)")

    def test_every_in_page_anchor_resolves(self):
        broken = [a.attrs["href"] for a in self.site.root.find_all("a")
                  if a.attrs.get("href", "").startswith("#")
                  and a.attrs["href"][1:] not in self.site.ids]
        self.assertEqual(broken, [], "in-page anchors without a target")

    def test_no_hotlinked_isbi_logo(self):
        srcs = [i.attrs.get("src", "") for i in self.site.root.find_all("img")]
        self.assertFalse([s for s in srcs if "biomedicalimaging.org" in s],
                         "ISBI logo must be served locally, not hotlinked")

    def test_css_local_urls_exist(self):
        css = self.css()
        missing = []
        for url in re.findall(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", css):
            if is_local_ref(url) and not url.startswith("data:"):
                target = (CSS.parent / unquote(urlsplit(url).path)).resolve()
                if not target.is_file():
                    missing.append(url)
        self.assertEqual(missing, [], "css/style.css references missing files")


# --------------------------------------------------------------------------
# AC: usable at 375px, dark mode
# --------------------------------------------------------------------------

class TestResponsiveAndDarkMode(SiteTestCase):

    def test_css_follows_prefers_color_scheme_dark(self):
        self.assertRegex(self.css(), r"@media[^{]*prefers-color-scheme\s*:\s*dark")

    def test_css_has_narrow_screen_media_query(self):
        widths = [int(w) for w in re.findall(r"@media[^{]*max-width\s*:\s*(\d+)px", self.css())]
        self.assertTrue([w for w in widths if w >= 375],
                        "needs a max-width media query that applies at 375px")


# --------------------------------------------------------------------------
# AC: GitHub Pages / public contract files
# --------------------------------------------------------------------------

class TestRepoFiles(unittest.TestCase):

    def test_nojekyll_exists_at_root(self):
        self.assertTrue((ROOT / ".nojekyll").is_file(), ".nojekyll missing at repo root")

    def test_version_file_is_semver(self):
        version = ROOT / "VERSION"
        self.assertTrue(version.is_file(), "VERSION missing")
        self.assertRegex(version.read_text(encoding="utf-8").strip(), r"^\d+\.\d+\.\d+$")

    def test_asset_folders_exist(self):
        self.assertTrue((ROOT / "img" / "logos").is_dir(), "img/logos/ missing")
        self.assertTrue((ROOT / "img" / "organizers").is_dir(), "img/organizers/ missing")


if __name__ == "__main__":
    unittest.main()
