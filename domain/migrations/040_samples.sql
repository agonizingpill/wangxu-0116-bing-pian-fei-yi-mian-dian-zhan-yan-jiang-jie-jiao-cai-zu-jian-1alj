CREATE TABLE frozen_sets (
    code TEXT PRIMARY KEY,
    craft TEXT NOT NULL,
    cutoff TEXT NOT NULL,
    digest TEXT NOT NULL,
    row_count INTEGER NOT NULL CHECK(row_count>=0)
);
CREATE TABLE evidence_rows (
    frame TEXT NOT NULL REFERENCES frozen_sets(code),
    sighting TEXT NOT NULL REFERENCES sightings(id),
    excerpt TEXT NOT NULL REFERENCES excerpts(code),
    station TEXT NOT NULL REFERENCES stations(station),
    shown TEXT NOT NULL,
    label INTEGER NOT NULL CHECK(label IN(0,1)),
    sealed TEXT NOT NULL,
    PRIMARY KEY(frame,sighting)
);
CREATE INDEX evidence_excerpts ON evidence_rows(frame,excerpt);
