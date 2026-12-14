-- Deleting an old file of a document (owner, 10 Dec 2026): "when I click Open, make it editable: add more files or
-- delete old ones". DOCUMENT_VERSION stays append-only (its trigger is unchanged): a deleted version gets a row here
-- instead, and is then hidden from the document's versions and never served again, like a deleted library entry
-- ("hidden for good, kept in audit"). The current version cannot be deleted: a newer file replaces it first.
-- Twin of db/sqlite/V013__document_version_deletion.sql.
-- Runtime grant: SELECT, INSERT ON document_version_deletion (db/oracle/runtime-grants.sql), append-only.

CREATE SEQUENCE document_version_deletion_seq START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE TABLE document_version_deletion (
    id                  NUMBER(19,0)        NOT NULL,
    document_version_id NUMBER(19,0)        NOT NULL,
    deleted_at          TIMESTAMP WITH TIME ZONE NOT NULL,
    deleted_by          NUMBER(19,0)        NOT NULL,
    reason              VARCHAR2(2000 CHAR),
    CONSTRAINT pk_document_version_deletion PRIMARY KEY (id),
    CONSTRAINT uq_document_version_deletion UNIQUE (document_version_id),
    CONSTRAINT fk_doc_version_deletion_ver FOREIGN KEY (document_version_id) REFERENCES document_version (id),
    CONSTRAINT fk_doc_version_deletion_by FOREIGN KEY (deleted_by) REFERENCES app_user (id)
);

CREATE OR REPLACE TRIGGER trg_doc_version_deletion_append
    BEFORE UPDATE OR DELETE ON document_version_deletion
BEGIN
    RAISE_APPLICATION_ERROR(-20002, 'DOCUMENT_VERSION_DELETION is append-only');
END;
/
