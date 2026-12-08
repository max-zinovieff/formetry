import time

from flask import abort
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .models import Audit, RateWindow, db


def audit(actor, action, target):
    db.session.add(Audit(actor=actor, action=action, target=str(target)))


def throttle(identity, limit, seconds=60):
    window = int(time.time()) // seconds * seconds
    table = RateWindow.__table__
    db.session.execute(delete(table).where(table.c.window < int(time.time()) - 3600))
    insert = pg_insert if db.engine.dialect.name == "postgresql" else sqlite_insert
    statement = insert(table).values(identity=identity, window=window, count=1)
    count = db.session.execute(statement.on_conflict_do_update(
        index_elements=[table.c.identity, table.c.window],
        set_={"count": table.c.count + 1},
    ).returning(table.c.count)).scalar_one()
    db.session.commit()
    if count > limit:
        abort(429)
