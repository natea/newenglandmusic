"""
the parts of a rendered page that tests ask about (redesign-screens-with-tailwind): the header,
the footer, elements by css selector, and their text. pages are styled with utility classes, so
tests find elements by their hook classes and ids, not by matching a whole tag's markup
"""

import re

from lxml import html as lxml_html


def tree(html):
    return lxml_html.fromstring(html)


def select(html, selector):
    """the elements matching a css selector, in the page's order"""
    root = html if not isinstance(html, str) else tree(html)
    return root.cssselect(selector)


def one(html, selector):
    found = select(html, selector)
    assert len(found) == 1, f"{len(found)} elements match {selector!r}"
    return found[0]


def text(element):
    """an element's text as a reader sees it: spaces collapsed"""
    return re.sub(r"\s+", " ", element.text_content()).strip()


def header(html):
    return one(html, "header.site-header")


def footer(html):
    return one(html, "footer#footer")


def links(element):
    """(href, text) for each link inside an element"""
    return [(a.get("href"), text(a)) for a in element.cssselect("a")]


def has_class(element, name):
    return name in (element.get("class") or "").split()
