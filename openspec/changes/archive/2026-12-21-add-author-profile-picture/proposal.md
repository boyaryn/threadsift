# Proposal

## Why

The archive keeps only the address of an author's profile picture. That address is signed and expires (opening it now gives "URL signature expired"), so what is stored is useless, and a database client cannot show a picture from it anyway. When reviewing in `review_queue`, the reviewer sees a username but no face, and the author's display name is only available by joining another table.

## What Changes

- Add a column to `authors` that holds the profile picture itself (image bytes), so a database client can display it in the value or image viewer while the reviewer works through the queue.
- Fill the picture only from what collection already receives: image responses the browser loads on its own while rendering a page, and image data embedded in the collected payloads. Collection issues no extra request for a picture, visits no author profile page and never fetches a picture's address on its own. If no picture was received for an author, the column stays empty.
- Keep the highest-resolution picture. Threads can offer more than one picture for an author. For example, a post page shows the poster in a smaller and a bigger size. When several are received, store the largest by dimensions. A stored picture is replaced when a later one is larger, and an empty value is replaced by any picture. A picture is never replaced by a smaller one or by nothing.
- **BREAKING**: remove `authors.profile_pic_url`. Its content is an expired signed address, so nothing of value is lost. The address is still read while collecting, only to tell which author a received picture belongs to, and is no longer stored.
- Change `review_queue` and `review_items` (the list of every item, reviewed or not) the same way, so the two stay consistent:
  - Add two columns: the author's display name and the author's profile picture.
  - **BREAKING**: reorder the columns of both views so the last ones are `root_text`, `parent_text`, `text`, `username`, display name, profile picture, `is_evidence`, `is_lead`, `author_type`. Anything reading the view's columns by position sees different data. Editing by column name is unaffected.
  - The new columns are read-only, like the other collected content in the views.
  - Where the remaining columns (for example `author_status`) sit before those last nine is left to the design.
- Provide a migration that adds the column and recreates the views in the new order. Existing authors get the picture only when they are collected again, since old pictures cannot be fetched.

### Out of scope

- Fetching pictures by any new request: no profile page visits, no separate image downloads, no changes to what the browser loads, and no blocking or resizing of images.
- Fetching pictures for authors already in the archive.
- Adding the picture or display name to `author_candidates` or `collection_yield`.
- Resizing, converting or compressing pictures, or recognising anything in them.
- Showing pictures outside a database client (no viewer, no CLI output).
- Making the picture or display name editable through a view.
- The stored media URLs in `posts.media`, which may expire in the same way. They are left as they are.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `post-archive`: the requirement "Store authors from collected items" gains the stored profile picture, the rule that it comes only from data collection already receives, and the highest-resolution replacement rule. The picture address is no longer stored.
- `trait-review`: the requirement "Review queue excludes decided authors" gains the author's display name and profile picture on each item, a new requirement gives the review queue its column order, and another gives the list of all items the same two columns in the same order.

## Impact

- Database: one new column on `authors`, the `profile_pic_url` column dropped (a downgrade re-adds it empty), and a new migration that recreates `review_items` and `review_queue` with their update triggers. This follows the existing procedure of dropping the views before the author type list changes, which the README describes. The README's view table and review section need updating.
- Collection: the response capture must also see image responses, which it currently ignores. Extraction and the archive's author upsert must carry the picture and apply the replacement rule, and the stored address is removed from the author record and its tests.
- Tests: archive tests for keep-largest and never-erase, extraction tests with picture responses, and view tests for column order and read-only columns. Fixtures need real-looking picture data. No test may contact Threads or need an installed Postgres server.
- Risks to settle in the design:
  - The browser's own image responses are mostly small thumbnails, so the "highest resolution" may be modest. Real payloads need checking for additional sizes.
  - Matching a received image to its author may be unreliable if the image's address differs from the address in the data.
  - Pictures add database size. The design should estimate it.
  - Comparing sizes needs the image's dimensions. Reading them from the image header avoids a new dependency.
  - The design must confirm that capturing images does not change how or when pages load, because a changed pattern could raise ban risk.
