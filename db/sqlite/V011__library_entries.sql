-- migrate: foreign-keys-off
-- Studies, Acquisition (plan, mechanism) and Concept of use (owner, 7 Dec 2026). Each page holds entries: a Word or
-- Excel file (a versioned DOCUMENT of the library, entity LIBRARY) or a written paragraph kept as a note, each with an
-- optional reference number; a concept-of-use entry may name the capability (model) it explains. The user guides and
-- acquisition plans of the culture library move here: every one still in use becomes an entry of its page, pointing at
-- the same document (no file is copied). Twin of db/oracle/V013__library_entries.sql.

-- SQLite cannot change a CHECK constraint in place: DOCUMENT is rebuilt with the new library kinds STUDY and
-- ACQ_MECHANISM (same columns, same order, same rows; DOCUMENT_VERSION keeps pointing at DOCUMENT by name).
CREATE TABLE DOCUMENT_NEW (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    code            TEXT    NOT NULL UNIQUE CHECK (length(code) BETWEEN 2 AND 20 AND code NOT GLOB '*[^-A-Z0-9]*'),
    title_en        TEXT    NOT NULL CHECK (length(title_en) BETWEEN 2 AND 200),
    title_ar        TEXT    NOT NULL CHECK (length(title_ar) BETWEEN 2 AND 200),
    doc_type        TEXT    NOT NULL CHECK (doc_type IN ('REPORT', 'SPECIFICATION', 'CONTRACT', 'TEST_REPORT', 'MANUAL',
                        'CERTIFICATE', 'CORRESPONDENCE', 'PRESENTATION', 'DATASHEET', 'OTHER',
                        'GOLDEN_TRIAL', 'DIRECTIVE_LETTER', 'OFFICIAL_TRIAL_FORM', 'INVESTIGATION', 'CAPABILITY_DEED',
                        'LIVE_DEMO_REPORT', 'REFERENCE', 'USER_GUIDE', 'ACQUISITION_PLAN', 'STUDY', 'ACQ_MECHANISM')),
    entity_type     TEXT    NOT NULL CHECK (entity_type IN ('CAPABILITY_MODEL', 'ASSET', 'PROJECT', 'TEST_EVENT',
                        'MAINTENANCE_ORDER', 'ORGANIZATION', 'CONTRACT', 'CAPABILITY_REQUIREMENT',
                        'GOLDEN_SAMPLE_TRIAL', 'LIBRARY')),
    entity_id       INTEGER NOT NULL,
    department_id   INTEGER REFERENCES DEPARTMENT (id),
    current_version INTEGER NOT NULL DEFAULT 0 CHECK (current_version >= 0),
    created_at      TEXT    NOT NULL,
    updated_at      TEXT    NOT NULL,
    created_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    updated_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    version         INTEGER NOT NULL DEFAULT 1,
    archived_at     TEXT,
    archived_by     INTEGER REFERENCES APP_USER (id)
);
INSERT INTO DOCUMENT_NEW (id, code, title_en, title_ar, doc_type, entity_type, entity_id, department_id, current_version,
                          created_at, updated_at, created_by, updated_by, version, archived_at, archived_by)
    SELECT id, code, title_en, title_ar, doc_type, entity_type, entity_id, department_id, current_version,
           created_at, updated_at, created_by, updated_by, version, archived_at, archived_by FROM DOCUMENT;
DROP TABLE DOCUMENT;
ALTER TABLE DOCUMENT_NEW RENAME TO DOCUMENT;
CREATE INDEX ix_document_entity ON DOCUMENT (entity_type, entity_id);

CREATE TABLE LIBRARY_ENTRY (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    code            TEXT    NOT NULL UNIQUE CHECK (length(code) BETWEEN 2 AND 20 AND code NOT GLOB '*[^-A-Z0-9]*'),
    section         TEXT    NOT NULL CHECK (section IN ('STUDY', 'ACQUISITION_PLAN', 'ACQUISITION_MECHANISM',
                        'CONCEPT_OF_USE')),
    title_en        TEXT    NOT NULL CHECK (length(title_en) BETWEEN 1 AND 200),
    title_ar        TEXT    NOT NULL CHECK (length(title_ar) BETWEEN 1 AND 200),
    reference_no    TEXT    CHECK (reference_no IS NULL OR length(reference_no) BETWEEN 1 AND 100),
    model_id        INTEGER REFERENCES CAPABILITY_MODEL (id),
    body_text       TEXT    CHECK (body_text IS NULL OR length(body_text) BETWEEN 1 AND 10000),
    document_id     INTEGER REFERENCES DOCUMENT (id),
    created_at      TEXT    NOT NULL,
    updated_at      TEXT    NOT NULL,
    created_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    updated_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    version         INTEGER NOT NULL DEFAULT 1,
    archived_at     TEXT,
    archived_by     INTEGER REFERENCES APP_USER (id),
    CHECK (body_text IS NOT NULL OR document_id IS NOT NULL),
    CHECK (model_id IS NULL OR section = 'CONCEPT_OF_USE')
);
CREATE INDEX ix_library_entry_section ON LIBRARY_ENTRY (section, archived_at);
CREATE INDEX ix_library_entry_model ON LIBRARY_ENTRY (model_id);

-- The user guides and acquisition plans of the culture library, moved to Concept of use and Acquisition.
INSERT INTO LIBRARY_ENTRY (code, section, title_en, title_ar, document_id, created_at, updated_at, created_by, updated_by,
                           version)
    SELECT CASE doc_type WHEN 'USER_GUIDE' THEN 'COU-' ELSE 'ACP-' END || printf('%03d', id),
           CASE doc_type WHEN 'USER_GUIDE' THEN 'CONCEPT_OF_USE' ELSE 'ACQUISITION_PLAN' END,
           title_en, title_ar, id, created_at, updated_at, created_by, updated_by, 1
    FROM DOCUMENT
    WHERE entity_type = 'LIBRARY' AND doc_type IN ('USER_GUIDE', 'ACQUISITION_PLAN') AND archived_at IS NULL
    ORDER BY id;
