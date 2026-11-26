"""Tests for issue #3: Lake Geneva banner, self-hosted fonts and a11y fixes.

Standard library only. Run from the repo root with:

    python3 -m unittest discover -s tests

These tests must work in a clean clone, where the untracked original photo
img/lac.jpg does not exist.
"""

import re
import shutil
import struct
import subprocess
import unittest
from urllib.parse import unquote, urlsplit

from test_site import CSS, INDEX, ROOT, Site, SiteTestCase, is_external, is_local_ref, local_path, norm
from test_site_audit import (contrast, css_text, image_size, luminance, over, resolve,
                             rule_for, rules, split_media, theme_vars)

BANNER = ROOT / "img" / "lausanne-banner.jpg"
BANNER_CSS_URL = "../img/lausanne-banner.jpg"
ORIGINAL = "img/lac.jpg"
FONTS = ROOT / "fonts"
FONT_FILES = {
    # file -> (font-family, font-weight)
    "roboto-400.woff2": ("Roboto", "400"),
    "roboto-500.woff2": ("Roboto", "500"),
    "roboto-700.woff2": ("Roboto", "700"),
    "roboto-slab-700.woff2": ("Roboto Slab", "700"),
}
LICENSE_NAMES = ("OFL.txt", "LICENSE.txt", "LICENSE")
MAX_BANNER_BYTES = 350 * 1000   # "<= 350 KB" read strictly (decimal KB)
AA_NORMAL = 4.5
WHITE = (255, 255, 255, 1.0)

NOTE_ID = "new-tab-note"
NOTE_TEXT = "Opens in a new tab"

# Partner logos as shipped in #1 (src -> alt): must be kept unchanged.
PARTNERS = [
    ("img/logos/hes-so-valais.png", "HES-SO Valais-Wallis"),
    ("img/logos/chuv.png", "CHUV – Lausanne University Hospital"),
    ("img/logos/epfl.png", "EPFL"),
]

# The new-tab links of #1 (href -> visible text / accessible name): text must not change.
BLANK_LINKS = [
    ("https://biomedicalimaging.org/2027/", "banner-logo", None),
    ("https://biomedicalimaging.org/2027/workshops/", None, "See all ISBI 2027 workshops"),
    ("https://biomedicalimaging.org/2027/papers/", None, "ISBI 2027 author instructions"),
    ("https://biomedicalimaging.org/2027/", "footer",
     "IEEE ISBI 2027 – International Symposium on Biomedical Imaging"),
]

THIRD_PARTY_FONT_HOSTS = ("fonts.googleapis.com", "fonts.gstatic.com")


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def parse_color(value):
    """(r, g, b, a) or None. Like the audit helper, plus #rgba / #rrggbbaa / names."""
    v = value.strip().lower()
    names = {"transparent": (0, 0, 0, 0.0), "white": WHITE, "black": (0, 0, 0, 1.0)}
    if v in names:
        return names[v]
    m = re.fullmatch(r"#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})", v)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)
    m = re.fullmatch(r"rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)(?:[\s,/]+([\d.]+%?))?\s*\)", v)
    if m:
        a = m.group(4)
        alpha = 1.0 if a is None else (float(a[:-1]) / 100 if a.endswith("%") else float(a))
        return (float(m.group(1)), float(m.group(2)), float(m.group(3)), alpha)
    return None


def split_top_level(text, sep=","):
    """Split on `sep` outside parentheses."""
    parts, depth, cur = [], 0, []
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == sep and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return [p.strip() for p in parts]


def function_args(value, name):
    """Arguments (top-level split) of the first `name(...)` call in value, or None."""
    m = re.search(r"\b%s\(" % re.escape(name), value)
    if not m:
        return None
    i = m.end()
    depth = 1
    for j in range(i, len(value)):
        if value[j] == "(":
            depth += 1
        elif value[j] == ")":
            depth -= 1
            if depth == 0:
                return split_top_level(value[i:j])
    return None


def gradient_stops(gradient_args, variables):
    """Colours of every stop of a linear-gradient, resolved. Raises ValueError if unreadable."""
    stops = []
    for k, arg in enumerate(gradient_args):
        arg = arg.strip()
        if k == 0 and re.fullmatch(r"(to\s+[a-z\s]+|-?[\d.]+(deg|rad|turn|grad))", arg):
            continue  # direction
        if re.fullmatch(r"-?[\d.]+(%|px|rem|em)?", arg):
            continue  # colour hint
        fn = re.match(r"(var|rgba?|hsla?)\(", arg)
        if fn:
            depth, end = 0, None
            for j, ch in enumerate(arg):
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        end = j + 1
                        break
            token = arg[:end]
        else:
            token = arg.split()[0]
        c = parse_color(resolve(token, variables))
        if c is None:
            raise ValueError("cannot read gradient stop %r" % arg)
        stops.append(c)
    return stops


