# Design

## Context

See proposal.md for motivation and the specs for requirements. Current state that shapes the approach:

- `ResponseCapture` already listens to every response the page receives, but keeps only GraphQL replies and the page documents. It never reads image responses.
- `Expander._ingest` stores an item whenever it differs from what it last stored in this run, and extraction re-runs over all buffered payloads after every scroll. So an item can be stored again cheaply when something about it improves.
- The author upsert is a single SQL statement with `COALESCE` rules. It cannot compare image sizes.
- `review_queue` is `SELECT * FROM review_items`, so the column order of `review_items` decides the queue's order. A view cannot reorder or insert columns in place, so both views are dropped and recreated.
- Migrations after 0001 must never touch `author_type` (see migrations/README). The view triggers share one function, `review_view_update()`, which compares `to_jsonb(OLD)` and `to_jsonb(NEW)` to find read-only violations.

## Goals / Non-Goals

**Goals:**
- Get the picture from responses the browser already received, with no new request, no routing, no blocking and no script run in the page.
- Make a failed picture read harmless: the author is stored without a picture.

**Non-Goals:**
- Backfilling pictures for authors already stored.
- Any change to what the page loads, or to when it loads.

## Decisions

**1. Store the picture as `authors.profile_picture`, type `bytea`.**
A database client shows binary values in its value viewer, with an image preview in the common ones, so the reviewer sees the picture without extra steps. Per your answer the view exposes the same type.
- *Base64 text or a `data:` text value*: about a third larger, and clients show it as plain text unless a plugin renders it.
- *Large objects or files on disk*: not visible as a column value, so no easy viewing.

**2. Read the picture from the image responses the browser already has.**
The capture's existing response listener also notes each successful image response, keyed by host and path with the query string removed. It keeps only the response handle, not the body. The body is read later, only for a response whose key matches an author's picture address, through the browser's own record of that response, which sends nothing to Threads. A body that cannot be read is skipped. The handles are cleared in `begin_url`, like the payload buffer, and capped in number.
- *Why match on host and path without the query:* the query holds the signature and the size variant. Two real addresses of one author's picture, 150 px and 320 px, share host and path and differ only in the query (`stp=dst-jpg_s150x150_tt6` against `s320x320_tt6`, plus signature fields). Different sizes of the same picture then reach the same author, and the size is measured from the image itself (decision 4), not read from the query.
- *Why read lazily:* the JSON that names the picture and the image response arrive in either order, and most image responses are post media that must not be read.
- *Fetching the address with the browser's request API or a plain HTTP client*: a new request, which the proposal rules out.
- *Drawing the page's image element onto a canvas, or a screenshot*: runs script in the page and reads the page, a detection surface the project avoids, and gives re-encoded or cropped pixels.

**3. Author addresses come from the author data already extracted.**
The extractor stops carrying one stored address. `CollectedAuthor` gets `picture_addresses` (every profile picture address in the author's data, in memory only, never stored) and `profile_picture` (bytes plus measured width and height, or none). It reads `profile_pic_url` and, when present, the larger variants Threads offers (see Risks). The expander looks up pictures at each ingest and again once before it finishes a URL, so an image that arrives after the item that names it is still attached. The changed author makes the item differ from the stored copy, so it is stored again and the author's picture is improved.

**4. Compare sizes by decoding the image header.**
A small module reads width and height from the first bytes of JPEG, PNG, WebP and GIF, without a new dependency, and the larger pixel count wins; a tie keeps the stored one. A picture of unknown format has no size.
- *Pillow*: a dependency to install and update for four header parsers.
- *Compare by byte length*: depends on compression, not resolution.
- *Extra width/height columns*: more columns in a table the reviewer reads, and a second copy of facts the bytes already hold.

**5. Decide replacement in the author upsert, in the same transaction.**
When an incoming author has a picture, the repository first locks and reads the stored picture and sizes both. It then writes only if the stored one is empty, or the incoming size is known and larger. Authors without a picture take the existing path with no extra read. A picture over 2 MB is ignored, since a profile picture is far smaller and a large match would be post media.

**6. One new migration, `0003`, recreates the views.** `review_items` carries the two new columns itself, and `review_queue` gets them by selecting from it, so the two views always agree.
- Upgrade: drop `review_queue` and `review_items`, add `profile_picture`, drop `profile_pic_url`, recreate `review_items` with the new order, then `review_queue` and both update triggers. `review_view_update()` is left alone: both new columns are read-only already, because any change to them fails its read-only check.
- Downgrade: drop the two views, drop `profile_picture`, add `profile_pic_url` back (empty), recreate the old views. The old view definitions are copied into the migration, because migration files cannot import each other.
- Column order of `review_items` and `review_queue`: `post_id`, `root_id`, `parent_id`, `depth`, `published_at`, `url`, `like_count`, `reply_count`, `author_id`, `trait`, `reviewer_kind`, `reviewer_name`, `reviewed_at`, `author_status`, then the required last nine: `root_text`, `parent_text`, `text`, `username`, `display_name`, `profile_picture`, `is_evidence`, `is_lead`, `author_type`. `author_status` is not in your list, so it sits just before them with the other author-level and review context.
- The migration does not touch `author_type`, so the migrations/README rule holds. `author_candidates` and `collection_yield` do not use the dropped column and stay.

## Risks / Trade-offs

- **The larger picture may not be loaded by the browser, or may not be named in the author's data** → Two real addresses show that the 150 px and 320 px variants share host and path, so a larger image response matches the author even if the data names only the smaller address. What is still unverified is that the browser actually receives the larger response while collecting, because the fixtures are sanitized and hold one address per user. The first task saves one real capture and checks which image responses arrive. If the larger one never arrives, the stored picture is the smaller one, which the specs allow.
- **Only small pictures may ever load** → The result is a small stored picture, never a wrong one. The sizes rule keeps the largest that does arrive. Observed in a real capture: 89 authors' pictures all arrived as the 150 × 150 variant and none as 320 × 320, so stored pictures are 150 × 150 in practice.
- **A body can be gone by the time it is read** (the browser drops old responses) → The picture stays empty and a later page or scroll may supply it. Reading happens at every ingest, soon after the response.
- **Wrong author** → Matching is by picture address from the author's own data, not by position on the page.
- **Size**: a profile picture is roughly 5–30 KB, so 10,000 authors is about 50–300 MB, uncompressed (JPEG does not compress further). Acceptable on the operator's machine.
- **Heavier queue rows** → Every row carries its picture, so `SELECT *` on the queue moves a few tens of KB per row. Clients fetch a page at a time, so this is usable; selecting named columns avoids it.
- **Slower view edits** → `review_view_update()` converts both rows to JSON, so each edit now converts the picture twice. It is a few tens of KB per edit and not worth changing the function for.
- **Dropping `profile_pic_url` is irreversible for data** → Its values are expired and useless. The downgrade restores the empty column.
- **Breaking for readers by position** → Anyone using `review_queue` columns by position must update. Editing and selecting by name is unaffected. The README names the new order.

## Migration Plan

1. `threadsift db-upgrade` runs 0003, which takes no operator action. Authors collected from then on get pictures; earlier authors get one the next time they are collected.
2. Rollback: `alembic downgrade 0002`. Stored pictures are dropped with the column and the old, empty address column returns.
3. The README's procedure for removing an author type value (downgrade to 0001, recreate the type, upgrade) still works, because 0003 is downgraded first and runs again on the way back up.
