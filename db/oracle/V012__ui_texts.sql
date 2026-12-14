-- Interface texts edited on the website (owner, 7 Dec 2026: the system administrator edits any text of the website and
-- the change is kept). One row per changed label and language: the label's key in frontend/js/labels*.js (the same key
-- in js/i18n/ar/*.js) and the text shown instead of the built-in one. A row archived = the built-in text again (rows
-- are never deleted; the audit trail keeps every change). Twin of db/sqlite/V010__ui_texts.sql.
-- Runtime grant: SELECT, INSERT, UPDATE ON ui_text (db/oracle/runtime-grants.sql).

CREATE SEQUENCE ui_text_seq START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE TABLE ui_text (
    id              NUMBER(19,0)        NOT NULL,
    lang            VARCHAR2(2 CHAR)    NOT NULL,
    text_key        VARCHAR2(200 CHAR)  NOT NULL,
    value_text      VARCHAR2(2000 CHAR) NOT NULL,
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at      TIMESTAMP WITH TIME ZONE NOT NULL,
    created_by      NUMBER(19,0)        NOT NULL,
    updated_by      NUMBER(19,0)        NOT NULL,
    version         NUMBER(19,0)        DEFAULT 1 NOT NULL,
    archived_at     TIMESTAMP WITH TIME ZONE,
    archived_by     NUMBER(19,0),
    CONSTRAINT pk_ui_text PRIMARY KEY (id),
    CONSTRAINT uq_ui_text_key UNIQUE (lang, text_key),
    CONSTRAINT ck_ui_text_lang CHECK (lang IN ('en', 'ar')),
    CONSTRAINT ck_ui_text_key CHECK (REGEXP_LIKE(text_key, '^[A-Za-z0-9_.-]{1,200}$')),
    CONSTRAINT fk_ui_text_created_by FOREIGN KEY (created_by) REFERENCES app_user (id),
    CONSTRAINT fk_ui_text_updated_by FOREIGN KEY (updated_by) REFERENCES app_user (id),
    CONSTRAINT fk_ui_text_archived_by FOREIGN KEY (archived_by) REFERENCES app_user (id)
);
