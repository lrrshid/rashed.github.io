// The Documents tab of a record (owner, 10 Dec 2026: "the same feature in all the tabs that can receive
// attachments", and yes to projects and assets; then capability models and requirements): the documents linked to the
// record, "+ Document" to add one with its first file (edit.documents and access to the record's department, checked
// on the server), and Open for the document window (components/document-window.js: versions, more files, deleting old
// files or the document). Records without a page of their own (milestones, risks, issues, development opportunities)
// show the same list in a window from the button in their row (documentsButton).
import { api } from '../api.js';
import { h, icon, replace } from '../lib/dom.js';
import { name, t } from '../labels.js';
import { formatDate } from '../lib/format.js';
import { dataTable, errorBox, loadingBox } from '../components/ui.js';
import { DOC_KINDS, MAX_BYTES, canAttach, uploadDocument } from '../components/attachments.js';
import { openDocument } from '../components/document-window.js';
import { openModal } from '../components/modal.js';
import { formDialog } from './forms.js';

// entityType: the record's kind (PROJECT, ASSET, CAPABILITY_MODEL...); code: its code or name, for the dialog title.
export function documentsPanel({ entityType, entityId, code }) {
  const box = h('div', {}, loadingBox());
  async function load() {
    let d;
    try { d = await api.get('/documents', { entityType, entityId }); } catch (e) { replace(box, errorBox(e, load)); return; }
    replace(box,
      canAttach() ? h('div', { class: 'actions' }, h('button', { type: 'button', class: 'btn btn-primary', onclick: () => addDocument(entityType, entityId, code, load) },
        icon('plus'), t('documents.add'))) : null,
      dataTable([
        { key: 'code', label: t('documents.fields.code'), render: (doc) => h('button', { type: 'button', class: 'btn btn-sm btn-ghost mono', text: doc.code, onclick: () => openDocument(doc.id, { onChanged: load }) }) },
        { key: 'title', label: t('documents.fields.title'), render: (doc) => name(doc, 'title') },
        { key: 'type', label: t('documents.fields.type'), render: (doc) => t(`documents.types.${doc.docType}`) },
        { key: 'file', label: t('documents.fields.fileName'), render: (doc) => (doc.latest ? h('span', { dir: 'auto', text: doc.latest.fileName }) : h('span', { class: 'muted small', text: t('documents.noFiles') })) },
        { key: 'version', label: t('documents.fields.version'), num: true, render: (doc) => String(doc.currentVersion) },
        { key: 'date', label: t('documents.fields.date'), render: (doc) => (doc.latest ? formatDate(doc.latest.uploadedAt.slice(0, 10)) : null) },
        { key: 'by', label: t('documents.fields.by'), render: (doc) => (doc.latest ? doc.latest.uploadedBy : null) },
        { key: 'open', label: '', render: (doc) => h('button', { type: 'button', class: 'btn btn-sm', 'aria-label': `${t('documents.open')}: ${doc.code}`, onclick: () => openDocument(doc.id, { onChanged: load }) }, icon('file'), t('documents.open')) },
      ], d.items, { empty: t('documents.noneLinked') }));
  }
  load();
  return box;
}

// The documents of a record shown as a row (a milestone, risk, issue or development opportunity), in a window.
export function documentsButton({ entityType, entityId, code }) {
  return h('button', { type: 'button', class: 'btn btn-sm', title: t('attachments.files'), 'aria-label': `${t('attachments.files')}: ${code}`,
    onclick: () => openModal({ title: t('documents.ofRecord', { code }), body: documentsPanel({ entityType, entityId, code }), size: 'lg' }) }, icon('file'));
}

// A new document of the record: its kind, its title (English, Arabic or both; the file's name if neither) and its
// first file, made together in one request.
function addDocument(entityType, entityId, code, onSaved) {
  formDialog({
    title: t('documents.newFor', { code }), size: 'md', values: { docType: DOC_KINDS[0] },
    spec: [
      { key: 'docType', label: t('documents.fields.type'), type: 'select', required: true, options: DOC_KINDS.map((k) => ({ value: k, label: t(`documents.types.${k}`) })) },
      { key: 'titleEn', label: t('documents.fields.titleEn'), max: 200, dir: 'ltr', span: true },
      { key: 'titleAr', label: t('documents.fields.titleAr'), max: 200, dir: 'rtl', span: true },
      { key: 'file', label: t('documents.file'), type: 'file', required: true, span: true },
    ],
    submit: async (data) => {
      if (!data.file) throw new Error(t('documents.chooseFiles'));
      if (data.file.size > MAX_BYTES) throw new Error(t('documents.tooBig'));
      return uploadDocument(entityType, entityId, data.docType, data.file, { titleEn: data.titleEn, titleAr: data.titleAr });
    },
    onSaved,
  });
}
