// Unit abilities «قدرات الوحدات» (owner, 10 Dec 2026: a green button on the home banner; "when we click in it it show the
// units ... the name should be editable. inside each unit we have key models tab which can import attachments as excel,
// pdf and word, the budget tab which also can import attachments ..., adding capability tab, daily tracking of the
// capability tab, workflow").
//   /units      the units in order under «Unit abilities», each with its figures (the owner's picture, 14 Dec 2026).
//   /units/:id  a unit and its tabs; only the System administrator renames it. Adding a line needs edit.models;
//               changing, moving a capability along the workflow or archiving needs records.change (checked again on
//               the server).
//   /units/:id/capabilities/:capId  a capability being added and its acquisition plan (owner, 14 Dec 2026: "in each
//               adding capability, add the table that I provide, attachment in the red must be considered"): the three
//               phases of the owner's table, its «attachment» cells (slots), its pictures and the plan's chart.
// The files of Key models and Budget are documents of the unit (PDF, Word or Excel), with the agreed rules: adding a
// first file needs edit.documents; newer versions and deleting are in the document window (records.change). The same
// rules hold for a capability's «attachment» cells and pictures.
// A capability is chosen from the capability list (its own tab; owner: "a tab which consist of 11 capability where the
// user can choose from, the admin can add or delete capability from the capability list menu"): only the System
// administrator adds, renames or deletes one (checked again on the server).
import { api } from '../api.js';
import { navigate } from '../router.js';
import { h, icon, replace } from '../lib/dom.js';
import { s } from '../lib/svg.js';
import { canChange, canEdit, isSystemAdmin, lookupList } from '../lib/state.js';
import { name, t } from '../labels.js';
import { formatCount, formatDate, formatMoney, formatPercent, todayInZone } from '../lib/format.js';
import { badge, card, dataTable, errorBox, kpiTile, loadingBox, tabs, toast } from '../components/ui.js';
import { confirmDialog } from '../components/modal.js';
import { ACCEPT, MAX_BYTES, attachAll, attachScan, canAttach, checkFiles, fileUrl, uploadAll, uploadDocument } from '../components/attachments.js';
import { openDocument } from '../components/document-window.js';
import { diff, formDialog } from './forms.js';

const PERMISSION = 'edit.models';
const STAGES = ['REQUEST', 'STUDY', 'APPROVAL', 'ACQUISITION', 'DELIVERY', 'TESTING', 'OPERATIONAL'];
const STATUSES = ['ON_TRACK', 'AT_RISK', 'DELAYED', 'COMPLETED'];
const STATUS_COLORS = { ON_TRACK: 'green', AT_RISK: 'amber', DELAYED: 'red', COMPLETED: 'blue' };
const OFFICE = '.pdf,.doc,.docx,.xls,.xlsx';
// The red «attachment» cells of the owner's table: five in phase one, the receipt and handover form in phase three.
const PHASE1_SLOTS = ['UCAP_PUBLIC_OPINION', 'UCAP_GOLDEN_SAMPLE', 'UCAP_TRIAL_FORM', 'UCAP_TRIAL_REPORT', 'UCAP_DIRECTIVES'];
const HANDOVER = 'UCAP_HANDOVER';
const PICTURES = '.png,.jpg,.jpeg';
const sheetHref = (c) => `/units/${c.unitId}/capabilities/${c.id}`;

export async function render(container, ctx) {
  if (ctx.meta.sheet) await sheetPage(container, ctx);
  else if (ctx.meta.unit) await unitPage(container, ctx);
  else await listPage(container);
}

// ---------------------------------------------------------------- the units, top down

// The owner's picture (14 Dec 2026: "change the illustration graph from branched circle to organized list
// descending"): «Unit abilities» at the top and a line running down to the units in their order, each with its
// figures; the name opens the unit.
async function listPage(container) {
  async function load() {
    replace(container, loadingBox());
    let d;
    try { d = await api.get('/units'); } catch (e) { replace(container, errorBox(e, load)); return; }
    replace(container,
      h('div', { class: 'page-head' }, h('div', {},
        h('h1', { tabindex: '-1', text: t('units.title') }), h('div', { class: 'page-sub', text: t('units.subtitle') }))),
      h('div', { class: 'card unit-flow-card' },
        h('div', { class: 'unit-flow-head' }, icon('grid'), h('span', { text: t('units.core') })),
        h('ol', { class: 'unit-flow' }, d.items.map((u, i) => unitRow(u, i + 1, load)))));
  }
  await load();
}

function unitRow(u, number, reload) {
  const stat = (label, value) => h('span', { class: 'unit-flow-stat' }, h('span', { class: 'muted', text: label }), h('strong', { text: value }));
  return h('li', { class: 'unit-flow-item' },
    h('span', { class: 'unit-flow-no', 'aria-hidden': 'true', text: String(number) }),
    h('div', { class: 'unit-flow-main' },
      h('a', { class: 'unit-flow-name', href: `/units/${u.id}`, text: name(u) }),
      h('span', { class: 'mono small muted', text: u.code })),
    h('div', { class: 'unit-flow-stats' },
      stat(t('units.kpi.keyModels'), formatCount(u.keyModels)),
      stat(t('units.kpi.capabilities'), formatCount(u.capabilities)),
      stat(t('units.kpi.operational'), formatCount(u.operational)),
      stat(t('units.kpi.allocated'), formatMoney(u.budgetAllocated)),
      stat(t('units.kpi.lastUpdate'), u.lastUpdate ? formatDate(u.lastUpdate) : '—')),
    isSystemAdmin() ? h('button', { type: 'button', class: 'btn btn-sm', 'aria-label': `${t('units.rename')}: ${name(u)}`,
      onclick: () => renameUnit(u, reload) }, icon('edit'), t('units.rename')) : null);
}

// Only the System administrator renames a unit (owner, 14 Dec 2026: "only the admin can edit unit names"; the server
// checks it again, security/auth.py require_system_admin).
function renameUnit(u, onSaved) {
  const values = { nameEn: u.nameEn, nameAr: u.nameAr };
  formDialog({
    title: t('units.renameTitle', { name: name(u) }), size: 'md', values, withReason: true,
    spec: [
      { key: 'nameEn', label: t('units.nameEn'), required: true, max: 200, dir: 'ltr', span: true },
      { key: 'nameAr', label: t('units.nameAr'), required: true, max: 200, dir: 'rtl', span: true },
    ],
    submit: (data) => api.patch(`/units/${u.id}`, { ...diff(values, data), version: u.version }),
    onSaved,
  });
}

