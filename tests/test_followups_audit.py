"""Audit tests for issue #3: gaps not covered by tests/test_followups.py.

Standard library only (an optional check uses `fc-scan` from fontconfig when it is
installed, and skips otherwise). Run from the repo root with:

    python3 -m unittest discover -s tests
"""

import hashlib
import re
import shutil
import subprocess
import unittest

from test_site import CSS, INDEX, ROOT, Site, SiteTestCase
from test_site_audit import contrast, css_text, rules, split_media, theme_vars, resolve, over
from test_followups import (BANNER, FONT_FILES, FONTS, NOTE_ID, BannerCssCase, effective_rule,
                            git, jpeg_segments, parse_color, require_git_repo, split_top_level)

BLACK = (0, 0, 0, 1.0)
WHITE = (255, 255, 255, 1.0)
NON_TEXT_MIN = 3.0  # WCAG 1.4.11 / 2.4.13: focus indicator vs adjacent colours


# --------------------------------------------------------------------------
# Banner JPEG: no metadata of any kind, not only EXIF/XMP
# --------------------------------------------------------------------------

class TestBannerJpegMetadata(unittest.TestCase):

    # APP0 (JFIF), APP2 (ICC_PROFILE only) and APP14 (Adobe colour transform) carry no
    # personal data. Everything else before the scan (COM, APP1, APP13 IPTC, ...) can.
    ALLOWED = {0xE0: (b"JFIF\x00", b"JFXX\x00"), 0xE2: (b"ICC_PROFILE\x00",), 0xEE: (b"Adobe",)}

    def test_no_comment_iptc_or_other_app_segments(self):
        data = BANNER.read_bytes()
        bad = []
        for marker, payload in jpeg_segments(data):
            if marker == 0xFE:
                bad.append("COM %r" % payload[:40])
            elif 0xE0 <= marker <= 0xEF:
                prefixes = self.ALLOWED.get(marker, ())
                if not any(payload.startswith(p) for p in prefixes):
                    bad.append("APP%d %r" % (marker - 0xE0, payload[:20]))
        self.assertEqual(bad, [], "banner JPEG carries metadata segments")


# --------------------------------------------------------------------------
# Fonts: each license matches its family; files are distinct and correct
# --------------------------------------------------------------------------

