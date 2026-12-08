import hashlib
import io
import json
import re
from pathlib import Path
from xml.etree import ElementTree

import pytest
from PIL import Image

from formetry.ingestion import CHECKLIST, Invalid, ingest, package, parse_package
from formetry.models import ApiKey, Article, db
from formetry.rendering import render_article

from conftest import PASSWORD, TOKEN

AUTH = {"Authorization": f"Bearer {TOKEN}"}


def article(**overrides):
    return {
        "schema_version": 1, "slug": "volume-guide", "title": "Training volume guide",
        "excerpt": "Understand how researchers describe training volume.",
        "markdown": "## Methods\n\nAn isolated workflow test.\n\n## Methods\n\nA second heading.",
        "author": "test-author", "primary_topic": "training", "original_contribution": "Test editorial workflow",
        "seo_title": "Training volume", "seo_description": "How to read training volume.",
        "quick_answer": "Training volume describes the amount of work.", **overrides,
    }


def csrf(client, path):
    return re.search(r'name="csrf_token" value="([^"]+)"', client.get(path).text)[1]


def login(client):
    token = csrf(client, "/admin/login/")
    return client.post("/admin/login/", data={"csrf_token": token, "username": "editor", "password": PASSWORD})


def version(client, article_id):
    return re.search(r'id="draft-version" name="version" value="(\d+)"',
                     client.get(f"/admin/articles/{article_id}/").text)[1]


def action(client, article_id, token, target):
    return client.post(f"/admin/articles/{article_id}/action/", data={
        "csrf_token": token, "version": version(client, article_id), "action": target, "check": list(CHECKLIST),
    })


def test_manual_publication_flow(app):
    client = app.test_client()
    source = """---
schema_version: 1
slug: volume-guide
title: Training volume guide
excerpt: Read training volume.
author: test-author
topics: [training]
original_contribution: Workflow test
seo_title: Training volume
seo_description: How to read training volume.
---
## Methods

Some content.

## Methods

More content.
"""
    assert client.get("/admin/").status_code == 302
    assert login(client).status_code == 303
    token = csrf(client, "/admin/import/")
    preview = client.post("/admin/import/", data={"csrf_token": token, "package": source, "intent": "preview"})
    assert "Validated preview" in preview.text
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(Article.id))) == 0
    imported = client.post("/admin/import/", data={"csrf_token": token, "package": source})
    item = int(imported.location.rstrip("/").split("/")[-1])
    path = "/articles/volume-guide/"
    assert client.get(path).status_code == 404
    assert client.get("/topics/training/").status_code == 404
    assert client.get(f"/admin/articles/{item}/preview/").headers["Cache-Control"] == "private, no-store"
    assert action(client, item, token, "publish").status_code == 422
    assert action(client, item, token, "ready").status_code == 303
    assert action(client, item, token, "publish").status_code == 303
    public = client.get(path)
    assert public.status_code == 200
    assert 'id="section-methods-2"' in public.text
    assert 'href="#section-methods-2"' in public.text
    assert 'href="https://formetry.example/articles/volume-guide/"' in public.text
    structured = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', public.text)[1])
    assert structured[0]["headline"] == "Training volume guide"
    assert client.get("/topics/training/").status_code == 200
    assert client.get("/people/test-author/").status_code == 200
    for target in ("/sitemap.xml", "/feed.xml"):
        response = client.get(target)
        ElementTree.fromstring(response.data)
        assert path in response.text
    assert 'name="robots" content="noindex"' in client.get("/search/?q=training").text
    assert "Training volume guide" in client.get("/search/?q=training").text
    assert client.get("/admin/", headers={"HX-Request": "true"}).text.lstrip().startswith("<div")
    # Saving edits must leave the published snapshot and date untouched.
    with app.app_context():
        current = db.session.get(Article, item)
        previous_modified = current.modified_at
        revised = package(current)
    revised.update(slug="new-volume-guide", title="Revised training volume", excerpt="An updated excerpt.",
                   markdown="## Updated methods\n\nA private draft change.")
    form = {key: revised.pop(key) for key in ("slug", "title", "excerpt", "markdown")}
    form.update(metadata=json.dumps(revised), csrf_token=token, version=version(client, item))
    saves = client.post(f"/admin/articles/{item}/?autosave=1", data=form)
    assert "Saved at" in saves.text
    assert client.get("/articles/new-volume-guide/").status_code == 404
    assert "private draft change" not in client.get(path).text
    with app.app_context():
        assert db.session.get(Article, item).modified_at == previous_modified
    assert action(client, item, token, "ready").status_code == 303
    assert action(client, item, token, "publish").status_code == 303
    redirect = client.get(path)
    assert (redirect.status_code, redirect.location) == (301, "/articles/new-volume-guide/")
    assert "new-volume-guide" in client.get("/sitemap.xml").text
    assert "articles/volume-guide/" not in client.get("/sitemap.xml").text
    assert action(client, item, token, "archived").status_code == 303
    assert client.get(path).status_code == 404


