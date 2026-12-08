from collections import defaultdict, deque
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlsplit

from flask import url_for

from .models import db
from .public import article_url, published


class Links(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.anchors = set()
        self.links = set()
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if values.get("id"):
            self.anchors.add(values["id"])
        if tag == "a" and values.get("href"):
            self.links.add(values["href"])


def check_links(app):
    base = app.config["SITE_URL"]
    origin = urlsplit(base)
    with app.test_request_context(base_url=base):
        articles = {article_url(item) for item in db.session.scalars(published())}
    client = app.test_client()
    cache = {}
    discovered = set()
    graph = defaultdict(set)
    issues = set()
    pending = deque(["/"])

    def fetch(path):
        if path not in cache:
            response = client.get(path, base_url=base)
            document = Links(response.text) if response.mimetype == "text/html" else None
            cache[path] = response, document
        return cache[path]

    while pending:
        path = pending.popleft()
        if path in discovered:
            continue
        discovered.add(path)
        response, doc = fetch(path)
        if response.status_code != 200 or not doc:
            continue
        for href in doc.links:
            target = urlsplit(urljoin(base + path, href))
            if (target.scheme, target.netloc) != (origin.scheme, origin.netloc):
                continue
            target_path = target.path + ("?" + target.query if target.query else "")
            result, target_doc = fetch(target_path)
            if 300 <= result.status_code < 400:
                issues.add(f"{path} links to redirect {target_path}")
                continue
            if result.status_code != 200:
                issues.add(f"{path} links to {target_path} ({result.status_code})")
                continue
            if target.fragment and (not target_doc or unquote(target.fragment) not in target_doc.anchors):
                issues.add(f"{path} links to missing anchor {target_path}#{target.fragment}")
            graph[path].add(target_path)
            if target_doc and target_path not in discovered:
                pending.append(target_path)
    for path in articles - discovered:
        issues.add(f"{path} is unreachable from public navigation")
    for path in articles:
        if not any(path in links for source, links in graph.items()
                   if source != path and source.startswith(("/articles/", "/topics/", "/people/"))):
            issues.add(f"{path} has no incoming library, topic, profile, or related article links")
    return sorted(issues)
