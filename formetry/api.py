import hashlib
import re
from functools import wraps
from pathlib import Path

from flask import Blueprint, abort, g, jsonify, request, send_file, url_for
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from .ingestion import Invalid, fingerprint, ingest, package, parse_package, validate
from .models import ApiKey, Article, Idempotency, Person, Reference, Topic, db, now
from .resources import reference_dict, save_media, save_reference
from .security import audit, throttle

bp = Blueprint("api", __name__, url_prefix="/api/v1")


def require(scope):
    def decorate(view):
        @wraps(view)
        def guarded(*args, **kwargs):
            auth = request.headers.get("Authorization", "")
            if not re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}", auth, re.I):
                abort(401, "A valid bearer token is required")
            digest = hashlib.sha256(auth.split()[1].encode()).hexdigest()
            credential = db.session.get(ApiKey, digest)
            if not credential or not credential.active:
                abort(401, "Unknown or revoked credential")
            if scope not in credential.scopes:
                abort(403, "Credential lacks the required scope")
            throttle("api:" + digest, 90)
            g.credential = credential
            return view(*args, **kwargs)
        return guarded
    return decorate


@bp.errorhandler(Invalid)
def invalid(error):
    db.session.rollback()
    return jsonify(error={"code": error.status, "details": error.errors}), error.status


@bp.errorhandler(IntegrityError)
@bp.errorhandler(StaleDataError)
def conflict(error):
    db.session.rollback()
    return jsonify(error={"code": 409, "message": "Duplicate or competing update. Reload and retry."}), 409


def input_package():
    if request.mimetype not in {"application/json", "text/markdown", "text/plain"}:
        abort(415, "Use application/json or text/markdown")
    if len(request.get_data(cache=True)) > 250_000:
        abort(413)
    try:
        text = request.get_data(cache=True).decode("utf-8")
    except UnicodeDecodeError:
        abort(400, "Use UTF-8")
    return parse_package(text)


def serialize(item):
    return {"id": item.id, "status": item.status, "version": item.version, "package": package(item),
            "published": bool(item.public and item.status != "archived")}


@bp.get("/openapi.yaml")
def openapi():
    return send_file(Path(__file__).with_name("openapi.yaml"), mimetype="application/yaml")


@bp.post("/validate")
@require("draft")
def validate_package():
    return jsonify(valid=True, package=validate(input_package()))


@bp.post("/articles")
@require("draft")
def create_article():
    payload = input_package()
    request_hash = fingerprint(payload)
    key = request.headers.get("Idempotency-Key", "")
    if not re.fullmatch(r"[a-zA-Z0-9._:-]{1,128}", key):
        raise Invalid({"Idempotency-Key": "Supply a key of 1–128 ASCII letters, numbers, periods, underscores, colons or hyphens"}, 400)
    digest = g.credential.digest
    identity = digest, key

    def replay(entry):
        if entry.request_hash != request_hash:
            raise Invalid({"Idempotency-Key": "Already used for different content"}, 409)
        return jsonify(serialize(db.session.get(Article, entry.article_id)))

    entry = db.session.get(Idempotency, identity)
    if entry:
        return replay(entry)
    try:
        item = ingest(payload, source=g.credential.label)
        db.session.add(Idempotency(credential=digest, key=key, request_hash=request_hash, article_id=item.id))
        audit(g.credential.label, "api.draft.create", item.id)
        db.session.commit()
    except (IntegrityError, Invalid):
        db.session.rollback()
        entry = db.session.get(Idempotency, identity)
        if entry:
            return replay(entry)
        raise
    response = jsonify(serialize(item))
    response.headers["Location"] = url_for(".get_article", article_id=item.id)
    return response, 201


@bp.get("/articles/<int:article_id>")
@require("read")
def get_article(article_id):
    return jsonify(serialize(db.get_or_404(Article, article_id)))


@bp.put("/articles/<int:article_id>")
@require("draft")
def update_article(article_id):
    item = db.get_or_404(Article, article_id)
    if request.headers.get("If-Match") != f'"{item.version}"':
        abort(412, 'Supply If-Match with the current version in double quotes')
    ingest(input_package(), source=g.credential.label, article=item)
    audit(g.credential.label, "api.draft.update", item.id)
    db.session.commit()
    return jsonify(serialize(item))


@bp.post("/articles/<int:article_id>/review")
@require("draft")
def review(article_id):
    item = db.get_or_404(Article, article_id)
    if item.status not in {"draft", "in-review"}:
        raise Invalid("Only an active draft can be submitted for review", 409)
    item.status = "in-review"
    item.updated_at = now()
    audit(g.credential.label, "api.review.request", item.id)
    db.session.commit()
    return jsonify(id=item.id, status=item.status)


@bp.get("/articles/<int:article_id>/status")
@require("read")
def publication_status(article_id):
    item = db.get_or_404(Article, article_id)
    return jsonify(id=item.id, status=item.status, published=bool(item.public and item.status != "archived"),
                   url=url_for("public.article", slug=item.public["slug"]) if item.public else None)


@bp.get("/topics")
@require("read")
def topics():
    return jsonify([{"slug": topic.slug, "title": topic.title, "parent": topic.parent_slug}
                    for topic in db.session.scalars(db.select(Topic).order_by(Topic.slug))])


@bp.get("/authors")
@require("read")
def authors():
    return jsonify([{"slug": person.slug, "name": person.name, "credentials": person.credentials}
                    for person in db.session.scalars(db.select(Person).order_by(Person.slug))])


@bp.get("/references")
@require("read")
def references():
    return jsonify([reference_dict(item) for item in db.session.scalars(db.select(Reference).order_by(Reference.id))])


@bp.post("/references")
@bp.put("/references/<int:reference_id>")
@require("references")
def update_reference(reference_id=None):
    if request.mimetype != "application/json":
        abort(415, "Use application/json")
    item = save_reference(input_package(), db.get_or_404(Reference, reference_id) if reference_id else None)
    audit(g.credential.label, "api.reference.save", item.id)
    db.session.commit()
    return jsonify(reference_dict(item)), 200 if reference_id else 201


@bp.post("/media")
@require("media")
def upload_media():
    item = save_media(request.files.get("file"))
    audit(g.credential.label, "api.media.upload", item.name)
    db.session.commit()
    return jsonify(name=item.name, width=item.width, height=item.height,
                   url=url_for("public.media", name=item.name)), 201
