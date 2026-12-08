import hashlib
import io
import re
from pathlib import Path

from flask import current_app
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.utils import secure_filename

from .ingestion import Invalid, http_url
from .models import Media, Reference, db

REFERENCE_FIELDS = ("title", "doi", "pmid", "authors", "journal", "year", "url", "study_type")


def save_reference(values, record=None):
    if not isinstance(values, dict) or set(values) - set(REFERENCE_FIELDS):
        raise Invalid("Use the documented reference fields")
    clean = {}
    for key in REFERENCE_FIELDS:
        value = values.get(key, "")
        if key == "year" and type(value) is int:
            value = str(value)
        if not isinstance(value, str) or len(value) > (400 if key == "title" else 255) or "\x00" in value or re.search(r"[\ud800-\udfff]", value):
            raise Invalid({key: "Enter valid reference text"})
        clean[key] = value.strip()
    for key in ("title", "authors", "journal", "year", "study_type"):
        if not clean[key]:
            raise Invalid({key: "Required"})
    doi = clean["doi"].lower().removeprefix("https://doi.org/") or None
    pmid = clean["pmid"] or None
    if doi and not re.fullmatch(r"10\.\d{4,9}/\S+", doi):
        raise Invalid({"doi": "Use a DOI such as 10.xxxx/identifier"})
    if pmid and not re.fullmatch(r"[1-9][0-9]{0,11}", pmid):
        raise Invalid({"pmid": "Use the positive PubMed numeric identifier"})
    if not re.fullmatch(r"(?:18|19|20)\d{2}", clean["year"]):
        raise Invalid({"year": "Use a four-digit publication year"})
    if clean["url"] and not http_url(clean["url"]):
        raise Invalid({"url": "Use an absolute HTTP or HTTPS URL"})
    if not (doi or pmid or clean["url"]):
        raise Invalid("Supply a DOI, PMID or source URL")
    for key, value in (("doi", doi), ("pmid", pmid)):
        match = db.session.scalar(db.select(Reference).filter_by(**{key: value})) if value else None
        if match and (not record or match.id != record.id):
            raise Invalid({key: f"Already stored as reference {match.id}"}, 409)
    if clean["url"]:
        match = db.session.scalar(db.select(Reference).where(
            Reference.data["url"].as_string() == clean["url"],
            Reference.id != (record.id if record else 0),
        ).limit(1))
        if match:
            raise Invalid({"url": f"Already stored as reference {match.id}"}, 409)
    if record is None:
        record = Reference(verified=False)
        db.session.add(record)
    updated = {key: value for key, value in clean.items() if key not in {"doi", "pmid", "title"}}
    if (record.title, record.doi, record.pmid, record.data) != (clean["title"], doi, pmid, updated):
        record.verified = False
    record.title, record.doi, record.pmid, record.data = clean["title"], doi, pmid, updated
    db.session.flush()
    return record


def reference_dict(record):
    return {"id": record.id, "title": record.title, "doi": record.doi, "pmid": record.pmid,
            **record.data, "verified": record.verified}


def save_media(upload):
    if not upload or not upload.filename:
        raise Invalid({"file": "Choose a PNG, JPEG or WebP image"})
    data = upload.stream.read(8 * 1024 * 1024 + 1)
    if len(data) > 8 * 1024 * 1024:
        raise Invalid({"file": "The original image may be at most 8 MB"}, 413)
    try:
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as image:
            if image.width * image.height > 24_000_000 or getattr(image, "is_animated", False):
                raise Invalid({"file": "Use a still image up to 24 megapixels"})
            normalized = ImageOps.exif_transpose(image)
            normalized = normalized.convert("RGBA" if "A" in normalized.getbands() or "transparency" in image.info else "RGB")
            normalized.thumbnail((2000, 2000))
            buffer = io.BytesIO()
            normalized.save(buffer, "WEBP", quality=86, method=4)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise Invalid({"file": "Image could not be decoded"}) from error
    payload = buffer.getvalue()
    name = hashlib.sha256(payload).hexdigest() + ".webp"
    destination = Path(current_app.config["MEDIA_ROOT"]) / name
    # Publish a complete file atomically. Duplicate uploads have identical bytes.
    from tempfile import NamedTemporaryFile
    with NamedTemporaryFile(dir=destination.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(payload)
            output.flush()
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
    record = db.session.get(Media, name)
    if not record:
        record = Media(name=name, width=normalized.width, height=normalized.height,
                       original_name=secure_filename(upload.filename)[:255])
        db.session.add(record)
        db.session.flush()
    return record
