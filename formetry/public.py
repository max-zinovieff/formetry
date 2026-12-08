from datetime import timezone
from email.utils import format_datetime
from xml.etree import ElementTree as XML

from flask import Blueprint, Response, abort, current_app, redirect, render_template, request, send_from_directory, url_for
from flask_login import current_user
from sqlalchemy import or_, text

from .models import Article, Media, Person, Reference, Slug, Topic, db
from .rendering import render_article

bp = Blueprint("public", __name__)
PER_PAGE = 12

POLICIES = {
    "about": ("About Formetry", "Formetry is an independent publication about how the body adapts to training, nutrition, and recovery."),
    "methodology": ("Editorial methodology", "We define the question, assess what each study measured, and distinguish direct evidence from interpretation. Each article should explain important limitations and give readers a path to the sources."),
    "ai-policy": ("AI usage policy", "AI tools may assist research organization or drafting. An editor checks claims, citations, attribution, and the final text before publication. Article-specific disclosures appear with the article."),
    "corrections": ("Corrections policy", "Send the article URL, the relevant passage, and any supporting sources. Material corrections are reflected in the article and its modification date."),
    "commercial-disclosure": ("Commercial disclosure", "Relevant commercial relationships are disclosed on the affected article. Editorial review follows the same checklist for all articles."),
    "privacy": ("Privacy", "The administration area uses session cookies. Formetry stores editorial and security records to operate the service."),
    "contact": ("Contact the publisher", "Use the publisher contact for corrections, source questions, and editorial requests."),
}


def absolute(path):
    return current_app.config["SITE_URL"] + path


def published():
    return db.select(Article).where(Article.published_at.is_not(None), Article.status != "archived")


def ordered(statement):
    return statement.order_by(Article.published_at.desc(), Article.id.desc())


def article_url(article):
    return url_for("public.article", slug=article.public["slug"])


def topic_articles(topic):
    # The published taxonomy is part of the immutable public snapshot.
    return published().where(or_(
        Article.public["primary_topic"].as_string() == topic,
        topic_membership(topic),
    ))


def topic_membership(slug):
    if db.engine.dialect.name == "postgresql":
        return text("CAST(article.public AS jsonb) -> 'topics' @> jsonb_build_array(CAST(:topic_slug AS text))").bindparams(topic_slug=slug)
    return text("EXISTS (SELECT 1 FROM json_each(article.public, '$.topics') WHERE value = :topic_slug)").bindparams(topic_slug=slug)


def page_of(statement):
    page = request.args.get("page", 1, type=int)
    if page < 1:
        abort(404)
    return db.paginate(ordered(statement), page=page, per_page=PER_PAGE, error_out=True)


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


@bp.app_context_processor
def common():
    config = current_app.config
    return dict(publisher=config["PUBLISHER"], contact_email=config["CONTACT_EMAIL"],
                site_indexable=config["SITE_INDEXABLE"], verification=config["SEARCH_VERIFICATION"],
                article_url=article_url, absolute=absolute, policies=POLICIES,
                analytics_enabled=bool(config["ANALYTICS_SCRIPT_URL"]),
                analytics_consent=request.cookies.get("formetry_analytics") == "allow",
                analytics_script=config["ANALYTICS_SCRIPT_URL"] if config["ANALYTICS_SCRIPT_URL"]
                and request.endpoint in {"public.home", "public.library", "public.topic", "public.article", "public.person", "public.policy"}
                and not current_user.is_authenticated else "",
                analytics_domain=config["ANALYTICS_DOMAIN"])


@bp.get("/")
def home():
    items = db.session.scalars(ordered(published()).limit(6)).all()
    topics = visible_topics()
    structured = [
        {"@context": "https://schema.org", "@type": "Organization", "name": current_app.config["PUBLISHER"],
         "url": absolute("/"), "logo": absolute(url_for("static", filename="formetry-black.svg"))},
        {"@context": "https://schema.org", "@type": "WebSite", "name": "Formetry", "url": absolute("/")},
    ]
    return render_template("home.html", items=items, topics=topics, canonical=absolute("/"), structured=structured)


@bp.get("/articles/")
def library():
    return render_template("listing.html", title="Article library", pagination=page_of(published()),
                           description="Browse Formetry’s guides to training, nutrition, recovery, and body composition.",
                           canonical=absolute(url_for(".library", **({"page": request.args["page"]} if request.args.get("page", 1, type=int) > 1 else {}))))


@bp.get("/search/")
def search():
    query = request.args.get("q", "")[:160].strip()
    statement = published()
    for word in query.split()[:10]:
        statement = statement.where(or_(Article.public["title"].as_string().icontains(word, autoescape=True),
                                        Article.public["excerpt"].as_string().icontains(word, autoescape=True),
                                        Article.public["markdown"].as_string().icontains(word, autoescape=True)))
    return render_template("listing.html", title="Search Formetry", query=query, noindex=True,
                           pagination=page_of(statement) if query else None)


