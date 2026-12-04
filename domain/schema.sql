CREATE TABLE booklets (
    code TEXT PRIMARY KEY,
    craft TEXT NOT NULL,
    holder TEXT NOT NULL,
    licence_until TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN('open','withdrawn')),
    epoch INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE excerpts (
    code TEXT PRIMARY KEY,
    booklet TEXT NOT NULL REFERENCES booklets(code),
    kind TEXT NOT NULL CHECK(kind IN('setup','motion','cleanup')),
    caption TEXT NOT NULL,
    minutes INTEGER NOT NULL CHECK(minutes BETWEEN 1 AND 99),
    min_level INTEGER NOT NULL CHECK(min_level BETWEEN 1 AND 3),
    source_page INTEGER NOT NULL CHECK(source_page>0),
    UNIQUE(booklet,source_page,kind)
);
CREATE TABLE source_history (
    id INTEGER PRIMARY KEY,
    booklet TEXT NOT NULL REFERENCES booklets(code),
    epoch INTEGER NOT NULL,
    change TEXT NOT NULL,
    reason TEXT NOT NULL
);
