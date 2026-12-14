-- A unit capability's acquisition plan and the capability list (owner, 14 Dec 2026: "in each adding capability, add the
-- table that I provide, attachment in the red must be considered. add a tab which consist of 11 capability where the
-- user can choose from, the admin can add or delete capability from the capability list menu"). The table's three
-- phases are columns of unit_capability; its «attachment» cells and pictures are documents of the capability (record
-- kind UNIT_CAPABILITY). Twin of db/sqlite/V017__unit_capability_sheet.sql.
-- Runtime grant: SELECT, INSERT, UPDATE ON capability_list_item (db/oracle/runtime-grants.sql).

ALTER TABLE document DROP CONSTRAINT ck_document_type;
ALTER TABLE document ADD CONSTRAINT ck_document_type CHECK (doc_type IN ('REPORT', 'SPECIFICATION', 'CONTRACT',
    'TEST_REPORT', 'MANUAL', 'CERTIFICATE', 'CORRESPONDENCE', 'PRESENTATION', 'DATASHEET', 'OTHER',
    'GOLDEN_TRIAL', 'DIRECTIVE_LETTER', 'OFFICIAL_TRIAL_FORM', 'INVESTIGATION', 'CAPABILITY_DEED',
    'LIVE_DEMO_REPORT', 'REFERENCE', 'USER_GUIDE', 'ACQUISITION_PLAN', 'STUDY', 'ACQ_MECHANISM',
    'UNIT_KEY_MODELS', 'UNIT_BUDGET', 'UCAP_PUBLIC_OPINION', 'UCAP_GOLDEN_SAMPLE', 'UCAP_TRIAL_FORM',
    'UCAP_TRIAL_REPORT', 'UCAP_DIRECTIVES', 'UCAP_HANDOVER', 'UCAP_PHOTO'));
ALTER TABLE document DROP CONSTRAINT ck_document_entity;
ALTER TABLE document ADD CONSTRAINT ck_document_entity CHECK (entity_type IN ('CAPABILITY_MODEL', 'ASSET', 'PROJECT',
    'TEST_EVENT', 'MAINTENANCE_ORDER', 'ORGANIZATION', 'CONTRACT', 'CAPABILITY_REQUIREMENT',
    'GOLDEN_SAMPLE_TRIAL', 'LIBRARY', 'MILESTONE', 'RISK', 'ISSUE', 'DEVELOPMENT_OPPORTUNITY', 'CAPABILITY_UNIT',
    'UNIT_CAPABILITY'));

CREATE SEQUENCE capability_list_item_seq START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE TABLE capability_list_item (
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
    archived_at     TIMESTAMP WITH TIME ZONE,
    archived_by     NUMBER(19,0),
    CONSTRAINT pk_capability_list_item PRIMARY KEY (id),
    CONSTRAINT uq_capability_list_item_code UNIQUE (code),
    CONSTRAINT ck_capability_list_item_code CHECK (REGEXP_LIKE(code, '^[A-Z0-9-]{2,20}$')),
    CONSTRAINT ck_capability_list_item_names CHECK (LENGTH(name_en) >= 2 AND LENGTH(name_ar) >= 2),
    CONSTRAINT fk_cap_list_item_created_by FOREIGN KEY (created_by) REFERENCES app_user (id),
    CONSTRAINT fk_cap_list_item_updated_by FOREIGN KEY (updated_by) REFERENCES app_user (id),
    CONSTRAINT fk_cap_list_item_archived_by FOREIGN KEY (archived_by) REFERENCES app_user (id)
);