def visible_topics():
    return [topic for topic in db.session.scalars(db.select(Topic).filter_by(published=True).order_by(Topic.title))
            if topic.introduction and db.session.scalar(topic_articles(topic.slug).limit(1))]


@bp.get("/topics/<slug>/")
def topic(slug):
    item = db.session.get(Topic, slug)
    if not item or not item.published or not item.introduction or not db.session.scalar(topic_articles(slug).limit(1)):
        abort(404)
    topics = visible_topics()
    parent = next((entry for entry in topics if entry.slug == item.parent_slug), None)
    pillar = db.session.scalar(topic_articles(slug).where(Article.id == item.pillar_id)) if item.pillar_id else None
    page = page_of(topic_articles(slug))
    return render_template("listing.html", title=item.title, description=item.seo_description or item.description,
                           meta_title=item.seo_title, introduction=item.introduction, pagination=page,
                           topics=[child for child in topics if child.parent_slug == slug], parent=parent, pillar=pillar,
                           noindex=not item.indexable,
                           canonical=absolute(url_for(".topic", slug=slug, **({"page": page.page} if page.page > 1 else {}))))


@bp.get("/articles/<slug>/")
def article(slug):
    reservation = db.session.get(Slug, slug)
    item = db.session.get(Article, reservation.article_id) if reservation and reservation.was_public else None
    if not item or not item.public or item.status == "archived":
        abort(404)
    target = article_url(item)
    if item.public["slug"] != slug:
        return redirect(target, 301)
    return render_reading(item, item.public)


def render_reading(item, data, preview=False):
    author = db.session.get(Person, data.get("author")) if data.get("author") else None
    reviewer = db.session.get(Person, data.get("reviewer")) if data.get("reviewer") else None
    references = data.get("bibliography")
    if references is None:
        references = [db.session.get(Reference, key) for key in data.get("references", [])]
    body, toc = render_article(data["markdown"], len(references))
    related_ids = list(data.get("related", []))
    if data.get("pillar_id") and data["pillar_id"] not in related_ids:
        related_ids.insert(0, data["pillar_id"])
    related = db.session.scalars(ordered(published().where(Article.id.in_(related_ids)))).all() if related_ids else []
    media = db.session.get(Media, data["featured_image"]) if data.get("featured_image") else None
    topic_item = db.session.get(Topic, data["primary_topic"]) if data.get("primary_topic") else None
    if not (topic_item and topic_item.published and topic_item.introduction
            and db.session.scalar(topic_articles(topic_item.slug).limit(1))):
        topic_item = None
    canonical = None
    structured = None
    social = data.get("social_image") or data.get("featured_image")
    if not preview:
        canonical = data.get("canonical") or absolute(article_url(item))
        people = {"@type": "Person", "name": author.name, "url": absolute(url_for(".person", slug=author.slug))} if author else None
        schema = {
            "@context": "https://schema.org", "@type": "Article", "mainEntityOfPage": canonical,
            "headline": data["title"], "description": data.get("seo_description") or data["excerpt"],
            "datePublished": utc(item.published_at).isoformat(),
            "dateModified": utc(item.modified_at).isoformat(),
            "publisher": {"@type": "Organization", "name": current_app.config["PUBLISHER"]},
        }
        if people:
            schema["author"] = people
        if social:
            schema["image"] = absolute(url_for(".media", name=social))
        structured = [schema, {
            "@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Library", "item": absolute(url_for(".library"))},
                {"@type": "ListItem", "position": 2, "name": data["title"], "item": canonical},
            ],
        }]
    return render_template("article.html", item=item, data=data, body=body, toc=toc, references=references,
                           author=author, reviewer=reviewer, related=related, media=media, topic_item=topic_item,
                           canonical=canonical, structured=structured, title=data["title"],
                           meta_title=data.get("seo_title"), description=data.get("seo_description") or data["excerpt"],
                           social=social if not preview else None, preview=preview, noindex=preview or not data.get("indexable", True))


def person_articles(slug):
    return published().where(or_(Article.public["author"].as_string() == slug,
                                 Article.public["reviewer"].as_string() == slug))


@bp.get("/people/<slug>/")
def person(slug):
    item = db.session.get(Person, slug)
    if not item or not db.session.scalar(person_articles(slug).limit(1)):
        abort(404)
    canonical = absolute(url_for(".person", slug=slug))
    structured = {"@context": "https://schema.org", "@type": "ProfilePage",
                  "mainEntity": {"@type": "Person", "name": item.name, "url": canonical}}
    return render_template("listing.html", title=item.name, description=item.bio, introduction=item.bio,
                           credentials=item.credentials, pagination=page_of(person_articles(slug)),
                           canonical=canonical, structured=structured)