// ---------------------------------------------------------------- a unit and its tabs

async function unitPage(container, ctx) {
  let tab = ctx.query.tab || 'models';
  async function load() {
    replace(container, loadingBox());
    let u;
    try { u = await api.get(`/units/${ctx.params.id}`); } catch (e) { replace(container, errorBox(e, load)); return; }
    const header = h('div', { class: 'card' }, h('div', { class: 'page-head', style: 'margin:0' },
      h('div', {},
        h('div', { class: 'breadcrumb' }, h('a', { href: '/units', text: t('units.title') }), h('span', { text: ` › ${u.code}` })),
        h('h1', { tabindex: '-1', text: name(u) }),
        h('div', { class: 'page-sub', text: u.code })),
      isSystemAdmin() ? h('div', { class: 'actions' }, h('button', { type: 'button', class: 'btn btn-primary', onclick: () => renameUnit(u, load) },
        icon('edit'), t('units.rename'))) : null));
    const kpis = h('div', { class: 'kpis' },
      kpiTile({ label: t('units.kpi.keyModels'), value: formatCount(u.keyModels.length), onClick: () => go('models') }),
      kpiTile({ label: t('units.kpi.capabilities'), value: formatCount(u.capabilities.length), onClick: () => go('capabilities') }),
      kpiTile({ label: t('units.kpi.operational'), value: formatCount(u.operational), tone: 'green', onClick: () => go('workflow') }),
      kpiTile({ label: t('units.kpi.allocated'), value: formatMoney(u.budgetAllocated), onClick: () => go('budget') }),
      kpiTile({ label: t('units.kpi.spent'), value: formatMoney(u.budgetSpent), onClick: () => go('budget') }),
      kpiTile({ label: t('units.kpi.lastUpdate'), value: u.lastUpdate ? formatDate(u.lastUpdate) : '—', onClick: () => go('daily') }));
    const tabBar = tabs(['models', 'budget', 'catalog', 'capabilities', 'daily', 'workflow'].map((k) => ({ key: k, label: t(`units.tabs.${k}`) })), tab, go);
    const body = h('div', { class: 'stack' });
    replace(container, header, h('div', { class: 'section-label' }), kpis, h('div', { class: 'section-label' }), tabBar, body);
    const view = { models: keyModelsTab, budget: budgetTab, catalog: catalogTab, capabilities: capabilitiesTab, daily: dailyTab, workflow: workflowTab }[tab] || keyModelsTab;
    body.append(...view(u, load));
  }
  function go(k) { tab = k; ctx.setQuery({ tab: k }); load(); }
  await load();
}

const addButton = (label, onClick) => (canEdit(PERMISSION)
  ? h('div', { class: 'actions' }, h('button', { type: 'button', class: 'btn btn-primary', onclick: onClick }, icon('plus'), label)) : null);

// Edit and Archive on a line: records.change.
function lineActions(kind, line, edit, reload) {
  if (!canChange(PERMISSION)) return null;
  return h('span', { class: 'actions' },
    h('button', { type: 'button', class: 'btn btn-sm', 'aria-label': t('units.edit'), title: t('units.edit'), onclick: () => edit(line) }, icon('edit')),
    h('button', { type: 'button', class: 'btn btn-sm', 'aria-label': t('units.archive'), title: t('units.archive'), onclick: async () => {
      const ok = await confirmDialog({ title: t('units.archive'), body: t('units.archiveConfirm'), confirmLabel: t('units.archive') });
      if (!ok) return;
      try { await api.post(`/${kind}/${line.id}/archive`, { archived: true, version: line.version }); toast(t('common.saved')); reload(); } catch (e) { toast(e.message, true); }
    } }, icon('archive')));
}

// Opens a line's form: new (POST with the unit) or edit (PATCH of what changed, with the version and a reason).
function lineForm(kind, u, line, { title, spec, values, toBody = (d) => d }, onSaved) {
  formDialog({
    title, spec, values, size: 'md', withReason: Boolean(line),
    submit: (data) => (line ? api.patch(`/${kind}/${line.id}`, { ...toBody(diff(values, data)), version: line.version })
      : api.post(`/${kind}`, { ...toBody(data), unitId: u.id })),
    onSaved,
  });
}

// The files of a tab: documents of the unit of one kind (PDF, Word or Excel). Add files makes one document per file;
// Open shows its versions, a newer file, deleting old ones or the document (components/document-window.js).
function filesCard(u, docType) {
  const box = h('div', {}, loadingBox());
  async function load() {
    let d;
    try { d = await api.get('/documents', { entityType: 'CAPABILITY_UNIT', entityId: u.id, type: docType }); } catch (e) { replace(box, errorBox(e, load)); return; }
    const input = h('input', { type: 'file', class: 'input', multiple: true, accept: OFFICE, 'aria-label': t('units.addFiles') });
    const add = h('button', { type: 'button', class: 'btn btn-primary', onclick: async () => {
      const files = [...input.files];
      if (!files.length) { toast(t('documents.chooseFiles'), true); return; }
      add.disabled = true;
      const problems = [];
      for (const file of files) {
        if (!/\.(pdf|docx?|xlsx?)$/i.test(file.name)) { problems.push(`${file.name}: ${t('units.onlyOffice')}`); continue; }
        if (file.size > MAX_BYTES) { problems.push(`${file.name}: ${t('documents.tooBig')}`); continue; }
        try { await uploadDocument('CAPABILITY_UNIT', u.id, docType, file); } catch (e) { problems.push(`${file.name}: ${e.message}`); }
      }
      add.disabled = false;
      if (problems.length) toast(problems.join(' · '), true);
      if (files.length > problems.length) toast(t('units.filesAdded', { n: files.length - problems.length }));
      load();
    } }, icon('plus'), t('units.addFiles'));
    replace(box,
      canAttach() ? h('div', { class: 'stack' }, h('div', { class: 'actions' }, input, add), h('p', { class: 'small muted', text: t('units.filesHint') })) : null,
      dataTable([
        { key: 'file', label: t('documents.fields.fileName'), render: (doc) => h('button', { type: 'button', class: 'btn btn-sm btn-ghost', dir: 'auto',
          text: doc.latest ? doc.latest.fileName : doc.code, onclick: () => openDocument(doc.id, { onChanged: load }) }) },
        { key: 'code', label: t('documents.fields.code'), render: (doc) => h('span', { class: 'mono', text: doc.code }) },
        { key: 'version', label: t('documents.fields.version'), num: true, render: (doc) => String(doc.currentVersion) },
        { key: 'date', label: t('documents.fields.date'), render: (doc) => (doc.latest ? formatDate(doc.latest.uploadedAt.slice(0, 10)) : null) },
        { key: 'by', label: t('documents.fields.by'), render: (doc) => (doc.latest ? doc.latest.uploadedBy : null) },
        { key: 'open', label: '', render: (doc) => h('button', { type: 'button', class: 'btn btn-sm', 'aria-label': `${t('documents.open')}: ${doc.code}`,
          onclick: () => openDocument(doc.id, { onChanged: load }) }, icon('file'), t('documents.open')) },
      ], d.items, { empty: t('units.noFiles') }));
  }
  load();
  return card(t('units.files'), box);
}