class TestFontLicensesPerFamily(unittest.TestCase):
    """Roboto ships under OFL 1.1, Roboto Slab under Apache 2.0: both must be present."""

    def read(self, name):
        path = FONTS / name
        self.assertTrue(path.is_file(), "fonts/%s missing" % name)
        return path.read_text(encoding="utf-8", errors="replace")

    def test_roboto_ofl_license_present(self):
        text = self.read("OFL.txt")
        self.assertRegex(text, r"SIL Open Font License,? Version 1\.1|SIL OPEN FONT LICENSE Version 1\.1")
        self.assertRegex(text, r"Copyright[^\n]*Roboto", "OFL.txt lacks the Roboto copyright line")

    def test_roboto_slab_apache_license_present(self):
        text = self.read("LICENSE.txt")
        self.assertRegex(text, r"Apache License\s+Version 2\.0", "LICENSE.txt is not Apache 2.0")

    def test_readme_names_the_right_license_per_family(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertRegex(readme, r"Roboto\b(?! Slab)[^\n,]{0,60}Open Font License[^\n,]{0,20}`fonts/OFL\.txt`")
        self.assertRegex(readme, r"Roboto Slab[^\n,]{0,40}Apache[^\n,]{0,20}`fonts/LICENSE\.txt`")

    def test_readme_fonts_paths_exist(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        missing = [p for p in re.findall(r"`(fonts/[\w./-]*)`", readme) if not (ROOT / p).exists()]
        self.assertEqual(missing, [], "README mentions font files that do not exist")


class TestFontFileContents(unittest.TestCase):

    def test_font_files_are_all_different(self):
        """A copy-paste of one weight under another name would pass every other check."""
        digests = {}
        for name in FONT_FILES:
            path = FONTS / name
            self.assertTrue(path.is_file(), "fonts/%s missing" % name)
            digests.setdefault(hashlib.sha256(path.read_bytes()).hexdigest(), []).append(name)
        dupes = [names for names in digests.values() if len(names) > 1]
        self.assertEqual(dupes, [], "identical font files under different names")

    def test_font_files_match_family_weight_and_latin_subset(self):
        """Uses fontconfig's fc-scan (FreeType decodes woff2) when available."""
        if shutil.which("fc-scan") is None:
            self.skipTest("fc-scan not installed")
        # fontconfig weights: 80 regular (400), 100 medium (500), 200 bold (700)
        fc_weight = {"400": 80, "500": 100, "700": 200}
        for name, (family, weight) in FONT_FILES.items():
            with self.subTest(font=name):
                res = subprocess.run(["fc-scan", "--format", "%{family}|%{weight}|%{charset}\n",
                                      str(FONTS / name)], capture_output=True, text=True)
                line = res.stdout.strip().splitlines()[0] if res.stdout.strip() else ""
                if not line:
                    self.skipTest("fc-scan cannot read woff2 here")
                fams, w, charset = line.split("|", 2)
                self.assertIn(family, [f.strip() for f in fams.split(",")],
                              "fonts/%s is family %r, not %r" % (name, fams, family))
                if family == "Roboto":
                    self.assertNotIn("Roboto Slab", fams)
                self.assertEqual(int(float(w)), fc_weight[weight],
                                 "fonts/%s has fontconfig weight %s" % (name, w))
                # latin subset: no Cyrillic (0400-04FF) or Greek (0370-03FF) ranges
                for rng in charset.split():
                    lo = int(rng.split("-")[0], 16)
                    self.assertFalse(0x370 <= lo <= 0x4FF,
                                     "fonts/%s includes Greek/Cyrillic (%s): not a latin subset"
                                     % (name, rng))


# --------------------------------------------------------------------------
# Banner: visible focus indicator on the dark overlay
# --------------------------------------------------------------------------

def _outline_parts(value):
    """(style, width, colour token) from an outline shorthand; missing parts are None."""
    style = width = color = None
    for tok in split_top_level(value, " "):
        t = tok.strip().lower()
        if not t:
            continue
        if t in ("none", "hidden", "solid", "dotted", "dashed", "double", "groove", "ridge",
                 "inset", "outset", "auto"):
            style = t
        elif re.fullmatch(r"(0|[\d.]+(px|rem|em))|thin|medium|thick", t):
            width = t
        else:
            color = tok.strip()
    return style, width, color


class TestBannerFocusIndicator(BannerCssCase):

    SELECTORS = {
        # link -> selectors that can style its :focus-visible outline, low to high specificity
        ".banner-link": ("a:focus-visible", ".banner a:focus-visible", ".banner-link:focus-visible",
                         ".banner .banner-link:focus-visible"),
        ".banner-logo": ("a:focus-visible", ".banner a:focus-visible", ".banner-logo:focus-visible",
                         ".banner .banner-logo:focus-visible"),
    }

    def outline(self, selectors, media):
        style, width, color = "none", "medium", "currentcolor"
        for sel in selectors:
            for body in [self.top] + media:
                for rsel, decls in rules(body):
                    if sel not in [s.strip() for s in rsel.split(",")]:
                        continue
                    for prop, val in decls.items():
                        if prop == "outline":
                            s, w, c = _outline_parts(val)
                            style, width = s or "none", w or "medium"
                            color = c or "currentcolor"
                        elif prop == "outline-style":
                            style = val.strip().lower()
                        elif prop == "outline-width":
                            width = val.strip().lower()
                        elif prop == "outline-color":
                            color = val.strip()
        return style, width, color

    def test_banner_links_have_a_visible_focus_outline_with_3_to_1(self):
        for name, variables, media in self.contexts():
            _, over_white = self.composited_stops(variables, media)
            stops, _ = self.composited_stops(variables, media)
            over_black = [over(s, BLACK) for s in stops]
            text = parse_color(resolve("var(--banner-text)", variables))
            for link, selectors in self.SELECTORS.items():
                with self.subTest(context=name, link=link):
                    style, width, color = self.outline(selectors, media)
                    self.assertNotIn(style, ("none", "hidden"), "%s has no focus outline" % link)
                    self.assertNotRegex(width, r"^0(px|rem|em)?$", "%s focus outline is 0 wide" % link)
                    c = text if color.lower() == "currentcolor" else parse_color(resolve(color, variables))
                    self.assertIsNotNone(c, "cannot read outline colour %r" % color)
                    self.assertEqual(c[3], 1.0, "focus outline colour must be opaque")
                    worst = min(contrast(c, bg) for bg in over_white + over_black)
                    self.assertGreaterEqual(worst, NON_TEXT_MIN,
                                            "%s focus outline %r vs banner overlay: %.2f:1"
                                            % (link, color, worst))


class TestBannerTextNotFaded(BannerCssCase):

    def test_no_opacity_or_filter_on_banner_text(self):
        """Contrast is computed on the colours; opacity/filter would silently lower it."""
        for name, _, media in self.contexts():
            for sel in (".banner", ".banner h1", ".subtitle", ".banner .subtitle", ".banner a",
                        ".banner-link"):
                with self.subTest(context=name, selector=sel):
                    decl = effective_rule(sel, media, self.top)
                    op = decl.get("opacity", "1").strip()
                    self.assertGreaterEqual(float(op.rstrip("%")) / (100 if op.endswith("%") else 1),
                                            1.0, "%s has opacity %s" % (sel, op))
                    self.assertNotIn("filter", decl, "%s has a filter" % sel)


class TestBannerNarrowPosition(BannerCssCase):

    def test_narrow_screens_recentre_the_photo(self):
        """Design: on <= 768px, centre on the lake and far mountains (around 55% 50%)."""
        self.assertTrue(self.narrow_q, "no narrow-screen media query")
        decl = effective_rule(".banner", [self.media[q] for q in self.narrow_q], "")
        self.assertIn("background-position", decl,
                      ".banner needs a background-position in the narrow media query")


# --------------------------------------------------------------------------
# New-tab note: only on new-tab links, at the end of <body>
# --------------------------------------------------------------------------

class TestNewTabNoteScope(SiteTestCase):

    def test_only_new_tab_links_reference_the_note(self):
        """Saying "Opens in a new tab" on a same-tab link would be false."""
        bad = []
        for n in self.site.root.iter():
            if NOTE_ID in n.attrs.get("aria-describedby", "").split():
                if n.tag != "a" or n.attrs.get("target", "").strip().lower() != "_blank":
                    bad.append("%s href=%r" % (n.tag, n.attrs.get("href")))
        self.assertEqual(bad, [], "only target=_blank links may be described by the note")

    def test_note_is_last_element_of_body(self):
        body = self.site.root.find("body")
        elems = [c for c in body.children if not isinstance(c, str)]
        self.assertTrue(elems)
        self.assertEqual(elems[-1].attrs.get("id"), NOTE_ID,
                         "#%s must sit at the end of <body>, outside every landmark" % NOTE_ID)


# --------------------------------------------------------------------------
# .gitignore is scoped to the original photo only
# --------------------------------------------------------------------------

class TestGitignoreScope(unittest.TestCase):

    def test_other_images_are_not_ignored(self):
        require_git_repo()
        for path in ("img/new-banner.jpg", "img/photo.jpeg", "img/logos/new.png",
                     "img/organizers/new-person.jpg", "fonts/roboto-400.woff2", "fonts/OFL.txt"):
            with self.subTest(path=path):
                res = git("check-ignore", "-q", "--no-index", "--", path)
                self.assertNotEqual(res.returncode, 0, "%s would be git-ignored" % path)


if __name__ == "__main__":
    unittest.main()
