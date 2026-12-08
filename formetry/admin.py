import csv
import hashlib
import io
import json
from collections import defaultdict
from datetime import date

import yaml
from flask import Blueprint, Response, abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import case, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
from werkzeug.security import check_password_hash, generate_password_hash

from .ingestion import CHECKLIST, SLUG, Invalid, ingest, package, parse_package, publish
from .models import Admin, Article, Media, Person, Reference, Revision, SearchMetric, Topic, db, now
from .public import render_reading
from .rendering import render_article
from .resources import REFERENCE_FIELDS, reference_dict, save_media, save_reference
from .security import audit, throttle

bp = Blueprint("admin", __name__, url_prefix="/admin")
@bp.app_template_filter("metadata_json")
def metadata_json(pairs):
    return json.dumps(dict(pairs), ensure_ascii=False, indent=2)


STATES = ("draft", "in-review", "ready", "published", "archived")
EDITOR_FIELDS = ("seo_title", "seo_description", "quick_answer", "author", "reviewer", "primary_topic")
DUMMY_HASH = generate_password_hash("formetry-invalid-account")


@bp.get("/login/")
@bp.post("/login/")
def login():
    if current_user.is_authenticated:
        return redirect(url_for(".inventory"))
    error = ""
    if request.method == "POST":
        identity = hashlib.sha256((request.remote_addr or "").encode()).hexdigest()
        throttle("login:" + identity, 12, 300)
        username = request.form.get("username", "")[:80]
        password = request.form.get("password", "")
        user = db.session.scalar(db.select(Admin).filter_by(username=username))
        if len(password) <= 1024 and check_password_hash(user.password_hash if user else DUMMY_HASH, password) and user:
            session.clear()
            login_user(user)
            session.permanent = True
            return redirect(url_for(".inventory"), 303)
        error = "Invalid username or password."
    return render_template("login.html", error=error, title="Editorial sign in", noindex=True)


@bp.post("/logout/")
@login_required
def logout():
    logout_user()
    session.clear()
    return redirect(url_for(".login"), 303)


def inventory_data():
    query = request.args.get("q", "")[:160].strip()
    status = request.args.get("status", "")
    sort = request.args.get("sort", "updated")
    statement = db.select(Article)
    if query:
        statement = statement.where(or_(Article.title.icontains(query, autoescape=True),
                                        Article.slug.icontains(query, autoescape=True)))
    if status in STATES:
        statement = statement.where(Article.status == status)
    order = {"updated": Article.updated_at.desc(), "title": Article.title.asc(),
             "status": Article.status.asc()}.get(sort, Article.updated_at.desc())
    pagination = db.paginate(statement.order_by(order, Article.id.desc()), per_page=30)
    return dict(pagination=pagination, query=query, status=status, sort=sort, states=STATES)


@bp.get("/")
@login_required
def inventory():
    template = "inventory_rows.html" if request.headers.get("HX-Request") == "true" else "inventory.html"
    return render_template(template, **inventory_data(), title="Articles", noindex=True)


@bp.route("/import/", methods=["GET", "POST"])
@login_required
def import_articles():
    source = request.form.get("package", "")
    errors = None
    preview = None
    if request.method == "POST":
        try:
            payload = parse_package(source)
            entries = payload if isinstance(payload, list) else [payload]
            if not 1 <= len(entries) <= 20:
                raise Invalid("Import between 1 and 20 packages per batch")
            articles = [ingest(entry, source="manual") for entry in entries]
            if request.form.get("intent") == "preview":
                preview = [(item.title, render_article(item.markdown, len(item.data.get("references", [])))[0]) for item in articles]
                db.session.rollback()
            else:
                for article in articles:
                    audit(current_user.username, "draft.import", article.id)
                db.session.commit()
                endpoint = ".edit" if len(articles) == 1 else ".inventory"
                return redirect(url_for(endpoint, **({"article_id": articles[0].id} if len(articles) == 1 else {})), 303)
        except (Invalid, IntegrityError) as error:
            db.session.rollback()
            errors = messages(error)
    return render_template("import.html", source=source, errors=errors, preview=preview, title="Import drafts", noindex=True)


def messages(error):
    return error.errors if isinstance(error, Invalid) else {"save": "A competing edit or duplicate key prevented the save. Reload and retry."}