const modelOptions = () => lookupList('models').filter((m) => !m.archived).map((m) => ({ value: m.id, label: `${m.code} · ${name(m)}` }));
const modelLink = (m) => (m ? h('a', { href: `/models/${m.id}`, text: `${m.code} · ${name(m)}` }) : null);

function keyModelsTab(u, reload) {
  const kind = 'unit-key-models';
  const open = (line) => lineForm(kind, u, line, {
    title: line ? t('units.keyModels.editTitle') : t('units.keyModels.newTitle'),
    values: line ? { modelId: line.model && line.model.id, quantity: line.quantity, notes: line.notes } : {},
    spec: [
      { key: 'modelId', label: t('units.keyModels.model'), type: 'select', required: true, options: modelOptions(), span: true },
      { key: 'quantity', label: t('units.keyModels.quantity'), type: 'number', step: 1 },
      { key: 'notes', label: t('units.keyModels.notes'), type: 'textarea', max: 2000, span: true },
    ],
  }, reload);
  return [
    card(t('units.tabs.models'), h('div', { class: 'stack' }, addButton(t('units.keyModels.add'), () => open(null)), dataTable([
      { key: 'model', label: t('units.keyModels.model'), render: (k) => modelLink(k.model) },
      { key: 'qty', label: t('units.keyModels.quantity'), num: true, render: (k) => (k.quantity === null ? null : formatCount(k.quantity)) },
      { key: 'notes', label: t('units.keyModels.notes'), render: (k) => (k.notes ? h('span', { dir: 'auto', text: k.notes }) : null) },
      { key: 'act', label: '', render: (k) => lineActions(kind, k, open, reload) },
    ], u.keyModels, { empty: t('units.keyModels.none') }))),
    filesCard(u, 'UNIT_KEY_MODELS'),
  ];
}

function budgetTab(u, reload) {
  const kind = 'unit-budget-lines';
  const open = (line) => lineForm(kind, u, line, {
    title: line ? t('units.budget.editTitle') : t('units.budget.newTitle'),
    values: line ? { fiscalYear: line.fiscalYear, titleEn: line.titleEn, titleAr: line.titleAr, allocated: line.allocated, spent: line.spent, notes: line.notes }
      : { fiscalYear: Number(todayInZone().slice(0, 4)) },
    spec: [
      { key: 'fiscalYear', label: t('units.budget.year'), type: 'number', step: 1, required: true },
      { key: 'titleEn', label: t('units.budget.itemEn'), max: 200, dir: 'ltr', span: true },
      { key: 'titleAr', label: t('units.budget.itemAr'), max: 200, dir: 'rtl', span: true },
      { key: 'allocated', label: t('units.budget.allocated'), type: 'number', required: true },
      { key: 'spent', label: t('units.budget.spent'), type: 'number' },
      { key: 'notes', label: t('units.budget.notes'), type: 'textarea', max: 2000, span: true },
    ],
  }, reload);
  return [
    card(t('units.budget.byYear'), dataTable([
      { key: 'year', label: t('units.budget.year'), render: (y) => String(y.year) },
      { key: 'allocated', label: t('units.budget.allocated'), num: true, render: (y) => formatMoney(y.allocated) },
      { key: 'spent', label: t('units.budget.spent'), num: true, render: (y) => formatMoney(y.spent) },
      { key: 'remaining', label: t('units.budget.remaining'), num: true, render: (y) => h('span', { class: y.remaining < 0 ? 'badge c-red no-dot' : '', text: formatMoney(y.remaining) }) },
      { key: 'used', label: '%', num: true, render: (y) => (y.allocated ? formatPercent(Math.round((y.spent / y.allocated) * 100)) : null) },
      { key: 'lines', label: t('units.budget.lines'), num: true, render: (y) => formatCount(y.lines) },
    ], u.budget.years, { empty: t('units.budget.none') })),
    card(t('units.tabs.budget'), h('div', { class: 'stack' }, addButton(t('units.budget.add'), () => open(null)), dataTable([
      { key: 'year', label: t('units.budget.year'), render: (b) => String(b.fiscalYear) },
      { key: 'item', label: t('units.budget.item'), render: (b) => name(b, 'title') },
      { key: 'allocated', label: t('units.budget.allocated'), num: true, render: (b) => formatMoney(b.allocated) },
      { key: 'spent', label: t('units.budget.spent'), num: true, render: (b) => formatMoney(b.spent) },
      { key: 'remaining', label: t('units.budget.remaining'), num: true, render: (b) => formatMoney(b.remaining) },
      { key: 'notes', label: t('units.budget.notes'), render: (b) => (b.notes ? h('span', { dir: 'auto', text: b.notes }) : null) },
      { key: 'act', label: '', render: (b) => lineActions(kind, b, open, reload) },
    ], u.budget.lines, { empty: t('units.budget.none') }))),
    filesCard(u, 'UNIT_BUDGET'),
  ];
}

