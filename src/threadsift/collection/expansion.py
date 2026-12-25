"""Collecting a post and its reply tree, within the action budget and the tree caps.

Threads shows a post's replies as chains and pages them. A page therefore carries
only part of the tree, and a reply whose own replies are not all in view is opened
on its own page (a paced, counted navigation, never a click on a "Reply" control),
unless a chain already showed that its one reply is not shown to this account.
Pages are opened breadth first, so running out of budget loses the deepest and
latest replies rather than whole top-level branches.

A refresh of a top-level post that was collected in full before does less. The
post's reply count covers its whole thread, so if it has not grown since the last
collection nothing else is opened, and if it has grown the expansion stops as soon
as that many new replies have been found, looking first where a reply count changed.
"""
import random
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from threadsift.collection.browser import PageDriver
from threadsift.collection.budget import BudgetExhausted
from threadsift.collection.capture import Payload, ResponseCapture
from threadsift.collection.extract import Extraction, ExtractionError, extract, post_ids
from threadsift.collection.monitor import Monitor
from threadsift.config import LimitsConfig
from threadsift.domain import (
    CollectedAuthor,
    CollectedItem,
    ProfilePicture,
    StoreOutcome,
    StoreSummary,
    ThreadBaseline,
)
from threadsift.images import pixel_count

# A scroll that brings nothing new this many times in a row ends paging a post's replies.
MAX_EMPTY_SCROLLS = 3


class NotFound(Exception):
    pass


@dataclass
class ExpansionResult:
    state: str  # "done", "partial" or "failed"
    reason: str | None
    post_id: str | None
    summary: StoreSummary = field(default_factory=StoreSummary)
    pages_opened: int = 0


