-- Unit abilities (owner, 10 Dec 2026): a green button beside "Dashboard analytics" opens the units around the "unit
-- abilities" circle (16, named on the page); inside each unit the tabs Key models (and their PDF, Word or Excel files),
-- Budget (and its files), Adding capability, Daily tracking and Workflow. Twin of db/sqlite/V016__unit_abilities.sql.
-- Runtime grant: SELECT, INSERT, UPDATE ON the five new tables (db/oracle/runtime-grants.sql).

ALTER TABLE document DROP CONSTRAINT ck_document_type;
ALTER TABLE document ADD CONSTRAINT ck_document_type CHECK (doc_type IN ('REPORT', 'SPECIFICATION', 'CONTRACT',
    'TEST_REPORT', 'MANUAL', 'CERTIFICATE', 'CORRESPONDENCE', 'PRESENTATION', 'DATASHEET', 'OTHER',
    'GOLDEN_TRIAL', 'DIRECTIVE_LETTER', 'OFFICIAL_TRIAL_FORM', 'INVESTIGATION', 'CAPABILITY_DEED',
    'LIVE_DEMO_REPORT', 'REFERENCE', 'USER_GUIDE', 'ACQUISITION_PLAN', 'STUDY', 'ACQ_MECHANISM',
    'UNIT_KEY_MODELS', 'UNIT_BUDGET'));
ALTER TABLE document DROP CONSTRAINT ck_document_entity;
ALTER TABLE document ADD CONSTRAINT ck_document_entity CHECK (entity_type IN ('CAPABILITY_MODEL', 'ASSET', 'PROJECT',
    'TEST_EVENT', 'MAINTENANCE_ORDER', 'ORGANIZATION', 'CONTRACT', 'CAPABILITY_REQUIREMENT',
    'GOLDEN_SAMPLE_TRIAL', 'LIBRARY', 'MILESTONE', 'RISK', 'ISSUE', 'DEVELOPMENT_OPPORTUNITY', 'CAPABILITY_UNIT'));

CREATE SEQUENCE capability_unit_seq START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE TABLE capability_unit (
    id              NUMBER(19,0)        NOT NULL,
    code            VARCHAR2(20 CHAR)   NOT NULL,
    name_en         VARCHAR2(200 CHAR)  NOT NULL,
    name_ar         VARCHAR2(200 CHAR)  NOT NULL,
    sort_order      NUMBER(10,0)        DEFAULT 0 NOT NULL,
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at      TIMESTAMP WITH TIME ZONE NOT NULL,
    created_by      NUMBER(19,0)        NOT NULL,
    updated_by      NUMBER(19,0)        NOT NULL,
    version         NUMBER(19,0)        DEFAULT 1 NOT NULL,
    CONSTRAINT pk_capability_unit PRIMARY KEY (id),
    CONSTRAINT uq_capability_unit_code UNIQUE (code),
    CONSTRAINT ck_capability_unit_code CHECK (REGEXP_LIKE(code, '^[A-Z0-9-]{2,20}$')),
    CONSTRAINT ck_capability_unit_names CHECK (LENGTH(name_en) >= 2 AND LENGTH(name_ar) >= 2),
    CONSTRAINT fk_capability_unit_created_by FOREIGN KEY (created_by) REFERENCES app_user (id),
    CONSTRAINT fk_capability_unit_updated_by FOREIGN KEY (updated_by) REFERENCES app_user (id)
);

CREATE SEQUENCE unit_key_model_seq START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE TABLE unit_key_model (
    id              NUMBER(19,0)        NOT NULL,
    unit_id         NUMBER(19,0)        NOT NULL,
    model_id        NUMBER(19,0)        NOT NULL,
    quantity        NUMBER(10,0),
    notes           VARCHAR2(2000 CHAR),
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at      TIMESTAMP WITH TIME ZONE NOT NULL,
    created_by      NUMBER(19,0)        NOT NULL,
    updated_by      NUMBER(19,0)        NOT NULL,
    version         NUMBER(19,0)        DEFAULT 1 NOT NULL,
    archived_at     TIMESTAMP WITH TIME ZONE,
    archived_by     NUMBER(19,0),
    CONSTRAINT pk_unit_key_model PRIMARY KEY (id),
    CONSTRAINT ck_unit_key_model_qty CHECK (quantity IS NULL OR quantity BETWEEN 0 AND 100000),
    CONSTRAINT fk_unit_key_model_unit FOREIGN KEY (unit_id) REFERENCES capability_unit (id),
    CONSTRAINT fk_unit_key_model_model FOREIGN KEY (model_id) REFERENCES capability_model (id),
    CONSTRAINT fk_unit_key_model_created_by FOREIGN KEY (created_by) REFERENCES app_user (id),
    CONSTRAINT fk_unit_key_model_updated_by FOREIGN KEY (updated_by) REFERENCES app_user (id),
    CONSTRAINT fk_unit_key_model_archived_by FOREIGN KEY (archived_by) REFERENCES app_user (id)
);
CREATE INDEX ix_unit_key_model_unit ON unit_key_model (unit_id, archived_at);
CREATE INDEX ix_unit_key_model_model ON unit_key_model (model_id);

