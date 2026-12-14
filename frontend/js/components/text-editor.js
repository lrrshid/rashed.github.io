// "Edit texts" (owner, 7 Dec 2026): a system administrator changes any text of the website and the change is kept
// for everyone (services/ui_text_service.py, GET/PUT /ui-texts). With the mode on (top bar button, kept for this browser
// tab), the text under the pointer is outlined and a click opens the editor instead of doing what the click would do.
// The clicked text is matched to its label in labels*.js (several labels may share a text: the ones this page uses
// come first); the new text is saved for the interface language, then the page is drawn again with it.
// Texts that are data (names of records, list entries, figures) are not labels: they are changed on their own forms.
import { api } from '../api.js';
import { h, icon, replace } from '../lib/dom.js';
import { language } from '../lib/i18n.js';
import { canEditTexts } from '../lib/state.js';
import { labelIndex, setTextOverrides, t, textOverride, usedLabel } from '../labels.js';
import { openModal } from './modal.js';
import { field, toast } from './ui.js';

const MODE_KEY = 'cpc.textEdit';
const FLASH_KEY = 'cpc.textEditFlash';
// Never intercepted: the editor's own banner and button, dialogs, toasts, Settings > Interface texts (.text-edit-own).
const OWN = '.text-edit-banner, .text-edit-toggle, .text-edit-own, .modal-backdrop, .toasts';

let on = false;
let hovered = null;
let index = null;          // { exact: Map text -> [keys], templates: [{ key, re }], all: Map key -> text }
let changed = new Map();   // `${lang}:${key}` -> row of GET /ui-texts/changed (its version)

const norm = (s) => String(s || '').replace(/\s+/g, ' ').trim();

function stored() {
  try { return window.sessionStorage.getItem(MODE_KEY) === '1'; } catch { return false; }
}
function store(value) {
  try {
    if (value) window.sessionStorage.setItem(MODE_KEY, '1'); else window.sessionStorage.removeItem(MODE_KEY);
  } catch { /* kept for this page only */ }
}

export function textEditing() { return on; }

// After boot (signed in): turn the mode back on if it was on in this tab, and show what the last save said.
export function startTextEditor() {
  try {
    const flash = window.sessionStorage.getItem(FLASH_KEY);
    if (flash) { window.sessionStorage.removeItem(FLASH_KEY); toast(flash); }
  } catch { /* nothing to show */ }
  if (canEditTexts() && stored()) setTextEditing(true);
}

export function setTextEditing(value) {
  const next = Boolean(value) && canEditTexts();
  store(next);
  if (next === on) { drawBanner(); return; }
  on = next;
  document.documentElement.classList.toggle('text-edit-mode', on);
  if (on) {
    document.addEventListener('click', onClick, true);
    document.addEventListener('mouseover', onOver, true);
    document.addEventListener('mouseout', onOut, true);
    loadChanged();
  } else {
    document.removeEventListener('click', onClick, true);
    document.removeEventListener('mouseover', onOver, true);
    document.removeEventListener('mouseout', onOut, true);
    unmark();
  }
  drawBanner();
  for (const btn of document.querySelectorAll('.text-edit-toggle')) btn.setAttribute('aria-pressed', on ? 'true' : 'false');
}

// The top bar button (the System administrator role only).
export function textEditButton() {
  if (!canEditTexts()) return null;
  return h('button', { type: 'button', class: 'btn btn-icon text-edit-toggle', 'aria-label': t('texts.toggle'), title: t('texts.toggle'),
    'aria-pressed': on ? 'true' : 'false', onclick: () => setTextEditing(!on) }, icon('edit'));
}

function drawBanner() {
  const old = document.querySelector('.text-edit-banner');
  if (old) old.remove();
  if (!on) return;
  const bar = document.getElementById('topbar');
  if (!bar) return;
  bar.after(h('div', { class: 'text-edit-banner', role: 'status' },
    icon('edit'), h('span', { text: t('texts.banner') }), ' ',
    h('a', { class: 'btn btn-sm', href: '/settings?tab=texts', text: t('texts.allTexts') }),
    h('button', { type: 'button', class: 'btn btn-sm', text: t('texts.stop'), onclick: () => setTextEditing(false) })));
}

async function loadChanged() {
  try {
    const d = await api.get('/ui-texts/changed');
    changed = new Map(d.items.map((r) => [`${r.lang}:${r.key}`, r]));
  } catch { changed = new Map(); }
}

