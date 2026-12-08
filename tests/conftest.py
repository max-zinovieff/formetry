import hashlib
import os

import pytest
from sqlalchemy import create_engine, text
from werkzeug.security import generate_password_hash

from formetry import create_app
from formetry.models import Admin, ApiKey, Person, Topic, db

TOKEN = "a" * 43
PASSWORD = "local-editor-test-password"


@pytest.fixture
def app(tmp_path):
    postgres = os.getenv("FORMETRY_TEST_DATABASE_URL")
    config = dict(TESTING=True, SECRET_KEY="test-key-only", MEDIA_ROOT=str(tmp_path / "media"),
                  SITE_URL="https://formetry.example", SITE_INDEXABLE=True,
                  TRUSTED_HOSTS=["localhost"], SESSION_COOKIE_SECURE=False)
    if postgres:
        schema = "test_" + tmp_path.name.replace("-", "_").lower()
        assert schema.replace("_", "").isalnum()
        engine = create_engine(postgres)
        with engine.begin() as conn:
            conn.execute(text(f'CREATE SCHEMA "{schema}"'))
        config.update(SQLALCHEMY_DATABASE_URI=postgres,
                      SQLALCHEMY_ENGINE_OPTIONS={"connect_args": {"options": f"-csearch_path={schema}"}})
    else:
        config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app = create_app(config)
    try:
        with app.app_context():
            db.create_all()
            db.session.add_all([
                Admin(username="editor", password_hash=generate_password_hash(PASSWORD)),
                ApiKey(digest=hashlib.sha256(TOKEN.encode()).hexdigest(), label="test",
                       scopes=["read", "draft", "media", "references"]),
                Person(slug="test-author", name="Test-only author", bio="Isolated test record."),
                Topic(slug="training", title="Training", description="Training guide archive",
                      introduction="An isolated topic fixture for testing archive behavior.", published=True),
            ])
            db.session.commit()
        yield app
    finally:
        if postgres:
            with engine.begin() as conn:
                conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            engine.dispose()
