import hashlib
import os
import secrets
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

import click
from flask import Flask, jsonify, render_template, request
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect
from werkzeug.exceptions import HTTPException
from werkzeug.security import generate_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix

from .models import Admin, ApiKey, db

csrf = CSRFProtect()


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.getenv("SECRET_KEY"),
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///formetry.db"),
        SITE_URL=os.getenv("SITE_URL", "http://localhost:8080").rstrip("/"),
        SITE_INDEXABLE=os.getenv("SITE_INDEXABLE", "0") == "1",
        PROXY_HTTPS=os.getenv("PROXY_HTTPS", "0") == "1",
        OAI_SEARCH=os.getenv("OAI_SEARCH", "1") == "1",
        AI_TRAINING=os.getenv("AI_TRAINING", "0") == "1",
        PUBLISHER=os.getenv("PUBLISHER", "Formetry"),
        CONTACT_EMAIL=os.getenv("CONTACT_EMAIL", ""),
        SEARCH_VERIFICATION=os.getenv("SEARCH_VERIFICATION", ""),
        ANALYTICS_SCRIPT_URL=os.getenv("ANALYTICS_SCRIPT_URL", ""),
        ANALYTICS_EVENT_ORIGIN=os.getenv("ANALYTICS_EVENT_ORIGIN", ""),
        ANALYTICS_DOMAIN=os.getenv("ANALYTICS_DOMAIN", ""),
        MEDIA_ROOT=os.getenv("MEDIA_ROOT", str(Path(app.instance_path) / "media")),
        MAX_CONTENT_LENGTH=10 * 1024 * 1024,
        MAX_FORM_MEMORY_SIZE=2 * 1024 * 1024,
        MAX_FORM_PARTS=120,
        SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "0") == "1",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        TRUSTED_HOSTS=os.getenv("TRUSTED_HOSTS", "localhost,127.0.0.1").split(","),
    )
    if config:
        app.config.update(config)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("Set SECRET_KEY before starting Formetry")
    url = urlsplit(app.config["SITE_URL"])
    if url.scheme not in ("http", "https") or not url.netloc or url.path or url.query or url.fragment:
        raise RuntimeError("SITE_URL must be an HTTP(S) origin")
    Path(app.config["MEDIA_ROOT"]).mkdir(parents=True, exist_ok=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    for key in ("ANALYTICS_SCRIPT_URL", "ANALYTICS_EVENT_ORIGIN"):
        value = app.config[key]
        if not value:
            continue
        endpoint = urlsplit(value)
        if (endpoint.scheme != "https" or not endpoint.hostname or endpoint.username or endpoint.password
                or endpoint.fragment or not endpoint.netloc.isascii()
                or any(not (char.isalnum() or char in ".-:[]") for char in endpoint.netloc)
                or (key == "ANALYTICS_EVENT_ORIGIN" and (endpoint.path or endpoint.query))):
            raise RuntimeError(f"{key} must be a valid HTTPS {'origin' if key.endswith('ORIGIN') else 'URL'}")
    if app.config["ANALYTICS_SCRIPT_URL"] and not app.config["ANALYTICS_EVENT_ORIGIN"]:
        endpoint = urlsplit(app.config["ANALYTICS_SCRIPT_URL"])
        app.config["ANALYTICS_EVENT_ORIGIN"] = f"{endpoint.scheme}://{endpoint.netloc}"
    if app.config["PROXY_HTTPS"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1)
    db.init_app(app)
    Migrate(app, db, compare_type=True)
    csrf.init_app(app)
    login = LoginManager(app)
    login.login_view = "admin.login"
    login.session_protection = "strong"

    @login.user_loader
    def load_user(identifier):
        return db.session.get(Admin, int(identifier)) if identifier.isdecimal() else None

    from .admin import bp as admin
    from .api import bp as api
    from .public import bp as public

    app.register_blueprint(public)
    app.register_blueprint(admin)
    app.register_blueprint(api)
    csrf.exempt(api)

    @app.after_request
    def response_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        private = request.path.startswith(("/admin", "/api/"))
        script_url = app.config["ANALYTICS_SCRIPT_URL"]
        script_source = ""
        connect_source = ""
        if script_url and not private and response.mimetype == "text/html":
            response.vary.add("Cookie")
            if request.cookies.get("formetry_analytics") == "allow":
                endpoint = urlsplit(script_url)
                script_source = f" {endpoint.scheme}://{endpoint.netloc}"
                connect_source = " " + app.config["ANALYTICS_EVENT_ORIGIN"]
        response.headers.setdefault("Content-Security-Policy",
            f"default-src 'self'; script-src 'self'{script_source}; connect-src 'self'{connect_source}; "
            "style-src 'self'; img-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'; object-src 'none'")
        if private:
            response.headers["Cache-Control"] = "private, no-store"
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
        elif not app.config["SITE_INDEXABLE"]:
            response.headers["X-Robots-Tag"] = "noindex"
        if app.config["SESSION_COOKIE_SECURE"]:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):
        if request.path.startswith("/api/"):
            response = jsonify(error={"code": error.code, "message": error.description})
        else:
            response = app.make_response((render_template("error.html", error=error, noindex=True), error.code))
        response.status_code = error.code
        if error.code == 429:
            response.headers["Retry-After"] = "60"
        if error.code == 401 and request.path.startswith("/api/"):
            response.headers["WWW-Authenticate"] = "Bearer"
        return response

    @app.cli.command("admin-create")
    @click.argument("username")
    @click.password_option()
    def admin_create(username, password):
        if not 1 <= len(username) <= 80 or len(password) < 14:
            raise click.ClickException("Use a username of up to 80 characters and a password of at least 14 characters.")
        user = db.session.scalar(db.select(Admin).filter_by(username=username))
        if not user:
            user = Admin(username=username)
            db.session.add(user)
        user.password_hash = generate_password_hash(password)
        db.session.commit()
        click.echo("Administrator credentials saved.")

    @app.cli.command("api-key-create")
    @click.argument("label")
    @click.option("--scope", "scopes", multiple=True, type=click.Choice(["read", "draft", "media", "references"]), required=True)
    def api_key_create(label, scopes):
        if not 1 <= len(label) <= 80:
            raise click.ClickException("Use a label of up to 80 characters.")
        token = secrets.token_urlsafe(32)
        db.session.add(ApiKey(digest=hashlib.sha256(token.encode()).hexdigest(), label=label, scopes=list(scopes)))
        db.session.commit()
        click.echo(token)

    @app.cli.command("api-key-revoke")
    @click.argument("label")
    def api_key_revoke(label):
        keys = db.session.scalars(db.select(ApiKey).filter_by(label=label, active=True)).all()
        for key in keys:
            key.active = False
        db.session.commit()
        click.echo(f"Revoked {len(keys)} credentials.")

    @app.cli.command("audit-links")
    def audit_links():
        from .diagnostics import check_links
        issues = check_links(app)
        for issue in issues:
            click.echo(issue)
        if issues:
            raise click.ClickException(f"{len(issues)} issues found")
        click.echo("Public links and article discovery checks passed.")

    return app
