-- Interface texts edited on the website (owner, 7 Dec 2026: the system administrator edits any text of the website and
-- the change is kept). One row per changed label and language: the label's key in frontend/js/labels*.js (the same key
-- in js/i18n/ar/*.js) and the text shown instead of the built-in one. A row archived = the built-in text again (rows
-- are never deleted; the audit trail keeps every change). Read by everyone (GET /ui-texts, the sign-in page too),
-- changed only by system administrators (services/ui_text_service.py). Twin of db/oracle/V012__ui_texts.sql.

CREATE TABLE UI_TEXT (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    lang            TEXT    NOT NULL CHECK (lang IN ('en', 'ar')),
    text_key        TEXT    NOT NULL CHECK (length(text_key) BETWEEN 1 AND 200 AND text_key NOT GLOB '*[^A-Za-z0-9_.-]*'),
    value_text      TEXT    NOT NULL CHECK (length(value_text) BETWEEN 1 AND 2000),
    created_at      TEXT    NOT NULL,
    updated_at      TEXT    NOT NULL,
    created_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    updated_by      INTEGER NOT NULL REFERENCES APP_USER (id),
    version         INTEGER NOT NULL DEFAULT 1,
    archived_at     TEXT,
    archived_by     INTEGER REFERENCES APP_USER (id),
    UNIQUE (lang, text_key)
);
