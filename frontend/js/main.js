// Boot: language, session, lookups, shell, routes.
import { api, setCsrfToken, setUnauthenticatedHandler } from './api.js';
import { h, replace } from './lib/dom.js';
import { applyDocumentLanguage, language } from './lib/i18n.js';
import { applyTheme, effectiveTheme, rememberTheme } from './lib/theme.js';
import { setTimeZone } from './lib/format.js';
import { setLookups, setSession, setViewAs, state } from './lib/state.js';
import { loadLanguage, setTextOverrides, t } from './labels.js';
import { startTextEditor } from './components/text-editor.js';
import { renderLogin } from './pages/login.js';
import { route, setNavigateHandler, startRouter } from './router.js';
import { renderSidebar, renderTopbar, setAlertCount } from './shell.js';

route('/', () => import('./pages/dashboard.js'), { nav: 'home' });
route('/analytics', () => import('./pages/dashboard.js'), { nav: 'home', analytics: true });
// Unit abilities: the units around the circle, and a unit's tabs (key models, budget, adding capability, daily tracking,
// workflow).
route('/units', () => import('./pages/units.js'));
route('/units/:id', () => import('./pages/units.js'), { unit: true });
route('/units/:id/capabilities/:capId', () => import('./pages/units.js'), { sheet: true });
route('/capabilities', () => import('./pages/registry.js'));
route('/capabilities/category/:code', () => import('./pages/registry.js'), { category: true });
route('/assets/:id', () => import('./pages/asset.js'));
route('/models/:id', () => import('./pages/model.js'));
route('/requirements/:id', () => import('./pages/requirement.js'));
route('/completion', () => import('./pages/completion.js'));
route('/gaps', () => import('./pages/gaps.js'));
route('/search', () => import('./pages/search.js'));
route('/projects', () => import('./pages/projects.js'));
route('/projects/:id', () => import('./pages/project.js'));
route('/timeline', () => import('./pages/timeline.js'));
route('/gantt', () => import('./pages/timeline.js'));
route('/milestones', () => import('./pages/milestones.js'));
route('/risks', () => import('./pages/risks.js'));
route('/issues', () => import('./pages/issues.js'));
for (const path of ['/testing', '/maintenance', '/ai', '/development', '/decision']) route(path, () => import('./pages/operations.js'));
route('/maintenance/capability', () => import('./pages/operations.js'));
route('/golden-samples', () => import('./pages/golden.js'));
route('/culture/references', () => import('./pages/culture.js'));
// Studies, Acquisition and Concept of use (the user guides and acquisition plans moved there from Culture: their old
// addresses lead to the new pages).
for (const path of ['/studies', '/acquisition', '/acquisition/plan', '/acquisition/mechanism', '/concept-of-use',
  '/culture/guide', '/culture/acquisition']) route(path, () => import('./pages/library.js'));
// User tracking; /user-board was its earlier address (the user board it replaced).
for (const path of ['/user-tracking', '/user-board']) route(path, () => import('./pages/user-tracking.js'));
route('/documents', () => import('./pages/documents.js'));
route('/alerts', () => import('./pages/alerts.js'));
route('/settings', () => import('./pages/settings.js'));
route('/audit', () => import('./pages/settings.js'));
route('/reports', () => import('./pages/reports.js'));

export function registerRoute(path, loader, meta) { route(path, loader, meta); }

async function boot() {
  applyDocumentLanguage();
  // Interface colours (Settings > Appearance) and the interface texts a system administrator changed (components/
  // text-editor.js), both public so the sign-in page has them too; the built-in ones if unreachable.
  const [theme, texts] = await Promise.all([api.get('/appearance').then((d) => d.theme, () => null),
    api.get('/ui-texts').catch(() => null), loadLanguage()]);
  setTextOverrides(texts && texts[language()]);
  rememberTheme(theme);
  applyTheme(effectiveTheme());   // this device's own palette, if one was chosen
  document.title = t('app.name');
  const app = document.getElementById('app');
  setUnauthenticatedHandler(() => window.location.assign('/'));
  let session = null;
  try {
    session = await api.get('/session');
  } catch (error) {
    if (error.status === 401) {
      setViewAs(null);
      const options = await api.get('/session/options');
      app.classList.add('signed-out');
      renderLogin(document.getElementById('main'), options, () => window.location.reload());
      return;
    }
    replace(document.getElementById('main'), h('div', { class: 'error-box', text: error.message }));
    return;
  }
  if (state.viewAs && !session.viewAs) setViewAs(null);  // preview no longer allowed (role changed)
  setCsrfToken(session.csrfToken);
  setTimeZone(session.timezone);
  setSession(session);
  setLookups(await api.get('/lookups'));
  renderTopbar();
  startTextEditor();   // "Edit texts" for system administrators, if they had it on (kept for this browser tab)
  setNavigateHandler(() => { renderSidebar(); document.getElementById('app').classList.remove('nav-open'); });
  startRouter();
  refreshAlertCount();
}

export async function refreshAlertCount() {
  try {
    const data = await api.get('/alerts/count');
    setAlertCount(data.open);
    renderSidebar(data.open);
  } catch { /* the alert centre arrives in a later phase */ }
}

boot();
