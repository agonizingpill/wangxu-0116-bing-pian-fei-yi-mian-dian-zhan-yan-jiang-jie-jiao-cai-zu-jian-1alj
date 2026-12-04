CREATE TABLE packs (
    code TEXT PRIMARY KEY,
    station TEXT NOT NULL REFERENCES stations(station),
    station_revision INTEGER NOT NULL,
    badge_revision INTEGER NOT NULL,
    min_total INTEGER NOT NULL,
    pack_count INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('issued','collected','superseded'))
);
CREATE UNIQUE INDEX one_current_pack ON packs(station) WHERE state='issued';
CREATE TABLE candidates (
    pack TEXT NOT NULL REFERENCES packs(code),
    position INTEGER NOT NULL,
    excerpt TEXT NOT NULL REFERENCES excerpts(code),
    epoch INTEGER NOT NULL,
    probability REAL NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('primary','alternate')),
    PRIMARY KEY(pack,excerpt),
    UNIQUE(pack,position)
);