CREATE SEQUENCE unit_budget_line_seq START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE TABLE unit_budget_line (
    id              NUMBER(19,0)        NOT NULL,
    unit_id         NUMBER(19,0)        NOT NULL,
    fiscal_year     NUMBER(4,0)         NOT NULL,
    title_en        VARCHAR2(200 CHAR)  NOT NULL,
    title_ar        VARCHAR2(200 CHAR)  NOT NULL,
    allocated       NUMBER(16,2)        NOT NULL,
    spent           NUMBER(16,2),
    notes           VARCHAR2(2000 CHAR),
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at      TIMESTAMP WITH TIME ZONE NOT NULL,
    created_by      NUMBER(19,0)        NOT NULL,
    updated_by      NUMBER(19,0)        NOT NULL,
    version         NUMBER(19,0)        DEFAULT 1 NOT NULL,
    archived_at     TIMESTAMP WITH TIME ZONE,
    archived_by     NUMBER(19,0),
    CONSTRAINT pk_unit_budget_line PRIMARY KEY (id),
    CONSTRAINT ck_unit_budget_line_year CHECK (fiscal_year BETWEEN 2000 AND 2100),
    CONSTRAINT ck_unit_budget_line_titles CHECK (LENGTH(title_en) >= 2 AND LENGTH(title_ar) >= 2),
    CONSTRAINT ck_unit_budget_line_amounts CHECK (allocated >= 0 AND (spent IS NULL OR spent >= 0)),
    CONSTRAINT fk_unit_budget_line_unit FOREIGN KEY (unit_id) REFERENCES capability_unit (id),
    CONSTRAINT fk_unit_budget_line_created_by FOREIGN KEY (created_by) REFERENCES app_user (id),
    CONSTRAINT fk_unit_budget_line_updated_by FOREIGN KEY (updated_by) REFERENCES app_user (id),
    CONSTRAINT fk_unit_budget_line_archived_by FOREIGN KEY (archived_by) REFERENCES app_user (id)
);
CREATE INDEX ix_unit_budget_line_unit ON unit_budget_line (unit_id, archived_at);

CREATE SEQUENCE unit_capability_seq START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE TABLE unit_capability (
    id              NUMBER(19,0)        NOT NULL,
    unit_id         NUMBER(19,0)        NOT NULL,
    title_en        VARCHAR2(200 CHAR)  NOT NULL,
    title_ar        VARCHAR2(200 CHAR)  NOT NULL,
    model_id        NUMBER(19,0),
    quantity        NUMBER(10,0),
    target_date     DATE,
    stage_code      VARCHAR2(20 CHAR)   NOT NULL,
    notes           VARCHAR2(2000 CHAR),
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at      TIMESTAMP WITH TIME ZONE NOT NULL,
    created_by      NUMBER(19,0)        NOT NULL,
    updated_by      NUMBER(19,0)        NOT NULL,
    version         NUMBER(19,0)        DEFAULT 1 NOT NULL,
    archived_at     TIMESTAMP WITH TIME ZONE,
    archived_by     NUMBER(19,0),
    CONSTRAINT pk_unit_capability PRIMARY KEY (id),
    CONSTRAINT ck_unit_capability_titles CHECK (LENGTH(title_en) >= 2 AND LENGTH(title_ar) >= 2),
    CONSTRAINT ck_unit_capability_qty CHECK (quantity IS NULL OR quantity BETWEEN 0 AND 100000),
    CONSTRAINT ck_unit_capability_stage CHECK (stage_code IN ('REQUEST', 'STUDY', 'APPROVAL', 'ACQUISITION',
        'DELIVERY', 'TESTING', 'OPERATIONAL')),
    CONSTRAINT fk_unit_capability_unit FOREIGN KEY (unit_id) REFERENCES capability_unit (id),
    CONSTRAINT fk_unit_capability_model FOREIGN KEY (model_id) REFERENCES capability_model (id),
    CONSTRAINT fk_unit_capability_created_by FOREIGN KEY (created_by) REFERENCES app_user (id),
    CONSTRAINT fk_unit_capability_updated_by FOREIGN KEY (updated_by) REFERENCES app_user (id),
    CONSTRAINT fk_unit_capability_archived_by FOREIGN KEY (archived_by) REFERENCES app_user (id)
);
CREATE INDEX ix_unit_capability_unit ON unit_capability (unit_id, archived_at);
CREATE INDEX ix_unit_capability_model ON unit_capability (model_id);