// ---- which label is this text? ------------------------------------------------------------------------------
function buildIndex() {
  const all = labelIndex();
  const exact = new Map();
  const templates = [];
  const add = (text, key) => {
    const k = norm(text);
    if (!k) return;
    if (!exact.has(k)) exact.set(k, []);
    if (!exact.get(k).includes(key)) exact.get(k).push(key);
  };
  for (const [key, builtIn] of all) {
    const shown = textOverride(key) ?? builtIn;
    add(shown, key);
    if (shown !== builtIn) add(builtIn, key);
    if (/\{\w+\}/.test(shown)) {
      const pattern = norm(shown).split(/\{\w+\}/).map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('.+?');
      if (pattern.replace(/\.\+\?/g, '').trim()) templates.push({ key, re: new RegExp(`^${pattern}$`, 'u') });
    }
  }
  return { exact, templates, all };
}

// The texts a clicked element shows: its own words, its whole text, and what it says to assistive technology.
function textsOf(el) {
  const out = [];
  const own = norm([...el.childNodes].filter((n) => n.nodeType === Node.TEXT_NODE).map((n) => n.textContent).join(' '));
  if (own) out.push(own);
  const whole = norm(el.textContent);
  if (whole && whole.length <= 400) out.push(whole);
  for (const attr of ['placeholder', 'title', 'aria-label', 'alt']) {
    const v = norm(el.getAttribute && el.getAttribute(attr));
    if (v) out.push(v);
  }
  if (el.tagName === 'SELECT' && el.selectedOptions && el.selectedOptions[0]) out.push(norm(el.selectedOptions[0].textContent));
  if (el.tagName === 'INPUT' && ['button', 'submit'].includes(el.type)) out.push(norm(el.value));
  return [...new Set(out)];
}

function keysFor(texts) {
  if (!index) index = buildIndex();
  const found = [];
  const push = (k) => { if (!found.includes(k)) found.push(k); };
  for (const text of texts) (index.exact.get(text) || []).forEach(push);
  if (!found.length) {
    for (const text of texts) for (const tpl of index.templates) if (tpl.re.test(text)) push(tpl.key);
  }
  if (!found.length) {
    // A label inside a longer text ("Active people: 3 · Own departments"): the longest ones first.
    const parts = [];
    for (const text of texts) {
      for (const [key] of index.all) {
        const shown = norm(textOverride(key) ?? index.all.get(key));
        if (shown.length >= 4 && !/\{\w+\}/.test(shown) && text.includes(shown)) parts.push([key, shown.length]);
      }
    }
    parts.sort((a, b) => b[1] - a[1]).slice(0, 12).forEach(([k]) => push(k));
  }
  return found.sort((a, b) => Number(usedLabel(b)) - Number(usedLabel(a)));
}

function candidates(target) {
  let el = target instanceof Element ? target : target.parentElement;
  for (let depth = 0; el && depth < 4 && el !== document.body; depth += 1, el = el.parentElement) {
    const keys = keysFor(textsOf(el));
    if (keys.length) return keys;
  }
  return [];
}

// ---- pointer --------------------------------------------------------------------------------------------------
function unmark() {
  if (hovered) hovered.classList.remove('text-edit-target');
  hovered = null;
}
function onOver(event) {
  const el = event.target;
  if (!(el instanceof Element) || el.closest(OWN)) { unmark(); return; }
  if (!norm(el.textContent) && !el.getAttribute('placeholder') && !el.getAttribute('aria-label')) return;
  unmark();
  hovered = el;
  el.classList.add('text-edit-target');
}
function onOut(event) {
  if (event.target === hovered) unmark();
}
function onClick(event) {
  const el = event.target;
  // Ctrl (⌘ on a Mac) + click does what the click normally does: open a menu, a tab or a page while the mode is on.
  if (!(el instanceof Element) || el.closest(OWN) || event.ctrlKey || event.metaKey) return;
  event.preventDefault();
  event.stopPropagation();
  event.stopImmediatePropagation();
  const keys = candidates(el);
  if (!keys.length) { toast(t('texts.notALabel'), true); return; }
  openTextDialog({ keys });
}