const stageBadge = (c) => badge(c.stage === 'OPERATIONAL' ? 'green' : 'blue', `${c.stageIndex}/${c.stageCount} · ${t(`units.stages.${c.stage}`)}`);
const statusBadge = (status) => badge(STATUS_COLORS[status], t(`units.statuses.${status}`));
const latestText = (c) => (c.latest ? h('span', { class: 'actions' }, formatDate(c.latest.date), statusBadge(c.latest.status),
  c.latest.progressPct === null ? null : formatPercent(c.latest.progressPct)) : null);

// The capability list's choices; a capability that chose one since deleted keeps it (named so).
const catalogOptions = (catalog, current) => catalog.map((i) => ({ value: i.id, label: name(i) }))
  .concat(current && !catalog.some((i) => i.id === current.id) ? [{ value: current.id, label: `${name(current)} (${t('units.catalog.deleted')})` }] : []);

// A capability being added: chosen from the capability list. A new one also takes phase one of its acquisition plan and
// the files of its «attachment» cells and pictures (owner, 10 Dec 2026: "any insert button must include attachment
// feature"), then opens its plan; phases two and three are filled on the plan (records.change).
function capabilityForm({ unitId, catalog, line, reload, preset = {} }) {
  const isNew = !line;
  const values = line ? { listItemId: line.listItem && line.listItem.id, titleEn: line.titleEn, titleAr: line.titleAr,
    modelId: line.model && line.model.id, quantity: line.quantity, targetDate: line.targetDate, stageCode: line.stage, notes: line.notes }
    : { stageCode: 'REQUEST', ...preset };
  const plan = (key, extra = {}) => ({ key, label: t(`units.plan.${key}`), max: 200, ...extra });
  const spec = [
    { key: 'listItemId', label: t('units.capabilities.listItem'), type: 'select', required: isNew || Boolean(line.listItem),
      options: catalogOptions(catalog, line && line.listItem), span: true },
    { key: 'titleEn', label: t('units.capabilities.nameEn'), max: 200, dir: 'ltr', hint: t('units.capabilities.nameHint') },
    { key: 'titleAr', label: t('units.capabilities.nameAr'), max: 200, dir: 'rtl' },
    { key: 'modelId', label: t('units.capabilities.model'), type: 'select', options: modelOptions(), span: true },
    { key: 'quantity', label: t('units.capabilities.quantity'), type: 'number', step: 1 },
    { key: 'targetDate', label: t('units.capabilities.target'), type: 'date' },
    { key: 'stageCode', label: t('units.capabilities.stage'), type: 'select', required: true, options: STAGES.map((stage, i) => ({ value: stage, label: `${i + 1}. ${t(`units.stages.${stage}`)}` })) },
    { key: 'notes', label: t('units.capabilities.notes'), type: 'textarea', max: 2000, span: true },
    ...(isNew ? [
      { type: 'heading', label: t('units.capabilities.phase1') },
      plan('beneficiary'), plan('components'), plan('projectName'), plan('origin'), plan('localAgent'),
      plan('description', { type: 'textarea', max: 2000, span: true }),
    ] : []),
    ...(isNew && canAttach() ? [
      { type: 'heading', label: t('units.capabilities.attachments') },
      ...PHASE1_SLOTS.map((slot) => ({ key: `file_${slot}`, label: t(`units.plan.slots.${slot}`), type: 'file' })),
      { key: 'pictures', label: t('units.plan.pictures'), type: 'files', accept: PICTURES, span: true, hint: t('units.plan.picturesHint') },
    ] : []),
  ];
  formDialog({
    title: line ? t('units.capabilities.editTitle') : t('units.capabilities.newTitle'), spec, values, withReason: Boolean(line),
    submit: async (data) => {
      const body = { ...data };
      const files = {};
      for (const slot of PHASE1_SLOTS) {
        if (body[`file_${slot}`]) files[slot] = body[`file_${slot}`];
        delete body[`file_${slot}`];
      }
      const pictures = body.pictures || [];
      delete body.pictures;
      if (line) return api.patch(`/unit-capabilities/${line.id}`, { ...diff(values, body), version: line.version });
      checkFiles([...Object.values(files), ...pictures]);
      const saved = await api.post('/unit-capabilities', { ...body, unitId });
      await attachAll('UNIT_CAPABILITY', saved.id, files);
      if (pictures.length) await uploadAll('UNIT_CAPABILITY', saved.id, pictures, 'UCAP_PHOTO');
      return saved;
    },
    onSaved: (saved) => (line ? reload() : navigate(sheetHref(saved))),
  });
}

function capabilitiesTab(u, reload) {
  const kind = 'unit-capabilities';
  const open = (line) => capabilityForm({ unitId: u.id, catalog: u.capabilityList, line, reload });
  return [card(t('units.tabs.capabilities'), h('div', { class: 'stack' }, addButton(t('units.capabilities.add'), () => open(null)), dataTable([
    { key: 'title', label: t('units.capabilities.title'), render: (c) => h('div', {},
      h('a', { href: sheetHref(c), text: name(c, 'title') }),
      c.listItem && name(c.listItem) !== name(c, 'title') ? h('div', { class: 'small muted', text: name(c.listItem) }) : null) },
    { key: 'model', label: t('units.capabilities.model'), render: (c) => modelLink(c.model) },
    { key: 'qty', label: t('units.capabilities.quantity'), num: true, render: (c) => (c.quantity === null ? null : formatCount(c.quantity)) },
    { key: 'target', label: t('units.capabilities.target'), render: (c) => formatDate(c.targetDate) },
    { key: 'stage', label: t('units.capabilities.stage'), render: stageBadge },
    { key: 'plan', label: t('units.capabilities.plan'), num: true, render: (c) => h('a', { href: sheetHref(c), class: 'ucap-plan-link',
      'aria-label': `${t('units.capabilities.openPlan')}: ${name(c, 'title')}` }, icon('file'), formatPercent(c.plan.pct)) },
    { key: 'latest', label: t('units.capabilities.latest'), render: latestText },
    { key: 'act', label: '', render: (c) => lineActions(kind, c, open, reload) },
  ], u.capabilities, { empty: t('units.capabilities.none') })))];
}

