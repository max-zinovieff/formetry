import hashlib
import json
import re
from urllib.parse import urlsplit

import yaml
from sqlalchemy import select

from .models import Article, Media, Person, Reference, Revision, Slug, Topic, db, now
from .rendering import slugify

SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
CHECKLIST = {
    "intent": "Search intent matches the article",
    "originality": "Original contribution and duplication checked",
    "claims": "Scientific claims and evidence limitations reviewed",
    "references": "References checked against the original sources",
    "attribution": "Author and reviewer attribution confirmed",
    "risk": "Health-related risk, uncertainty and applicability assessed",
    "rights": "Copyright, image licensing and attribution checked",
    "links": "Internal links and references checked",
    "metadata": "Search metadata and disclosures checked",
}
LIMITS = {
    "title": 180, "slug": 100, "excerpt": 500, "markdown": 150_000,
    "quick_answer": 2000, "target_query": 200, "search_intent": 120,
    "keyword_cluster": 160, "seo_title": 180, "seo_description": 320,
    "featured_image": 69, "social_image": 69, "image_alt": 300, "image_caption": 600,
    "author": 100, "reviewer": 100, "review_date": 10, "primary_topic": 100,
    "evidence_limitations": 6000, "ai_disclosure": 2000, "commercial_disclosure": 2000,
    "editorial_notes": 12000, "original_contribution": 6000, "external_id": 160,
    "ingestion_source": 80, "canonical": 2048, "practical_recommendations": 6000,
    "experiment_group": 160, "keyword_research_method": 300,
}
STR_LISTS = {"takeaways", "secondary_queries", "topics", "expert_sources"}
ID_LISTS = {"references", "related"}
PRIVATE = {"editorial_notes", "target_query", "secondary_queries", "search_intent", "keyword_cluster",
           "keyword_metrics", "original_contribution", "external_id", "ingestion_source",
           "experiment_group", "keyword_research_method", "production_cost"}
FIXED = {"schema_version", "slug", "title", "excerpt", "markdown", "external_id", "ingestion_source"}


class Invalid(ValueError):
    def __init__(self, errors, status=422):
        self.errors = errors if isinstance(errors, dict) else {"package": str(errors)}
        self.status = status
        super().__init__("; ".join(f"{key}: {value}" for key, value in self.errors.items()))


def http_url(value):
    try:
        parts = urlsplit(value)
        return bool(parts.scheme in {"https", "http"} and parts.hostname and not parts.username
                    and not parts.password and not re.search(r"[\s\\\x00-\x1f]", value))
    except (ValueError, UnicodeError):
        return False


class PackageLoader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise Invalid("YAML aliases are unsupported")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in result:
                raise Invalid("YAML mappings require unique string keys")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


