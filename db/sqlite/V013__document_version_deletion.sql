-- Deleting an old file of a document (owner, 10 Dec 2026): "when I click Open, make it editable: add more files or
-- delete old ones". DOCUMENT_VERSION stays append-only (its triggers are unchanged): a deleted version gets a row here
-- instead, and is then hidden from the document's versions and never served again, like a deleted library entry
-- ("hidden for good, kept in audit"). The current version cannot be deleted: a newer file replaces it first.
-- Twin of db/oracle/V015__document_version_deletion.sql.
CREATE TABLE DOCUMENT_VERSION_DELETION (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    document_version_id INTEGER NOT NULL UNIQUE REFERENCES DOCUMENT_VERSION (id),
    deleted_at          TEXT    NOT NULL,
    deleted_by          INTEGER NOT NULL REFERENCES APP_USER (id),
    reason              TEXT    CHECK (reason IS NULL OR length(reason) <= 2000)
);
CREATE TRIGGER trg_document_version_deletion_no_update BEFORE UPDATE ON DOCUMENT_VERSION_DELETION
BEGIN
    SELECT RAISE(ABORT, 'DOCUMENT_VERSION_DELETION is append-only');
END;
CREATE TRIGGER trg_document_version_deletion_no_delete BEFORE DELETE ON DOCUMENT_VERSION_DELETION
BEGIN
    SELECT RAISE(ABORT, 'DOCUMENT_VERSION_DELETION is append-only');
END;
