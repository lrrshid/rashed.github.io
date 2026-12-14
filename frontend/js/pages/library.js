// Studies (/studies), Acquisition (/acquisition/plan, /acquisition/mechanism) and Concept of use (/concept-of-use):
// entries that are a Word or Excel file or a paragraph written here and kept as a note, each with an optional
// reference number; a concept-of-use entry may name the capability it explains (what it is, how to use it).
// Server: services/library_service.py. Everyone sees them; adding needs "edit documents", changing, archiving or a
// new file version also needs records.change. The culture library's user guides and acquisition plans moved here, so
// their old addresses lead here too.
import { api, request } from '../api.js';
import { debounce, h, icon, replace } from '../lib/dom.js';
import { lookupList } from '../lib/state.js';
import { name, t } from '../labels.js';
import { formatDate } from '../lib/format.js';
import { card, dataTable, errorBox, loadingBox, toast } from '../components/ui.js';
import { MAX_BYTES, canAttach, canReplace, fileUrl } from '../components/attachments.js';
import { openDocument } from '../components/document-window.js';
import { confirmDialog, openModal } from '../components/modal.js';
import { formDialog } from './forms.js';

const PAGES = {
  '/studies': { section: 'STUDY', slug: 'studies' },
  '/acquisition/plan': { section: 'ACQUISITION_PLAN', slug: 'acquisition-plan' },
  '/acquisition/mechanism': { section: 'ACQUISITION_MECHANISM', slug: 'acquisition-mechanism' },
  '/concept-of-use': { section: 'CONCEPT_OF_USE', slug: 'concept-of-use' },
};
// Earlier addresses of what moved here.
const ALIASES = { '/acquisition': '/acquisition/plan', '/culture/acquisition': '/acquisition/plan', '/culture/guide': '/concept-of-use' };
const WORD_EXCEL = '.docx,.xlsx,.doc,.xls';
const isWordExcel = (file) => /\.(docx|xlsx|doc|xls)$/i.test(file.name);

const models = () => lookupList('models').filter((m) => !m.archived);
const modelOptions = () => models().map((m) => ({ value: m.id, label: `${m.code} · ${name(m)}` }));