def effective_rule(selector, media_bodies, top):
    merged = dict(rule_for(top, selector))
    for body in media_bodies:
        merged.update(rule_for(body, selector))
    return merged


def jpeg_segments(data):
    """[(marker, payload bytes)] up to start-of-scan. Raises ValueError on bad structure."""
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG (no SOI)")
    out = []
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            raise ValueError("bad marker at offset %d" % i)
        marker = data[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        if marker in (0x01,) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        seg_len = struct.unpack(">H", data[i + 2:i + 4])[0]
        out.append((marker, data[i + 4:i + 2 + seg_len]))
        if marker == 0xDA:  # SOS: entropy-coded data follows
            break
        i += 2 + seg_len
    return out


def git(*args):
    if shutil.which("git") is None:
        raise unittest.SkipTest("git not available")
    res = subprocess.run(["git", "-C", str(ROOT)] + list(args),
                         capture_output=True, text=True)
    return res


def require_git_repo():
    res = git("rev-parse", "--is-inside-work-tree")
    if res.returncode != 0 or res.stdout.strip() != "true":
        raise unittest.SkipTest("not a git work tree")


def blank_links_without_note(site):
    """Every <a target=_blank> whose aria-describedby does not reference the note."""
    bad = []
    for a in site.root.find_all("a"):
        if a.attrs.get("target", "").strip().lower() == "_blank":
            if NOTE_ID not in a.attrs.get("aria-describedby", "").split():
                bad.append(a.attrs.get("href", "<no href>"))
    return bad


def font_face_blocks(css):
    """[{prop: value}] for each @font-face block."""
    blocks = []
    for m in re.finditer(r"@font-face\s*\{([^{}]*)\}", css):
        decls = {}
        for d in m.group(1).split(";"):
            if ":" in d:
                k, v = d.split(":", 1)
                decls[k.strip().lower()] = v.strip()
        blocks.append(decls)
    return blocks


def unquote_css(value):
    return value.strip().strip("'\"")


# --------------------------------------------------------------------------
# AC: banner photo file
# --------------------------------------------------------------------------

class TestBannerPhotoFile(unittest.TestCase):

    def setUp(self):
        if not BANNER.is_file():
            self.fail("img/lausanne-banner.jpg missing")
        self.data = BANNER.read_bytes()

    def test_banner_photo_is_a_jpeg(self):
        self.assertEqual(self.data[:3], b"\xff\xd8\xff", "not a JPEG (bad SOI signature)")
        self.assertEqual(self.data.rstrip(b"\x00")[-2:], b"\xff\xd9", "JPEG has no EOI marker")
        jpeg_segments(self.data)  # parses cleanly

    def test_banner_photo_is_landscape_and_1920_to_2560_wide(self):
        size = image_size(BANNER)
        self.assertIsNotNone(size, "cannot read JPEG dimensions")
        w, h = size
        self.assertGreater(w, h, "banner must be landscape, got %dx%d" % (w, h))
        self.assertGreaterEqual(w, 1920, "banner too narrow: %d px" % w)
        self.assertLessEqual(w, 2560, "banner too wide: %d px" % w)

    def test_banner_photo_is_at_most_350_kb(self):
        self.assertLessEqual(len(self.data), MAX_BANNER_BYTES,
                             "banner is %d bytes (> 350 KB)" % len(self.data))

    def test_banner_photo_has_no_exif(self):
        for marker, payload in jpeg_segments(self.data):
            if marker == 0xE1:
                self.assertFalse(payload.startswith(b"Exif\x00\x00"),
                                 "banner still carries an EXIF segment (camera, date, location)")

    def test_banner_photo_has_no_xmp(self):
        for marker, payload in jpeg_segments(self.data):
            if marker == 0xE1:
                self.assertFalse(payload.startswith(b"http://ns.adobe.com/xap/1.0/"),
                                 "banner still carries an XMP segment")
        self.assertNotIn(b"http://ns.adobe.com/xap/1.0/", self.data, "XMP packet found in banner")


# --------------------------------------------------------------------------
# AC: the original img/lac.jpg is not committed
# --------------------------------------------------------------------------

class TestOriginalPhotoNotCommitted(unittest.TestCase):

    def setUp(self):
        require_git_repo()

    def test_original_photo_is_not_tracked(self):
        res = git("ls-files", "--", ORIGINAL)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), "", "img/lac.jpg is tracked by git")
        res = git("ls-files", "--error-unmatch", "--", ORIGINAL)
        self.assertNotEqual(res.returncode, 0, "img/lac.jpg is tracked by git")

    def test_original_photo_is_not_staged(self):
        res = git("diff", "--cached", "--name-only", "--", ORIGINAL)
        self.assertEqual(res.stdout.strip(), "", "img/lac.jpg is staged for commit")

    def test_original_photo_never_in_history(self):
        res = git("rev-list", "--all", "--", ORIGINAL)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), "", "img/lac.jpg appears in a commit")

    def test_gitignore_ignores_original_photo(self):
        res = git("check-ignore", "-q", "--no-index", "--", ORIGINAL)
        self.assertEqual(res.returncode, 0, ".gitignore must ignore img/lac.jpg")

    def test_gitignore_rule_lives_in_repo_gitignore(self):
        """The ignore must travel with the repo, not depend on a personal global excludes file."""
        gi = ROOT / ".gitignore"
        self.assertTrue(gi.is_file(), ".gitignore missing")
        res = git("check-ignore", "-v", "--no-index", "--", ORIGINAL)
        self.assertEqual(res.returncode, 0, ".gitignore must ignore img/lac.jpg")
        source = res.stdout.split(":", 1)[0]
        self.assertEqual(source, ".gitignore", "img/lac.jpg is ignored by %r, not the repo .gitignore"
                         % source)

    def test_banner_photo_is_not_ignored(self):
        """Regression: the ignore rule must not also hide the committed banner (e.g. img/*.jpg)."""
        for path in ("img/lausanne-banner.jpg", "img/organizers/adrien-depeursinge.jpg",
                     "img/organizers/dorina-thanou.jpg"):
            with self.subTest(path=path):
                res = git("check-ignore", "-q", "--no-index", "--", path)
                self.assertNotEqual(res.returncode, 0, "%s must not be git-ignored" % path)


