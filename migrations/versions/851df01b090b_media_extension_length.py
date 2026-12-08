"""Allow a SHA-256 digest and the full WebP file suffix."""

from alembic import op
import sqlalchemy as sa

revision = "851df01b090b"
down_revision = "dccd761072c6"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("media") as batch:
        batch.alter_column("name", existing_type=sa.String(68), type_=sa.String(69))


def downgrade():
    with op.batch_alter_table("media") as batch:
        batch.alter_column("name", existing_type=sa.String(69), type_=sa.String(68))
