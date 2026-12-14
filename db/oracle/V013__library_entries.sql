-- Studies, Acquisition (plan, mechanism) and Concept of use (owner, 7 Dec 2026). Each page holds entries: a Word or
-- Excel file (a versioned DOCUMENT of the library, entity LIBRARY) or a written paragraph kept as a note, each with an
-- optional reference number; a concept-of-use entry may name the capability (model) it explains. The user guides and
-- acquisition plans of the culture library move here: every one still in use becomes an entry of its page, pointing at
-- the same document (no file is copied). Twin of db/sqlite/V011__library_entries.sql.
-- Runtime grant: SELECT, INSERT, UPDATE ON library_entry (db/oracle/runtime-grants.sql).

ALTER TABLE document DROP CONSTRAINT ck_document_type;
ALTER TABLE document ADD CONSTRAINT ck_document_type CHECK (doc_type IN ('REPORT', 'SPECIFICATION', 'CONTRACT',
    'TEST_REPORT', 'MANUAL', 'CERTIFICATE', 'CORRESPONDENCE', 'PRESENTATION', 'DATASHEET', 'OTHER',
    'GOLDEN_TRIAL', 'DIRECTIVE_LETTER', 'OFFICIAL_TRIAL_FORM', 'INVESTIGATION', 'CAPABILITY_DEED',
    'LIVE_DEMO_REPORT', 'REFERENCE', 'USER_GUIDE', 'ACQUISITION_PLAN', 'STUDY', 'ACQ_MECHANISM'));

CREATE SEQUENCE library_entry_seq START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE TABLE library_entry (
    id              NUMBER(19,0)        NOT NULL,
    code            VARCHAR2(20 CHAR)   NOT NULL,
    section         VARCHAR2(30 CHAR)   NOT NULL,
    title_en        VARCHAR2(200 CHAR)  NOT NULL,
    title_ar        VARCHAR2(200 CHAR)  NOT NULL,
    reference_no    VARCHAR2(100 CHAR),
    model_id        NUMBER(19,0),
    body_text       CLOB,
    document_id     NUMBER(19,0),
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at      TIMESTAMP WITH TIME ZONE NOT NULL,
    created_by      NUMBER(19,0)        NOT NULL,
    updated_by      NUMBER(19,0)        NOT NULL,
    version         NUMBER(19,0)        DEFAULT 1 NOT NULL,
    archived_at     TIMESTAMP WITH TIME ZONE,
    archived_by     NUMBER(19,0),
    CONSTRAINT pk_library_entry PRIMARY KEY (id),
    CONSTRAINT uq_library_entry_code UNIQUE (code),
    CONSTRAINT ck_library_entry_code CHECK (REGEXP_LIKE(code, '^[A-Z0-9-]{2,20}$')),
    CONSTRAINT ck_library_entry_section CHECK (section IN ('STUDY', 'ACQUISITION_PLAN', 'ACQUISITION_MECHANISM',
        'CONCEPT_OF_USE')),
    CONSTRAINT ck_library_entry_body CHECK (body_text IS NULL OR LENGTH(body_text) <= 10000),
    CONSTRAINT ck_library_entry_content CHECK (body_text IS NOT NULL OR document_id IS NOT NULL),
    CONSTRAINT ck_library_entry_model CHECK (model_id IS NULL OR section = 'CONCEPT_OF_USE'),
    CONSTRAINT fk_library_entry_model FOREIGN KEY (model_id) REFERENCES capability_model (id),
    CONSTRAINT fk_library_entry_document FOREIGN KEY (document_id) REFERENCES document (id),
    CONSTRAINT fk_library_entry_created_by FOREIGN KEY (created_by) REFERENCES app_user (id),
    CONSTRAINT fk_library_entry_updated_by FOREIGN KEY (updated_by) REFERENCES app_user (id),
    CONSTRAINT fk_library_entry_archived_by FOREIGN KEY (archived_by) REFERENCES app_user (id)
);
CREATE INDEX ix_library_entry_section ON library_entry (section, archived_at);
CREATE INDEX ix_library_entry_model ON library_entry (model_id);

-- The user guides and acquisition plans of the culture library, moved to Concept of use and Acquisition.
INSERT INTO library_entry (id, code, section, title_en, title_ar, document_id, created_at, updated_at, created_by,
                           updated_by, version)
    SELECT library_entry_seq.NEXTVAL,
           CASE doc_type WHEN 'USER_GUIDE' THEN 'COU-' ELSE 'ACP-' END || LPAD(id, 3, '0'),
           CASE doc_type WHEN 'USER_GUIDE' THEN 'CONCEPT_OF_USE' ELSE 'ACQUISITION_PLAN' END,
           title_en, title_ar, id, created_at, updated_at, created_by, updated_by, 1
    FROM document
    WHERE entity_type = 'LIBRARY' AND doc_type IN ('USER_GUIDE', 'ACQUISITION_PLAN') AND archived_at IS NULL;
COMMIT;