// ---------------------------------------------------------------- the capability list

// The capabilities a unit can add, with what this unit chose from each. Choose opens a new capability with it; only the
// System administrator adds, renames or deletes one (for every unit).
function catalogTab(u, reload) {
  const admin = isSystemAdmin();
  const adds = canEdit(PERMISSION);
  const items = u.capabilityList;
  const choose = (item) => capabilityForm({ unitId: u.id, catalog: items, line: null, reload, preset: { listItemId: item.id } });
  return [card(t('units.catalog.title'), h('div', { class: 'stack' },
    h('p', { class: 'small muted', text: t('units.catalog.hint') }),
    admin ? h('div', { class: 'toolbar' }, h('span', { class: 'small muted', text: t('units.catalog.adminHint') }),
      h('button', { type: 'button', class: 'btn btn-primary', onclick: () => itemForm(null, reload) }, icon('plus'), t('units.catalog.add'))) : null,
    items.length ? h('ol', { class: 'unit-catalog' }, items.map((item, i) => h('li', { class: 'unit-catalog-item' },
      h('span', { class: 'unit-flow-no', 'aria-hidden': 'true', text: String(i + 1) }),
      h('div', { class: 'unit-catalog-main' },
        h('strong', { class: 'unit-catalog-name', text: name(item) }),
        h('div', { class: 'unit-catalog-here' }, item.capabilities.length
          ? item.capabilities.map((c) => h('a', { class: 'unit-catalog-cap', href: sheetHref(c) },
            h('span', { text: name(c, 'title') }), stageBadge(c), h('span', { class: 'small muted', text: formatPercent(c.plan.pct) })))
          : h('span', { class: 'small muted', text: t('units.catalog.notInUnit') }))),
      h('div', { class: 'actions' },
        adds ? h('button', { type: 'button', class: 'btn btn-sm btn-primary', 'aria-label': `${t('units.catalog.choose')}: ${name(item)}`,
          onclick: () => choose(item) }, icon('plus'), t('units.catalog.choose')) : null,
        admin ? h('button', { type: 'button', class: 'btn btn-sm', 'aria-label': `${t('units.catalog.rename')}: ${name(item)}`,
          onclick: () => itemForm(item, reload) }, icon('edit'), t('units.catalog.rename')) : null,
        admin ? h('button', { type: 'button', class: 'btn btn-sm btn-danger', 'aria-label': `${t('units.catalog.delete')}: ${name(item)}`,
          onclick: () => deleteItem(item, reload) }, icon('trash'), t('units.catalog.delete')) : null))))
      : h('p', { class: 'muted', text: t('units.catalog.none') })))];
}

function itemForm(item, onSaved) {
  const values = item ? { nameEn: item.nameEn, nameAr: item.nameAr } : {};
  formDialog({
    title: item ? t('units.catalog.renameTitle', { name: name(item) }) : t('units.catalog.newTitle'), size: 'md', values, withReason: Boolean(item),
    spec: [
      { key: 'nameEn', label: t('units.catalog.nameEn'), required: true, max: 200, dir: 'ltr', span: true },
      { key: 'nameAr', label: t('units.catalog.nameAr'), required: true, max: 200, dir: 'rtl', span: true },
    ],
    submit: (data) => (item ? api.patch(`/capability-list/${item.id}`, { ...diff(values, data), version: item.version }) : api.post('/capability-list', data)),
    onSaved,
  });
}

// Deleting archives it: it leaves the list and the choices; the capabilities that chose it keep it.
async function deleteItem(item, reload) {
  const ok = await confirmDialog({ title: t('units.catalog.deleteTitle', { name: name(item) }), body: t('units.catalog.deleteConfirm'),
    confirmLabel: t('units.catalog.delete'), danger: true });
  if (!ok) return;
  try { await api.post(`/capability-list/${item.id}/archive`, { archived: true, version: item.version }); toast(t('common.saved')); reload(); } catch (e) { toast(e.message, true); }
}

function dailyTab(u, reload) {
  const kind = 'unit-daily-logs';
  const capOptions = u.capabilities.map((c) => ({ value: c.id, label: name(c, 'title') }));
  const open = (line) => lineForm(kind, u, line, {
    title: line ? t('units.daily.editTitle') : t('units.daily.newTitle'),
    values: line ? { logDate: line.date, unitCapabilityId: line.capability && line.capability.id, statusCode: line.status, progressPct: line.progressPct, note: line.note }
      : { logDate: todayInZone(), statusCode: 'ON_TRACK' },
    spec: [
      { key: 'logDate', label: t('units.daily.date'), type: 'date', required: true },
      { key: 'statusCode', label: t('units.daily.status'), type: 'select', required: true, options: STATUSES.map((s) => ({ value: s, label: t(`units.statuses.${s}`) })) },
      { key: 'unitCapabilityId', label: t('units.daily.capability'), type: 'select', options: capOptions, span: true },
      { key: 'progressPct', label: t('units.daily.progress'), type: 'number', step: 1 },
      { key: 'note', label: t('units.daily.note'), type: 'textarea', required: true, max: 2000, span: true },
    ],
  }, reload);
  let filter = '';
  const table = h('div');
  const draw = () => replace(table, dataTable([
    { key: 'date', label: t('units.daily.date'), render: (l) => formatDate(l.date) },
    { key: 'cap', label: t('units.daily.capability'), render: (l) => (l.capability ? name(l.capability, 'title') : h('span', { class: 'muted', text: t('units.daily.general') })) },
    { key: 'status', label: t('units.daily.status'), render: (l) => statusBadge(l.status) },
    { key: 'progress', label: t('units.daily.progress'), num: true, render: (l) => (l.progressPct === null ? null : formatPercent(l.progressPct)) },
    { key: 'note', label: t('units.daily.note'), render: (l) => h('span', { dir: 'auto', text: l.note }) },
    { key: 'act', label: '', render: (l) => lineActions(kind, l, open, reload) },
  ], u.dailyLogs.filter((l) => !filter || (l.capability && l.capability.id === filter)), { empty: t('units.daily.none') }));
  const select = h('select', { class: 'select', 'aria-label': t('units.daily.capability'), onchange: (e) => { filter = e.target.value; draw(); } },
    h('option', { value: '', text: t('units.daily.all') }), capOptions.map((o) => h('option', { value: o.value, text: o.label })));
  draw();
  return [card(t('units.tabs.daily'), h('div', { class: 'stack' },
    h('div', { class: 'toolbar' }, addButton(t('units.daily.add'), () => open(null)), u.capabilities.length ? select : null), table))];
}

