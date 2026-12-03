"""Audit tests for the workshop website (issue #1).

Complements tests/test_site.py with checks it does not make: WCAG colour
contrast of the theme in light and dark mode, dark-mode logo backing,
sticky-nav details, narrow-screen overflow risks in the CSS, heading
hierarchy, https for every external resource, and image/asset consistency.

Standard library only. Run from the repo root with:

    python3 -m unittest discover -s tests
"""

import re
import struct
import unittest
from pathlib import Path

from test_site import CSS, HEADINGS, INDEX, ROOT, SiteTestCase, is_external, local_path, norm

NARROW = 375          # px, acceptance criterion
SIDE_PADDING = 20     # px, ~1.25rem on each side of the content column
AA_NORMAL = 4.5
AA_LARGE = 3.0        # large / bold text (initials avatar is ~42px bold)


# --------------------------------------------------------------------------
# CSS helpers
# --------------------------------------------------------------------------

def css_text():
    return re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.S)


def _block_after(text, start):
    """Return the body of the {...} block whose '{' is at or after `start`."""
    i = text.index("{", start)
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return text[i + 1:j]
    raise ValueError("unbalanced braces in CSS")


def split_media(css):
    """(top-level css without @media blocks, {media query: body})."""
    media = {}
    out = []
    pos = 0
    for m in re.finditer(r"@media([^{]*)\{", css):
        if m.start() < pos:
            continue
        body = _block_after(css, m.start())
        media[norm(m.group(1))] = body
        out.append(css[pos:m.start()])
        pos = m.end() + len(body) + 1
    out.append(css[pos:])
    return "".join(out), media


def rules(css):
    """List of (selector, {prop: value}) for flat CSS (no nested at-rules)."""
    found = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        decls = {}
        for d in m.group(2).split(";"):
            if ":" in d:
                k, v = d.split(":", 1)
                decls[k.strip().lower()] = v.strip()
        found.append((norm(m.group(1)), decls))
    return found


def rule_for(css, selector):
    merged = {}
    for sel, decls in rules(css):
        if selector in [s.strip() for s in sel.split(",")]:
            merged.update(decls)
    return merged


def theme_vars():
    """{'light': {...}, 'dark': {...}} custom properties."""
    top, media = split_media(css_text())
    light = {k: v for k, v in rule_for(top, ":root").items() if k.startswith("--")}
    dark = dict(light)
    dark_q = [q for q in media if re.search(r"prefers-color-scheme\s*:\s*dark", q)]
    for q in dark_q:
        dark.update({k: v for k, v in rule_for(media[q], ":root").items() if k.startswith("--")})
    return {"light": light, "dark": dark}, (media[dark_q[0]] if dark_q else "")


def resolve(value, variables, depth=0):
    value = value.strip()
    m = re.fullmatch(r"var\(\s*(--[\w-]+)\s*(?:,\s*(.+))?\)", value)
    if m and depth < 10:
        if m.group(1) in variables:
            return resolve(variables[m.group(1)], variables, depth + 1)
        if m.group(2):
            return resolve(m.group(2), variables, depth + 1)
    return value


def parse_color(value):
    """(r, g, b, a) in 0..255 / 0..1, or None for things we can't read."""
    v = value.strip().lower()
    if v == "transparent":
        return (0, 0, 0, 0.0)
    if v in ("white", "#fff"):
        return (255, 255, 255, 1.0)
    if v in ("black", "#000"):
        return (0, 0, 0, 1.0)
    m = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", v)
    if m:
        h = m.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0)
    m = re.fullmatch(r"rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)(?:[\s,/]+([\d.]+%?))?\s*\)", v)
    if m:
        a = m.group(4)
        alpha = 1.0 if a is None else (float(a[:-1]) / 100 if a.endswith("%") else float(a))
        return (float(m.group(1)), float(m.group(2)), float(m.group(3)), alpha)
    return None


def over(fg, bg):
    """Composite a possibly translucent colour over an opaque one."""
    a = fg[3]
    return tuple(fg[i] * a + bg[i] * (1 - a) for i in range(3)) + (1.0,)


def luminance(c):
    def ch(x):
        x /= 255
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2])


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# --------------------------------------------------------------------------
# Image helpers (intrinsic size from file headers)
# --------------------------------------------------------------------------