CREATE SEQUENCE unit_daily_log_seq START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE TABLE unit_daily_log (
    id                  NUMBER(19,0)        NOT NULL,
    unit_id             NUMBER(19,0)        NOT NULL,
    unit_capability_id  NUMBER(19,0),
    log_date            DATE                NOT NULL,
    status_code         VARCHAR2(20 CHAR)   NOT NULL,
    progress_pct        NUMBER(3,0),
    note                VARCHAR2(2000 CHAR) NOT NULL,
    created_at          TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at          TIMESTAMP WITH TIME ZONE NOT NULL,
    created_by          NUMBER(19,0)        NOT NULL,
    updated_by          NUMBER(19,0)        NOT NULL,
    version             NUMBER(19,0)        DEFAULT 1 NOT NULL,
    archived_at         TIMESTAMP WITH TIME ZONE,
    archived_by         NUMBER(19,0),
    CONSTRAINT pk_unit_daily_log PRIMARY KEY (id),
    CONSTRAINT ck_unit_daily_log_status CHECK (status_code IN ('ON_TRACK', 'AT_RISK', 'DELAYED', 'COMPLETED')),
    CONSTRAINT ck_unit_daily_log_progress CHECK (progress_pct IS NULL OR progress_pct BETWEEN 0 AND 100),
    CONSTRAINT ck_unit_daily_log_note CHECK (LENGTH(note) >= 2),
    CONSTRAINT fk_unit_daily_log_unit FOREIGN KEY (unit_id) REFERENCES capability_unit (id),
    CONSTRAINT fk_unit_daily_log_capability FOREIGN KEY (unit_capability_id) REFERENCES unit_capability (id),
    CONSTRAINT fk_unit_daily_log_created_by FOREIGN KEY (created_by) REFERENCES app_user (id),
    CONSTRAINT fk_unit_daily_log_updated_by FOREIGN KEY (updated_by) REFERENCES app_user (id),
    CONSTRAINT fk_unit_daily_log_archived_by FOREIGN KEY (archived_by) REFERENCES app_user (id)
);
CREATE INDEX ix_unit_daily_log_unit ON unit_daily_log (unit_id, log_date);
CREATE INDEX ix_unit_daily_log_capability ON unit_daily_log (unit_capability_id);

-- The sixteen units of the circle, named "Unit 1"... until renamed on the page, on a schema that already has its first
-- user (a new one gets them from `flask setup-database`, seed/reference_data.py CAPABILITY_UNITS). The Arabic name is
-- written with UNISTR so it does not depend on the client's character set.
INSERT INTO capability_unit (id, code, name_en, name_ar, sort_order, created_at, updated_at, created_by, updated_by,
                             version)
    SELECT capability_unit_seq.NEXTVAL, 'UNIT-' || LPAD(n.lvl, 2, '0'), 'Unit ' || n.lvl,
           UNISTR('\0627\0644\0648\062D\062F\0629 ') || n.lvl, n.lvl, SYSTIMESTAMP, SYSTIMESTAMP, u.id, u.id, 1
    FROM (SELECT LEVEL AS lvl FROM DUAL CONNECT BY LEVEL <= 16) n
    CROSS JOIN (SELECT MIN(id) AS id FROM app_user) u
    WHERE u.id IS NOT NULL;
COMMIT;