@bp.get("/<slug>/")
def policy(slug):
    if slug not in POLICIES:
        abort(404)
    title, description = POLICIES[slug]
    return render_template("policy.html", title=title, description=description, slug=slug, canonical=absolute(url_for(".policy", slug=slug)))


@bp.post("/privacy/analytics/")
def analytics_preferences():
    if not current_app.config["ANALYTICS_SCRIPT_URL"]:
        abort(404)
    preference = request.form.get("preference")
    if preference not in ("allow", "decline"):
        abort(400)
    response = redirect(url_for(".policy", slug="privacy"), 303)
    if preference == "allow":
        response.set_cookie("formetry_analytics", "allow", max_age=180 * 86400, secure=current_app.config["SESSION_COOKIE_SECURE"],
                            httponly=True, samesite="Lax")
    else:
        response.delete_cookie("formetry_analytics", secure=current_app.config["SESSION_COOKIE_SECURE"],
                               httponly=True, samesite="Lax")
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.get("/media/<name>")
def media(name):
    record = db.session.get(Media, name)
    if not record:
        abort(404)
    if not any(media_is_public(item.public, name) for item in db.session.scalars(published())):
        if not current_user.is_authenticated:
            abort(404)
        response = send_from_directory(current_app.config["MEDIA_ROOT"], name, mimetype="image/webp", max_age=0)
        response.headers["Cache-Control"] = "private, no-store"
        return response
    return send_from_directory(current_app.config["MEDIA_ROOT"], name, mimetype="image/webp", max_age=300)


def media_is_public(data, name):
    return name in (data.get("featured_image"), data.get("social_image")) or f"/media/{name}" in data["markdown"]


@bp.get("/healthz")
def health():
    db.session.execute(text("SELECT 1"))
    return {"status": "ok"}


@bp.get("/robots.txt")
def robots():
    cfg = current_app.config
    private = "Disallow: /admin/\nDisallow: /api/\n"
    if not cfg["SITE_INDEXABLE"]:
        content = "User-agent: *\nDisallow: /\n"
    else:
        content = "User-agent: *\n" + private
        for agent, enabled in (("OAI-SearchBot", cfg["OAI_SEARCH"]), ("GPTBot", cfg["AI_TRAINING"])):
            content += f"\nUser-agent: {agent}\n" + (private if enabled else "Disallow: /\n")
        content += f"\nSitemap: {absolute('/sitemap.xml')}\n"
    return Response(content, mimetype="text/plain")


def xml_response(root, mimetype="application/xml"):
    return Response(XML.tostring(root, encoding="utf-8", xml_declaration=True), mimetype=mimetype)


@bp.get("/sitemap.xml")
def sitemap():
    root = XML.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")

    def entry(path, lastmod=None):
        node = XML.SubElement(root, "url")
        XML.SubElement(node, "loc").text = absolute(path)
        if lastmod:
            XML.SubElement(node, "lastmod").text = utc(lastmod).isoformat()

    if current_app.config["SITE_INDEXABLE"]:
        entry("/")
        entry(url_for(".library"))
        for slug in POLICIES:
            entry(url_for(".policy", slug=slug))
        for item in visible_topics():
            if item.indexable:
                entry(url_for(".topic", slug=item.slug))
        for item in db.session.scalars(db.select(Person)):
            if db.session.scalar(person_articles(item.slug).limit(1)):
                entry(url_for(".person", slug=item.slug))
        for item in db.session.scalars(published()):
            path = article_url(item)
            if item.public.get("indexable", True) and item.public.get("canonical", absolute(path)) == absolute(path):
                entry(path, item.modified_at)
    return xml_response(root)


@bp.get("/feed.xml")
def feed():
    root = XML.Element("rss", version="2.0")
    channel = XML.SubElement(root, "channel")
    for tag, value in {"title": "Formetry", "link": absolute("/"),
                       "description": "Scientific fitness guides from Formetry"}.items():
        XML.SubElement(channel, tag).text = value
    for article in db.session.scalars(ordered(published()).limit(30)):
        node = XML.SubElement(channel, "item")
        for tag, value in {"title": article.public["title"], "link": absolute(article_url(article)),
                           "description": article.public["excerpt"], "pubDate": format_datetime(utc(article.published_at))}.items():
            XML.SubElement(node, tag).text = value
        XML.SubElement(node, "guid", isPermaLink="false").text = absolute("/") + f"#article-{article.id}"
    return xml_response(root, "application/rss+xml")
