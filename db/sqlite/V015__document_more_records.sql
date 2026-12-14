-- migrate: foreign-keys-off
-- Attachments in every add form (owner, 10 Dec 2026: "any insert button must include attachment feature"). Milestones,
-- risks, issues and development opportunities can now hold documents too, like the other records. Twin of
-- db/oracle/V017__document_more_records.sql.

-- SQLite cannot change a CHECK constraint in place: DOCUMENT is rebuilt with the four new record kinds (same columns,
-- same order, same rows; DOCUMENT_VERSION and LIBRARY_ENTRY keep pointing at DOCUMENT by name).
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
                        'GOLDEN_SAMPLE_TRIAL', 'LIBRARY', 'MILESTONE', 'RISK', 'ISSUE', 'DEVELOPMENT_OPPORTUNITY')),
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
