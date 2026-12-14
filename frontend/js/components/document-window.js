// The document window: one versioned document, whichever page it was opened from (Documents, a scan in a record's
// slot, a culture reference, a Studies / Acquisition / Concept of use file, the Documents tab of a project or asset).
// Owner, 10 Dec 2026: "when I click Open, make it editable: add more files or delete old ones", then "the same feature
// in all the tabs that can receive attachments". Add files (each one the document's next version, the last one the
// current file), open any version, delete old files (never the current one) and delete the whole document. Deleted
// files and documents are hidden for good and kept in the audit history (services/document_service.py delete_version,
// delete_document); adding a later file, deleting a file or the document needs records.change (canChange).
import { api, request } from '../api.js';
import { h, icon, replace } from '../lib/dom.js';
import { canChange, canEdit } from '../lib/state.js';
import { name, t } from '../labels.js';
import { formatDateTime, formatNumber } from '../lib/format.js';
import { confirmDialog, openModal } from './modal.js';
import { card, dataTable, errorBox, field, loadingBox, toast } from './ui.js';

const MAX_BYTES = 20 * 1024 * 1024;
const size = (bytes) => (bytes >= 1048576 ? `${formatNumber(bytes / 1048576, 1)} MB` : `${formatNumber(bytes / 1024, 0)} KB`);
const fileUrl = (doc, version) => `/api/v1/documents/${doc.id}/file${version ? `?version=${version}` : ''}`;
// Files of a Studies / Acquisition / Concept of use entry: Word or Excel only, and the document goes with its entry
// (deleted on the entry's page, not here).
export const WORD_EXCEL_TYPES = ['USER_GUIDE', 'ACQUISITION_PLAN', 'STUDY', 'ACQ_MECHANISM'];
const ANY_FILE = '.pdf,.png,.jpg,.jpeg,.docx,.xlsx,.pptx,.txt,.csv';
const WORD_EXCEL = '.docx,.xlsx,.doc,.xls';