export async function render(container, ctx) {
  const path = ALIASES[window.location.pathname] || window.location.pathname;
  if (path !== window.location.pathname) window.history.replaceState(null, '', path);
  const page = PAGES[path] || PAGES['/studies'];
  const concept = page.section === 'CONCEPT_OF_USE';
  const label = (key) => t(`library.sections.${page.section}.${key}`);
  let items = [];
  let query = '';
  let modelFilter = (ctx && ctx.query && ctx.query.model) || '';

  const list = h('div');
  const search = h('input', { class: 'input', type: 'search', placeholder: t('library.search'), 'aria-label': t('library.search') });
  search.addEventListener('input', debounce(() => { query = search.value.trim().toLowerCase(); draw(); }, 150));
  const filter = concept ? h('select', { class: 'select', 'aria-label': t('library.fields.capability') },
    h('option', { value: '', text: t('library.allCapabilities') }),
    modelOptions().map((o) => h('option', { value: o.value, text: o.label, selected: o.value === modelFilter || undefined }))) : null;
  if (filter) filter.addEventListener('change', () => { modelFilter = filter.value; draw(); });
  // Archived entries are kept (never deleted): this shows them again, marked, with a button to restore them.
  let showArchived = Boolean(ctx && ctx.query && ctx.query.archived);
  const archivedBox = h('label', { class: 'checks' },
    h('input', { type: 'checkbox', checked: showArchived || undefined, onchange: (ev) => { showArchived = ev.target.checked; load(); } }),
    t('library.showArchived'));

  container.append(
    h('div', { class: 'page-head' },
      h('div', {}, h('div', { class: 'page-kicker', text: label('kicker') }), h('h1', { tabindex: '-1', text: label('title') }),
        h('div', { class: 'page-sub', text: label('subtitle') })),
      canAttach() ? h('div', { class: 'actions' },
        h('button', { type: 'button', class: 'btn', onclick: () => writeNote(page, null, load) }, icon('edit'), t('library.write')),
        h('button', { type: 'button', class: 'btn btn-primary', onclick: () => uploadFile(page, load) }, icon('plus'), t('library.upload'))) : null),
    h('div', { class: 'toolbar' }, h('div', { class: 'library-filters' }, search, filter, archivedBox)),
    list);

  async function load() {
    replace(list, loadingBox());
    try {
      items = (await api.get(`/library/${page.slug}`, { archived: showArchived || undefined })).items;
      items.sort((a, b) => Number(a.archived) - Number(b.archived));  // archived ones last
    } catch (e) { replace(list, errorBox(e, load)); return; }
    draw();
  }

  function matches(e) {
    if (modelFilter && (!e.model || e.model.id !== modelFilter)) return false;
    if (!query) return true;
    return [e.code, e.titleEn, e.titleAr, e.referenceNo, e.text, e.file && e.file.fileName, e.model && e.model.code,
      e.model && name(e.model)].some((v) => v && String(v).toLowerCase().includes(query));
  }

  function draw() {
    const shown = items.filter(matches);
    if (!concept) { replace(list, table(shown, page, load)); return; }
    // Concept of use: one card per capability, then the entries that name none.
    const groups = new Map();
    for (const e of shown) {
      const key = e.model ? e.model.id : '';
      if (!groups.has(key)) groups.set(key, { model: e.model, entries: [] });
      groups.get(key).entries.push(e);
    }
    if (!groups.size) { replace(list, table([], page, load)); return; }
    const ordered = [...groups.values()].sort((a, b) => (a.model ? 0 : 1) - (b.model ? 0 : 1)
      || (a.model && b.model ? a.model.code.localeCompare(b.model.code) : 0));
    replace(list, h('div', { class: 'stack' }, ordered.map((g) => card(
      g.model ? `${g.model.code} · ${name(g.model)}` : t('library.general'),
      table(g.entries, page, load),
      { actions: g.model ? h('a', { class: 'btn btn-sm', href: `/models/${g.model.id}` }, t('library.openCapability')) : null }))));
  }

  await load();
}

function table(entries, page, reload) {
  return dataTable([
    { key: 'code', label: t('library.fields.code'), render: (e) => h('span', {}, h('span', { class: 'mono small', text: e.code }),
      e.archived ? h('div', {}, h('span', { class: 'badge c-grey no-dot', text: t('common.archived') })) : null) },
    { key: 'title', label: t('library.fields.titleShort'), render: (e) => name(e, 'title') },
    { key: 'ref', label: t('library.fields.referenceShort'), render: (e) => (e.referenceNo ? h('span', { class: 'mono small', dir: 'auto', text: e.referenceNo }) : h('span', { class: 'muted', text: t('common.none') })) },
    { key: 'content', label: t('library.fields.content'), render: (e) => content(e, reload) },
    { key: 'added', label: t('library.fields.added'), render: (e) => h('span', {}, formatDate(e.createdAt.slice(0, 10)), e.createdBy ? h('div', { class: 'muted small', text: e.createdBy }) : null) },
    canReplace() ? { key: 'actions', label: '', render: (e) => actions(e, page, reload) } : null,
  ].filter(Boolean), entries, { empty: t(`library.sections.${page.section}.empty`) });
}