class Expander:
    def __init__(
        self,
        driver: PageDriver,
        capture: ResponseCapture,
        store: Callable[[CollectedItem], StoreOutcome],
        limits: LimitsConfig,
        monitor: Monitor | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self._driver = driver
        self._capture = capture
        self._store = store
        self._limits = limits
        self._monitor = monitor
        self._rng = rng or random.Random()
        self._summary = StoreSummary()
        self.scroll_log: list[dict] = []

    @property
    def summary(self) -> StoreSummary:
        """What the current (or last) collect() has stored so far, even if it was cut short."""
        return self._summary

    def collect(self, url: str, code: str, baseline: ThreadBaseline | None = None) -> ExpansionResult:
        """Collect one queued URL. Blocking and early-warning stops propagate;
        everything collected before them has already been stored. With a baseline
        (the URL was collected in full before) only what can be new is opened."""
        self._baseline = baseline
        self._growth: int | None = None  # new replies to find; None collects in full
        self._items: dict[str, CollectedItem] = {}
        self._stored: dict[str, CollectedItem] = {}
        self._pictures: dict[str, ProfilePicture] = {}  # best picture received per author this URL
        self._pictured: set[str] = set()  # authors whose current best picture has been stored
        self._visited: set[str] = set()
        self._withheld: set[str] = set()  # posts whose one reply Threads does not show this account
        self._more: dict[str, bool] = {}
        self._summary = StoreSummary()
        self._depth_cut = False
        self._stop: str | None = None
        self._start_id: str | None = None
        self._on: str | None = None  # id of the post whose own page the browser is showing
        self._pages = 0
        self.scroll_log = []
        self._capture.begin_url(code)
        try:
            result = self._collect(url, code)
            self._store_late_pictures()
            return result
        finally:
            self._capture.end_url()

    # --- the three phases ----------------------------------------------------

    def _collect(self, url: str, code: str) -> ExpansionResult:
        try:
            payloads: list[Payload] = []
            start = self._open(url, code, payloads)
        except NotFound:
            return ExpansionResult("failed", "not found", None, self._summary, self._pages)
        except ExtractionError as error:
            return ExpansionResult("failed", str(error), None, self._summary, self._pages)
        self._start_id = start.target.id
        self._visited.add(start.target.id)
        self._growth = self._growth_since_baseline(start.target)
        if self._growth is not None and self._growth <= 0:
            return ExpansionResult("done", None, start.target.id, self._summary, self._pages)
        try:
            if self._growth is not None:
                self._refresh(start.target, code, payloads)
                return self._finish(start.target.id)
            self._page_through(start.target, code, payloads)
            while (page := self._next_page()) is not None:
                if self._replies_collected() >= self._limits.max_replies:
                    self._stop = f"cap: {self._limits.max_replies} replies"
                    break
                self._visit(page)
        except BudgetExhausted:
            self._stop = "cap: action budget"
        except ExtractionError as error:
            self._stop = str(error)
        return self._finish(start.target.id)

    def _open(self, url: str, code: str, payloads: list[Payload]) -> Extraction:
        """Navigate to a post's page and ingest what it carries."""
        self._on = None
        navigation = self._driver.goto(url)
        self._pages += 1
        self._capture.raise_pending()
        if navigation.status == 404:
            raise NotFound(url)
        payloads.extend(self._capture.drain())
        extraction = extract(payloads, code)
        if self._start_id is None:
            self._start_id = extraction.target.id
        self._ingest(extraction)
        self._on = extraction.target.id
        return extraction

    def _visit(self, item: CollectedItem) -> None:
        """Open a reply's own page to reach the replies not yet in view."""
        payloads: list[Payload] = []
        known = len(self._items)
        try:
            extraction = self._open(item.url, item.code, payloads)
        except NotFound:
            self._visited.add(item.id)  # deleted since we saw it
            self._reveal(0, {"kind": "reply page", "post": item.code, "not_found": True})
            return
        self._visited.add(item.id)
        gained = len(self._items) - known
        self._reveal(gained, None if gained else self._reveal_note("reply page", item, payloads))
        self._page_through(extraction.target, item.code, payloads, until=self._enough)

    def _growth_since_baseline(self, post: CollectedItem) -> int | None:
        """How many replies the thread has gained since the baseline, or None when the
        page cannot be compared with it."""
        baseline = self._baseline
        if baseline is None or baseline.post_id != post.id or post.reply_count is None:
            return None
        return post.reply_count - baseline.reply_count

    def _refresh(self, start: CollectedItem, code: str, payloads: list[Payload]) -> None:
        """Look for the replies that are new, changed branches first, and stop when
        as many have been found as the thread's count grew."""
        scrolling = True
        while not self._enough():
            if self._replies_collected() >= self._limits.max_replies:
                self._stop = f"cap: {self._limits.max_replies} replies"
                return
            page = self._next_page()
            if page is not None and self._changed(page):
                self._visit(page)
            elif scrolling and self._more.get(start.id):
                if not self._show(start, code, payloads):
                    return
                self._page_through(start, code, payloads, until=self._found_something_to_open)
                if self._more.get(start.id) and not self._found_something_to_open():
                    scrolling = False  # it gave up (replies stopped loading, or the reply cap)
            elif page is not None:
                self._visit(page)
            else:
                return

    def _show(self, post: CollectedItem, code: str, payloads: list[Payload]) -> bool:
        """Make the browser show the post's own page, which is where its replies are paged
        by scrolling. After a branch was opened it shows that branch's page instead, where
        scrolling loads nothing of the post's replies. Opening the post's page again is one
        counted, paced navigation. False if the post is gone."""
        if self._on == post.id:
            return True
        try:
            self._open(post.url, code, payloads)
        except NotFound:
            self._stop = "not found"
            return False
        return True

    def _changed(self, item: CollectedItem) -> bool:
        """The item is new, or its reply count differs from the one stored before."""
        if self._growth is None or self._baseline is None:
            return False
        known = self._baseline.known
        return item.id not in known or known[item.id] != item.reply_count

    def _new_replies(self) -> int:
        known = self._baseline.known if self._baseline else {}
        return sum(1 for item_id in self._descendants() if item_id not in known)

    def _enough(self) -> bool:
        return self._growth is not None and self._new_replies() >= self._growth

    def _found_something_to_open(self) -> bool:
        if self._enough():
            return True
        page = self._next_page()
        return page is not None and self._changed(page)

    def _page_through(self, owner: CollectedItem, code: str, payloads: list[Payload],
                      until: Callable[[], bool] | None = None) -> None:
        """Scroll to load further pages of a post's direct replies, until `until` holds.

        Threads loads the next batch before the end of the page is reached (how far
        ahead is not known), and many scrolls load nothing, so a scroll that loads
        nothing is only a miss once the page is at its bottom; before that,
        scrolling just continues (each gesture still costs an action).
        """
        empty = 0
        since_batch = 0
        while self._more.get(owner.id):
            if until is not None and until():
                return
            if self._replies_collected() >= self._limits.max_replies:
                self._stop = f"cap: {self._limits.max_replies} replies"
                return
            known = len(self._items)
            before = self._driver.remaining_px()
            self._driver.scroll_screen()
            self._capture.raise_pending()
            arrived = self._capture.drain()
            payloads.extend(arrived)
            self._ingest(extract(payloads, code))
            gained = len(self._items) - known
            # A page that was opened again serves the replies already collected first: the
            # app is working, it just has nothing new for this scroll yet.
            serving_known = not gained and bool(post_ids(arrived) & self._items.keys())
            since_batch += 1
            after = self._driver.remaining_px()
            # What the live check needs: scrolls per batch, and how far from the end of
            # the page a batch arrives.
            self.scroll_log.append({
                "post": code, "scroll_in_batch": since_batch, "new_items": gained,
                "px_to_end_before": before, "px_to_end_after": after,
            })
            if gained:
                empty = 0
                since_batch = 0
                self._reveal(gained)
            elif serving_known:
                empty = 0
            elif self._driver.at_bottom():
                empty += 1
                note = self._reveal_note("scroll", owner, arrived)
                note["px_to_end"] = after
                self._reveal(0, note)
                if empty >= MAX_EMPTY_SCROLLS:
                    self._stop = "cap: replies stopped loading"
                    return

    # --- bookkeeping -----------------------------------------------------------

    def _reveal(self, new_items: int, note: dict | None = None) -> None:
        if self._monitor is not None:
            self._monitor.record_reveal(new_items, more_expected=True, note=note)

    def _reveal_note(self, kind: str, owner: CollectedItem, arrived: list[Payload]) -> dict:
        """What an empty reveal was, for the early warning's details: which post, how many
        data responses came back (none means the app asked for nothing), and how its
        reply count compares with the replies in view. Public codes and counts only."""
        current = self._items.get(owner.id, owner)
        return {
            "kind": kind,
            "post": owner.code,
            "responses": sum(1 for p in arrived if p.kind == "graphql"),
            "reply_count": current.reply_count,
            "replies_seen": self._children_count().get(owner.id, 0),
            "more_expected": bool(self._more.get(owner.id)),
        }

    def _ingest(self, extraction: Extraction) -> None:
        for item in extraction.items:
            if (
                item.depth is not None
                and item.depth > self._limits.max_depth
                and item.id != self._start_id
            ):
                self._depth_cut = True
                continue
            self._items[item.id] = item
            with_picture = self._with_picture(item)
            if self._stored.get(item.id) != item:
                self._summary.add(self._store(with_picture))
                self._stored[item.id] = item
                self._mark_pictured(item.author)
            elif self._needs_picture_stored(item.author):
                # Only the author's picture is new: store it once, through this item. The
                # item itself is unchanged, so it is not counted again.
                self._store(with_picture)
                self._mark_pictured(item.author)
        self._more.update(extraction.more_replies)
        self._withheld.update(extraction.withheld)

    # --- profile pictures ------------------------------------------------------

    def _best_picture(self, author: CollectedAuthor) -> ProfilePicture | None:
        """The largest picture received so far for the author this URL, or None."""
        known = self._pictures.get(author.id)
        found = self._capture.picture_for(author.picture_addresses) if author.picture_addresses else None
        if found is not None and (known is None or pixel_count(found.size) > pixel_count(known.size)):
            self._pictures[author.id] = known = found
            self._pictured.discard(author.id)
        return known

    def _with_picture(self, item: CollectedItem) -> CollectedItem:
        picture = self._best_picture(item.author)
        if picture is None:
            return item
        return replace(item, author=replace(item.author, profile_picture=picture))

    def _needs_picture_stored(self, author: CollectedAuthor) -> bool:
        return author.id in self._pictures and author.id not in self._pictured

    def _mark_pictured(self, author: CollectedAuthor) -> None:
        if author.id in self._pictures:
            self._pictured.add(author.id)

    def _store_late_pictures(self) -> None:
        """Pictures that arrived after the last item naming them was ingested."""
        for item in self._items.values():
            if item.author.picture_addresses:
                self._best_picture(item.author)
            if self._needs_picture_stored(item.author):
                self._store(self._with_picture(item))
                self._mark_pictured(item.author)

    def _children_count(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for item in self._items.values():
            if item.parent_id is not None:
                counts[item.parent_id] = counts.get(item.parent_id, 0) + 1
        return counts

    def _descendants(self) -> set[str]:
        """Ids of the items below the URL's own post. Its ancestors arrive with the
        page but are never expanded: that would fetch siblings and parents."""
        children: dict[str, list[str]] = {}
        for item in self._items.values():
            if item.parent_id is not None:
                children.setdefault(item.parent_id, []).append(item.id)
        seen: set[str] = set()
        stack = [self._start_id]
        while stack:
            for child in children.get(stack.pop(), []):
                if child not in seen:
                    seen.add(child)
                    stack.append(child)
        return seen

    def _replies_collected(self) -> int:
        return len(self._descendants())

    def _unresolved(self) -> list[CollectedItem]:
        """Items below the URL's post that have replies we have not seen (and have
        not tried to see). A reply that a chain left out is not shown on its parent's
        own page either: opening it would only cost an action and load nothing."""
        counts = self._children_count()
        below = self._descendants()
        return [
            item
            for item in self._items.values()
            if item.id in below
            and item.id not in self._visited
            and item.id not in self._withheld
            and item.depth is not None
            and (item.reply_count or 0) > counts.get(item.id, 0)
        ]

    def _next_page(self) -> CollectedItem | None:
        """The shallowest, earliest item whose replies can still be opened."""
        candidates = [i for i in self._unresolved() if i.depth < self._limits.max_depth]
        if not candidates:
            return None
        order = {item_id: n for n, item_id in enumerate(self._items)}
        return min(candidates, key=lambda i: (not self._changed(i), i.depth, order[i.id]))

    def _finish(self, post_id: str) -> ExpansionResult:
        if self._enough():  # a refresh that found every new reply is complete, whatever it left unopened
            return ExpansionResult("done", None, post_id, self._summary, self._pages)
        paging = any(more and owner in self._items for owner, more in self._more.items())
        unresolved = self._unresolved()
        if (unresolved or paging) and self._stop:
            state, reason = "partial", self._stop
        elif unresolved or paging or self._depth_cut:
            state, reason = "partial", f"cap: depth {self._limits.max_depth}"
        else:
            state, reason = "done", None
        return ExpansionResult(state, reason, post_id, self._summary, self._pages)
