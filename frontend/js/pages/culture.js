// Culture (/culture/references): the library of scanned references. Each scan is a versioned document of the library
// (entity LIBRARY on the server), seen by everyone; adding one needs the "edit documents" permission. The user guides
// and acquisition plans moved to Concept of use and Acquisition (pages/library.js, 7 Dec 2026). "Open" opens the
// document window (components/document-window.js): versions, more files, deleting old files or the reference.
import { api, request } from '../api.js';
import { h, icon, replace } from '../lib/dom.js';
import { name, t } from '../labels.js';
import { formatDate } from '../lib/format.js';
import { dataTable, errorBox, loadingBox, toast } from '../components/ui.js';
import { MAX_BYTES, canAttach, currentFile, openButton } from '../components/attachments.js';
import { formDialog } from './forms.js';

const PAGES = {
  '/culture/references': { key: 'references', docType: 'REFERENCE' },
};
const LIBRARY_ID = '1';

export async function render(container) {
  const page = PAGES[window.location.pathname] || PAGES['/culture/references'];
  const body = h('div');
  container.append(body);
  async function load() {
    replace(body, loadingBox());
    let d;
    try { d = await api.get('/documents', { entityType: 'LIBRARY', type: page.docType }); } catch (e) { replace(body, errorBox(e, load)); return; }
    replace(body,
      h('div', { class: 'page-head' },
        h('div', {}, h('div', { class: 'page-kicker', text: t('culture.title') }), h('h1', { tabindex: '-1', text: t(`culture.${page.key}.title`) }),
          h('div', { class: 'page-sub', text: t(`culture.${page.key}.subtitle`) })),
        canAttach() ? h('button', { type: 'button', class: 'btn btn-primary', onclick: () => addScan(page, load) }, icon('plus'), t('culture.add')) : null),
      dataTable([
        { key: 'title', label: t('culture.fields.title'), render: (doc) => name(doc, 'title') },
        { key: 'file', label: t('culture.fields.file'), render: (doc) => currentFile(doc.latest ? { id: doc.id, fileName: doc.latest.fileName, version: doc.currentVersion } : null) },
        { key: 'date', label: t('culture.fields.date'), render: (doc) => (doc.latest ? formatDate(doc.latest.uploadedAt.slice(0, 10)) : null) },
        { key: 'by', label: t('culture.fields.by'), render: (doc) => (doc.latest ? doc.latest.uploadedBy : null) },
        { key: 'code', label: t('culture.fields.code'), render: (doc) => h('span', { class: 'mono small', text: doc.code }) },
        // The document window: its files, a newer file (records.change unless it has none yet), deleting old files or
        // the reference itself.
        { key: 'open', label: '', render: (doc) => openButton(doc.id, name(doc, 'title'), load) },
      ], d.items, { empty: t(`culture.${page.key}.empty`) }));
  }
  await load();
}

function upload(documentId, file) {
  const form = new FormData();
  form.append('file', file, file.name);
  return request('POST', `/documents/${documentId}/versions`, { form });
}

// A new scan: its title (in one language or both) and the file; the document and its first version are made together.
async function addScan(page, onSaved) {
  formDialog({
    title: t('culture.newTitle', { page: t(`culture.${page.key}.title`) }), size: 'md', values: {},
    spec: [
      { key: 'titleAr', label: t('culture.fields.titleAr'), max: 200, dir: 'rtl', span: true },
      { key: 'titleEn', label: t('culture.fields.titleEn'), max: 200, dir: 'ltr', span: true },
      { key: 'file', label: t('culture.fields.scan'), type: 'file', required: true, span: true },
    ],
    submit: async (data) => {
      const titleAr = data.titleAr || data.titleEn;
      const titleEn = data.titleEn || data.titleAr;
      if (!titleAr) throw new Error(t('culture.needTitle'));
      if (!data.file) throw new Error(t('culture.needFile'));
      if (data.file.size > MAX_BYTES) throw new Error(t('documents.tooBig'));
      const { code } = await api.get('/documents/next-code');
      const doc = await api.post('/documents', { code, docType: page.docType, titleEn, titleAr, entityType: 'LIBRARY', entityId: LIBRARY_ID });
      try { await upload(doc.id, data.file); } catch (e) {
        toast(t('attachments.partly', { list: `${data.file.name}: ${e.message}` }), true);
      }
      return doc;
    },
    onSaved,
  });
}