// A file: its link, its version and a button for the document window (its versions, more files, deleting old ones);
// a note: its first words and a button to read it all. An entry may have both.
function content(e, reload) {
  const parts = [];
  if (e.file) {
    parts.push(h('div', { class: 'library-note' },
      h('a', { class: 'slot-file', href: fileUrl(e.file.documentId), target: '_blank', rel: 'noopener' }, icon('file'),
        h('span', { text: e.file.fileName }), h('span', { class: 'muted small', text: ` · v${e.file.version}` })),
      e.archived ? null : h('button', { type: 'button', class: 'btn btn-sm btn-ghost', 'aria-label': `${t('documents.versions')}: ${e.file.fileName}`,
        onclick: () => openDocument(e.file.documentId, { onChanged: reload }) }, t('documents.versions'))));
  }
  if (e.text) {
    const excerpt = e.text.length > 140 ? `${e.text.slice(0, 140)}…` : e.text;
    parts.push(h('div', { class: 'library-note' }, h('span', { class: 'badge c-blue no-dot', text: t('library.note') }),
      h('span', { class: 'library-excerpt', dir: 'auto', text: excerpt }),
      h('button', { type: 'button', class: 'btn btn-sm btn-ghost', onclick: () => readNote(e) }, t('library.read'))));
  }
  return h('div', { class: 'library-content' }, parts);
}

function actions(e, page, reload) {
  const deleteBtn = h('button', { type: 'button', class: 'btn btn-sm btn-danger', 'aria-label': `${t('library.delete')}: ${e.code}`, title: t('library.delete'), onclick: () => remove(e, reload) }, icon('trash'));
  if (e.archived) {
    return h('span', { class: 'actions' }, h('button', { type: 'button', class: 'btn btn-sm', 'aria-label': `${t('common.restore')}: ${e.code}`, onclick: () => restore(e, reload) },
      icon('restore'), t('common.restore')), deleteBtn);
  }
  const input = h('input', { type: 'file', accept: WORD_EXCEL, class: 'slot-input', 'aria-label': t('library.newVersion') });
  const fileBtn = h('button', { type: 'button', class: 'btn btn-sm', title: e.file ? t('library.newVersion') : t('library.addFile') },
    icon(e.file ? 'restore' : 'plus'), e.file ? t('library.newVersion') : t('library.addFile'));
  fileBtn.addEventListener('click', () => input.click());
  input.addEventListener('change', async () => {
    const file = input.files[0];
    input.value = '';
    if (!file) return;
    if (!isWordExcel(file)) { toast(t('library.wrongType'), true); return; }
    if (file.size > MAX_BYTES) { toast(t('documents.tooBig'), true); return; }
    fileBtn.disabled = true;
    try { await sendFile(`/library/entries/${e.id}/file`, file); toast(t('attachments.saved')); reload(); } catch (err) { toast(err.message, true); } finally { fileBtn.disabled = false; }
  });
  return h('span', { class: 'actions' },
    h('button', { type: 'button', class: 'btn btn-sm', 'aria-label': `${t('common.edit')}: ${e.code}`, onclick: () => writeNote(page, e, reload) }, icon('edit')),
    input, fileBtn,
    h('button', { type: 'button', class: 'btn btn-sm', 'aria-label': `${t('common.archive')}: ${e.code}`, title: t('common.archive'), onclick: () => archive(e, reload) }, icon('archive')),
    deleteBtn);
}

function sendFile(path, file, fields = {}) {
  const form = new FormData();
  for (const [k, v] of Object.entries(fields)) if (v !== null && v !== undefined && v !== '') form.append(k, v);
  if (file) form.append('file', file, file.name);
  return request('POST', path, { form });
}

// The fields every entry has: a title, the optional reference number and, in Concept of use, the capability.
function commonSpec(page) {
  return [
    { key: 'title', label: t('library.fields.title'), max: 200, span: true, dir: 'auto' },
    { key: 'referenceNo', label: t('library.fields.referenceNo'), max: 100, dir: 'auto' },
    page.section === 'CONCEPT_OF_USE' ? { key: 'modelId', label: t('library.fields.capabilityOptional'), type: 'select', options: modelOptions() } : null,
  ].filter(Boolean);
}

// One title box: it is kept as the English and the Arabic title (the server fills the one not given).
function titleFields(title) {
  if (!title) return {};
  return /[؀-ۿ]/.test(title) ? { titleAr: title } : { titleEn: title };
}