// onChanged: called after anything changed (a file added or deleted, the document deleted), to refresh the page.
export function openDocument(id, { onChanged } = {}) {
  const changed = () => { if (onChanged) onChanged(); };
  const body = h('div', {}, loadingBox());
  const modal = openModal({ title: t('documents.title'), body, size: 'lg' });
  async function load() {
    const doc = await api.get(`/documents/${id}`);
    // The first file completes a new document (adding); a later one replaces the current file, a change
    // (records.change). A role that only adds may therefore give a new document its first file, one file only.
    const mayChange = canChange('edit.documents');
    const mayUpload = doc.currentVersion ? mayChange : canEdit('edit.documents');
    const several = Boolean(doc.currentVersion) || mayChange;
    const fileInput = h('input', { type: 'file', class: 'input', accept: WORD_EXCEL_TYPES.includes(doc.docType) ? WORD_EXCEL : ANY_FILE,
      multiple: several || undefined, 'aria-label': t('documents.file') });
    const note = h('input', { class: 'input', maxlength: 500 });
    const uploadBtn = h('button', { type: 'button', class: 'btn btn-primary' }, icon('plus'), t('documents.addFiles'));
    uploadBtn.addEventListener('click', async () => {
      const files = [...fileInput.files];
      if (!files.length) { toast(t('documents.chooseFiles'), true); return; }
      if (files.some((f) => f.size > MAX_BYTES)) { toast(t('documents.tooBig'), true); return; }
      uploadBtn.disabled = true;
      let done = 0;
      try {
        // One after another: each file is the document's next version, the last one becomes the current file.
        for (const file of files) {
          const form = new FormData();
          form.append('file', file, file.name);
          if (note.value.trim()) form.append('note', note.value.trim());
          await request('POST', `/documents/${id}/versions`, { form });
          done += 1;
        }
        toast(files.length > 1 ? t('documents.filesAdded', { n: done }) : t('common.saved'));
      } catch (e) {
        toast(done ? `${t('documents.filesAdded', { n: done })} ${e.message}` : e.message, true);
      } finally {
        uploadBtn.disabled = false;
        changed();
        await load();
      }
    });
    const current = doc.versions.find((v) => v.versionNo === doc.currentVersion);
    replace(body,
      h('div', { class: 'doc-head' },
        h('div', {}, h('h3', { text: `${doc.code} · ${name(doc, 'title')}` }),
          h('p', { class: 'muted small' }, `${t(`documents.types.${doc.docType}`)} · `, h('a', { href: doc.linked.link, text: `${t(`documents.entities.${doc.linked.type}`)} ${doc.linked.code} · ${name(doc.linked)}` }))),
        h('div', { class: 'actions' },
          current ? h('a', { class: 'btn', href: fileUrl(doc), target: '_blank', rel: 'noopener' }, icon('download'), t('documents.openCurrent')) : null,
          mayChange && !WORD_EXCEL_TYPES.includes(doc.docType)
            ? h('button', { type: 'button', class: 'btn btn-danger', onclick: () => deleteDocument(doc) }, icon('trash'), t('documents.deleteDocument'))
            : null)),
      mayUpload ? card(t('documents.addFiles'), h('div', { class: 'stack' },
        h('div', { class: 'form-grid' }, field(t('documents.file'), fileInput), field(t('documents.note'), note),
          h('div', { class: 'field' }, h('span', { class: 'label', text: ' ' }), uploadBtn)),
        h('p', { class: 'muted small', text: several ? t('documents.addFilesHint') : t('documents.firstFileHint') }))) : null,
      h('div', { class: 'section-label', text: t('documents.versions') }),
      dataTable([
        { key: 'v', label: t('documents.fields.version'), num: true, render: (v) => String(v.versionNo) },
        { key: 'f', label: t('documents.fields.fileName'), render: (v) => h('span', {}, h('span', { dir: 'auto', text: v.fileName }),
          v.versionNo === doc.currentVersion ? h('span', { class: 'badge c-green no-dot doc-current', text: t('documents.current') }) : null) },
        { key: 'n', label: t('documents.note'), render: (v) => v.note },
        { key: 's', label: t('documents.fields.size'), num: true, render: (v) => size(v.sizeBytes) },
        { key: 'd', label: t('documents.fields.date'), render: (v) => formatDateTime(v.uploadedAt) },
        { key: 'b', label: t('documents.fields.by'), render: (v) => v.uploadedBy },
        { key: 'o', label: '', render: (v) => h('span', { class: 'actions' },
          h('a', { class: 'btn btn-sm', href: fileUrl(doc, v.versionNo), target: '_blank', rel: 'noopener' }, icon('download'), t('documents.open')),
          mayChange && v.versionNo !== doc.currentVersion
            ? h('button', { type: 'button', class: 'btn btn-sm btn-danger', title: t('documents.deleteVersion'), 'aria-label': `${t('documents.deleteVersion')}: ${v.fileName}`, onclick: () => deleteVersion(doc, v) }, icon('trash'))
            : null) },
      ], doc.versions, { empty: t('documents.noFiles') }));
  }
  // The whole document with all its files: hidden for good, kept in the audit history.
  async function deleteDocument(doc) {
    const ok = await confirmDialog({ title: t('documents.deleteDocument'), body: t('documents.deleteDocumentConfirm', { code: doc.code, n: doc.versions.length }), confirmLabel: t('documents.deleteDocument'), danger: true });
    if (!ok) return;
    try { await api.del(`/documents/${doc.id}`, { version: doc.version }); toast(t('documents.documentDeleted')); modal.close(true); changed(); } catch (e) { toast(e.message, true); }
  }
  // An old file (never the current one): hidden for good, kept in the audit history.
  async function deleteVersion(doc, v) {
    const ok = await confirmDialog({ title: t('documents.deleteVersion'), body: t('documents.deleteVersionConfirm', { n: v.versionNo, file: v.fileName }), confirmLabel: t('documents.deleteVersion'), danger: true });
    if (!ok) return;
    try { await api.del(`/documents/${doc.id}/versions/${v.versionNo}`, {}); toast(t('documents.versionDeleted')); changed(); await load(); } catch (e) { toast(e.message, true); }
  }
  load().catch((e) => replace(body, errorBox(e)));
  return modal;
}
