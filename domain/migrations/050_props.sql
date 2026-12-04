CREATE TABLE props (
    code TEXT PRIMARY KEY,
    caption TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 9999),
    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>0)
);
CREATE TABLE fragment_props (
    excerpt TEXT NOT NULL REFERENCES excerpts(code),
    prop TEXT NOT NULL REFERENCES props(code),
    PRIMARY KEY(excerpt,prop)
);
CREATE TABLE pack_reservations (
    pack TEXT NOT NULL REFERENCES packs(code),
    station TEXT NOT NULL REFERENCES stations(station),
    prop TEXT NOT NULL REFERENCES props(code),
    PRIMARY KEY(pack,prop)
);
CREATE INDEX reservations_station ON pack_reservations(station,prop);
CREATE INDEX reservations_prop ON pack_reservations(prop,station);