def editor(item, payload=None, errors=None):
    values = package(item) if payload is None else payload
    if not isinstance(values, dict):
        values = package(item)
    preview, _ = render_article(values.get("markdown", "") if isinstance(values.get("markdown"), str) else "")
    cluster = item.data.get("keyword_cluster")
    relevance = case(
        (Article.data["keyword_cluster"].as_string() == cluster, 2),
        (Article.public["primary_topic"].as_string() == item.primary_topic, 1),
        else_=0,
    )
    suggestions = db.session.scalars(db.select(Article).where(
        Article.id != item.id, Article.published_at.is_not(None), Article.status != "archived"
    ).order_by(relevance.desc(), Article.published_at.desc()).limit(8)).all()
    warnings = db.session.scalars(db.select(Article).where(
        Article.id != item.id, Article.data["keyword_cluster"].as_string() == cluster
    ).limit(5)).all() if cluster else []
    history = db.session.scalars(db.select(Revision).filter_by(article_id=item.id).order_by(Revision.id.desc()).limit(30)).all()
    return render_template("edit.html", item=item, values=values, preview=preview, suggestions=suggestions,
                           warnings=warnings, history=history, checks=CHECKLIST, errors=errors, title=item.title, noindex=True,
                           editor_fields=EDITOR_FIELDS,
                           people=db.session.scalars(db.select(Person).order_by(Person.name)).all(),
                           topics=db.session.scalars(db.select(Topic).order_by(Topic.title)).all())


@bp.route("/articles/<int:article_id>/", methods=["GET", "POST"])
@login_required
def edit(article_id):
    item = db.get_or_404(Article, article_id)
    if request.method == "GET":
        return editor(item)
    values = package(item)
    is_auto = request.args.get("autosave") == "1"
    try:
        if request.form.get("version") != str(item.version):
            raise Invalid("A newer revision exists. Reload before saving.", 409)
        values = parse_package(request.form.get("metadata", ""))
        if not isinstance(values, dict):
            raise Invalid("Metadata must be a JSON object")
        values.update({key: request.form.get(key, "") for key in ("title", "slug", "excerpt", "markdown")})
        values.update({key: request.form[key] for key in EDITOR_FIELDS if key in request.form})
        values["schema_version"] = 1
        item = ingest(values, source="manual", article=item)
        audit(current_user.username, "draft.autosave" if is_auto else "draft.save", item.id)
        db.session.commit()
    except (Invalid, IntegrityError, StaleDataError) as error:
        db.session.rollback()
        if is_auto:
            return render_template("save_status.html", item=item, errors=messages(error)), 200
        return editor(item, values, messages(error)), 422
    if is_auto:
        return render_template("save_status.html", item=item), 200, {"X-Formetry-Saved": "1"}
    flash("Draft saved.")
    return redirect(url_for(".edit", article_id=item.id), 303)


@bp.post("/render/")
@login_required
def preview_fragment():
    body, _ = render_article(request.form.get("markdown", "")[:150000])
    return render_template("rendered.html", body=body)


@bp.get("/articles/<int:article_id>/preview/")
@login_required
def preview_article(article_id):
    item = db.get_or_404(Article, article_id)
    return render_reading(item, package(item), preview=True)


@bp.post("/articles/<int:article_id>/action/")
@login_required
def action(article_id):
    item = db.get_or_404(Article, article_id)
    target = request.form.get("action")
    try:
        if request.form.get("version") != str(item.version):
            raise Invalid("A newer revision exists. Reload before saving.", 409)
        if target == "publish":
            publish(item)
        elif target == "duplicate":
            values = package(item)
            values.pop("external_id", None)
            values["title"] = (item.title[:173] + " (copy)")
            root = item.slug[:85].rstrip("-")
            from .models import Slug
            suffix = 1
            while db.session.get(Slug, f"{root}-copy-{suffix}"):
                suffix += 1
            values["slug"] = f"{root}-copy-{suffix}"
            item = ingest(values, source="manual", allow_duplicate=True)
        elif target in {"draft", "in-review", "ready", "archived"}:
            if target == "ready":
                item.checklist = [key for key in request.form.getlist("check") if key in CHECKLIST]
                if set(item.checklist) != set(CHECKLIST):
                    raise Invalid("Complete all editorial checks before marking ready")
            elif target != "archived":
                item.checklist = []
            if target == "archived":
                item.public = None
                item.published_at = None
                item.modified_at = None
            item.status = target
        else:
            abort(400)
        item.updated_at = now()
        audit(current_user.username, f"article.{target}", item.id)
        db.session.commit()
    except (Invalid, IntegrityError, StaleDataError) as error:
        db.session.rollback()
        return editor(item, errors=messages(error)), 422
    flash("Editorial action saved.")
    return redirect(url_for(".edit", article_id=item.id), 303)


