CREATE TABLE presenters (
    credential TEXT PRIMARY KEY,
    craft TEXT NOT NULL,
    max_level INTEGER NOT NULL,
    valid_until TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN('current','suspended')),
    revision INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE stations (
    station TEXT PRIMARY KEY,
    credential TEXT NOT NULL REFERENCES presenters(credential),
    craft TEXT NOT NULL,
    audience_level INTEGER NOT NULL,
    mins INTEGER NOT NULL,
    start_at TEXT NOT NULL,
    wrap_at TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN('booked','live','finished','cancelled')),
    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>0)
);
CREATE TABLE station_witness (
    station TEXT NOT NULL REFERENCES stations(station),
    state TEXT NOT NULL,
    initials TEXT NOT NULL,
    recorded TEXT NOT NULL,
    PRIMARY KEY(station,state)
);