function uploadFile(page, onSaved) {
  formDialog({
    title: t('library.uploadTitle', { page: t(`library.sections.${page.section}.title`) }), size: 'md', values: {},
    spec: [{ key: 'file', label: t('library.fields.file'), type: 'file', accept: WORD_EXCEL, required: true, span: true }, ...commonSpec(page)],
    submit: async (data) => {
      if (!data.file) throw new Error(t('library.needFile'));
      if (!isWordExcel(data.file)) throw new Error(t('library.wrongType'));
      if (data.file.size > MAX_BYTES) throw new Error(t('documents.tooBig'));
      return sendFile(`/library/${page.slug}`, data.file, { ...titleFields(data.title), referenceNo: data.referenceNo, modelId: data.modelId });
    },
    onSaved,
  });
}

// A new note (entry null), or the details of an entry that exists: its title, reference number, capability and text.
function writeNote(page, entry, onSaved) {
  const values = entry ? { title: name(entry, 'title'), referenceNo: entry.referenceNo, modelId: entry.model ? entry.model.id : '', text: entry.text } : {};
  const textField = { key: 'text', label: t('library.fields.text'), type: 'textarea', max: 10000, span: true, dir: 'auto',
    required: !entry || !entry.file };
  formDialog({
    title: entry ? t('library.editTitle', { code: entry.code }) : t('library.writeTitle', { page: t(`library.sections.${page.section}.title`) }),
    size: 'lg', values, withReason: Boolean(entry),
    spec: [...commonSpec(page), textField],
    submit: async (data) => {
      if (!entry) {
        if (!data.text) throw new Error(t('library.needContent'));
        return sendFile(`/library/${page.slug}`, null, { ...titleFields(data.title), referenceNo: data.referenceNo, modelId: data.modelId, text: data.text });
      }
      const body = { version: entry.version, referenceNo: data.referenceNo, text: data.text, reason: data.reason };
      if (data.title !== values.title) Object.assign(body, data.title ? { titleEn: data.title, titleAr: data.title } : {});
      if (page.section === 'CONCEPT_OF_USE') body.modelId = data.modelId || null;
      return api.patch(`/library/entries/${entry.id}`, body);
    },
    onSaved,
  });
}

// A note in full, as a notebook page.
function readNote(e) {
  openModal({
    title: name(e, 'title'), titleDir: 'auto', size: 'lg',
    body: h('div', { class: 'stack' },
      h('div', { class: 'muted small' }, h('span', { class: 'mono', text: e.code }),
        e.referenceNo ? ` · ${t('library.referenceLabel', { ref: e.referenceNo })}` : '',
        e.model ? ` · ${e.model.code} · ${name(e.model)}` : '',
        ` · ${formatDate(e.createdAt.slice(0, 10))}`, e.createdBy ? ` · ${e.createdBy}` : ''),
      h('div', { class: 'notebook', dir: 'auto', text: e.text })),
  });
}

async function archive(e, reload) {
  const ok = await confirmDialog({ title: t('common.archive'), body: t('library.archiveConfirm', { code: e.code }), confirmLabel: t('common.archive'), danger: true });
  if (!ok) return;
  try { await api.post(`/library/entries/${e.id}/archive`, { archived: true, version: e.version }); toast(t('library.archived')); reload(); } catch (err) { toast(err.message, true); }
}

// Delete (in use or archived): hidden for good, cannot be restored from the screen; the audit history keeps it.
async function remove(e, reload) {
  const ok = await confirmDialog({ title: t('library.delete'), body: t('library.deleteConfirm', { code: e.code }), confirmLabel: t('library.delete'), danger: true });
  if (!ok) return;
  try { await api.del(`/library/entries/${e.id}`, { version: e.version }); toast(t('library.deleted')); reload(); } catch (err) { toast(err.message, true); }
}

async function restore(e, reload) {
  try { await api.post(`/library/entries/${e.id}/archive`, { archived: false, version: e.version }); toast(t('library.restored')); reload(); } catch (err) { toast(err.message, true); }
}
