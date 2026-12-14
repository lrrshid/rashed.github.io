// Document management: versioned documents linked to records. "Open" opens the document window
// (components/document-window.js): add files, open any version, delete old files or the whole document.
import { api } from '../api.js';
import { debounce, h, icon, replace } from '../lib/dom.js';
import { canEdit } from '../lib/state.js';
import { name, t } from '../labels.js';
import { formatDate } from '../lib/format.js';
import { dataTable, errorBox, field, selectEl, loadingBox } from '../components/ui.js';
import { openDocument } from '../components/document-window.js';
import { DOC_KINDS, MAX_BYTES, uploadDocument } from '../components/attachments.js';
import { formDialog } from './forms.js';

export async function render(container, ctx) {
  const filters = { q: ctx.query.q || '', type: ctx.query.type || '', entityType: ctx.query.entityType || '' };
  const list = h('div');
  const editable = canEdit('edit.documents');
  const search = h('input', { class: 'input', type: 'search', value: filters.q, placeholder: t('common.search') });
  search.addEventListener('input', debounce(() => { filters.q = search.value.trim(); save(); load(); }, 300));
  const typeSel = selectEl(Object.keys(t('documents.types')).map((k) => ({ value: k, label: t(`documents.types.${k}`) })), filters.type, { includeEmpty: true });
  typeSel.addEventListener('change', () => { filters.type = typeSel.value; save(); load(); });
  const entSel = selectEl(Object.keys(t('documents.entities')).map((k) => ({ value: k, label: t(`documents.entities.${k}`) })), filters.entityType, { includeEmpty: true });
  entSel.addEventListener('change', () => { filters.entityType = entSel.value; save(); load(); });
  const save = () => ctx.setQuery(filters);
  container.append(
    h('div', { class: 'page-head' }, h('div', {}, h('h1', { tabindex: '-1', text: t('documents.title') }), h('div', { class: 'page-sub', text: t('documents.subtitle') })),
      editable ? h('button', { type: 'button', class: 'btn btn-primary', onclick: () => newDocument(load) }, icon('plus'), t('documents.add')) : null),
    h('div', { class: 'filters' }, h('div', { class: 'field search' }, h('label', { text: t('common.search') }), search),
      field(t('documents.fields.type'), typeSel), field(t('documents.fields.linkedType'), entSel)),
    list);

  async function load() {
    replace(list, loadingBox());
    try {
      const d = await api.get('/documents', { q: filters.q || undefined, type: filters.type || undefined, entityType: filters.entityType || undefined });
      replace(list, dataTable([
        { key: 'code', label: t('documents.fields.code'), render: (doc) => h('button', { type: 'button', class: 'btn btn-sm btn-ghost mono', text: doc.code, onclick: () => openDocument(doc.id, { onChanged: load }) }) },
        { key: 'title', label: t('documents.fields.title'), render: (doc) => name(doc, 'title') },
        { key: 'type', label: t('documents.fields.type'), render: (doc) => t(`documents.types.${doc.docType}`) },
        { key: 'linked', label: t('documents.fields.linked'), render: (doc) => h('a', { href: doc.linked.link, text: `${t(`documents.entities.${doc.linked.type}`)} · ${doc.linked.code}` }) },
        { key: 'version', label: t('documents.fields.version'), num: true, render: (doc) => String(doc.currentVersion) },
        { key: 'date', label: t('documents.fields.date'), render: (doc) => (doc.latest ? formatDate(doc.latest.uploadedAt.slice(0, 10)) : null) },
        { key: 'by', label: t('documents.fields.by'), render: (doc) => (doc.latest ? doc.latest.uploadedBy : null) },
        { key: 'open', label: '', render: (doc) => h('button', { type: 'button', class: 'btn btn-sm', 'aria-label': `${t('documents.open')}: ${doc.code}`, onclick: () => openDocument(doc.id, { onChanged: load }) }, icon('file'), t('documents.open')) },
      ], d.items));
    } catch (e) { replace(list, errorBox(e, load)); }
  }
  await load();
}

// + Document: a document of a project or a capability model with its first file, made together (POST /documents/upload;
// a record's own Documents tab does the same for that record). More files are added from the document window.
async function newDocument(onSaved) {
  const [projects, models] = await Promise.all([api.get('/projects'), api.get('/models')]);
  const records = [...projects.items.map((p) => ({ value: `PROJECT:${p.id}`, label: `${t('documents.entities.PROJECT')} · ${p.code} · ${name(p)}` })),
    ...models.items.map((m) => ({ value: `CAPABILITY_MODEL:${m.id}`, label: `${t('documents.entities.CAPABILITY_MODEL')} · ${m.code} · ${name(m)}` }))];
  formDialog({
    title: t('documents.newTitle'), size: 'md', values: { docType: DOC_KINDS[0] },
    spec: [
      { key: 'docType', label: t('documents.fields.type'), type: 'select', required: true, options: DOC_KINDS.map((k) => ({ value: k, label: t(`documents.types.${k}`) })) },
      { key: 'titleEn', label: t('documents.fields.titleEn'), max: 200, dir: 'ltr', span: true },
      { key: 'titleAr', label: t('documents.fields.titleAr'), max: 200, dir: 'rtl', span: true },
      { key: 'record', label: t('documents.fields.linkedRecord'), type: 'select', required: true, options: records, span: true },
      { key: 'file', label: t('documents.file'), type: 'file', required: true, span: true },
    ],
    submit: async (data) => {
      if (!data.file) throw new Error(t('documents.chooseFiles'));
      if (data.file.size > MAX_BYTES) throw new Error(t('documents.tooBig'));
      const [entityType, entityId] = (data.record || ':').split(':');
      return uploadDocument(entityType, entityId, data.docType, data.file, { titleEn: data.titleEn, titleAr: data.titleAr });
    },
    onSaved: () => onSaved(),
  });
}