-- One column per statement.
ALTER TABLE unit_capability ADD (list_item_id NUMBER(19,0));
-- Phase one: studies, trials and the golden sample.
ALTER TABLE unit_capability ADD (beneficiary VARCHAR2(200 CHAR));
ALTER TABLE unit_capability ADD (components VARCHAR2(200 CHAR));
ALTER TABLE unit_capability ADD (project_name VARCHAR2(200 CHAR));
ALTER TABLE unit_capability ADD (description VARCHAR2(2000 CHAR));
ALTER TABLE unit_capability ADD (origin VARCHAR2(200 CHAR));
ALTER TABLE unit_capability ADD (local_agent VARCHAR2(200 CHAR));
ALTER TABLE unit_capability ADD (phase1_pct NUMBER(3,0));
-- Phase two: the important details of the project (its contract and supply plan).
ALTER TABLE unit_capability ADD (project_status VARCHAR2(200 CHAR));
ALTER TABLE unit_capability ADD (contract_no VARCHAR2(100 CHAR));
ALTER TABLE unit_capability ADD (contract_start DATE);
ALTER TABLE unit_capability ADD (contract_end DATE);
ALTER TABLE unit_capability ADD (maintenance_contract VARCHAR2(500 CHAR));
ALTER TABLE unit_capability ADD (contract_manager VARCHAR2(200 CHAR));
ALTER TABLE unit_capability ADD (contract_status VARCHAR2(500 CHAR));
ALTER TABLE unit_capability ADD (project_value NUMBER(16,2));
ALTER TABLE unit_capability ADD (project_spent NUMBER(16,2));
ALTER TABLE unit_capability ADD (supply_year NUMBER(4,0));
ALTER TABLE unit_capability ADD (supply_q1 VARCHAR2(200 CHAR));
ALTER TABLE unit_capability ADD (supply_q2 VARCHAR2(200 CHAR));
ALTER TABLE unit_capability ADD (supply_q3 VARCHAR2(200 CHAR));
ALTER TABLE unit_capability ADD (supply_q4 VARCHAR2(200 CHAR));
ALTER TABLE unit_capability ADD (phase2_pct NUMBER(3,0));
-- Phase three: the supply status and completion (its Notes are the capability's notes).
ALTER TABLE unit_capability ADD (supply_status VARCHAR2(2000 CHAR));
ALTER TABLE unit_capability ADD (challenges VARCHAR2(2000 CHAR));
ALTER TABLE unit_capability ADD (phase3_pct NUMBER(3,0));
ALTER TABLE unit_capability ADD CONSTRAINT ck_unit_capability_pcts CHECK ((phase1_pct IS NULL OR phase1_pct BETWEEN 0 AND 100) AND (phase2_pct IS NULL OR phase2_pct BETWEEN 0 AND 100)
    AND (phase3_pct IS NULL OR phase3_pct BETWEEN 0 AND 100));
ALTER TABLE unit_capability ADD CONSTRAINT ck_unit_capability_money CHECK ((project_value IS NULL OR project_value >= 0) AND (project_spent IS NULL OR project_spent >= 0));
ALTER TABLE unit_capability ADD CONSTRAINT ck_unit_capability_year CHECK (supply_year IS NULL OR supply_year BETWEEN 2000 AND 2100);
ALTER TABLE unit_capability ADD CONSTRAINT fk_unit_capability_list_item FOREIGN KEY (list_item_id)
    REFERENCES capability_list_item (id);
CREATE INDEX ix_unit_capability_list_item ON unit_capability (list_item_id);

-- The eleven capabilities of the list, named "Capability 1"... until the System administrator renames them, on a
-- schema that already has its first user (a new one gets them from `flask setup-database`, seed/reference_data.py
-- CAPABILITY_LIST). The Arabic name is written with UNISTR so it does not depend on the client's character set.
INSERT INTO capability_list_item (id, code, name_en, name_ar, sort_order, created_at, updated_at, created_by,
                                  updated_by, version)
    SELECT capability_list_item_seq.NEXTVAL, 'CAP-' || LPAD(n.lvl, 2, '0'), 'Capability ' || n.lvl,
           UNISTR('\0627\0644\0642\062F\0631\0629 ') || n.lvl, n.lvl, SYSTIMESTAMP, SYSTIMESTAMP, u.id, u.id, 1
    FROM (SELECT LEVEL AS lvl FROM DUAL CONNECT BY LEVEL <= 11) n
    CROSS JOIN (SELECT MIN(id) AS id FROM app_user) u
    WHERE u.id IS NOT NULL;
COMMIT;