# --------------------------------------------------------------------------
# AC: banner CSS background, overlay, contrast, logo card
# --------------------------------------------------------------------------

class BannerCssCase(unittest.TestCase):

    def setUp(self):
        if not CSS.is_file():
            self.fail("css/style.css missing")
        self.css = css_text()
        self.top, self.media = split_media(self.css)
        self.vars, _ = theme_vars()
        self.dark_q = [q for q in self.media if re.search(r"prefers-color-scheme\s*:\s*dark", q)]
        self.narrow_q = [q for q in self.media if re.search(r"max-width\s*:\s*\d+px", q)]

    def contexts(self):
        """(name, variables, [media bodies applied on top of the base rules])."""
        dark = [self.media[q] for q in self.dark_q]
        narrow = [self.media[q] for q in self.narrow_q]
        return [
            ("light", self.vars["light"], []),
            ("dark", self.vars["dark"], dark),
            ("light-narrow", self.vars["light"], narrow),
            ("dark-narrow", self.vars["dark"], dark + narrow),
        ]

    def banner_background(self, media_bodies):
        decl = effective_rule(".banner", media_bodies, self.top)
        return decl.get("background-image") or decl.get("background", "")

    def composited_stops(self, variables, media_bodies):
        bg = self.banner_background(media_bodies)
        args = function_args(bg, "linear-gradient")
        self.assertIsNotNone(args, ".banner background has no linear-gradient overlay: %r" % bg)
        try:
            stops = gradient_stops(args, variables)
        except ValueError as e:
            self.fail(str(e))
        self.assertGreaterEqual(len(stops), 1, "overlay gradient has no colour stops")
        return stops, [over(s, WHITE) for s in stops]

    def banner_text(self, variables):
        self.assertIn("--banner-text", self.vars["light"], "--banner-text is not defined in :root")
        c = parse_color(resolve("var(--banner-text)", variables))
        self.assertIsNotNone(c, "cannot read --banner-text %r" % variables.get("--banner-text"))
        return c


