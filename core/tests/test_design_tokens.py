"""
design-tokens (redesign-screens-with-tailwind): one token file holds the site's look, pages use its
roles and never literal values, and changing a role restyles the site. also the contrast of each
text role on its ground (site-layout, "Keyboard and screen reader use").
"""

import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest import skipUnless

from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parents[2]
TOKENS = ROOT / "styles" / "tokens.css"
SITE_CSS = ROOT / "styles" / "site.css"
TEMPLATES = ROOT / "core" / "templates"

ROLES = (
    "--color-ground", "--color-surface", "--color-ink", "--color-quiet", "--color-faint", "--color-rule",
    "--color-link", "--color-accent", "--color-on-accent", "--color-map-ground", "--color-map-water",
    "--color-map-park", "--color-map-pin", "--font-display", "--font-sans", "--font-mono",
    "--radius-box", "--radius-chip", "--radius-pill",
)


def token_values(css=None):
    """{"--color-accent": "#ffef3b", ...} from the token file's @theme block"""
    css = TOKENS.read_text() if css is None else css
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return {name: value.strip() for name, value in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", css)}


# ---- the rule: no literal colours, colour-scale classes or fonts outside the token file ----

PALETTES = (
    "slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|"
    "indigo|violet|purple|fuchsia|pink|rose"
)
UTILITIES = r"bg|text|border(?:-[trblxyse])?|fill|stroke|outline|ring|decoration|divide|from|via|to|placeholder|caret|accent|shadow"
RULES = (
    ("a literal colour", re.compile(r"(?<![\w&/{$-])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})(?![\w-])")),
    ("a literal colour", re.compile(r"\b(?:rgba?|hsla?|oklch|oklab|lab|lch)\(")),
    ("an arbitrary colour class", re.compile(r"[\w:]*-\[(?:#|(?:rgba?|hsla?|oklch)\(|color:|var\(--color)[^\]]*\]")),
    ("a colour-scale class", re.compile(rf"(?<![\w-])(?:[\w-]+:)*(?:{UTILITIES})-(?:(?:{PALETTES})-\d{{2,3}}|black|white)(?:/\d+)?(?![\w-])")),
    # a named colour ("white", "green") in a style or an svg attribute
    ("a literal colour", re.compile(
        r"(?<![\w-])(?:color|background-color|background|fill|stroke|border-color|outline-color)\s*:\s*"
        r"(?!(?:var|color-mix|url)\(|currentColor|transparent|inherit|none|initial|unset|0\b)[a-zA-Z]+"
    )),
    ("a literal colour", re.compile(r"(?<![\w-])(?:fill|stroke|color)=\"(?!none|currentColor|url\(|var\()[a-zA-Z]+\"")),
    ("a literal font", re.compile(r"(?<![\w-])font-\[[^\]]*\]")),
    ("a literal font", re.compile(r"font-family\s*:(?!\s*(?:var\(|inherit))")),
)

# what the rule can't apply to: values a browser reads before any stylesheet (the meta theme
# colours), a link's or anchor's target ("#event-12"), and the @font-face rules that name the
# font files the font roles point at
EXEMPT = (
    re.compile(r"<meta\b[^>]*>"),
    re.compile(r"\b(?:href|id|name|for|action|aria-controls|data-[\w-]+)=\"[^\"]*\""),
    re.compile(r"@font-face\s*{[^}]*}", re.S),
    re.compile(r"\{#.*?#\}", re.S),
)


def literal_values(path, source):
    """[(path, line, kind, value)] for every literal the rule forbids in one file's text"""
    for pattern in EXEMPT:
        # blanked to spaces, not removed, so line numbers stay right
        source = pattern.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), source)
    found = []
    for kind, pattern in RULES:
        for match in pattern.finditer(source):
            line = source.count("\n", 0, match.start()) + 1
            found.append((str(path), line, kind, match.group(0)))
    return found


def checked_files(templates=TEMPLATES, stylesheets=(SITE_CSS,)):
    """the public templates (not the admin's or the email digest's) and the site's own stylesheets"""
    for path in sorted(templates.rglob("*.html")):
        relative = path.relative_to(templates).parts
        if relative[0] == "admin" or relative[:2] == ("core", "email"):
            continue
        yield path
    yield from stylesheets


def scan(files):
    found = []
    for path in files:
        found.extend(literal_values(path, Path(path).read_text()))
    return found


# templates the other screens' tasks are still moving: emptied by the end of group 9 (task 9.3),
# when the rule holds over the whole tree. a file listed here that's already clean fails the
# test, so the list only shrinks
NOT_YET_MOVED = set()


class TokenFileTestCase(SimpleTestCase):
    def test_the_roles_exist(self):
        values = token_values()
        for role in ROLES:
            with self.subTest(role=role):
                self.assertTrue(values.get(role), role)

    def test_the_accent_as_designed(self):
        values = token_values()
        self.assertEqual(values["--color-accent"].lower(), "#ffef3b")
        self.assertEqual(values["--color-link"].lower(), "#1f35ff")
        self.assertTrue(values["--font-display"].startswith('"Inter Tight"'))
        self.assertTrue(values["--font-sans"].startswith("system-ui"))
        self.assertTrue(values["--font-mono"].startswith('"Geist Mono"'))

    def test_no_outside_font_or_stylesheet(self):
        for path in (TOKENS, SITE_CSS):
            self.assertNotRegex(path.read_text(), r"https?://", path)