def test_api_scope_idempotency_and_update(app):
    client = app.test_client()
    path = "/api/v1/articles"
    incoming = article(external_id="job-1", ingestion_source="factory")
    headers = {**AUTH, "Idempotency-Key": "job-1"}
    assert client.post(path, json=incoming).status_code == 401
    first = client.post(path, json=incoming, headers=headers)
    assert first.status_code == 201, first.text
    body = first.get_json()
    assert body["status"] == "draft"
    assert client.post(path, json=incoming, headers=headers).get_json()["id"] == body["id"]
    assert client.post(path, json={**incoming, "title": "Different"}, headers=headers).status_code == 409
    assert client.post(path, json=incoming, headers={**AUTH, "Idempotency-Key": "second"}).status_code == 409
    assert client.post("/api/v1/validate", json={**incoming, "status": "published"}, headers=AUTH).status_code == 422
    endpoint = first.location
    update = {**incoming, "excerpt": "A private updated excerpt."}
    assert client.put(endpoint, json=update, headers=AUTH).status_code == 412
    headers = {**AUTH, "If-Match": f'"{body["version"]}"'}
    assert client.put(endpoint, json=update, headers=headers).status_code == 200
    assert client.put(endpoint, json=update, headers=headers).status_code == 412
    assert client.post(endpoint + "/review", headers=AUTH).get_json()["status"] == "in-review"
    assert client.get(endpoint + "/status", headers=AUTH).get_json()["published"] is False
    assert client.get("/articles/volume-guide/").status_code == 404
    with app.app_context():
        other = "b" * 43
        db.session.add(ApiKey(digest=hashlib.sha256(other.encode()).hexdigest(), label="read only", scopes=["read"]))
        db.session.commit()
    assert client.post(path, json=incoming, headers={"Authorization": f"Bearer {other}"}).status_code == 403
    assert client.get("/api/v1/openapi.yaml").status_code == 200


def test_csrf_private_preview_and_safe_rendering(app):
    client = app.test_client()
    assert client.post("/admin/login/", data={}).status_code == 400
    assert client.get("/admin/articles/1/preview/").status_code == 302
    html, toc = render_article(
        '## A heading\n\n<script>alert(1)</script>\n\n<a href="javascript:alert(1)" onclick="bad()">Link</a>\n\n'
        '![external](https://example.test/x.png)\n\nClaim [@1].\n\n`[@1]`', 1)
    assert "javascript:" not in html and "onclick" not in html and "<script" not in html
    assert "https://example.test" not in html
    assert html.count('href="#ref-1"') == 1
    assert toc[0][1] == "section-a-heading"


@pytest.mark.parametrize("source", [
    "---\nschema_version: 1\nschema_version: 2\n---\nBody", "---\na: &x [1]\nb: *x\n---\nBody",
    '{"schema_version": 1, "schema_version": 2}', "---\na: !!python/object/apply:os.system ['bad']\n---\nBody",
])
def test_bad_packages(source):
    with pytest.raises(Invalid):
        parse_package(source)


def test_reference_and_media_workflow(app):
    client = app.test_client()
    values = {"title": "Test fixture only", "authors": "Test fixture", "journal": "Test-only record",
              "year": 2020, "study_type": "Test record", "doi": "10.9999/test-fixture"}
    saved = client.post("/api/v1/references", json=values, headers=AUTH)
    assert saved.status_code == 201, saved.text
    ref = saved.get_json()["id"]
    assert not saved.get_json()["verified"]
    assert client.post("/api/v1/references", json=values, headers=AUTH).status_code == 409
    pixels = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(pixels, "PNG")
    pixels.seek(0)
    uploaded = client.post("/api/v1/media", data={"file": (pixels, "sample.png")}, headers=AUTH)
    assert uploaded.status_code == 201, uploaded.text
    image = uploaded.get_json()
    assert client.get(image["url"]).status_code == 404
    with app.app_context():
        item = ingest(article(references=[ref], featured_image=image["name"], image_alt="White square",
                              markdown="## Study\n\nA fixture citation [@1]."), source="test")
        db.session.commit()
        article_id = item.id
    assert login(client).status_code == 303
    assert client.get(image["url"]).status_code == 200
    token = csrf(client, "/admin/import/")
    assert action(client, article_id, token, "ready").status_code == 303
    assert action(client, article_id, token, "publish").status_code == 422
    verify = client.post(f"/admin/manage/references/?edit={ref}", data={**values, "csrf_token": token, "verified": "yes"})
    assert verify.status_code == 303, verify.text
    assert action(client, article_id, token, "publish").status_code == 303
    public = app.test_client()
    assert public.get(image["url"]).mimetype == "image/webp"
    page = public.get("/articles/volume-guide/")
    assert 'href="#ref-1"' in page.text and 'id="ref-1"' in page.text
    changed = client.put(f"/api/v1/references/{ref}", json={**values, "title": "Unreviewed change"}, headers=AUTH)
    assert changed.status_code == 200 and not changed.get_json()["verified"]
    assert "Unreviewed change" not in public.get("/articles/volume-guide/").text
    assert "Test fixture only" in public.get("/articles/volume-guide/").text