@bp.post("/articles/<int:article_id>/restore/<int:revision_id>/")
@login_required
def restore(article_id, revision_id):
    item = db.get_or_404(Article, article_id)
    revision = db.get_or_404(Revision, revision_id)
    if revision.article_id != item.id:
        abort(404)
    try:
        if request.form.get("version") != str(item.version):
            raise Invalid("A newer revision exists. Reload before restoring.", 409)
        ingest(revision.snapshot, source="manual", article=item, allow_duplicate=True)
        audit(current_user.username, "revision.restore", item.id)
        db.session.commit()
    except (Invalid, IntegrityError, StaleDataError) as error:
        db.session.rollback()
        return editor(item, errors=messages(error)), 422
    flash("Revision restored as a draft.")
    return redirect(url_for(".edit", article_id=item.id), 303)


@bp.get("/articles/<int:article_id>/export/<kind>/")
@login_required
def export(article_id, kind):
    item = db.get_or_404(Article, article_id)
    values = package(item)
    if kind == "json":
        response = Response(json.dumps(values, indent=2, ensure_ascii=False), mimetype="application/json")
    elif kind == "md":
        body = values.pop("markdown")
        response = Response("---\n" + yaml.safe_dump(values, allow_unicode=True) + "---\n" + body + "\n",
                            mimetype="text/markdown")
    else:
        abort(404)
    response.headers["Content-Disposition"] = f'attachment; filename="{item.slug}.{kind}"'
    return response


def form_text(key, size, required=False):
    value = request.form.get(key, "").strip()
    if (required and not value) or len(value) > size or "\x00" in value:
        raise Invalid({key: f"Use {'non-empty ' if required else ''}text up to {size} characters"})
    return value


@bp.route("/manage/<kind>/", methods=["GET", "POST"])
@login_required
def manage(kind):
    models = {"people": Person, "topics": Topic, "references": Reference, "media": Media}
    if kind not in models:
        abort(404)
    model = models[kind]
    key = request.args.get("edit", "")
    record = db.session.get(model, (int(key) if key.isascii() and key.isdecimal() and len(key) <= 9 else 0)
                            if kind == "references" else key) if key else None
    if key and not record:
        abort(404)
    errors = None
    if request.method == "POST":
        try:
            if kind == "media":
                record = save_media(request.files.get("file"))
            elif kind == "references":
                record = save_reference({field: request.form.get(field, "") for field in REFERENCE_FIELDS}, record)
                record.verified = request.form.get("verified") == "yes"
            else:
                record = save_catalog(kind, model, record)
            audit(current_user.username, f"{kind}.save", getattr(record, "slug", getattr(record, "id", getattr(record, "name", ""))))
            db.session.commit()
            return redirect(url_for(".manage", kind=kind), 303)
        except (Invalid, IntegrityError) as error:
            db.session.rollback()
            errors = messages(error)
    rows = db.session.scalars(db.select(model).order_by(*model.__table__.primary_key.columns).limit(200)).all()
    return render_template("manage.html", kind=kind, rows=rows, record=record, fields=REFERENCE_FIELDS,
                           reference_dict=reference_dict, errors=errors, title=kind.title(), noindex=True)


