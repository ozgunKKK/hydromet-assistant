-- Hydrometallurgy assistant data schema (step 1)
-- Rule: every numeric value carries a status; the status decides, through CHECK
-- constraints, which fields must be filled.
--   VERIFIED     source + location + second reviewer (verified_by) required
--   SOURCED      source + location required, awaiting review
--   DB_INHERITED source (database file) required
--   ESTIMATED    Claude's estimate; basis (note) required
--   UNVERIFIED   value may be empty; to be entered by the user
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS sources (
    id          TEXT PRIMARY KEY,               -- e.g. 'NBS1982'
    kind        TEXT NOT NULL CHECK (kind IN ('book','database','paper','software_db','estimate','other')),
    citation    TEXT NOT NULL,
    edition     TEXT,
    year        INTEGER,
    doi_url     TEXT,
    file_hash   TEXT,                           -- SHA-256 for software_db
    note        TEXT
);

CREATE TABLE IF NOT EXISTS species (
    id           TEXT PRIMARY KEY,              -- e.g. 'Co+2(aq)', 'Fe(OH)3(am)'
    formula      TEXT NOT NULL,
    phase        TEXT NOT NULL CHECK (phase IN ('aq','s','l','g')),
    charge       INTEGER NOT NULL DEFAULT 0,
    mineral_name TEXT,
    form         TEXT,                          -- amorphous / crystalline / aged
    note         TEXT
);

-- Shared status rule (repeated in every value table)
CREATE TABLE IF NOT EXISTS thermo_props (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    species_id  TEXT NOT NULL REFERENCES species(id),
    property    TEXT NOT NULL CHECK (property IN ('dGf','dHf','S','Cp')),
    value       REAL,
    unit        TEXT NOT NULL,                  -- pint-readable: 'kJ/mol', 'J/mol/K', 'kcal/mol', 'cal/mol'
    T_K         REAL NOT NULL DEFAULT 298.15,
    std_state   TEXT,
    uncertainty REAL,
    source_id   TEXT REFERENCES sources(id),
    location    TEXT,                           -- table / page
    status      TEXT NOT NULL CHECK (status IN ('VERIFIED','SOURCED','DB_INHERITED','ESTIMATED','UNVERIFIED')),
    verified_by TEXT,
    entered_by  TEXT,
    entered_at  TEXT NOT NULL DEFAULT (datetime('now')),
    note        TEXT,
    CHECK (value IS NOT NULL OR status = 'UNVERIFIED'),
    CHECK (status NOT IN ('VERIFIED','SOURCED') OR (source_id IS NOT NULL AND location IS NOT NULL)),
    CHECK (status <> 'VERIFIED' OR verified_by IS NOT NULL),
    CHECK (status <> 'DB_INHERITED' OR source_id IS NOT NULL),
    CHECK (status <> 'ESTIMATED' OR (note IS NOT NULL AND length(trim(note)) > 0))
);

CREATE TABLE IF NOT EXISTS reactions (
    id          TEXT PRIMARY KEY,
    equation    TEXT NOT NULL,                  -- the written form the log K refers to
    type        TEXT NOT NULL CHECK (type IN ('Ksp','hydrolysis','complex','redox','other')),
    stoich_json TEXT NOT NULL                   -- {"Co(OH)2(s)": -1, "Co+2(aq)": 1, "OH-(aq)": 2}
);

CREATE TABLE IF NOT EXISTS reaction_constants (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    reaction_id    TEXT NOT NULL REFERENCES reactions(id),
    logK           REAL,
    T_K            REAL NOT NULL DEFAULT 298.15,
    ionic_strength REAL NOT NULL DEFAULT 0,
    medium         TEXT,
    source_id      TEXT REFERENCES sources(id),
    location       TEXT,
    status         TEXT NOT NULL CHECK (status IN ('VERIFIED','SOURCED','DB_INHERITED','ESTIMATED','UNVERIFIED')),
    verified_by    TEXT,
    entered_by     TEXT,
    entered_at     TEXT NOT NULL DEFAULT (datetime('now')),
    note           TEXT,
    CHECK (logK IS NOT NULL OR status = 'UNVERIFIED'),
    CHECK (status NOT IN ('VERIFIED','SOURCED') OR (source_id IS NOT NULL AND location IS NOT NULL)),
    CHECK (status <> 'VERIFIED' OR verified_by IS NOT NULL),
    CHECK (status <> 'DB_INHERITED' OR source_id IS NOT NULL),
    CHECK (status <> 'ESTIMATED' OR (note IS NOT NULL AND length(trim(note)) > 0))
);

CREATE TABLE IF NOT EXISTS redox_couples (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    couple        TEXT NOT NULL,                -- 'Fe+3/Fe+2'
    half_reaction TEXT NOT NULL,
    n_electrons   INTEGER NOT NULL,
    E_V           REAL,
    ref_electrode TEXT NOT NULL DEFAULT 'SHE',
    kind          TEXT NOT NULL CHECK (kind IN ('standard','formal')),
    medium        TEXT,
    T_K           REAL NOT NULL DEFAULT 298.15,
    source_id     TEXT REFERENCES sources(id),
    location      TEXT,
    status        TEXT NOT NULL CHECK (status IN ('VERIFIED','SOURCED','DB_INHERITED','ESTIMATED','UNVERIFIED')),
    verified_by   TEXT,
    entered_by    TEXT,
    entered_at    TEXT NOT NULL DEFAULT (datetime('now')),
    note          TEXT,
    CHECK (E_V IS NOT NULL OR status = 'UNVERIFIED'),
    CHECK (kind <> 'formal' OR medium IS NOT NULL),
    CHECK (status NOT IN ('VERIFIED','SOURCED') OR (source_id IS NOT NULL AND location IS NOT NULL)),
    CHECK (status <> 'VERIFIED' OR verified_by IS NOT NULL),
    CHECK (status <> 'DB_INHERITED' OR source_id IS NOT NULL),
    CHECK (status <> 'ESTIMATED' OR (note IS NOT NULL AND length(trim(note)) > 0))
);

CREATE TABLE IF NOT EXISTS validation_cases (
    id            TEXT PRIMARY KEY,
    description   TEXT NOT NULL,
    expected_json TEXT NOT NULL,
    tolerance     REAL,
    source_id     TEXT REFERENCES sources(id),
    location      TEXT
);

CREATE TABLE IF NOT EXISTS calc_runs (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    module_id      TEXT NOT NULL,
    profile        TEXT NOT NULL CHECK (profile IN ('v1','v1-verified')),
    inputs_json    TEXT NOT NULL,
    engine         TEXT,
    engine_version TEXT,
    db_file_hash   TEXT,
    results_json   TEXT
);