def test_fixtures_are_private(app):
    client = app.test_client()
    with app.app_context():
        item = ingest(article(fixture=True), source="tests")
        db.session.commit()
        item_id = item.id
    assert login(client).status_code == 303
    token = csrf(client, "/admin/import/")
    assert action(client, item_id, token, "ready").status_code == 303
    assert "Development fixtures cannot be published" in action(client, item_id, token, "publish").text
    assert app.test_client().get("/articles/volume-guide/").status_code == 404
    assert parse_package(Path("examples/development-article.md").read_text())["fixture"] is True


def test_audit_and_crawler_configuration(app):
    app.config["SITE_URL"] = "https://localhost"
    with app.app_context():
        from formetry.ingestion import publish
        item = ingest(article(indexable=False), source="tests")
        item.status, item.checklist = "ready", list(CHECKLIST)
        publish(item)
        db.session.commit()
    assert app.test_cli_runner().invoke(args=["audit-links"]).exit_code == 0
    client = app.test_client()
    robots = client.get("/robots.txt").text
    assert "User-agent: OAI-SearchBot\nDisallow: /admin/" in robots
    assert "User-agent: GPTBot\nDisallow: /\n" in robots
    assert "volume-guide" not in client.get("/sitemap.xml").text
    assert 'name="robots" content="noindex"' in client.get("/articles/volume-guide/").text


def test_optional_analytics_requires_consent_and_excludes_admin(app):
    app.config.update(ANALYTICS_SCRIPT_URL="https://metrics.example/script.js",
                      ANALYTICS_EVENT_ORIGIN="https://events.example")
    client = app.test_client()
    assert "metrics.example" not in client.get("/").text
    token = csrf(client, "/privacy/")
    assert client.post("/privacy/analytics/", data={"csrf_token": token, "preference": "allow"}).status_code == 303
    home = client.get("/")
    assert 'src="https://metrics.example/script.js"' in home.text
    assert "connect-src 'self' https://events.example" in home.headers["Content-Security-Policy"]
    assert "metrics.example" not in client.get("/admin/login/").text
    assert "metrics.example" not in client.get("/search/?q=private").text
    assert client.post("/privacy/analytics/", data={"csrf_token": token, "preference": "decline"}).status_code == 303
    assert "metrics.example" not in client.get("/").text


def test_crawlable_pagination_and_canonical_override(app):
    app.config["SITE_URL"] = "https://localhost"
    with app.app_context():
        from formetry.ingestion import publish
        for index in range(13):
            item = ingest(article(slug=f"volume-guide-{index}", title=f"Volume guide {index}",
                                  markdown=f"## Methods\n\nPage fixture {index}.",
                                  **({"canonical": "https://elsewhere.example/preferred"} if index == 0 else {})),
                          source="tests")
            item.status, item.checklist = "ready", list(CHECKLIST)
            publish(item)
        db.session.commit()
    client = app.test_client()
    assert 'href="/articles/?page=2"' in client.get("/articles/").text
    assert "Volume guide 0" in client.get("/articles/?page=2").text
    assert client.get("/articles/?page=3").status_code == 404
    assert "https://elsewhere.example/preferred" in client.get("/articles/volume-guide-0/").text
    assert "/articles/volume-guide-0/" not in client.get("/sitemap.xml").text
    assert app.test_cli_runner().invoke(args=["audit-links"]).exit_code == 0


def test_search_console_csv_report(app):
    client = app.test_client()
    with app.app_context():
        item = ingest(article(experiment_group="Guides experiment"), source="tests")
        db.session.commit()
        article_id = item.id
    assert login(client).status_code == 303
    token = csrf(client, "/admin/metrics/")
    header = "article_id,date,clicks,impressions\n"
    body = header + f"{article_id},2026-01-02,4,50\n"
    updated = client.post("/admin/metrics/", data={"csrf_token": token, "csv": body})
    assert updated.status_code == 303
    report = client.get("/admin/metrics/")
    assert "By primary topic" in report.text and "Guides experiment" in report.text
    assert f"{article_id},2026-01-02,4,50" in client.get("/admin/metrics/export/").text