class TestBannerBackground(BannerCssCase):

    def test_banner_uses_photo_as_css_background(self):
        bg = self.banner_background([])
        urls = re.findall(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", bg)
        self.assertEqual(urls, [BANNER_CSS_URL], ".banner background must be url(%r), got %r"
                         % (BANNER_CSS_URL, bg))

    def test_overlay_gradient_is_layered_above_the_photo(self):
        bg = self.banner_background([])
        g = bg.find("linear-gradient(")
        u = bg.find("url(")
        self.assertNotEqual(g, -1, ".banner background has no linear-gradient")
        self.assertNotEqual(u, -1, ".banner background has no url()")
        self.assertLess(g, u, "the gradient must be the first (top) background layer")
        layers = split_top_level(bg)
        self.assertGreaterEqual(len(layers), 2, "gradient and photo must be separate layers")

    def test_banner_background_size_is_cover(self):
        for name, _, media in self.contexts():
            with self.subTest(context=name):
                decl = effective_rule(".banner", media, self.top)
                size = decl.get("background-size")
                if size is None:
                    bg = decl.get("background", "")
                    photo_layer = [l for l in split_top_level(bg) if "url(" in l]
                    self.assertTrue(photo_layer and re.search(r"/\s*cover\b", photo_layer[0]),
                                    "photo layer needs background-size: cover, got %r" % bg)
                else:
                    self.assertIn("cover", size, "background-size must be cover, got %r" % size)

    def test_photo_survives_dark_and_narrow_overrides(self):
        """A media query must not replace the banner background with one that drops the photo."""
        for name, _, media in self.contexts():
            with self.subTest(context=name):
                bg = self.banner_background(media)
                self.assertIn("linear-gradient(", bg)
                self.assertRegex(bg, r"url\(\s*['\"]?%s['\"]?\s*\)" % re.escape(BANNER_CSS_URL))

    def test_overlay_is_semi_transparent_and_dark(self):
        for name, variables, media in self.contexts():
            with self.subTest(context=name):
                stops, _ = self.composited_stops(variables, media)
                for s in stops:
                    self.assertGreater(s[3], 0.0, "overlay stop %r is fully transparent" % (s,))
                    self.assertLess(s[3], 1.0, "overlay stop %r is opaque: the photo would not show"
                                    % (s,))
                    self.assertLess(luminance(s), 0.2, "overlay stop %r is not dark" % (s,))

    def test_photo_is_not_an_img_element(self):
        if not INDEX.is_file():
            self.fail("index.html missing")
        html = INDEX.read_text(encoding="utf-8")
        site = Site(html)
        imgs = [i.attrs.get("src", "") for i in site.root.find_all(("img", "source"))
                if "lausanne-banner" in i.attrs.get("src", "") + i.attrs.get("srcset", "")]
        self.assertEqual(imgs, [], "the decorative banner photo must be a CSS background, not <img>")
        self.assertNotIn("lausanne-banner", html, "the banner photo must not be referenced in HTML")


class TestBannerTextContrast(BannerCssCase):

    def test_banner_text_variable_is_a_light_colour(self):
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                c = self.banner_text(self.vars[mode])
                self.assertEqual(c[3], 1.0, "--banner-text must be opaque")
                self.assertGreater(luminance(c), 0.7, "--banner-text must be a light colour")

    def test_banner_text_elements_use_banner_text(self):
        for name, variables, media in self.contexts():
            text = self.banner_text(variables)
            for sel, alts in ((".banner h1", ()), (".subtitle", (".banner .subtitle",)),
                              (".banner a", ())):
                with self.subTest(context=name, selector=sel):
                    decl = {}
                    for s in (sel,) + alts:
                        decl.update(effective_rule(s, media, self.top))
                    self.assertIn("color", decl, "%s sets no color" % sel)
                    c = parse_color(resolve(decl["color"], variables))
                    self.assertEqual(c, text, "%s color %r is not --banner-text" % (sel, decl["color"]))

    def test_banner_text_contrast_against_overlay_over_white(self):
        for name, variables, media in self.contexts():
            text = self.banner_text(variables)
            _, composited = self.composited_stops(variables, media)
            for c in composited:
                with self.subTest(context=name, stop=tuple(round(x) for x in c[:3])):
                    ratio = contrast(text, c)
                    self.assertGreaterEqual(ratio, AA_NORMAL,
                                            "banner text vs overlay-over-white: %.2f:1" % ratio)

    def test_no_banner_rule_sets_an_unreadable_text_colour(self):
        """Any colour set on banner text (incl. hover/focus states) must be readable too."""
        for name, variables, media in self.contexts():
            _, composited = self.composited_stops(variables, media)
            for body in [self.top] + media:
                for sel, decls in rules(body):
                    parts = [p.strip() for p in sel.split(",")]
                    hit = [p for p in parts
                           if (p.startswith(".banner ") or p.startswith(".subtitle")
                               or p.startswith(".banner-link")) and "banner-logo" not in p]
                    if not hit or "color" not in decls:
                        continue
                    c = parse_color(resolve(decls["color"], variables))
                    with self.subTest(context=name, selector=sel):
                        self.assertIsNotNone(c, "cannot read %s color %r" % (sel, decls["color"]))
                        worst = min(contrast(c, s) for s in composited)
                        self.assertGreaterEqual(worst, AA_NORMAL,
                                                "%s colour on the banner: %.2f:1" % (sel, worst))

    def test_banner_link_keeps_its_colour_on_hover_and_focus(self):
        """`a:hover, a:focus-visible` (theme colour) has the same specificity as `.banner a`:
        either `.banner a` comes later in the file, or a more specific banner state rule exists."""
        flat = rules(self.top)

        def last_index(pred):
            idx = [i for i, (sel, d) in enumerate(flat)
                   if "color" in d and any(pred(p.strip()) for p in sel.split(","))]
            return max(idx) if idx else -1

        banner_a = last_index(lambda p: p == ".banner a")
        self.assertNotEqual(banner_a, -1, ".banner a sets no color")
        for state in ("hover", "focus-visible"):
            with self.subTest(state=state):
                generic = last_index(lambda p: p == "a:%s" % state)
                specific = last_index(lambda p: p.startswith(".banner") and (":%s" % state) in p
                                      and "banner-logo" not in p)
                self.assertTrue(specific != -1 or banner_a > generic,
                                "banner link turns theme-coloured (unreadable) on :%s" % state)


class TestBannerLogoCard(BannerCssCase):

    def test_banner_logo_sits_on_opaque_white_in_both_modes(self):
        for name, variables, media in self.contexts():
            with self.subTest(context=name):
                decl = effective_rule(".banner-logo", media, self.top)
                bg = decl.get("background-color") or decl.get("background")
                self.assertIsNotNone(bg, ".banner-logo has no background")
                c = parse_color(resolve(bg, variables))
                self.assertEqual(c, WHITE, ".banner-logo background %r is not opaque white" % bg)

    def test_banner_logo_card_has_padding(self):
        pad = rule_for(self.top, ".banner-logo").get("padding", "")
        self.assertRegex(pad, r"^(0?\.\d+|[1-9][\d.]*)(px|rem|em)\b",
                         "the white card needs padding around the logo, got %r" % pad)


# --------------------------------------------------------------------------
# AC: self-hosted font files and license
# --------------------------------------------------------------------------

class TestFontFiles(unittest.TestCase):

    def test_font_files_exist_and_are_woff2(self):
        for name in FONT_FILES:
            with self.subTest(font=name):
                path = FONTS / name
                self.assertTrue(path.is_file(), "fonts/%s missing" % name)
                data = path.read_bytes()
                self.assertEqual(data[:4], b"wOF2", "fonts/%s is not a woff2 file" % name)
                declared = struct.unpack(">I", data[8:12])[0]
                self.assertEqual(declared, len(data),
                                 "fonts/%s woff2 header length does not match the file" % name)

    def test_font_files_are_subset_sized(self):
        """Latin subsets are tens of KB; a full multi-script file would be far larger."""
        for name in FONT_FILES:
            with self.subTest(font=name):
                path = FONTS / name
                self.assertTrue(path.is_file(), "fonts/%s missing" % name)
                size = path.stat().st_size
                self.assertGreater(size, 5 * 1024, "fonts/%s is suspiciously small" % name)
                self.assertLess(size, 100 * 1024, "fonts/%s is too big for a latin subset" % name)

    def test_font_license_ships_with_the_fonts(self):
        found = [n for n in LICENSE_NAMES if (FONTS / n).is_file()]
        self.assertTrue(found, "fonts/ needs the font license (one of %s)" % ", ".join(LICENSE_NAMES))
        text = (FONTS / found[0]).read_text(encoding="utf-8", errors="replace")
        self.assertRegex(text, r"SIL OPEN FONT LICENSE|Open Font License|Apache License",
                         "fonts/%s does not look like the Roboto license" % found[0])


# --------------------------------------------------------------------------
# AC: @font-face declarations, font stacks unchanged
# --------------------------------------------------------------------------

class TestFontFace(unittest.TestCase):

    def setUp(self):
        if not CSS.is_file():
            self.fail("css/style.css missing")
        self.css = css_text()
        self.faces = font_face_blocks(self.css)

    def faces_for(self, name):
        return [f for f in self.faces if name in f.get("src", "")]

    def test_one_font_face_per_font_file(self):
        for name in FONT_FILES:
            with self.subTest(font=name):
                found = [f for f in self.faces
                         if re.search(r"url\(\s*['\"]?\.\./fonts/%s['\"]?\s*\)" % re.escape(name),
                                      f.get("src", ""))]
                self.assertEqual(len(found), 1, "expected exactly one @font-face for fonts/%s" % name)
        self.assertEqual(len(self.faces), len(FONT_FILES),
                         "expected %d @font-face rules, got %d" % (len(FONT_FILES), len(self.faces)))

    def test_font_face_src_is_local_woff2(self):
        for name in FONT_FILES:
            with self.subTest(font=name):
                faces = self.faces_for(name)
                self.assertTrue(faces, "no @font-face for %s" % name)
                src = faces[0]["src"]
                self.assertRegex(
                    src, r"^url\(\s*['\"]?\.\./fonts/%s['\"]?\s*\)\s*format\(\s*['\"]woff2['\"]\s*\)$"
                    % re.escape(name), "src must be url(\"../fonts/%s\") format(\"woff2\")" % name)

    def test_font_face_family_and_weight(self):
        for name, (family, weight) in FONT_FILES.items():
            with self.subTest(font=name):
                faces = self.faces_for(name)
                self.assertTrue(faces, "no @font-face for %s" % name)
                f = faces[0]
                self.assertEqual(unquote_css(f.get("font-family", "")), family)
                self.assertEqual(f.get("font-weight", "").strip(), weight)

    def test_font_face_uses_font_display_swap(self):
        for name in FONT_FILES:
            with self.subTest(font=name):
                faces = self.faces_for(name)
                self.assertTrue(faces, "no @font-face for %s" % name)
                self.assertEqual(faces[0].get("font-display", "").strip(), "swap")

    def test_no_italic_face_declared(self):
        for f in self.faces:
            self.assertNotIn("italic", f.get("font-style", "normal"),
                             "an italic face is a non-goal")

    def test_font_stacks_unchanged(self):
        light = theme_vars()[0]["light"]
        body = light.get("--font-body", "")
        heading = light.get("--font-heading", "")
        self.assertRegex(body, r"^[\"']?Roboto[\"']?\s*,", "--font-body must start with Roboto")
        self.assertRegex(heading, r"^[\"']Roboto Slab[\"']\s*,",
                         "--font-heading must start with \"Roboto Slab\"")
        self.assertTrue(body.rstrip().endswith("sans-serif"), "--font-body lost its fallback")
        self.assertTrue(heading.rstrip().endswith("serif"), "--font-heading lost its fallback")


# --------------------------------------------------------------------------
# AC: no third-party origins
# --------------------------------------------------------------------------

class TestNoThirdPartyRequests(SiteTestCase):

    def test_no_google_fonts_hosts_in_html_or_css(self):
        sources = {"index.html": self.site.raw, "css/style.css": CSS.read_text(encoding="utf-8")}
        for fname, text in sources.items():
            for host in THIRD_PARTY_FONT_HOSTS:
                with self.subTest(file=fname, host=host):
                    self.assertNotIn(host, text.lower(), "%s still references %s" % (fname, host))

    def test_no_preconnect_or_prefetch_hints(self):
        hints = [l.attrs.get("href") for l in self.site.root.find_all("link")
                 if set(l.attrs.get("rel", "").lower().split())
                 & {"preconnect", "dns-prefetch", "prerender", "prefetch"}]
        self.assertEqual(hints, [], "resource hints to other origins must go")

    def test_every_link_href_is_local_and_exists(self):
        links = self.site.root.find_all("link")
        self.assertTrue(links, "no <link> in the page")
        for link in links:
            href = link.attrs.get("href", "")
            with self.subTest(href=href):
                self.assertTrue(is_local_ref(href), "<link href=%r> is not a local file" % href)
                self.assertTrue(local_path(href).is_file(), "<link href=%r> does not exist" % href)

    def test_every_img_src_is_local_and_exists(self):
        for img in self.site.root.find_all("img"):
            src = img.attrs.get("src", "")
            with self.subTest(src=src):
                self.assertTrue(is_local_ref(src), "<img src=%r> is not local" % src)
                self.assertTrue(local_path(src).is_file(), "<img src=%r> does not exist" % src)

    def test_no_element_loads_from_another_origin(self):
        """Only <a href> may point elsewhere: it is navigation, not a request on page load."""
        bad = []
        for n in self.site.root.iter():
            if n.tag == "a":
                continue
            for attr in ("href", "src", "srcset", "poster", "data", "action"):
                for cand in n.attrs.get(attr, "").split(","):
                    url = cand.strip().split(" ")[0] if cand.strip() else ""
                    if url and is_external(url):
                        bad.append("%s[%s]=%s" % (n.tag, attr, url))
        self.assertEqual(bad, [], "the page must load no third-party resource")

    def test_no_inline_style_loads_from_another_origin(self):
        for n in self.site.root.iter():
            style = n.attrs.get("style", "")
            self.assertNotRegex(style, r"url\(\s*['\"]?(https?:)?//", "inline style loads remote URL")
        for st in self.site.root.find_all("style"):
            self.assertNotRegex(st.text(), r"(https?:)?//", "<style> loads remote URL")

    def test_every_css_url_is_local_and_exists(self):
        css = self.css()
        urls = re.findall(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", css)
        self.assertTrue(urls, "expected url()s for the banner photo and fonts")
        for url in urls:
            if url.strip().lower().startswith("data:"):
                continue
            with self.subTest(url=url):
                self.assertFalse(is_external(url), "css url(%r) is remote" % url)
                self.assertTrue(is_local_ref(url), "css url(%r) is not a local file" % url)
                target = (CSS.parent / unquote(urlsplit(url).path)).resolve()
                self.assertTrue(target.is_file(), "css url(%r) does not exist" % url)
                self.assertTrue(str(target).startswith(str(ROOT.resolve())),
                                "css url(%r) points outside the repo" % url)

    def test_css_has_no_remote_import(self):
        self.assertNotRegex(self.css(), r"@import", "@import adds a request; keep fonts in @font-face")


# --------------------------------------------------------------------------
# AC: partners row inside <main>
# --------------------------------------------------------------------------

class TestPartnersInMain(SiteTestCase):

    def main(self):
        mains = self.site.root.find_all("main")
        self.assertEqual(len(mains), 1, "expected exactly one <main>")
        return mains[0]

    def partners(self):
        rows = self.site.root.find_all(cls="partners")
        self.assertEqual(len(rows), 1, "expected exactly one .partners row")
        return rows[0]

    def test_partners_row_is_inside_main(self):
        self.assertTrue(self.partners().is_inside(self.main()), ".partners must be inside <main>")

    def test_partners_row_is_first_child_of_main(self):
        main = self.main()
        first = next((c for c in main.children if not isinstance(c, str)), None)
        self.assertIsNotNone(first, "<main> is empty")
        self.assertIn("partners", first.classes, "first element of <main> must be .partners, got %r"
                      % first)

    def test_partners_row_comes_before_intro(self):
        intro = self.section("intro")
        self.assertLess(self.partners().index, intro.index, ".partners must come before #intro")

    def test_partners_row_is_still_a_div(self):
        row = self.partners()
        self.assertEqual(row.tag, "div", ".partners must stay a <div>, got <%s>" % row.tag)
        self.assertNotIn("role", row.attrs, ".partners must not become a landmark/region")

    def test_nothing_between_header_and_main(self):
        body = self.site.root.find("body")
        elems = [c for c in body.children if not isinstance(c, str)]
        tags = [e.tag for e in elems]
        self.assertIn("header", tags)
        self.assertIn("main", tags)
        self.assertEqual(tags.index("main"), tags.index("header") + 1,
                         "no content may sit between </header> and <main> (outside landmarks)")

    def test_partners_row_keeps_the_same_logos(self):
        imgs = [(i.attrs.get("src"), norm(i.attrs.get("alt", "")))
                for i in self.partners().find_all("img")]
        self.assertEqual(imgs, PARTNERS)


# --------------------------------------------------------------------------
# AC: new-tab links announce it to screen readers
# --------------------------------------------------------------------------

class TestNewTabNote(SiteTestCase):

    def test_every_blank_link_is_described_by_the_note(self):
        blank = [a for a in self.site.root.find_all("a") if a.attrs.get("target") == "_blank"]
        self.assertGreaterEqual(len(blank), len(BLANK_LINKS), "the new-tab links of #1 are missing")
        self.assertEqual(blank_links_without_note(self.site), [],
                         'target="_blank" links need aria-describedby="%s"' % NOTE_ID)

    def test_checker_catches_a_new_blank_link_without_the_note(self):
        """Edge case: adding a _blank link without aria-describedby must fail."""
        html = ('<!DOCTYPE html><html><body>'
                '<a href="https://a.example/" target="_blank" rel="noopener" '
                'aria-describedby="new-tab-note">ok</a>'
                '<a href="https://b.example/" target="_blank" rel="noopener">missing</a>'
                '<a href="https://c.example/" target="_blank" aria-describedby="other">wrong</a>'
                '<a href="https://d.example/" target="_blank" '
                'aria-describedby="x new-tab-note">multi</a>'
                '<span id="new-tab-note" hidden>Opens in a new tab</span></body></html>')
        self.assertEqual(blank_links_without_note(Site(html)),
                         ["https://b.example/", "https://c.example/"])

    def test_note_exists_exactly_once(self):
        self.assertEqual(len(self.site.ids.get(NOTE_ID, [])), 1,
                         'expected exactly one element with id="%s"' % NOTE_ID)
        self.assertEqual(len(re.findall(r'id\s*=\s*["\']?%s\b' % NOTE_ID, self.site.raw)), 1)

    def test_note_text_is_exact(self):
        note = self.site.by_id(NOTE_ID)
        self.assertIsNotNone(note, "#%s missing" % NOTE_ID)
        self.assertEqual(note.text(), NOTE_TEXT)

    def test_note_is_hidden_from_view(self):
        note = self.site.by_id(NOTE_ID)
        self.assertIsNotNone(note, "#%s missing" % NOTE_ID)
        self.assertIn("hidden", note.attrs, "#%s needs the hidden attribute" % NOTE_ID)
        self.assertNotIn(note.attrs.get("hidden", "").strip().lower(), ("false", "until-found"))

    def test_css_does_not_unhide_the_note(self):
        css = self.css()
        for sel, decls in rules(css):
            if "#%s" % NOTE_ID in sel or "[hidden]" in sel:
                self.assertNotIn("display", decls, "CSS must not override display of the note")
                self.assertNotIn("visibility", decls)

    def test_note_is_outside_links_and_footer(self):
        note = self.site.by_id(NOTE_ID)
        self.assertIsNotNone(note, "#%s missing" % NOTE_ID)
        self.assertFalse([a for a in note.ancestors() if a.tag == "a"],
                         "the note must not be inside a link (it would change its text)")
        self.assertFalse([a for a in note.ancestors() if a.tag == "footer"],
                         "the note must sit outside the footer")
        self.assertTrue(any(a.tag == "body" for a in note.ancestors()), "the note must be in <body>")

    def test_links_do_not_embed_the_note_text(self):
        """The note must not be duplicated as visually hidden text inside the links."""
        for a in self.site.root.find_all("a"):
            self.assertNotIn(NOTE_TEXT.lower(), a.text().lower(),
                             "link %r contains the note text" % a.attrs.get("href"))

    def test_visible_link_text_unchanged(self):
        anchors = self.site.root.find_all("a")
        for href, where, text in BLANK_LINKS:
            with self.subTest(href=href, where=where):
                found = [a for a in anchors if a.attrs.get("href") == href]
                if where == "banner-logo":
                    found = [a for a in found if "banner-logo" in a.classes]
                    self.assertEqual(len(found), 1)
                    self.assertEqual(found[0].text(), "", "banner logo link gained text")
                    img = found[0].find("img")
                    self.assertEqual(norm(img.attrs.get("alt", "")),
                                     "IEEE ISBI 2027 – International Symposium on Biomedical Imaging")
                    continue
                if where == "footer":
                    footer = self.site.root.find("footer")
                    found = [a for a in found if a.is_inside(footer)]
                self.assertEqual(len(found), 1, "expected one link to %s" % href)
                self.assertEqual(found[0].text(), text)
                self.assertEqual(found[0].attrs.get("target"), "_blank")


# --------------------------------------------------------------------------
# Version
# --------------------------------------------------------------------------

class TestVersion(unittest.TestCase):

    def test_version_is_0_2_0(self):
        version = ROOT / "VERSION"
        self.assertTrue(version.is_file(), "VERSION missing")
        self.assertEqual(version.read_text(encoding="utf-8").strip(), "0.2.0")


if __name__ == "__main__":
    unittest.main()