def save_catalog(kind, model, record):
    slug = record.slug if record else form_text("slug", 100, True)
    if not SLUG.fullmatch(slug):
        raise Invalid({"slug": "Use lowercase ASCII letters, numbers and single hyphens"})
    if not record and db.session.get(model, slug):
        raise Invalid({"slug": "Already in use"}, 409)
    if record is None:
        record = model(slug=slug)
        db.session.add(record)
    if kind == "people":
        record.name = form_text("name", 160, True)
        record.bio = form_text("bio", 6000)
        record.credentials = form_text("credentials", 255)
        return record
    record.title = form_text("title", 160, True)
    record.description = form_text("description", 320, True)
    record.introduction = form_text("introduction", 12000)
    record.seo_title = form_text("seo_title", 180)
    record.seo_description = form_text("seo_description", 320)
    parent = form_text("parent_slug", 100)
    visited = {slug}
    node = parent
    while node:
        if node in visited:
            raise Invalid({"parent_slug": "Topic hierarchy cannot contain a cycle"})
        visited.add(node)
        ancestor = db.session.get(Topic, node)
        if not ancestor:
            raise Invalid({"parent_slug": "Topic does not exist"})
        node = ancestor.parent_slug
    record.parent_slug = parent or None
    pillar = form_text("pillar_id", 9)
    if pillar and (not pillar.isascii() or not pillar.isdecimal() or not db.session.get(Article, int(pillar))):
        raise Invalid({"pillar_id": "Article does not exist"})
    record.pillar_id = int(pillar) if pillar else None
    record.published = request.form.get("published") == "yes"
    record.indexable = request.form.get("indexable") == "yes"
    if record.published and not record.introduction:
        raise Invalid({"introduction": "Add the editorial introduction before making the topic public"})
    return record


@bp.route("/metrics/", methods=["GET", "POST"])
@login_required
def metrics():
    errors = None
    if request.method == "POST":
        try:
            rows = csv.DictReader(io.StringIO(request.form.get("csv", "")))
            if rows.fieldnames != ["article_id", "date", "clicks", "impressions"]:
                raise Invalid("Use CSV columns article_id,date,clicks,impressions in that order")
            seen = set()
            for row in rows:
                article_id = int(row["article_id"])
                day = date.fromisoformat(row["date"])
                key = article_id, day
                clicks, impressions = int(row["clicks"]), int(row["impressions"])
                if not 0 < article_id <= 2147483647 or not 0 <= clicks <= impressions <= 2147483647:
                    raise Invalid(f"Invalid counts or article ID on line {rows.line_num}")
                if key in seen or len(seen) >= 5000 or not db.session.get(Article, article_id):
                    raise Invalid(f"Duplicate row, missing article or row limit reached at line {rows.line_num}")
                seen.add(key)
                metric = db.session.get(SearchMetric, key) or SearchMetric(article_id=article_id, day=day)
                metric.clicks, metric.impressions = clicks, impressions
                db.session.add(metric)
            audit(current_user.username, "metrics.import", len(seen))
            db.session.commit()
            flash(f"Imported {len(seen)} rows.")
            return redirect(url_for(".metrics"), 303)
        except (ValueError, TypeError, csv.Error, IntegrityError) as error:
            db.session.rollback()
            errors = messages(error) if isinstance(error, (Invalid, IntegrityError)) else {"csv": "Check dates and integer counts."}
    rows = db.session.execute(
        db.select(Article, db.func.sum(SearchMetric.clicks), db.func.sum(SearchMetric.impressions))
        .join(SearchMetric, SearchMetric.article_id == Article.id)
        .group_by(Article.id)
    )
    article_totals = []
    topic_totals, experiment_totals = defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0])
    for article, clicks, impressions in rows:
        snapshot = article.public or {}
        title = snapshot.get("title", article.title)
        article_totals.append((f"{title} · {article.id}", clicks, impressions))
        topic = snapshot.get("primary_topic", article.primary_topic) or "No primary topic"
        experiment = article.data.get("experiment_group") or "No experiment group"
        for totals, key in ((topic_totals, topic), (experiment_totals, experiment)):
            totals[key][0] += clicks
            totals[key][1] += impressions

    reports = [
        ("By article", article_totals),
        ("By primary topic", [(key, *counts) for key, counts in topic_totals.items()]),
        ("By experiment group", [(key, *counts) for key, counts in experiment_totals.items()]),
    ]
    reports = [(name, sorted(entries, key=lambda row: (-row[1], row[0]))) for name, entries in reports]
    return render_template("metrics.html", errors=errors, reports=reports, title="Search performance", noindex=True)


@bp.get("/metrics/export/")
@login_required
def export_metrics():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["article_id", "date", "clicks", "impressions"])
    for row in db.session.scalars(db.select(SearchMetric).order_by(SearchMetric.day, SearchMetric.article_id)):
        writer.writerow([row.article_id, row.day.isoformat(), row.clicks, row.impressions])
    return Response(output.getvalue(), mimetype="text/csv", headers={"Content-Disposition": 'attachment; filename="search-performance.csv"'})
