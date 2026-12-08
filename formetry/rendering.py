import html
import re
import unicodedata

import markdown
import nh3
from markupsafe import Markup

TAGS = {
    "p", "h2", "h3", "h4", "h5", "h6", "a", "em", "strong", "ul", "ol",
    "li", "blockquote", "pre", "code", "table", "thead", "tbody", "tr", "th",
    "td", "hr", "br", "sup", "sub", "figure", "figcaption", "img",
    "math", "mrow", "mi", "mn", "mo", "mfrac", "msup", "msub", "msqrt", "mtext",
}


def slugify(value):
    ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_value.lower()).strip("-") or "section"


def render_article(source, reference_count=0):
    rendered = markdown.markdown(source, extensions=["tables", "fenced_code"])
    rendered = re.sub(r"<(/?)h1>", r"<\1h2>", rendered)
    rendered = nh3.clean(
        rendered, tags=TAGS, clean_content_tags={"script", "style", "iframe", "object", "svg"},
        attributes={"a": {"href", "title"}, "img": {"alt", "src", "width", "height"},
                    "th": {"scope"}, "math": {"display"}},
        url_schemes={"http", "https", "mailto"}, link_rel=None,
        attribute_filter=lambda tag, attr, value: (
            value if tag != "img" or attr != "src" or re.fullmatch(r"/media/[a-f0-9]{64}\.webp", value) else None
        ),
    )
    used = set()
    toc = []

    def heading(match):
        level, content = match.groups()
        label = html.unescape(re.sub(r"<[^>]*>", "", content))
        base = "section-" + slugify(label)
        anchor = base
        suffix = 2
        while anchor in used:
            anchor = f"{base}-{suffix}"
            suffix += 1
        used.add(anchor)
        toc.append((int(level), anchor, label))
        return f'<h{level} id="{anchor}">{content}</h{level}>'

    def citations(match):
        number = int(match[1])
        return f'<sup><a href="#ref-{number}" aria-label="Reference {number}">[{number}]</a></sup>' if 1 <= number <= reference_count else match[0]

    rendered = re.sub(r"<h([2-6])>(.*?)</h\1>", heading, rendered, flags=re.S)
    # Replace citation markers only in text, outside links and code.
    fragments = re.split(r"(<[^>]+>)", rendered)
    protected = set()
    for index, value in enumerate(fragments):
        tag = re.fullmatch(r"<(/?)(a|pre|code)(?:\s[^>]*)?>", value)
        if tag:
            if tag[1]:
                protected.discard(tag[2])
            else:
                protected.add(tag[2])
        elif not protected and index % 2 == 0:
            fragments[index] = re.sub(r"\[@([0-9]{1,3})\]", citations, value)
    rendered = re.sub(r"<img(?=\s)", '<img loading="lazy" decoding="async"', "".join(fragments))
    rendered = re.sub(r"<th>", '<th scope="col">', rendered)
    return Markup(rendered), toc
