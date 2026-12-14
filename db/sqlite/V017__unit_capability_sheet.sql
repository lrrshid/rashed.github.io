-- migrate: foreign-keys-off
-- A unit capability's acquisition plan and the capability list (owner, 14 Dec 2026: "in each adding capability, add the
-- table that I provide, attachment in the red must be considered. add a tab which consist of 11 capability where the
-- user can choose from, the admin can add or delete capability from the capability list menu"). The table's three
-- phases are columns of UNIT_CAPABILITY; its «attachment» cells and pictures are documents of the capability (record
-- kind UNIT_CAPABILITY). Twin of db/oracle/V019__unit_capability_sheet.sql.

-- SQLite cannot change a CHECK constraint in place: DOCUMENT is rebuilt with the plan's file kinds and the capability
-- as a record kind (same columns, same order, same rows; DOCUMENT_VERSION and LIBRARY_ENTRY keep pointing at DOCUMENT).
CREATE TABLE DOCUMENT_NEW (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    code            TEXT    NOT NULL UNIQUE CHECK (length(code) BETWEEN 2 AND 20 AND code NOT GLOB '*[^-A-Z0-9]*'),
    title_en        TEXT    NOT NULL CHECK (length(title_en) BETWEEN 2 AND 200),
    title_ar        TEXT    NOT NULL CHECK (length(title_ar) BETWEEN 2 AND 200),
    doc_type        TEXT    NOT NULL CHECK (doc_type IN ('REPORT', 'SPECIFICATION', 'CONTRACT', 'TEST_REPORT', 'MANUAL',
                        'CERTIFICATE', 'CORRESPONDENCE', 'PRESENTATION', 'DATASHEET', 'OTHER',
                        'GOLDEN_TRIAL', 'DIRECTIVE_LETTER', 'OFFICIAL_TRIAL_FORM', 'INVESTIGATION', 'CAPABILITY_DEED',
                        'LIVE_DEMO_REPORT', 'REFERENCE', 'USER_GUIDE', 'ACQUISITION_PLAN', 'STUDY', 'ACQ_MECHANISM',
                        'UNIT_KEY_MODELS', 'UNIT_BUDGET', 'UCAP_PUBLIC_OPINION', 'UCAP_GOLDEN_SAMPLE',
                        'UCAP_TRIAL_FORM', 'UCAP_TRIAL_REPORT', 'UCAP_DIRECTIVES', 'UCAP_HANDOVER', 'UCAP_PHOTO')),
    entity_type     TEXT    NOT NULL CHECK (entity_type IN ('CAPABILITY_MODEL', 'ASSET', 'PROJECT', 'TEST_EVENT',
                        'MAINTENANCE_ORDER', 'ORGANIZATION', 'CONTRACT', 'CAPABILITY_REQUIREMENT',
                        'GOLDEN_SAMPLE_TRIAL', 'LIBRARY', 'MILESTONE', 'RISK', 'ISSUE', 'DEVELOPMENT_OPPORTUNITY',
                        'CAPABILITY_UNIT', 'UNIT_CAPABILITY')),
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

CREATE TABLE CAPABILITY_LIST_ITEM (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    code            TEXT    NOT NULL UNIQUE CHECK (length(code) BETWEEN 2 AND 20 AND code NOT GLOB '*[^-A-Z0-9]*'),
    name_en         TEXT    NOT NULL CHECK (length(name_en) BETWEEN 2 AND 200),
    name_ar         TEXT    NOT NULL CHECK (length(name_ar) BETWEEN 2 AND 200),
    sort_order      INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT    NOT NULL,
    updated_at      TEXT    NOT NULL,
    created_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    updated_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    version         INTEGER NOT NULL DEFAULT 1,
    archived_at     TEXT,
    archived_by     INTEGER REFERENCES APP_USER (id)
);

ALTER TABLE UNIT_CAPABILITY ADD COLUMN list_item_id INTEGER REFERENCES CAPABILITY_LIST_ITEM (id);
-- Phase one: studies, trials and the golden sample.
ALTER TABLE UNIT_CAPABILITY ADD COLUMN beneficiary TEXT CHECK (beneficiary IS NULL OR length(beneficiary) BETWEEN 1 AND 200);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN components TEXT CHECK (components IS NULL OR length(components) BETWEEN 1 AND 200);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN project_name TEXT CHECK (project_name IS NULL OR length(project_name) BETWEEN 1 AND 200);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN description TEXT CHECK (description IS NULL OR length(description) BETWEEN 1 AND 2000);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN origin TEXT CHECK (origin IS NULL OR length(origin) BETWEEN 1 AND 200);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN local_agent TEXT CHECK (local_agent IS NULL OR length(local_agent) BETWEEN 1 AND 200);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN phase1_pct INTEGER CHECK (phase1_pct IS NULL OR phase1_pct BETWEEN 0 AND 100);
-- Phase two: the important details of the project (its contract and supply plan).
ALTER TABLE UNIT_CAPABILITY ADD COLUMN project_status TEXT CHECK (project_status IS NULL OR length(project_status) BETWEEN 1 AND 200);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN contract_no TEXT CHECK (contract_no IS NULL OR length(contract_no) BETWEEN 1 AND 100);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN contract_start TEXT;
ALTER TABLE UNIT_CAPABILITY ADD COLUMN contract_end TEXT;
ALTER TABLE UNIT_CAPABILITY ADD COLUMN maintenance_contract TEXT CHECK (maintenance_contract IS NULL OR length(maintenance_contract) BETWEEN 1 AND 500);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN contract_manager TEXT CHECK (contract_manager IS NULL OR length(contract_manager) BETWEEN 1 AND 200);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN contract_status TEXT CHECK (contract_status IS NULL OR length(contract_status) BETWEEN 1 AND 500);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN project_value REAL CHECK (project_value IS NULL OR project_value >= 0);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN project_spent REAL CHECK (project_spent IS NULL OR project_spent >= 0);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN supply_year INTEGER CHECK (supply_year IS NULL OR supply_year BETWEEN 2000 AND 2100);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN supply_q1 TEXT CHECK (supply_q1 IS NULL OR length(supply_q1) BETWEEN 1 AND 200);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN supply_q2 TEXT CHECK (supply_q2 IS NULL OR length(supply_q2) BETWEEN 1 AND 200);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN supply_q3 TEXT CHECK (supply_q3 IS NULL OR length(supply_q3) BETWEEN 1 AND 200);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN supply_q4 TEXT CHECK (supply_q4 IS NULL OR length(supply_q4) BETWEEN 1 AND 200);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN phase2_pct INTEGER CHECK (phase2_pct IS NULL OR phase2_pct BETWEEN 0 AND 100);
-- Phase three: the supply status and completion (its Notes are the capability's notes).
ALTER TABLE UNIT_CAPABILITY ADD COLUMN supply_status TEXT CHECK (supply_status IS NULL OR length(supply_status) BETWEEN 1 AND 2000);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN challenges TEXT CHECK (challenges IS NULL OR length(challenges) BETWEEN 1 AND 2000);
ALTER TABLE UNIT_CAPABILITY ADD COLUMN phase3_pct INTEGER CHECK (phase3_pct IS NULL OR phase3_pct BETWEEN 0 AND 100);
CREATE INDEX ix_unit_capability_list_item ON UNIT_CAPABILITY (list_item_id);

-- The eleven capabilities of the list, named "Capability 1"... until the System administrator renames them, on a
-- database that already has its first user (a new database gets them from seed/reference_data.py CAPABILITY_LIST).
INSERT INTO CAPABILITY_LIST_ITEM (code, name_en, name_ar, sort_order, created_at, updated_at, created_by, updated_by,
                                  version)
    WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 11)
    SELECT printf('CAP-%02d', i), 'Capability ' || i, 'القدرة ' || i, i, stamp, stamp, first_user, first_user, 1
    FROM n, (SELECT MIN(id) AS first_user, strftime('%Y-%m-%d %H:%M:%f000', 'now') AS stamp FROM APP_USER)
    WHERE first_user IS NOT NULL;
