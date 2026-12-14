-- Deleting a Studies / Acquisition / Concept of use entry (owner, 8 Dec 2026): "add delete also with the archived
-- button, and for data already archived". The owner chose "hidden for good, kept in audit": a deleted entry leaves every
-- list (the archived one too) and cannot be restored from the screen, but its row, text and file stay so the audit
-- history still shows what it was and who deleted it. Twin of db/oracle/V014__library_entry_delete.sql.
ALTER TABLE LIBRARY_ENTRY ADD COLUMN deleted_at TEXT;
ALTER TABLE LIBRARY_ENTRY ADD COLUMN deleted_by INTEGER REFERENCES APP_USER (id);
CREATE INDEX ix_library_entry_deleted ON LIBRARY_ENTRY (deleted_at);
