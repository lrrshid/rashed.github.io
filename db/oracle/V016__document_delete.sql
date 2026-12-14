-- Deleting a whole document (owner, 10 Dec 2026, asked "where to delete" on a document with one file and chose a
-- "Delete document" button). Like a deleted library entry ("hidden for good, kept in audit"): the document is archived
-- and marked deleted, leaves every list and address, and cannot be restored from the screen; the row and its files stay
-- for the audit history. Twin of db/sqlite/V014__document_delete.sql.
-- Runtime grant: unchanged (SELECT, INSERT, UPDATE ON document, db/oracle/runtime-grants.sql).
ALTER TABLE document ADD (deleted_at TIMESTAMP WITH TIME ZONE);
ALTER TABLE document ADD (deleted_by NUMBER(19,0));
ALTER TABLE document ADD CONSTRAINT fk_document_deleted_by FOREIGN KEY (deleted_by) REFERENCES app_user (id);