// ---- the editor -----------------------------------------------------------------------------------------------
// keys: the labels the text may be (the first is chosen); lang: the language edited (the interface language unless
// Settings > Interface texts opens a text of the other one). onSaved: instead of drawing the page again.
export async function openTextDialog({ keys, lang = language(), onSaved } = {}) {
  if (!changed.size) await loadChanged();
  const all = labelIndex(lang) || new Map();
  let key = keys[0];
  const choose = keys.length > 1 ? h('select', { class: 'select', 'aria-label': t('texts.which') },
    keys.map((k) => h('option', { value: k, text: `${norm(currentText(k, lang, all)).slice(0, 80)}  ·  ${k}` }))) : null;
  const keyLine = h('div', { class: 'mono muted small', dir: 'ltr' });
  const original = h('div', { class: 'text-edit-original' });
  const placeholders = h('p', { class: 'muted small' });
  const input = h('textarea', { class: 'input', rows: '4', maxlength: '2000', dir: lang === 'ar' ? 'rtl' : 'ltr', 'aria-label': t('texts.newText') });
  const error = h('span', { class: 'error', role: 'alert' });
  const resetBtn = h('button', { type: 'button', class: 'btn', text: t('texts.reset') });
  const saveBtn = h('button', { type: 'button', class: 'btn btn-primary', text: t('common.save') });
  const cancelBtn = h('button', { type: 'button', class: 'btn', text: t('common.cancel') });

  function show() {
    const builtIn = all.get(key);
    const row = changed.get(`${lang}:${key}`);
    keyLine.textContent = key;
    replace(original, h('div', { class: 'muted small', text: t('texts.original') }),
      h('div', { dir: lang === 'ar' ? 'rtl' : 'ltr', text: builtIn ?? t('common.none') }));
    input.value = currentText(key, lang, all) ?? '';
    const names = [...new Set(((builtIn || '').match(/\{\w+\}/g) || []))];
    placeholders.textContent = names.length ? t('texts.placeholders', { list: names.join(' ') }) : '';
    placeholders.hidden = !names.length;
    resetBtn.hidden = !(row && !row.archived);
    error.textContent = '';
  }
  if (choose) choose.addEventListener('change', () => { key = choose.value; show(); });

  const modal = openModal({
    title: t('texts.title'),
    size: 'md',
    body: h('div', { class: 'stack' },
      h('p', { class: 'muted small', text: t(lang === 'ar' ? 'texts.forArabic' : 'texts.forEnglish') }),
      choose ? field(t('texts.which'), choose) : null,
      keyLine, original,
      field(t('texts.newText'), input),
      placeholders, h('div', { class: 'field' }, error)),
    footer: [resetBtn, cancelBtn, saveBtn],
  });
  show();
  input.focus();

  async function done(message) {
    modal.close(true);
    if (onSaved) {
      toast(message);
      await loadChanged();
      setTextOverrides(currentOverrides());   // texts drawn from now on use it; the page itself is drawn again on reload
      index = null;
      onSaved();
      return;
    }
    // Every text of the page was drawn with the old wording: draw it again (the mode stays on in this tab).
    try { window.sessionStorage.setItem(FLASH_KEY, message); } catch { /* the toast is skipped */ }
    window.location.reload();
  }
  cancelBtn.addEventListener('click', () => modal.close(true));
  saveBtn.addEventListener('click', async () => {
    const value = input.value.trim();
    if (!value) { error.textContent = t('texts.empty'); return; }
    const row = changed.get(`${lang}:${key}`);
    saveBtn.disabled = true;
    try {
      const saved = await api.put(`/ui-texts/${lang}/${encodeURIComponent(key)}`, { value, version: row ? row.version : 0 });
      changed.set(`${lang}:${key}`, saved);
      await done(t('texts.saved'));
    } catch (e) {
      error.textContent = (e.fieldErrors && e.fieldErrors[0] && e.fieldErrors[0].message) || e.message;
      if (e.isStale) await loadChanged();
    } finally { saveBtn.disabled = false; }
  });
  resetBtn.addEventListener('click', async () => {
    const row = changed.get(`${lang}:${key}`);
    if (!row) return;
    resetBtn.disabled = true;
    try {
      const saved = await api.post(`/ui-texts/${lang}/${encodeURIComponent(key)}/archive`, { archived: true, version: row.version });
      changed.set(`${lang}:${key}`, saved);
      await done(t('texts.resetDone'));
    } catch (e) {
      error.textContent = e.message;
      if (e.isStale) await loadChanged();
    } finally { resetBtn.disabled = false; }
  });
}

function currentText(key, lang, all) {
  const row = changed.get(`${lang}:${key}`);
  if (row && !row.archived) return row.value;
  return all.get(key);
}

function currentOverrides() {
  const out = {};
  for (const [id, row] of changed) {
    const [lang, ...rest] = id.split(':');
    if (lang === language() && !row.archived) out[rest.join(':')] = row.value;
  }
  return out;
}

// Settings > Interface texts: every label of a language, found by its words or its key.
export function searchLabels(query, lang = language(), limit = 50) {
  const all = labelIndex(lang);
  if (!all) return [];
  const q = norm(query).toLowerCase();
  if (!q) return [];
  const out = [];
  for (const [key, builtIn] of all) {
    const shown = currentText(key, lang, all) ?? builtIn;
    if (key.toLowerCase().includes(q) || norm(shown).toLowerCase().includes(q) || norm(builtIn).toLowerCase().includes(q)) {
      out.push({ key, text: shown, builtIn, changed: shown !== builtIn });
      if (out.length >= limit) break;
    }
  }
  return out;
}

export function changedRows() { return [...changed.values()].filter((r) => !r.archived); }
export async function refreshChanged() { await loadChanged(); return changedRows(); }