// The capabilities being added, by stage; the heads move one a stage on or back (a change of its stage).
function workflowTab(u, reload) {
  const movable = canChange(PERMISSION);
  const rtl = document.documentElement.dir === 'rtl';  // the earlier stage is at the start of the row
  const [back, on] = rtl ? ['›', '‹'] : ['‹', '›'];
  const move = async (c, step) => {
    try {
      await api.patch(`/unit-capabilities/${c.id}`, { stageCode: STAGES[STAGES.indexOf(c.stage) + step], version: c.version });
      toast(t('common.saved')); reload();
    } catch (e) { toast(e.message, true); }
  };
  return [card(t('units.tabs.workflow'), h('div', { class: 'stack' },
    h('p', { class: 'small muted', text: t('units.workflow.hint') }),
    h('div', { class: 'unit-board' }, STAGES.map((stage, i) => {
      const here = u.capabilities.filter((c) => c.stage === stage);
      return h('section', { class: 'unit-stage', 'aria-label': t(`units.stages.${stage}`) },
        h('div', { class: 'unit-stage-head' }, h('span', {}, h('span', { class: 'unit-stage-step', text: `${i + 1}. ` }), t(`units.stages.${stage}`)), badge('grey', String(here.length), 'no-dot')),
        here.length ? here.map((c) => h('article', { class: 'unit-card' },
          h('strong', {}, h('a', { href: sheetHref(c), text: name(c, 'title') })),
          c.model ? h('span', { class: 'small muted', text: `${c.model.code} · ${name(c.model)}` }) : null,
          c.latest ? h('span', { class: 'actions small' }, statusBadge(c.latest.status), formatDate(c.latest.date)) : null,
          movable ? h('div', { class: 'unit-card-moves' },
            i > 0 ? h('button', { type: 'button', class: 'btn btn-sm', title: t('units.workflow.previous'), 'aria-label': `${t('units.workflow.previous')}: ${name(c, 'title')}`, onclick: () => move(c, -1) }, back) : h('span'),
            i < STAGES.length - 1 ? h('button', { type: 'button', class: 'btn btn-sm', title: t('units.workflow.next'), 'aria-label': `${t('units.workflow.next')}: ${name(c, 'title')}`, onclick: () => move(c, 1) }, on) : null) : null))
          : h('p', { class: 'small muted', text: t('units.workflow.empty') }));
    }))))];
}

// ---------------------------------------------------------------- a capability's acquisition plan

// The owner's table (14 Dec 2026), phase by phase, beside the plan's chart and the pictures. Each phase is changed from
// its own Edit (records.change); the «attachment» cells take a first file for whoever may add documents, and open
// the document window (newer file, deleting) once attached.
async function sheetPage(container, ctx) {
  async function load() {
    replace(container, loadingBox());
    let c;
    try { c = await api.get(`/unit-capabilities/${ctx.params.capId}`); } catch (e) { replace(container, errorBox(e, load)); return; }
    const unitHref = `/units/${c.unit.id}?tab=capabilities`;
    const edit = async () => {
      try {
        const list = await api.get('/capability-list');
        capabilityForm({ unitId: c.unit.id, catalog: list.items, line: c, reload: load });
      } catch (e) { toast(e.message, true); }
    };
    const header = h('div', { class: 'card' }, h('div', { class: 'page-head', style: 'margin:0' },
      h('div', {},
        h('div', { class: 'breadcrumb' }, h('a', { href: '/units', text: t('units.title') }), h('span', { text: ' › ' }),
          h('a', { href: unitHref, text: name(c.unit) }), h('span', { text: ` › ${t('units.plan.title')}` })),
        h('h1', { tabindex: '-1', text: name(c, 'title') }),
        h('div', { class: 'page-sub actions' }, c.listItem ? h('span', { text: name(c.listItem) }) : null, stageBadge(c),
          c.archived ? badge('grey', t('units.archive'), 'no-dot') : null)),
      h('div', { class: 'actions' },
        h('a', { class: 'btn', href: unitHref, text: t('units.plan.back') }),
        canChange(PERMISSION) && !c.archived ? h('button', { type: 'button', class: 'btn btn-primary', onclick: edit }, icon('edit'), t('units.capabilities.editTitle')) : null)));
    replace(container, header, h('div', { class: 'section-label' }),
      h('div', { class: 'ucap-sheet' },
        h('div', { class: 'ucap-main' }, phaseOne(c, load), phaseTwo(c, load), phaseThree(c, load)),
        h('aside', { class: 'ucap-side' }, planChart(c), picturesCard(c, load))));
  }
  await load();
}

const shown = (v) => (v === null || v === undefined || v === '' ? h('span', { class: 'muted', text: '—' }) : h('span', { dir: 'auto', text: String(v) }));
const pctText = (v) => (v === null || v === undefined ? '—' : formatPercent(v));

function phaseCard(c, n, reload, ...content) {
  const label = t(`units.plan.phase${n}`);
  return h('section', { class: `ucap-phase ucap-phase-${n}`, 'aria-labelledby': `ucap-phase-${n}` },
    h('div', { class: 'ucap-phase-head' }, h('h2', { id: `ucap-phase-${n}`, text: label }),
      canChange(PERMISSION) && !c.archived ? h('button', { type: 'button', class: 'btn btn-sm', 'aria-label': t('units.plan.editTitle', { phase: label }),
        onclick: () => phaseForm(c, n, reload) }, icon('edit'), t('units.edit')) : null),
    ...content,
    h('div', { class: 'ucap-completion' }, h('span', { text: t('units.plan.completion') }),
      h('strong', { class: 'ucap-pct', text: pctText(c.plan[`phase${n}Pct`]) }),
      h('span', { class: 'small muted', text: t('units.plan.share', { pct: c.weights[`phase${n}`] }) })));
}

