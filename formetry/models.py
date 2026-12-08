from datetime import datetime, timezone

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import MetaData

db = SQLAlchemy(metadata=MetaData(naming_convention={
    "ix": "ix_%(column_0_label)s", "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s", "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}))


def now():
    return datetime.now(timezone.utc)


class Admin(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)


class Person(db.Model):
    slug = db.Column(db.String(100), primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    bio = db.Column(db.Text, default="", nullable=False)
    credentials = db.Column(db.String(255), default="", nullable=False)


article_topic = db.Table(
    "article_topic",
    db.Column("article_id", db.Integer, db.ForeignKey("article.id"), primary_key=True),
    db.Column("topic_slug", db.String(100), db.ForeignKey("topic.slug"), primary_key=True),
)


class Topic(db.Model):
    slug = db.Column(db.String(100), primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=False)
    introduction = db.Column(db.Text, default="", nullable=False)
    seo_title = db.Column(db.String(180), default="", nullable=False)
    seo_description = db.Column(db.String(320), default="", nullable=False)
    parent_slug = db.Column(db.String(100), db.ForeignKey("topic.slug"))
    pillar_id = db.Column(db.Integer, db.ForeignKey("article.id", use_alter=True))
    published = db.Column(db.Boolean, default=False, nullable=False)
    indexable = db.Column(db.Boolean, default=True, nullable=False)


class Reference(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    doi = db.Column(db.String(255), unique=True)
    pmid = db.Column(db.String(20), unique=True)
    title = db.Column(db.String(400), nullable=False)
    data = db.Column(db.JSON, nullable=False)
    verified = db.Column(db.Boolean, default=False, nullable=False)


class Article(db.Model):
    __table_args__ = (
        db.UniqueConstraint("ingestion_source", "external_id", name="article_source_external"),
        db.CheckConstraint("status in ('draft','in-review','ready','published','archived')", name="article_status"),
    )
    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(100), unique=True, nullable=False)
    title = db.Column(db.String(180), nullable=False)
    excerpt = db.Column(db.String(500), nullable=False)
    markdown = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(16), default="draft", nullable=False, index=True)
    author_slug = db.Column(db.String(100), db.ForeignKey("person.slug"))
    reviewer_slug = db.Column(db.String(100), db.ForeignKey("person.slug"))
    primary_topic = db.Column(db.String(100), db.ForeignKey("topic.slug"))
    pillar_id = db.Column(db.Integer, db.ForeignKey("article.id"))
    topics = db.relationship(Topic, secondary=article_topic)
    data = db.Column(db.JSON, default=dict, nullable=False)
    checklist = db.Column(db.JSON, default=list, nullable=False)
    public = db.Column(db.JSON)
    ingestion_source = db.Column(db.String(80), nullable=False)
    external_id = db.Column(db.String(160))
    body_hash = db.Column(db.String(64), nullable=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), default=now, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=now, nullable=False)
    published_at = db.Column(db.DateTime(timezone=True))
    modified_at = db.Column(db.DateTime(timezone=True))
    version = db.Column(db.Integer, default=1, nullable=False)
    __mapper_args__ = {"version_id_col": version}


class Slug(db.Model):
    slug = db.Column(db.String(100), primary_key=True)
    article_id = db.Column(db.Integer, db.ForeignKey("article.id"), nullable=False)
    was_public = db.Column(db.Boolean, default=False, nullable=False)


class Revision(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    article_id = db.Column(db.Integer, db.ForeignKey("article.id"), nullable=False, index=True)
    snapshot = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=now, nullable=False)


class ApiKey(db.Model):
    digest = db.Column(db.String(64), primary_key=True)
    label = db.Column(db.String(80), nullable=False)
    scopes = db.Column(db.JSON, nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)


class Idempotency(db.Model):
    credential = db.Column(db.String(64), db.ForeignKey("api_key.digest"), primary_key=True)
    key = db.Column(db.String(128), primary_key=True)
    request_hash = db.Column(db.String(64), nullable=False)
    article_id = db.Column(db.Integer, db.ForeignKey("article.id"), nullable=False)


class Audit(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    actor = db.Column(db.String(100), nullable=False)
    action = db.Column(db.String(80), nullable=False)
    target = db.Column(db.String(160), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=now, nullable=False, index=True)


class RateWindow(db.Model):
    identity = db.Column(db.String(100), primary_key=True)
    window = db.Column(db.Integer, primary_key=True)
    count = db.Column(db.Integer, nullable=False)


class Media(db.Model):
    name = db.Column(db.String(69), primary_key=True)
    width = db.Column(db.Integer, nullable=False)
    height = db.Column(db.Integer, nullable=False)
    original_name = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=now, nullable=False)


class SearchMetric(db.Model):
    article_id = db.Column(db.Integer, db.ForeignKey("article.id"), primary_key=True)
    day = db.Column(db.Date, primary_key=True)
    clicks = db.Column(db.Integer, nullable=False)
    impressions = db.Column(db.Integer, nullable=False)
