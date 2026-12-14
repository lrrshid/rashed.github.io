-- Deleting a Studies / Acquisition / Concept of use entry (owner, 8 Dec 2026): "add delete also with the archived
-- button, and for data already archived". The owner chose "hidden for good, kept in audit": a deleted entry leaves every
-- list (the archived one too) and cannot be restored from the screen, but its row, text and file stay so the audit
-- history still shows what it was and who deleted it. Twin of db/sqlite/V012__library_entry_delete.sql.
-- Runtime grant: unchanged (SELECT, INSERT, UPDATE ON library_entry, db/oracle/runtime-grants.sql).
ALTER TABLE library_entry ADD (deleted_at TIMESTAMP WITH TIME ZONE);
ALTER TABLE library_entry ADD (deleted_by NUMBER(19,0));
ALTER TABLE library_entry ADD CONSTRAINT fk_library_entry_deleted_by FOREIGN KEY (deleted_by) REFERENCES app_user (id);
CREATE INDEX ix_library_entry_deleted ON library_entry (deleted_at);
