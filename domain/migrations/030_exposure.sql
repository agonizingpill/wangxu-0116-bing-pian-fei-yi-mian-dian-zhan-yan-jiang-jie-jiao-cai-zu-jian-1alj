CREATE TABLE sightings (
    id TEXT PRIMARY KEY,
    pack TEXT NOT NULL REFERENCES packs(code),
    excerpt TEXT NOT NULL REFERENCES excerpts(code),
    board TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    received TEXT NOT NULL,
    recorded_role TEXT NOT NULL,
    UNIQUE(pack,excerpt)
);
CREATE TABLE uses (
    id TEXT PRIMARY KEY,
    sighting TEXT NOT NULL UNIQUE REFERENCES sightings(id),
    selected TEXT NOT NULL,
    received TEXT NOT NULL,
    witness TEXT NOT NULL,
    mark TEXT NOT NULL CHECK(mark IN('selected','passed')),
    UNIQUE(witness,sighting)
);
CREATE TRIGGER no_cross_pack_events BEFORE INSERT ON sightings
WHEN NOT EXISTS(SELECT 1 FROM candidates WHERE pack=NEW.pack AND excerpt=NEW.excerpt)
BEGIN
    SELECT RAISE(ABORT,'sighting absent from issued pack');
END;