def image_size(path):
    data = Path(path).read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    if data[:2] == b"\xff\xd8":
        i = 2
        while i < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            seg_len = struct.unpack(">H", data[i + 2:i + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                          0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h
            i += 2 + seg_len
    return None


# --------------------------------------------------------------------------
# Colour contrast and dark mode
# --------------------------------------------------------------------------

class TestThemeContrast(unittest.TestCase):

    def setUp(self):
        if not CSS.is_file():
            self.fail("css/style.css missing")
        self.vars, self.dark_css = theme_vars()
        self.top, _ = split_media(css_text())

    def color(self, mode, value):
        c = parse_color(resolve(value, self.vars[mode]))
        self.assertIsNotNone(c, "cannot read colour %r (%s mode)" % (value, mode))
        return c

    def page_bg(self, mode):
        return self.color(mode, rule_for(self.top, "body").get("background", "#fff"))

    def check(self, mode, fg, bg, minimum, what):
        bg_c = bg if isinstance(bg, tuple) else self.color(mode, bg)
        if bg_c[3] < 1:
            bg_c = over(bg_c, self.page_bg(mode))
        fg_c = over(self.color(mode, fg), bg_c)
        ratio = contrast(fg_c, bg_c)
        self.assertGreaterEqual(round(ratio, 2), minimum,
                                "%s mode: %s contrast %.2f < %.1f" % (mode, what, ratio, minimum))

    def test_dark_mode_overrides_core_colours(self):
        _, dark_only = theme_vars()
        dark_vars = rule_for(dark_only, ":root")
        for name in ("--text", "--bg", "--muted", "--theme"):
            self.assertIn(name, dark_vars, "dark mode must override %s" % name)
            self.assertNotEqual(self.vars["dark"][name].lower(), self.vars["light"][name].lower(),
                                "dark mode %s equals the light value" % name)

    def test_body_text_contrast(self):
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                self.check(mode, "var(--text)", "var(--bg)", AA_NORMAL, "body text on background")
                self.check(mode, "var(--text)", "var(--bg-soft)", AA_NORMAL, "text in dates box")

    def test_muted_text_contrast(self):
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                self.check(mode, "var(--muted)", "var(--bg)", AA_NORMAL, "muted text on background")
                self.check(mode, "var(--muted)", "var(--bg-soft)", AA_NORMAL,
                           "muted text (deadline note) in dates box")
                self.check(mode, "var(--muted)", "var(--nav-bg)", AA_NORMAL, "nav links")

    def test_link_contrast(self):
        link = rule_for(self.top, "a").get("color", "var(--theme)")
        hover = rule_for(self.top, "a:hover").get("color", link)
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                self.check(mode, link, "var(--bg)", AA_NORMAL, "links on background")
                self.check(mode, link, "var(--bg-soft)", AA_NORMAL, "links on banner tint")
                self.check(mode, hover, "var(--bg)", AA_NORMAL, "hovered links")

    def test_initials_avatar_contrast(self):
        photo = rule_for(self.top, ".photo")
        self.assertIn("color", photo, ".photo needs a text colour for the initials fallback")
        self.assertIn("background", photo, ".photo needs a background for the initials fallback")
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                self.check(mode, photo["color"], photo["background"], AA_LARGE, "initials avatar")

    def test_footer_contrast(self):
        footer = rule_for(self.top, "footer")
        flink = rule_for(self.top, "footer a").get("color", "var(--theme)")
        for mode in ("light", "dark"):
            with self.subTest(mode=mode):
                self.check(mode, footer["color"], footer["background"], AA_NORMAL, "footer text")
                self.check(mode, flink, footer["background"], AA_NORMAL, "footer links")

    def test_logos_have_opaque_backing_in_dark_mode(self):
        """Transparent PNG logos with dark ink vanish on a dark page."""
        for sel in (".banner-logo", ".partners img"):
            with self.subTest(selector=sel):
                bg = rule_for(self.top, sel).get("background")
                self.assertIsNotNone(bg, "%s needs a background for dark mode" % sel)
                c = self.color("dark", bg)
                self.assertEqual(c[3], 1.0, "%s backing is transparent in dark mode" % sel)
                self.assertGreater(luminance(c), 0.8,
                                   "%s backing in dark mode must be light" % sel)


# --------------------------------------------------------------------------
# Sticky nav and narrow screens
# --------------------------------------------------------------------------

class TestLayoutCss(unittest.TestCase):

    def setUp(self):
        if not CSS.is_file():
            self.fail("css/style.css missing")
        self.css = css_text()
        self.top, self.media = split_media(self.css)

    def test_sticky_nav_pins_to_top(self):
        nav = rule_for(self.top, ".site-nav")
        self.assertEqual(nav.get("position"), "sticky")
        self.assertRegex(nav.get("top", ""), r"^0(px|rem|em)?$", "sticky nav needs top: 0")
        self.assertTrue(nav.get("background"), "sticky nav needs a background over content")

    def test_sections_clear_the_sticky_nav(self):
        self.assertRegex(self.css, r"scroll-margin-top\s*:\s*[1-9]",
                         "anchored sections need scroll-margin-top to clear the sticky nav")
        sm = [sel for sel, d in rules(self.top) if "scroll-margin-top" in d]
        self.assertTrue(any("section" in s or "[id]" in s for s in sm),
                        "scroll-margin-top must apply to the anchored sections")

    def test_nav_wraps_on_narrow_screens(self):
        for sel in (".nav-inner", ".nav-links"):
            with self.subTest(selector=sel):
                self.assertEqual(rule_for(self.top, sel).get("flex-wrap"), "wrap",
                                 "%s must wrap so the nav fits 375px" % sel)

    def test_images_never_exceed_their_container(self):
        self.assertRegex(rule_for(self.top, "img").get("max-width", ""), r"^100%$",
                         "img needs max-width: 100% (the HTML width attrs are up to 1478px)")

    def test_no_fixed_widths_wider_than_a_phone(self):
        limit = NARROW - 2 * SIDE_PADDING
        narrow_q = [q for q in self.media if re.search(r"max-width\s*:\s*(\d+)px", q)]
        narrow = "".join(self.media[q] for q in narrow_q)
        effective = {}
        for sel, d in rules(self.top):
            effective.setdefault(sel, {}).update(d)
        for sel, d in rules(narrow):
            effective.setdefault(sel, {}).update(d)
        bad = []
        for sel, d in effective.items():
            for prop in ("width", "min-width"):
                m = re.fullmatch(r"(\d+(?:\.\d+)?)px", d.get(prop, ""))
                if m and float(m.group(1)) > limit:
                    bad.append("%s { %s: %s }" % (sel, prop, d[prop]))
            for px in re.findall(r"minmax\(\s*(\d+)px", d.get("grid-template-columns", "")):
                if int(px) > limit:
                    bad.append("%s minmax(%spx)" % (sel, px))
        self.assertEqual(bad, [], "fixed widths overflow a %dpx screen" % NARROW)

    def test_css_hides_nothing(self):
        """A static content page has nothing to hide; hidden content = lost content."""
        self.assertNotRegex(self.css, r"display\s*:\s*none|visibility\s*:\s*hidden")


# --------------------------------------------------------------------------
# HTML: accessibility, external resources, images
# --------------------------------------------------------------------------

class TestAccessibilityAndResources(SiteTestCase):

    def test_heading_levels_never_skip(self):
        levels = [(int(n.tag[1]), n.text()) for n in self.site.root.iter() if n.tag in HEADINGS]
        self.assertTrue(levels and levels[0][0] == 1, "first heading must be the <h1>")
        for (prev, _), (cur, text) in zip(levels, levels[1:]):
            self.assertLessEqual(cur, prev + 1, "heading %r skips a level (h%d -> h%d)"
                                 % (text, prev, cur))

    def test_every_content_section_has_an_h2(self):
        for ident in ("intro", "cfp", "speakers", "schedule", "organizers", "contact"):
            with self.subTest(section=ident):
                first = self.section(ident).find(HEADINGS)
                self.assertIsNotNone(first, "#%s has no heading" % ident)
                self.assertEqual(first.tag, "h2", "#%s must start with an <h2>" % ident)

    def test_nav_has_accessible_label(self):
        nav = self.site.root.find("nav")
        self.assertIsNotNone(nav)
        self.assertTrue(nav.attrs.get("aria-label") or nav.attrs.get("aria-labelledby"),
                        "<nav> should be labelled")

    def test_external_resources_use_https(self):
        bad = []
        for n in self.site.root.iter():
            for attr in ("href", "src"):
                url = n.attrs.get(attr, "").strip()
                if url.lower().startswith("http://"):
                    bad.append("%s[%s]=%s" % (n.tag, attr, url))
            for cand in n.attrs.get("srcset", "").split(","):
                url = cand.strip().split(" ")[0]
                if url.lower().startswith("http://"):
                    bad.append("%s[srcset]=%s" % (n.tag, url))
        self.assertEqual(bad, [], "mixed content is blocked on https GitHub Pages")

    def test_only_local_images(self):
        ext = [i.attrs.get("src") for i in self.site.root.find_all("img")
               if is_external(i.attrs.get("src", ""))]
        ext += [c for i in self.site.root.find_all(("img", "source"))
                for c in i.attrs.get("srcset", "").split(",") if is_external(c.strip())]
        self.assertEqual(ext, [], "all images must be served from the repo")

    def test_stylesheets_apply_to_screen(self):
        for link in self.site.root.find_all("link"):
            if "stylesheet" in link.attrs.get("rel", "").lower().split():
                media = link.attrs.get("media", "all").lower()
                self.assertTrue("all" in media or "screen" in media,
                                "%s has media=%r" % (link.attrs.get("href"), media))

    def test_alt_text_is_human(self):
        for img in self.site.root.find_all("img"):
            alt = norm(img.attrs.get("alt", ""))
            with self.subTest(src=img.attrs.get("src")):
                self.assertNotRegex(alt.lower(), r"\.(png|jpe?g|svg|gif|webp)\b",
                                    "alt must not be a file name")
                self.assertNotIn(alt.lower(), {"image", "logo", "photo", "picture"})

    def test_no_nested_interactive_elements(self):
        for a in self.site.root.find_all("a"):
            self.assertIsNone(a.find("a"), "nested <a> is invalid HTML")

    def test_img_dimensions_match_files(self):
        """width/height attrs reserve space; a wrong ratio causes layout shift or stretching."""
        for img in self.site.root.find_all("img"):
            src = img.attrs.get("src", "")
            path = local_path(src)
            if not path.is_file():
                continue  # reported by test_site.py
            with self.subTest(src=src):
                size = image_size(path)
                self.assertIsNotNone(size, "unreadable image %s" % src)
                w, h = img.attrs.get("width"), img.attrs.get("height")
                self.assertTrue(w and h, "%s needs width and height attributes" % src)
                self.assertAlmostEqual(int(w) / int(h), size[0] / size[1], delta=0.02 * size[0] / size[1],
                                       msg="%s: attrs %sx%s vs file %dx%d" % (src, w, h, *size))

    def test_organizer_photos_are_square(self):
        """Photos are cropped into a circle with object-fit: cover; non-square crops faces."""
        for f in sorted((ROOT / "img" / "organizers").glob("*.jpg")):
            with self.subTest(photo=f.name):
                w, h = image_size(f)
                self.assertAlmostEqual(w / h, 1.0, delta=0.05, msg="%s is %dx%d" % (f.name, w, h))


# --------------------------------------------------------------------------
# README matches reality
# --------------------------------------------------------------------------

class TestReadme(unittest.TestCase):

    def setUp(self):
        self.readme = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_readme_paths_exist(self):
        missing = []
        for path in re.findall(r"`((?:img|css|tests)/[\w./-]*|index\.html|\.nojekyll|VERSION)`",
                               self.readme):
            if "<" in path:
                continue
            if not (ROOT / path).exists():
                missing.append(path)
        self.assertEqual(missing, [], "README mentions files that do not exist")

    def test_readme_lists_every_todo_in_the_page(self):
        todos = re.findall(r"<!--\s*(TODO:[^>]*?)\s*-->", INDEX.read_text(encoding="utf-8"))
        for todo in todos:
            with self.subTest(todo=todo):
                self.assertIn(todo, self.readme, "README 'Placeholders' must list %r" % todo)

    def test_readme_test_command_matches_agreed_one(self):
        self.assertIn("python3 -m unittest discover -s tests", self.readme)


if __name__ == "__main__":
    unittest.main()