// An «attachment» cell: the file (red, as in the owner's table) opens its document window; an empty cell takes a first
// file from whoever may add documents.
function slotCell(c, slot, reload) {
  const current = c.attachments[slot];
  const label = t(`units.plan.slots.${slot}`);
  if (current) {
    return h('div', { class: 'ucap-slot' },
      h('button', { type: 'button', class: 'ucap-attachment', title: current.fileName, 'aria-label': `${label}: ${current.fileName}`,
        onclick: () => openDocument(current.id, { onChanged: reload }) }, icon('file'), t('units.plan.attachment')),
      h('a', { class: 'small muted', href: fileUrl(current.id), target: '_blank', rel: 'noopener', dir: 'auto', text: `${current.fileName} · v${current.version}` }));
  }
  if (!canAttach() || c.archived) return h('span', { class: 'ucap-attachment is-missing', text: t('units.plan.notAttached') });
  const input = h('input', { type: 'file', accept: ACCEPT, class: 'slot-input', 'aria-label': label });
  const button = h('button', { type: 'button', class: 'btn btn-sm ucap-attach' }, icon('plus'), t('units.plan.attach'));
  button.addEventListener('click', () => input.click());
  input.addEventListener('change', async () => {
    const file = input.files[0];
    if (!file) return;
    button.disabled = true;
    try { await attachScan('UNIT_CAPABILITY', c.id, slot, file); toast(t('attachments.saved')); reload(); } catch (e) { toast(e.message, true); } finally { button.disabled = false; input.value = ''; }
  });
  return h('div', { class: 'ucap-slot' }, h('span', { class: 'ucap-attachment is-missing', text: t('units.plan.attachment') }), input, button);
}

function phaseOne(c, reload) {
  const p = c.plan;
  const cols = ['beneficiary', 'components', 'projectName', 'description', 'origin', 'localAgent'];
  return phaseCard(c, 1, reload,
    h('div', { class: 'ucap-scroll' }, h('table', { class: 'ucap-table' },
      h('thead', {}, h('tr', {}, h('th', { scope: 'col', text: t('units.plan.no') }), cols.map((k) => h('th', { scope: 'col', text: t(`units.plan.${k}`) })))),
      h('tbody', {}, h('tr', {}, h('td', { class: 'ucap-no', text: c.number ? String(c.number) : '—' }), cols.map((k) => h('td', {}, shown(p[k]))))))),
    h('table', { class: 'ucap-table ucap-slots' }, h('tbody', {}, PHASE1_SLOTS.map((slot) => h('tr', {},
      h('th', { scope: 'row', text: t(`units.plan.slots.${slot}`) }), h('td', {}, slotCell(c, slot, reload)))))));
}

function phaseTwo(c, reload) {
  const p = c.plan;
  const pair = (key, value) => [h('th', { scope: 'row', text: t(`units.plan.${key}`) }), h('td', {}, value)];
  const money = (v) => (v === null || v === undefined ? shown(null) : h('span', { text: formatMoney(v) }));
  const year = p.supplyYear ? String(p.supplyYear) : '…';
  return phaseCard(c, 2, reload,
    h('div', { class: 'ucap-scroll' }, h('table', { class: 'ucap-table ucap-pairs' }, h('tbody', {},
      h('tr', {}, h('th', { scope: 'row', rowspan: '2', text: t('units.plan.projectStatus') }), h('td', { rowspan: '2' }, shown(p.projectStatus)),
        h('th', { scope: 'colgroup', colspan: '2', class: 'ucap-group', text: t('units.plan.contracts') })),
      h('tr', {}, pair('contractManager', shown(p.contractManager))),
      h('tr', {}, pair('contractNo', shown(p.contractNo)), pair('contractStatus', shown(p.contractStatus))),
      h('tr', {}, pair('contractStart', shown(p.contractStart && formatDate(p.contractStart))), pair('projectValue', money(p.projectValue))),
      h('tr', {}, pair('contractEnd', shown(p.contractEnd && formatDate(p.contractEnd))), pair('projectSpent', money(p.projectSpent))),
      h('tr', {}, pair('maintenanceContract', shown(p.maintenanceContract)),
        h('th', { scope: 'row', text: t('units.plan.projectRemaining') }),
        h('td', { class: p.projectRemaining < 0 ? 'ucap-negative' : '' }, money(p.projectRemaining)))))),
    h('div', { class: 'ucap-scroll' }, h('table', { class: 'ucap-table' },
      h('thead', {}, h('tr', {}, h('th', { scope: 'col', text: t('units.plan.supplyPlan') }),
        ['q1', 'q2', 'q3', 'q4'].map((q) => h('th', { scope: 'col', text: t('units.plan.quarterOf', { q: t(`units.plan.quarters.${q}`), year }) })))),
      h('tbody', {}, h('tr', {}, h('td', { class: 'ucap-no', text: p.supplyYear ? String(p.supplyYear) : '—' }),
        ['supplyQ1', 'supplyQ2', 'supplyQ3', 'supplyQ4'].map((k) => h('td', {}, shown(p[k]))))))));
}

function phaseThree(c, reload) {
  const p = c.plan;
  return phaseCard(c, 3, reload,
    h('div', { class: 'ucap-scroll' }, h('table', { class: 'ucap-table' },
      h('thead', {}, h('tr', {}, ['notes', 'handover', 'challenges', 'supplyStatus'].map((k) => h('th', { scope: 'col', text: t(`units.plan.${k}`) })))),
      h('tbody', {}, h('tr', {}, h('td', {}, shown(c.notes)), h('td', {}, slotCell(c, HANDOVER, reload)),
        h('td', {}, shown(p.challenges)), h('td', {}, shown(p.supplyStatus)))))));
}

