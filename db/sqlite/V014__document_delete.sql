-- Deleting a whole document (owner, 10 Dec 2026, asked "where to delete" on a document with one file and chose a
-- "Delete document" button). Like a deleted library entry ("hidden for good, kept in audit"): the document is archived
-- and marked deleted, leaves every list and address, and cannot be restored from the screen; the row and its files stay
-- for the audit history. Twin of db/oracle/V016__document_delete.sql.
ALTER TABLE DOCUMENT ADD COLUMN deleted_at TEXT;
ALTER TABLE DOCUMENT ADD COLUMN deleted_by INTEGER REFERENCES APP_USER (id);
