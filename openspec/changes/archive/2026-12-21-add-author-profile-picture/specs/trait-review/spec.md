# Spec Delta

## MODIFIED Requirements

### Requirement: Review queue excludes decided authors
The system SHALL provide a review queue of unreviewed items for the active trait. It SHALL leave out items whose author is a match or has a type set. Each item SHALL be shown with its thread context: its top-level post, its direct parent's text, and its author, including the author's username, display name and profile picture. Items of the same thread SHALL be grouped together in tree order.

#### Scenario: Matched author leaves the queue
- **WHEN** the reviewer sets an author's status to match
- **THEN** none of that author's unreviewed items appear in the review queue anymore

#### Scenario: Author with a type leaves the queue
- **WHEN** the reviewer sets an author's type to any allowed value
- **THEN** none of that author's unreviewed items appear in the review queue anymore

#### Scenario: Author's face and name shown with the item
- **WHEN** an unreviewed item's author has a display name and a stored profile picture
- **THEN** the item's row in the review queue shows the author's username, display name and profile picture

#### Scenario: Author without a picture or display name
- **WHEN** an unreviewed item's author has no stored profile picture and no display name
- **THEN** the item still appears in the review queue, with those two values empty

## ADDED Requirements

### Requirement: Review queue column order
The review queue SHALL end with these columns, in this order: top-level post text, parent text, item text, username, display name, profile picture, evidence flag, lead flag, author type. Any other columns SHALL come before them. The display name and profile picture SHALL be read-only.

#### Scenario: Last columns of the queue
- **WHEN** the reviewer opens the review queue
- **THEN** its last nine columns are, in order, `root_text`, `parent_text`, `text`, `username`, the author's display name, the author's profile picture, `is_evidence`, `is_lead` and `author_type`

#### Scenario: Editing by name still works
- **WHEN** the reviewer sets the evidence flag on a queue row by naming the column
- **THEN** the item's review is stored exactly as before the columns were reordered

#### Scenario: Editing the display name or picture is rejected
- **WHEN** the reviewer edits the display name or profile picture of a row in the review queue
- **THEN** the change is rejected and the stored author is unchanged

### Requirement: List of all items matches the review queue columns
The list of every item for the active trait, reviewed or not, SHALL show the author's display name and profile picture, read-only, and SHALL end with the same nine columns in the same order as the review queue.

#### Scenario: Same last columns as the queue
- **WHEN** the reviewer opens the list of all items
- **THEN** its last nine columns are, in order, `root_text`, `parent_text`, `text`, `username`, the author's display name, the author's profile picture, `is_evidence`, `is_lead` and `author_type`

#### Scenario: Reviewed item shows the author's face
- **WHEN** an item that is already reviewed has an author with a stored profile picture
- **THEN** the item appears in the list of all items with the author's display name and picture

#### Scenario: Editing the display name or picture is rejected
- **WHEN** the reviewer edits the display name or profile picture of a row in the list of all items
- **THEN** the change is rejected and the stored author is unchanged