# Treat dates as ISO strings in both supported package formats.
PackageLoader.yaml_implicit_resolvers = {
    key: [(tag, regex) for tag, regex in resolvers if tag != "tag:yaml.org,2002:timestamp"]
    for key, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def unique_json(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Invalid(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def parse_package(source):
    source = source.strip().replace("\r\n", "\n")
    try:
        if source.startswith("---\n"):
            parts = re.split(r"\n---[ \t]*\n", source[4:], maxsplit=1)
            if len(parts) != 2 or len(parts[0]) > 50_000:
                raise Invalid("Use two YAML delimiters and place Markdown below the second")
            data = yaml.load(parts[0], Loader=PackageLoader)
            if not isinstance(data, dict) or "markdown" in data:
                raise Invalid("Front matter must be a mapping. Put Markdown below the closing delimiter")
            return {**data, "markdown": parts[1]}
        return json.loads(source, object_pairs_hook=unique_json)
    except (yaml.YAMLError, json.JSONDecodeError, RecursionError, OverflowError) as error:
        raise Invalid("Invalid YAML or JSON. Check indentation, delimiters and quoting") from error


def validate(data):
    if not isinstance(data, dict):
        raise Invalid("Each article must be an object")
    allowed = LIMITS.keys() | STR_LISTS | ID_LISTS | {
        "schema_version", "indexable", "fixture", "pillar_id", "keyword_metrics", "production_cost", "claims",
    }
    errors = {key: "Unknown field" for key in data if key not in allowed}
    values = {}
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        errors["schema_version"] = "Expected schema_version: 1"
    values["schema_version"] = 1
    for field, size in LIMITS.items():
        value = data.get(field, "")
        if not isinstance(value, str) or len(value) > size or "\x00" in value or re.search(r"[\ud800-\udfff]", value):
            errors[field] = f"Use text of at most {size} characters"
        elif value.strip():
            values[field] = value.strip()
    for field in ("title", "excerpt", "markdown"):
        if not values.get(field):
            errors.setdefault(field, "Required")
    slug = values.get("slug") or slugify(values.get("title", ""))[:100].rstrip("-")
    if len(slug) > 100 or not SLUG.fullmatch(slug):
        errors["slug"] = "Use lowercase ASCII letters, numbers and single hyphens"
    values["slug"] = slug
    for field in STR_LISTS | ID_LISTS:
        if field not in data:
            continue
        items = data[field]
        if not isinstance(items, list) or len(items) > 50:
            errors[field] = "Use a list of up to 50 entries"
        elif field in STR_LISTS and any(not isinstance(item, str) or not item.strip() or len(item) > 2000
                                       or "\x00" in item or re.search(r"[\ud800-\udfff]", item) for item in items):
            errors[field] = "Use non-empty text entries of up to 2000 characters"
        elif field in ID_LISTS and any(type(item) is not int or not 1 <= item <= 2147483647 for item in items):
            errors[field] = "Use positive integer IDs"
        elif len(set(items)) != len(items):
            errors[field] = "Remove duplicate entries"
        else:
            values[field] = items
    for field in ("indexable", "fixture"):
        if field in data:
            if type(data[field]) is not bool:
                errors[field] = "Use true or false"
            else:
                values[field] = data[field]
    for field in ("canonical",):
        if values.get(field) and (not http_url(values[field]) or urlsplit(values[field]).fragment):
            errors[field] = "Use an absolute HTTP or HTTPS URL without a fragment"
    if values.get("review_date"):
        from datetime import date
        try:
            if date.fromisoformat(values["review_date"]).isoformat() != values["review_date"]:
                raise ValueError
        except ValueError:
            errors["review_date"] = "Use YYYY-MM-DD"
    for field in ("pillar_id", "production_cost"):
        if field in data:
            value = data[field]
            if type(value) not in (int, float) or not 0 <= value <= 2147483647 or (
                field == "pillar_id" and (type(value) is not int or not value)
            ):
                errors[field] = "Use a valid nonnegative number or positive article ID"
            else:
                values[field] = value
    if "keyword_metrics" in data:
        metrics = data["keyword_metrics"]
        if not isinstance(metrics, dict) or len(metrics) > 25 or any(
            not isinstance(key, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,60}", key)
            or type(value) not in (int, float) or not 0 <= value <= 2147483647
            for key, value in metrics.items()
        ):
            errors["keyword_metrics"] = "Use a mapping of metric names to nonnegative numbers"
        else:
            values["keyword_metrics"] = metrics
    if "claims" in data:
        claims = data["claims"]
        if not isinstance(claims, list) or len(claims) > 50 or any(
            not isinstance(claim, dict) or set(claim) != {"text", "reference", "relationship"}
            or not isinstance(claim["text"], str) or not 1 <= len(claim["text"]) <= 2000
            or "\x00" in claim["text"] or re.search(r"[\ud800-\udfff]", claim["text"])
            or type(claim["reference"]) is not int or claim["reference"] not in values.get("references", [])
            or claim["relationship"] not in ("supports", "conflicts") for claim in claims
        ):
            errors["claims"] = "Use text, an attached reference ID, and supports or conflicts for each claim"
        else:
            values["claims"] = claims
    for field, model in (("author", Person), ("reviewer", Person), ("primary_topic", Topic),
                         ("featured_image", Media), ("social_image", Media), ("pillar_id", Article)):
        if values.get(field) and not db.session.get(model, values[field]):
            errors[field] = "Record does not exist"
    for field, model in (("topics", Topic), ("references", Reference), ("related", Article)):
        if any(not db.session.get(model, key) for key in values.get(field, [])):
            errors[field] = "One or more records do not exist"
    if any(not http_url(url) for url in values.get("expert_sources", [])):
        errors["expert_sources"] = "Use absolute HTTP or HTTPS URLs"
    if values.get("featured_image") and not values.get("image_alt"):
        errors["image_alt"] = "Describe the featured image"
    if values.get("review_date") and not values.get("reviewer"):
        errors["reviewer"] = "Select the person who performed the review"
    if any(int(number) not in range(1, len(values.get("references", [])) + 1)
           for number in re.findall(r"\[@([0-9]{1,3})\]", values.get("markdown", ""))):
        errors["references"] = "Citation numbers must correspond to attached references"
    if errors:
        raise Invalid(errors)
    return values


def fingerprint(values):
    return hashlib.sha256(json.dumps(values, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def package(article):
    return {"schema_version": 1, **article.data, "slug": article.slug, "title": article.title,
            "excerpt": article.excerpt, "markdown": article.markdown, "ingestion_source": article.ingestion_source,
            **({"external_id": article.external_id} if article.external_id else {})}


def ingest(raw, *, source, article=None, allow_duplicate=False):
    values = validate(raw)
    slug = values["slug"]
    origin = values.get("ingestion_source", article.ingestion_source if article else source)
    external = values.get("external_id") or None
    if article and (article.id in values.get("related", []) or values.get("pillar_id") == article.id):
        raise Invalid("An article cannot link to itself as a related article or pillar")
    reserved = db.session.get(Slug, slug)
    if reserved and (article is None or reserved.article_id != article.id):
        raise Invalid({"slug": "Slug is already reserved"}, 409)
    if external:
        existing = db.session.scalar(select(Article).filter_by(ingestion_source=origin, external_id=external))
        if existing and (article is None or existing.id != article.id):
            raise Invalid({"external_id": "External ID is already in use for this source"}, 409)
    body_hash = fingerprint(" ".join(values["markdown"].casefold().split()))
    duplicate = db.session.scalar(select(Article.id).where(
        Article.body_hash == body_hash, Article.id != (article.id if article else 0)
    ).limit(1))
    if duplicate and not allow_duplicate and (article is None or article.body_hash != body_hash):
        raise Invalid({"markdown": f"Possible duplicate of article {duplicate}"}, 409)
    if article and package(article) == {**values, "ingestion_source": origin}:
        return article
    if article is None:
        article = Article(status="draft")
        db.session.add(article)
    else:
        db.session.add(Revision(article_id=article.id, snapshot=package(article)))
        article.status = "draft"
        article.checklist = []
    article.slug = slug
    article.title = values["title"]
    article.excerpt = values["excerpt"]
    article.markdown = values["markdown"]
    article.ingestion_source = origin
    article.external_id = external
    article.body_hash = body_hash
    article.data = {field: value for field, value in values.items() if field not in FIXED}
    article.author_slug = values.get("author")
    article.reviewer_slug = values.get("reviewer")
    article.primary_topic = values.get("primary_topic")
    article.pillar_id = values.get("pillar_id")
    article.topics = [db.session.get(Topic, key) for key in
                      dict.fromkeys(filter(None, [article.primary_topic, *values.get("topics", [])]))]
    article.updated_at = now()
    db.session.flush()
    if not reserved:
        db.session.add(Slug(slug=slug, article_id=article.id))
    return article


def publish(article):
    values = package(article)
    missing = [key for key in ("author", "seo_title", "seo_description", "original_contribution") if not values.get(key)]
    if missing:
        raise Invalid({"publication": "Complete " + ", ".join(missing)})
    if article.status != "ready" or set(article.checklist) != set(CHECKLIST):
        raise Invalid("Mark the article ready and complete every editorial check before publishing")
    if values.get("fixture"):
        raise Invalid("Development fixtures cannot be published")
    references = [db.session.get(Reference, key) for key in values.get("references", [])]
    if any(not reference.verified for reference in references):
        raise Invalid("Verify the references in the reference editor before publishing")
    public = {key: value for key, value in values.items() if key not in PRIVATE | {"schema_version"}}
    if references:
        public["bibliography"] = [
            {"title": reference.title, "doi": reference.doi, "pmid": reference.pmid, "data": reference.data}
            for reference in references
        ]
    published = now()
    if article.published_at is None:
        article.published_at = published
    if article.public != public:
        article.modified_at = published
    article.public = public
    article.status = "published"
    db.session.get(Slug, article.slug).was_public = True
