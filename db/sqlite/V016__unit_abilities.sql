-- migrate: foreign-keys-off
-- Unit abilities «قدرات الوحدات» (owner, 10 Dec 2026): a green button beside "Dashboard analytics" opens the units
-- around the "unit abilities" circle (16, named on the page); inside each unit the tabs Key models (and their PDF,
-- Word or Excel files), Budget (and its files), Adding capability, Daily tracking and Workflow. Twin of
-- db/oracle/V018__unit_abilities.sql.

-- SQLite cannot change a CHECK constraint in place: DOCUMENT is rebuilt with the units' file kinds and the unit as a
-- record kind (same columns, same order, same rows; DOCUMENT_VERSION and LIBRARY_ENTRY keep pointing at DOCUMENT).
CREATE TABLE DOCUMENT_NEW (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    code            TEXT    NOT NULL UNIQUE CHECK (length(code) BETWEEN 2 AND 20 AND code NOT GLOB '*[^-A-Z0-9]*'),
    title_en        TEXT    NOT NULL CHECK (length(title_en) BETWEEN 2 AND 200),
    title_ar        TEXT    NOT NULL CHECK (length(title_ar) BETWEEN 2 AND 200),
    doc_type        TEXT    NOT NULL CHECK (doc_type IN ('REPORT', 'SPECIFICATION', 'CONTRACT', 'TEST_REPORT', 'MANUAL',
                        'CERTIFICATE', 'CORRESPONDENCE', 'PRESENTATION', 'DATASHEET', 'OTHER',
                        'GOLDEN_TRIAL', 'DIRECTIVE_LETTER', 'OFFICIAL_TRIAL_FORM', 'INVESTIGATION', 'CAPABILITY_DEED',
                        'LIVE_DEMO_REPORT', 'REFERENCE', 'USER_GUIDE', 'ACQUISITION_PLAN', 'STUDY', 'ACQ_MECHANISM',
                        'UNIT_KEY_MODELS', 'UNIT_BUDGET')),
    entity_type     TEXT    NOT NULL CHECK (entity_type IN ('CAPABILITY_MODEL', 'ASSET', 'PROJECT', 'TEST_EVENT',
                        'MAINTENANCE_ORDER', 'ORGANIZATION', 'CONTRACT', 'CAPABILITY_REQUIREMENT',
                        'GOLDEN_SAMPLE_TRIAL', 'LIBRARY', 'MILESTONE', 'RISK', 'ISSUE', 'DEVELOPMENT_OPPORTUNITY',
                        'CAPABILITY_UNIT')),
    entity_id       INTEGER NOT NULL,
    department_id   INTEGER REFERENCES DEPARTMENT (id),
    current_version INTEGER NOT NULL DEFAULT 0 CHECK (current_version >= 0),
    created_at      TEXT    NOT NULL,
    updated_at      TEXT    NOT NULL,
    created_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    updated_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    version         INTEGER NOT NULL DEFAULT 1,
    archived_at     TEXT,
    archived_by     INTEGER REFERENCES APP_USER (id),
    deleted_at      TEXT,
    deleted_by      INTEGER REFERENCES APP_USER (id)
);
INSERT INTO DOCUMENT_NEW (id, code, title_en, title_ar, doc_type, entity_type, entity_id, department_id, current_version,
                          created_at, updated_at, created_by, updated_by, version, archived_at, archived_by,
                          deleted_at, deleted_by)
    SELECT id, code, title_en, title_ar, doc_type, entity_type, entity_id, department_id, current_version,
           created_at, updated_at, created_by, updated_by, version, archived_at, archived_by,
           deleted_at, deleted_by FROM DOCUMENT;
DROP TABLE DOCUMENT;
ALTER TABLE DOCUMENT_NEW RENAME TO DOCUMENT;
CREATE INDEX ix_document_entity ON DOCUMENT (entity_type, entity_id);

