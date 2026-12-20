# Tasks

## 1. Image size reading

- [x] 1.1 Add a module that reads width and height from the first bytes of JPEG, PNG, WebP (lossy, lossless, extended) and GIF images, returning nothing for any other or damaged data, with no new dependency. Verify with unit tests on small generated images of each format, truncated data, random bytes and an empty input.
- [x] 1.2 Add a helper that decides whether a new picture replaces a stored one: replace if nothing is stored, or if the new size is known and its pixel count is larger; never on a tie, a smaller size or an unknown size; an unknown stored size counts as zero. Verify with unit tests covering every case in the "Keep the highest-resolution profile picture" scenarios.

## 2. Author data and extraction

- [x] 2.1 In `domain.py`, replace `CollectedAuthor.profile_pic_url` with `picture_addresses` (tuple of strings, never stored) and `profile_picture` (image bytes with measured width and height, or none). Verify `tests/test_domain.py` passes with the new fields and that an author without them still builds.
- [x] 2.2 In `collection/extract.py`, fill `picture_addresses` from the author's `profile_pic_url` and from any larger variants present in the author's data, skipping empty or missing ones. Update the assertion in `tests/test_extract.py` that read `profile_pic_url`, and add a test for an author carrying two addresses and one for an author with none. Verify `tests/test_extract.py` passes.

## 3. Database: migration and views

- [x] 3.1 Add `migrations/versions/0003_author_profile_picture.py`: drop `review_queue` and `review_items`, add `authors.profile_picture` (binary), drop `authors.profile_pic_url`, recreate `review_items` with the column order from the design (last nine: `root_text`, `parent_text`, `text`, `username`, `display_name`, `profile_picture`, `is_evidence`, `is_lead`, `author_type`), then `review_queue` and both update triggers. Downgrade drops the views, drops `profile_picture`, restores an empty `profile_pic_url` and recreates the 0002 views. Leave `author_type` and `review_view_update()` untouched. Verify `uv run threadsift db-upgrade` and then `uv run alembic downgrade 0002` followed by `db-upgrade` both succeed on a test database.
- [x] 3.2 Update `tests/test_schema.py` (author columns), `tests/test_cli_db_upgrade.py` (migration file list) and `tests/test_readme_recipes.py` if the new head changes what it expects. Verify those tests pass.
- [x] 3.3 Add view tests in `tests/test_review_views.py`: the last nine columns of `review_queue` and of `review_items` are in the required order; an author with a picture and display name shows both in each view, including a reviewed item in `review_items`; an author with neither still appears with empty values; editing `display_name` or `profile_picture` through either view is rejected and leaves the author unchanged; setting `is_evidence` by column name still stores the review. Verify the file passes.
- [x] 3.4 Update the README's review section: the column list and order of `review_queue` and `review_items`, the new display name and picture columns (read-only), a note on viewing the picture in a database client, and that the picture is filled only by later collections. Verify `tests/test_readme_recipes.py` and `tests/test_readme_running.py` still pass and the documented SQL runs.

## 4. Archive: store and keep the best picture

- [x] 4.1 In `archive/repository.py`, remove `profile_pic_url` from the author upsert. When an incoming author has a picture, lock and read the stored picture in the same transaction, apply the helper from 1.2, and write only when it says to; ignore pictures over 2 MB; authors without a picture take the existing path. Verify with tests in `tests/test_archive.py`: first picture stored, larger replaces smaller, smaller and equal-size do not replace, a collection without a picture leaves it, an unknown-size picture fills an empty value but never replaces, and no picture address is stored. Update `SUN` and the old `profile_pic_url` test there.
- [x] 4.2 Verify that collection still never writes review data and never deletes authors with pictures: the existing archive "never delete" and "never touch review data" tests pass unchanged.

## 5. Capture: noting image responses

- [x] 5.1 In `collection/capture.py`, note each successful image response by its host and path (query removed), keeping only the response handle, cleared in `begin_url` and capped in number (oldest dropped first). Add a lookup that, for a list of picture addresses, finds the matching responses, reads each body once, measures it, remembers a result or a failure so nothing is read twice, and returns the largest picture or none. Add image-response support to the fakes in `tests/fakes.py`. Verify with tests in `tests/test_capture.py`: a match by path with a different query, a non-matching image is never read, a body that raises is skipped without error, the cap, clearing between URLs, and two sizes returning the larger.
- [x] 5.2 When `save_dir` is set, also write `images.json` for the URL listing, per image response, its path without query, the size variant from the query's `stp` value if present, and the status, so a real run can be checked without saving image bodies or signatures. Verify with a test that the file contains no query string other than the size variant.
- [x] 5.3 Verify the listener never changes what the page does: add a test that registering the capture on the fake page makes no route, request or evaluate calls (the fake page already rejects them), and that reading a body uses only the response object.

## 6. Expander: attach pictures to authors

- [x] 6.1 In `collection/expansion.py`, attach the best picture to each item's author at every ingest, and run one more attach over all collected items before a URL's collection finishes, so an image that arrives after the post that names it is still stored. An item whose author gained or improved a picture is stored again. Verify with tests in `tests/test_expansion.py`: image before data, image after data, a larger image on a later scroll improving the stored picture, no picture available, and the same author on many items.
- [x] 6.2 Add an end-to-end check in `tests/test_e2e.py` that a fake collection with picture responses leaves `authors.profile_picture` filled, shows it in `review_queue`, and makes no request other than what the fake page already loads. Verify the file passes.

## 7. Integration and real-world check

- [x] 7.1 Run the whole test suite (`uv run pytest`) and the linter used by the project; verify everything passes, no test contacts Threads and none needs an installed database server beyond what the suite already uses.
- [x] 7.2 On the collecting machine, run `uv run threadsift run --capture .capture` for one URL and open `.capture/<shortcode>/images.json`. Verify that image responses for both the smaller (`s150x150`) and larger (`s320x320`) variants of the post author's picture appear, and note which of the two arrives. If the larger one never does, record that in the README as an expected limit.
- [x] 7.3 After a real collection, verify `SELECT username, length(profile_picture) FROM authors ORDER BY 2 DESC NULLS LAST LIMIT 10` shows pictures, open one `review_queue` row in a database client and confirm the picture displays, and confirm no new request type appeared in the run's log.

## Workflow follow-up

- Archive the change after implementation and the real-world check are done, so the main specs for `post-archive` and `trait-review` are updated.
