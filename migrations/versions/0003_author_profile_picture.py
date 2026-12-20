"""Author profile picture as an image, shown in the review views.

Adds authors.profile_picture (the image itself, as binary) and drops
authors.profile_pic_url (a signed address that expires, so it was useless once
stored). review_items and review_queue are recreated, because a view cannot get new
columns in the middle or be reordered in place: they now end with root_text,
parent_text, text, username, display_name, profile_picture, is_evidence, is_lead and
author_type. review_view_update() is kept as it is: any change to the new columns
already fails its read-only check.

This migration never touches the author_type type (see migrations/README).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-20
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

# Shared by both directions; only the author columns and their order differ.
_FROM = """
    FROM posts p
    JOIN authors a ON a.id = p.author_id
    LEFT JOIN posts root ON root.id = p.root_id
    LEFT JOIN posts parent ON parent.id = p.parent_id
    LEFT JOIN traits t ON t.is_active
    LEFT JOIN post_reviews r ON r.post_id = p.id AND r.trait_id = t.id
    LEFT JOIN author_trait_status s ON s.author_id = a.id AND s.trait_id = t.id"""

REVIEW_ITEMS = (
    """CREATE VIEW review_items AS
    SELECT p.id AS post_id,
           p.root_id,
           p.parent_id,
           p.depth,
           p.published_at,
           p.url,
           p.like_count,
           p.reply_count,
           a.id AS author_id,
           t.name AS trait,
           r.reviewer_kind,
           r.reviewer_name,
           r.reviewed_at,
           COALESCE(s.status, 'unknown'::trait_status) AS author_status,
           root.latest_text AS root_text,
           parent.latest_text AS parent_text,
           p.latest_text AS text,
           a.username,
           a.display_name,
           a.profile_picture,
           r.is_evidence,
           r.is_lead,
           a.type AS author_type"""
    + _FROM
)

# The views as 0002 made them, for the downgrade.
REVIEW_ITEMS_0002 = (
    """CREATE VIEW review_items AS
    SELECT p.id AS post_id,
           p.root_id,
           p.parent_id,
           p.depth,
           p.published_at,
           p.url,
           p.latest_text AS text,
           p.like_count,
           p.reply_count,
           a.id AS author_id,
           a.username,
           root.latest_text AS root_text,
           parent.latest_text AS parent_text,
           t.name AS trait,
           r.reviewer_kind,
           r.reviewer_name,
           r.reviewed_at,
           r.is_evidence,
           r.is_lead,
           COALESCE(s.status, 'unknown'::trait_status) AS author_status,
           a.type AS author_type"""
    + _FROM
)

REVIEW_ITEMS_TRIGGER = """CREATE TRIGGER review_items_update INSTEAD OF UPDATE ON review_items
    FOR EACH ROW EXECUTE FUNCTION review_view_update()"""

# Unreviewed items of authors who are neither a match nor given a type.
REVIEW_QUEUE = """CREATE VIEW review_queue AS
    SELECT * FROM review_items
    WHERE is_evidence IS NULL
      AND author_status <> 'match'
      AND author_type IS NULL
    ORDER BY root_id, depth, published_at, post_id"""

REVIEW_QUEUE_TRIGGER = """CREATE TRIGGER review_queue_update INSTEAD OF UPDATE ON review_queue
    FOR EACH ROW EXECUTE FUNCTION review_view_update()"""


def upgrade() -> None:
    op.execute("DROP VIEW review_queue")
    op.execute("DROP VIEW review_items")
    op.execute("ALTER TABLE authors ADD COLUMN profile_picture bytea")
    op.execute("ALTER TABLE authors DROP COLUMN profile_pic_url")
    op.execute(REVIEW_ITEMS)
    op.execute(REVIEW_ITEMS_TRIGGER)
    op.execute(REVIEW_QUEUE)
    op.execute(REVIEW_QUEUE_TRIGGER)


def downgrade() -> None:
    op.execute("DROP VIEW review_queue")
    op.execute("DROP VIEW review_items")
    op.execute("ALTER TABLE authors DROP COLUMN profile_picture")
    op.execute("ALTER TABLE authors ADD COLUMN profile_pic_url text")
    op.execute(REVIEW_ITEMS_0002)
    op.execute(REVIEW_ITEMS_TRIGGER)
    op.execute(REVIEW_QUEUE)
    op.execute(REVIEW_QUEUE_TRIGGER)