CREATE TABLE CAPABILITY_UNIT (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    code            TEXT    NOT NULL UNIQUE CHECK (length(code) BETWEEN 2 AND 20 AND code NOT GLOB '*[^-A-Z0-9]*'),
    name_en         TEXT    NOT NULL CHECK (length(name_en) BETWEEN 2 AND 200),
    name_ar         TEXT    NOT NULL CHECK (length(name_ar) BETWEEN 2 AND 200),
    sort_order      INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT    NOT NULL,
    updated_at      TEXT    NOT NULL,
    created_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    updated_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    version         INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE UNIT_KEY_MODEL (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id         INTEGER NOT NULL REFERENCES CAPABILITY_UNIT (id),
    model_id        INTEGER NOT NULL REFERENCES CAPABILITY_MODEL (id),
    quantity        INTEGER CHECK (quantity IS NULL OR quantity BETWEEN 0 AND 100000),
    notes           TEXT    CHECK (notes IS NULL OR length(notes) BETWEEN 1 AND 2000),
    created_at      TEXT    NOT NULL,
    updated_at      TEXT    NOT NULL,
    created_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    updated_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    version         INTEGER NOT NULL DEFAULT 1,
    archived_at     TEXT,
    archived_by     INTEGER REFERENCES APP_USER (id)
);
CREATE INDEX ix_unit_key_model_unit ON UNIT_KEY_MODEL (unit_id, archived_at);

CREATE TABLE UNIT_BUDGET_LINE (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id         INTEGER NOT NULL REFERENCES CAPABILITY_UNIT (id),
    fiscal_year     INTEGER NOT NULL CHECK (fiscal_year BETWEEN 2000 AND 2100),
    title_en        TEXT    NOT NULL CHECK (length(title_en) BETWEEN 2 AND 200),
    title_ar        TEXT    NOT NULL CHECK (length(title_ar) BETWEEN 2 AND 200),
    allocated       REAL    NOT NULL CHECK (allocated >= 0),
    spent           REAL    CHECK (spent IS NULL OR spent >= 0),
    notes           TEXT    CHECK (notes IS NULL OR length(notes) BETWEEN 1 AND 2000),
    created_at      TEXT    NOT NULL,
    updated_at      TEXT    NOT NULL,
    created_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    updated_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    version         INTEGER NOT NULL DEFAULT 1,
    archived_at     TEXT,
    archived_by     INTEGER REFERENCES APP_USER (id)
);
CREATE INDEX ix_unit_budget_line_unit ON UNIT_BUDGET_LINE (unit_id, archived_at);

CREATE TABLE UNIT_CAPABILITY (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id         INTEGER NOT NULL REFERENCES CAPABILITY_UNIT (id),
    title_en        TEXT    NOT NULL CHECK (length(title_en) BETWEEN 2 AND 200),
    title_ar        TEXT    NOT NULL CHECK (length(title_ar) BETWEEN 2 AND 200),
    model_id        INTEGER REFERENCES CAPABILITY_MODEL (id),
    quantity        INTEGER CHECK (quantity IS NULL OR quantity BETWEEN 0 AND 100000),
    target_date     TEXT,
    stage_code      TEXT    NOT NULL CHECK (stage_code IN ('REQUEST', 'STUDY', 'APPROVAL', 'ACQUISITION', 'DELIVERY',
                        'TESTING', 'OPERATIONAL')),
    notes           TEXT    CHECK (notes IS NULL OR length(notes) BETWEEN 1 AND 2000),
    created_at      TEXT    NOT NULL,
    updated_at      TEXT    NOT NULL,
    created_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    updated_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    version         INTEGER NOT NULL DEFAULT 1,
    archived_at     TEXT,
    archived_by     INTEGER REFERENCES APP_USER (id)
);
CREATE INDEX ix_unit_capability_unit ON UNIT_CAPABILITY (unit_id, archived_at);

CREATE TABLE UNIT_DAILY_LOG (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id             INTEGER NOT NULL REFERENCES CAPABILITY_UNIT (id),
    unit_capability_id  INTEGER REFERENCES UNIT_CAPABILITY (id),
    log_date            TEXT    NOT NULL,
    status_code         TEXT    NOT NULL CHECK (status_code IN ('ON_TRACK', 'AT_RISK', 'DELAYED', 'COMPLETED')),
    progress_pct        INTEGER CHECK (progress_pct IS NULL OR progress_pct BETWEEN 0 AND 100),
    note                TEXT    NOT NULL CHECK (length(note) BETWEEN 2 AND 2000),
    created_at          TEXT    NOT NULL,
    updated_at          TEXT    NOT NULL,
    created_by          INTEGER NOT NULL REFERENCES APP_USER (id),
    updated_by          INTEGER NOT NULL REFERENCES APP_USER (id),
    version             INTEGER NOT NULL DEFAULT 1,
    archived_at         TEXT,
    archived_by         INTEGER REFERENCES APP_USER (id)
);
CREATE INDEX ix_unit_daily_log_unit ON UNIT_DAILY_LOG (unit_id, log_date);
CREATE INDEX ix_unit_daily_log_capability ON UNIT_DAILY_LOG (unit_capability_id);

-- The sixteen units of the circle, named "Unit 1"... until renamed on the page, on a database that already has its
-- first user (a new database gets them from seed/reference_data.py CAPABILITY_UNITS with its first administrator).
INSERT INTO CAPABILITY_UNIT (code, name_en, name_ar, sort_order, created_at, updated_at, created_by, updated_by, version)
    WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 16)
    SELECT printf('UNIT-%02d', i), 'Unit ' || i, 'الوحدة ' || i, i, stamp, stamp, first_user, first_user, 1
    FROM n, (SELECT MIN(id) AS first_user, strftime('%Y-%m-%d %H:%M:%f000', 'now') AS stamp FROM APP_USER)
    WHERE first_user IS NOT NULL;
