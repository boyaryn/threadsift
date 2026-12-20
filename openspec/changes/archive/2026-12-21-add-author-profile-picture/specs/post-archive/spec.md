# Spec Delta

## MODIFIED Requirements

### Requirement: Store authors from collected items
The system SHALL store each author once, identified by their Threads user identifier, with username, display name and verified badge as seen in collected items. When these values change, they SHALL be updated. Author profile pages SHALL NOT be visited. The address of an author's profile picture SHALL NOT be stored, because it expires.

#### Scenario: Author renames
- **WHEN** an author whose username was `sun_fan` is collected again with username `solar_fan`
- **THEN** the same author record now shows `solar_fan`, and all of their items still point to it

#### Scenario: Picture address is not kept
- **WHEN** an item is collected whose author comes with a profile picture address
- **THEN** the author record holds no picture address

## ADDED Requirements

### Requirement: Store each author's best profile picture
The system SHALL store one profile picture image per author, taken only from images the collecting browser receives on its own while loading a page and from image data already inside collected data. It SHALL NOT make any request for a picture, and SHALL NOT visit author profile pages. An author for whom no picture was received SHALL have none stored.

#### Scenario: Picture received with a page
- **WHEN** a page is collected and the browser received the profile picture of one of its authors
- **THEN** that author's record holds the picture, ready to be displayed by a database client

#### Scenario: No picture received
- **WHEN** an author is collected and no picture of theirs was received
- **THEN** the author is stored without a picture, and no request is made to get one

#### Scenario: Authors already in the archive
- **WHEN** the archive holds authors collected before this behaviour existed
- **THEN** they have no picture until a later collection receives one, and no request is made to fill them in

### Requirement: Keep the highest-resolution profile picture
When more than one picture is received for the same author, the system SHALL keep the one with the largest dimensions. A stored picture SHALL be replaced only by a picture with larger dimensions. An author with no picture stored SHALL get any picture received. A picture SHALL NOT be removed or replaced by a smaller one, or by no picture.

#### Scenario: Two sizes on one page
- **WHEN** a collected page offers the same author's picture in a smaller and a bigger size
- **THEN** the author's stored picture is the bigger one

#### Scenario: Larger picture received later
- **WHEN** an author with a stored picture is collected again and a larger picture of theirs is received
- **THEN** the stored picture is replaced by the larger one

#### Scenario: Smaller picture received later
- **WHEN** an author with a stored picture is collected again and only a smaller picture of theirs is received
- **THEN** the stored picture is unchanged

#### Scenario: Later collection without a picture
- **WHEN** an author with a stored picture is collected again and no picture of theirs is received
- **THEN** the stored picture is unchanged

#### Scenario: Picture of unknown size
- **WHEN** a picture's dimensions cannot be determined
- **THEN** it is used only if the author has no picture stored, and never replaces a stored picture