// The plan's chart (the owner's «Acquisition plan» doughnut): each phase takes its share of the ring, filled as far
// as it is complete; in the middle the plan's completion (each phase's completion times its share).
function planChart(c) {
  const w = c.weights;
  const total = (w.phase1 + w.phase2 + w.phase3) || 100;
  const R = 42;
  const C = 2 * Math.PI * R;
  const arcs = [];
  let offset = 0;
  for (const n of [1, 2, 3]) {
    const len = (w[`phase${n}`] / total) * C;
    const visible = Math.max(len - (len > 3 ? 1.5 : 0), 0);
    const done = visible * Math.min(Math.max(c.plan[`phase${n}Pct`] || 0, 0), 100) / 100;
    const ring = { cx: 60, cy: 60, r: R, 'stroke-dashoffset': String(-offset) };
    arcs.push(s('circle', { ...ring, class: `ucap-arc ucap-arc-${n}`, 'stroke-dasharray': `${visible} ${C}` }));
    if (done > 0) arcs.push(s('circle', { ...ring, class: `ucap-arc-done ucap-arc-${n}`, 'stroke-dasharray': `${done} ${C}` }));
    offset += len;
  }
  const chart = s('svg', { class: 'ucap-donut', viewBox: '0 0 120 120', role: 'img', 'aria-label': `${t('units.plan.overall')}: ${formatPercent(c.plan.pct)}` },
    s('g', { transform: 'rotate(-90 60 60)' }, arcs),
    s('text', { class: 'ucap-donut-pct', x: 60, y: 60, 'text-anchor': 'middle', 'dominant-baseline': 'central' }, formatPercent(c.plan.pct)));
  return h('section', { class: 'card ucap-chart', 'aria-labelledby': 'ucap-chart' },
    h('h2', { id: 'ucap-chart', text: t('units.plan.title') }),
    h('div', { class: 'ucap-chart-body' }, chart,
      h('ul', { class: 'ucap-legend' }, [1, 2, 3].map((n) => h('li', {},
        h('span', { class: `ucap-swatch ucap-arc-${n}`, 'aria-hidden': 'true' }),
        h('span', { class: 'ucap-legend-name', text: t(`units.plan.short.p${n}`) }),
        h('span', { class: 'small muted', text: t('units.plan.share', { pct: w[`phase${n}`] }) }),
        h('strong', { text: pctText(c.plan[`phase${n}Pct`]) }))))),
    h('p', { class: 'small muted', text: `${t('units.plan.overall')}: ${formatPercent(c.plan.pct)}. ${t('units.plan.weightsHint')}` }));
}

// «Pictures» (الصور): PNG or JPEG documents of the capability; a picture opens its document window (replace, delete).
function picturesCard(c, reload) {
  const attach = canAttach() && !c.archived;
  const input = h('input', { type: 'file', class: 'slot-input', multiple: true, accept: PICTURES, 'aria-label': t('units.plan.addPictures') });
  const add = h('button', { type: 'button', class: 'btn btn-sm' }, icon('plus'), t('units.plan.addPictures'));
  add.addEventListener('click', () => input.click());
  input.addEventListener('change', async () => {
    const files = [...input.files];
    if (!files.length) return;
    add.disabled = true;
    const problems = [];
    for (const file of files) {
      if (!/\.(png|jpe?g)$/i.test(file.name)) { problems.push(`${file.name}: ${t('units.plan.onlyPictures')}`); continue; }
      if (file.size > MAX_BYTES) { problems.push(`${file.name}: ${t('documents.tooBig')}`); continue; }
      try { await uploadDocument('UNIT_CAPABILITY', c.id, 'UCAP_PHOTO', file); } catch (e) { problems.push(`${file.name}: ${e.message}`); }
    }
    add.disabled = false;
    input.value = '';
    if (problems.length) toast(problems.join(' · '), true);
    if (files.length > problems.length) toast(t('units.plan.picturesAdded', { n: files.length - problems.length }));
    reload();
  });
  return h('section', { class: 'card ucap-pictures', 'aria-labelledby': 'ucap-pictures' },
    h('div', { class: 'ucap-side-head' }, h('h2', { id: 'ucap-pictures', text: t('units.plan.pictures') }), attach ? [input, add] : null),
    c.pictures.length ? h('div', { class: 'ucap-gallery' }, c.pictures.map((p) => h('button', { type: 'button', class: 'ucap-thumb', title: p.fileName,
      'aria-label': `${t('units.plan.openPicture')}: ${p.fileName}`, onclick: () => openDocument(p.id, { onChanged: reload }) },
    h('img', { src: `${fileUrl(p.id)}?version=${p.version}`, alt: p.fileName, loading: 'lazy' }))))
      : h('p', { class: 'small muted', text: t('units.plan.noPictures') }),
    attach ? h('p', { class: 'small muted', text: t('units.plan.picturesHint') }) : null);
}

// One phase of the plan, changed from its own Edit (records.change; the server checks the dates and percentages).
function phaseForm(c, n, reload) {
  const f = (key, extra = {}) => ({ key, label: t(`units.plan.${key}`), max: 200, ...extra });
  const pct = { key: `phase${n}Pct`, label: t('units.plan.completionPct'), type: 'number', step: 1 };
  const spec = {
    1: [f('beneficiary'), f('components'), f('projectName'), f('origin'), f('localAgent'), pct,
      f('description', { type: 'textarea', max: 2000, span: true })],
    2: [f('projectStatus'), f('contractManager'), f('contractNo', { max: 100 }), f('contractStatus', { max: 500 }),
      f('contractStart', { type: 'date' }), f('contractEnd', { type: 'date' }), f('projectValue', { type: 'number' }),
      f('projectSpent', { type: 'number' }), f('maintenanceContract', { max: 500 }), pct,
      { type: 'heading', label: t('units.plan.supplyPlan') },
      f('supplyYear', { type: 'number', step: 1 }),
      ...['q1', 'q2', 'q3', 'q4'].map((q) => ({ key: `supplyQ${q.slice(1)}`, label: t(`units.plan.quarters.${q}`), max: 200 }))],
    3: [f('supplyStatus', { type: 'textarea', max: 2000, span: true }), f('challenges', { type: 'textarea', max: 2000, span: true }),
      pct, f('notes', { type: 'textarea', max: 2000, span: true })],
  }[n];
  const values = {};
  for (const field of spec) if (field.key) values[field.key] = field.key === 'notes' ? c.notes : c.plan[field.key];
  formDialog({
    title: t('units.plan.editTitle', { phase: t(`units.plan.phase${n}`) }), spec, values, withReason: true,
    submit: (data) => api.patch(`/unit-capabilities/${c.id}`, { ...diff(values, data), version: c.version }),
    onSaved: reload,
  });
}
