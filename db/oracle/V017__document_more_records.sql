-- Attachments in every add form (owner, 10 Dec 2026: "any insert button must include attachment feature"). Milestones,
-- risks, issues and development opportunities can now hold documents too, like the other records. Twin of
-- db/sqlite/V015__document_more_records.sql.
-- Runtime grant: unchanged (SELECT, INSERT, UPDATE ON document, db/oracle/runtime-grants.sql).
ALTER TABLE document DROP CONSTRAINT ck_document_entity;
ALTER TABLE document ADD CONSTRAINT ck_document_entity CHECK (entity_type IN ('CAPABILITY_MODEL', 'ASSET', 'PROJECT',
    'TEST_EVENT', 'MAINTENANCE_ORDER', 'ORGANIZATION', 'CONTRACT', 'CAPABILITY_REQUIREMENT',
    'GOLDEN_SAMPLE_TRIAL', 'LIBRARY', 'MILESTONE', 'RISK', 'ISSUE', 'DEVELOPMENT_OPPORTUNITY'));