class TokenRuleTestCase(SimpleTestCase):
    """Pages use roles, never literal values"""

    def plant(self, name, content):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        (folder / "core").mkdir()
        path = folder / "core" / name
        path.write_text(content)
        return scan(checked_files(templates=folder, stylesheets=()))

    def test_a_literal_colour_is_caught(self):
        for planted, value in (
            ('<p style="color: #8b5b8b">hi</p>', "#8b5b8b"),
            ('<p class="bg-[#8b5b8b] p-2">hi</p>', "bg-[#8b5b8b]"),
            ('<p class="mt-2 text-gray-700">hi</p>', "text-gray-700"),
            ('<p class="hover:bg-blue-600">hi</p>', "hover:bg-blue-600"),
            ('<p class="font-[Georgia]">hi</p>', "font-[Georgia]"),
            ('<p style="font-family: Georgia">hi</p>', "font-family:"),
            ('<svg><path fill="#000"/></svg>', "#000"),
            ('<a style="color:white;background:green;">map</a>', "color:white"),
            ('<svg><path stroke="black"/></svg>', 'stroke="black"'),
        ):
            with self.subTest(planted=planted):
                found = self.plant("planted.html", f"<div>\n{planted}\n</div>")
                self.assertIn(value, [entry[3] for entry in found])
                # it names the file and the line
                self.assertTrue(all(entry[0].endswith("planted.html") and entry[1] == 2 for entry in found), found)

    def test_roles_anchors_and_entities_pass(self):
        found = self.plant(
            "fine.html",
            '<a href="#event-12" class="bg-accent text-quiet font-display">&#215;</a>'
            '<a href="/x#add">x</a><svg><use href="#icon-save"></use></svg>'
            '<meta name="theme-color" content="#ffffff">{# a comment about #fff #}',
        )
        self.assertEqual(found, [])

    def test_the_admin_and_the_email_are_outside_the_rule(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        for part in ("admin", "core/email", "core"):
            (folder / part).mkdir(parents=True, exist_ok=True)
        (folder / "admin" / "base.html").write_text('<p style="color:#8b5b8b">')
        (folder / "core" / "email" / "digest.html").write_text('<p style="color:#8b5b8b">')
        self.assertEqual(list(checked_files(templates=folder, stylesheets=())), [])

    def test_the_shipped_templates_pass(self):
        found = scan(checked_files())
        moving = {str(TEMPLATES / name) for name in NOT_YET_MOVED}
        unexpected = [entry for entry in found if entry[0] not in moving]
        self.assertEqual(unexpected, [], "\n".join(f"{path}:{line}: {kind} {value}" for path, line, kind, value in unexpected))
        still_listed = moving - {entry[0] for entry in found}
        self.assertEqual(still_listed, set(), "these are clean now: take them off NOT_YET_MOVED")


# ---- contrast: each text role on the ground it's drawn on ----


def luminance(hex_colour):
    channels = [int(hex_colour.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(foreground, background):
    lighter, darker = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


class ContrastTestCase(SimpleTestCase):
    """Text and its ground meet 4.5 to 1 (site-layout)"""

    PAIRS = (
        ("--color-ink", "--color-ground"),
        ("--color-quiet", "--color-ground"),
        ("--color-link", "--color-ground"),
        ("--color-danger", "--color-ground"),
        ("--color-ink", "--color-surface"),
        ("--color-quiet", "--color-surface"),
        ("--color-on-accent", "--color-accent"),
        ("--color-on-ink", "--color-ink"),
    )

    def test_text_roles_on_their_grounds(self):
        values = token_values()
        for foreground, background in self.PAIRS:
            with self.subTest(text=foreground, ground=background):
                self.assertGreaterEqual(contrast(values[foreground], values[background]), 4.5)

    def test_type_on_the_accent(self):
        # a ticket price, the "Tonight" tag
        values = token_values()
        self.assertGreaterEqual(contrast(values["--color-on-accent"], values["--color-accent"]), 4.5)

    def test_the_faint_days(self):
        # faint marks only the month calendar's days gone by, as the home artboard draws them:
        # it meets 3 to 1, not 4.5 (a difference from the spec, for the owner at G4)
        values = token_values()
        self.assertGreaterEqual(contrast(values["--color-faint"], values["--color-ground"]), 3)


# ---- changing a role restyles the site ----


def tailwind_program():
    from django_tailwind_cli.config import get_config

    path = Path(get_config().cli_path)
    return path if path.exists() else None


class RestyleTestCase(SimpleTestCase):
    """Changing a token restyles every page: a build from a changed token file, into a temporary file"""

    @skipUnless(tailwind_program(), "tailwind's program isn't installed: run `manage.py tailwind build` once")
    def test_a_new_accent_and_display_font(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        tokens = TOKENS.read_text()
        tokens = re.sub(r"--color-accent:\s*[^;]+;", "--color-accent: #FF6B00;", tokens)
        tokens = re.sub(r"--font-display:\s*[^;]+;", '--font-display: "Georgia", serif;', tokens)
        (folder / "tokens.css").write_text(tokens)
        # the same stylesheet, its @source lines pointing back at the real templates
        site = SITE_CSS.read_text().replace('@source "../', f'@source "{ROOT}/')
        (folder / "site.css").write_text(site)
        built = folder / "out.css"
        subprocess.run(
            [str(tailwind_program()), "--input", str(folder / "site.css"), "--output", str(built)],
            check=True, capture_output=True, cwd=folder,
        )
        css = built.read_text()
        values = token_values(css)
        self.assertEqual(values["--color-accent"].lower(), "#ff6b00")
        self.assertIn("Georgia", values["--font-display"])
        # the price, the "Tonight" tag and the next-show band are bg-accent; headings font-display
        self.assertRegex(css, r"\.bg-accent\s*{\s*background-color:\s*var\(--color-accent\)")
        self.assertRegex(css, r"\.font-display\s*{\s*font-family:\s*var\(--font-display\)")
        # and nothing else is left holding the old accent
        self.assertNotIn("#ffef3b", css.lower())
