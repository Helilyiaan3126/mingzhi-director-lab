import { $, $$, api, button, debounce, el, empty, isOfflineBundle, toast, unitNumber, updateCardFlags } from './ui.js';
import { Stage } from './stage.js';
import { Inspector } from './inspector.js';
import { Operations } from './operations.js';
import { Lexicon } from './lexicon.js';
import { UnitEdits } from './unit-edits.js';
import { CardsWall } from './cards-wall.js';
import { resolveFourLens } from './unit-summary.js';

const workSelect = $('#work-select');
const searchInput = $('#global-search');
const searchResults = $('#search-results');
const state = { view: 'stage', works: new Map(), units: [] };
if (isOfflineBundle()) document.documentElement.dataset.offline = '1';

const edits = new UnitEdits((id, status) => inspector.updateSave(id, status));
const stage = new Stage((unit, options) => inspector.selectUnit(unit, options));
const inspector = new Inspector({
  edits,
  getWork: () => state.work ?? state.works.get(inspector.unit?.work_id) ?? null,
  getUnits: () => state.units,
  lookupTerm: name => lexicon.lookup(name),
  previewTerm: (name, anchor) => lexicon.preview(name, anchor),
  onFeedback: unit => {
    stage.updateFlags(unit);
    const cardUnit = cardsWall.lastUnits.find(item => item.id === unit.id);
    if (cardUnit && cardUnit !== unit) {
      Object.assign(cardUnit, { user_notes: unit.user_notes, starred: unit.starred, repro_score: unit.repro_score });
    }
    updateCardFlags($('#cards-wall [data-unit="' + unit.id + '"]'), unit);
  },
  onAnalyzed: unit => {
    // The analysis refresh owns the four-lens result, while active editors own their drafts.
    const current = state.units.find(item => item.id === unit.id);
    const card = cardsWall.lastUnits.find(item => item.id === unit.id);
    for (const target of [current, inspector.unit, card]) {
      if (target?.id === unit.id) {
        target.four_lens_view = unit.four_lens_view;
        if (unit.analysis_cards_json !== undefined) target.analysis_cards_json = unit.analysis_cards_json;
        if (unit.terms_json !== undefined) target.terms_json = unit.terms_json;
      }
    }
    if (state.view === 'cards' && cardsWall.mode === 'overview') cardsWall.render(cardsWall.lastUnits, cardsWall.lastMeta);
  },
});

function syncPracticeShortcut() {
  const active = state.view === 'cards' && cardsWall.mode === 'practice';
  const btn = $('#blind-toggle');
  btn.setAttribute('aria-pressed', active);
  btn.textContent = active ? '返回速览' : '✎ 手写对答案';
}

const cardsWall = new CardsWall({
  edits,
  getWorksMap: () => state.works,
  openUnit: (workId, unitId) => jumpTo(workId, unitId),
  onModeChange: () => syncPracticeShortcut(),
  onStarUnit: target => {
    const unit = state.units.find(item => item.id === target.id) ?? target;
    edits.change(unit, { starred: !target.starred });
    inspector.onFeedback(unit);
    if (inspector.unit?.id === unit.id) inspector.renderNotes();
  },
});

const ops = new Operations({
  openWork: id => jumpTo(id),
  onComplete: async ids => {
    await refreshWorks();
    if (ids.has(state.work?.id) && !stage.unit) await selectWork(state.work.id);
    if (state.view === 'cards') void renderCards();
    if (state.view === 'ops') void ops.loadProposals();
  },
  workName: id => state.works.get(id)?.title,
});
const lexicon = new Lexicon({
  openUnit: async id => {
    try {
      const unit = await api('/units/' + id);
      await jumpTo(unit.work_id, id);
    } catch (error) { toast(error.message, true); }
  },
  onChange: () => { if (state.view === 'ops') void ops.loadProposals(); },
});

function setView(view) {
  if (state.view === 'stage' && view !== 'stage') stage.pause();
  if (state.view === 'cards' && view !== 'cards') cardsWall.stopAllPlayback();
  const changed = state.view !== view;
  state.view = view;
  for (const node of $$('nav [data-view]')) {
    if (node.dataset.view === view) node.setAttribute('aria-current', 'page');
    else node.removeAttribute('aria-current');
    $('#view-' + node.dataset.view).hidden = node.dataset.view !== view;
  }
  if (changed) window.scrollTo(0, 0);
  syncPracticeShortcut();
  if (view === 'cards') void renderCards();
  if (view === 'lexicon') void lexicon.load();
  if (view === 'ops') void ops.loadProposals();
}

async function refreshWorks() {
  const works = await api('/works');
  state.works = new Map(works.map(work => [work.id, work]));
  const selected = String(state.work?.id ?? workSelect.value);
  workSelect.replaceChildren(el('option', { value: '' }, works.length ? '选择作品' : '暂无作品'),
    ...works.map(work => el('option', { value: work.id }, work.title)));
  if (state.works.has(Number(selected))) workSelect.value = selected;
  workSelect.disabled = !works.length;
  $('#library-count').textContent = works.length + ' 部作品 / ' +
    works.reduce((total, work) => total + work.unit_count, 0) + ' 个视觉单元';
  return works;
}

let selection = 0;
function prepareUnit(unit, work, units) {
  const prepared = unit.four_lens_view ? { ...unit, four_lens_view: resolveFourLens(unit, work, units) } : unit;
  return edits.overlay(prepared);
}

async function selectWork(id, selectedUnit) {
  const index = ++selection;
  workSelect.value = id || '';
  if (!id) {
    state.work = null;
    state.units = [];
    stage.setWork(null, []);
    if (state.view === 'cards') void renderCards();
    return;
  }
  try {
    if (state.work?.id === id && selectedUnit) {
      const unit = state.units.find(item => item.id === selectedUnit);
      if (unit) {
        stage.choose(unit);
        return;
      }
    }
    const [work, units] = await Promise.all([api('/works/' + id), api('/works/' + id + '/units')]);
    if (index !== selection) return;
    if (!state.works.has(id)) await refreshWorks();
    if (index !== selection) return;
    state.work = work;
    state.works.set(work.id, { ...state.works.get(work.id), ...work });
    state.units = units.map(unit => prepareUnit(unit, work, units));
    workSelect.value = String(id);
    stage.setWork(work, state.units, selectedUnit);
    if (state.view === 'cards') void renderCards();
  } catch (error) {
    if (index !== selection) return;
    workSelect.value = state.work?.id ?? '';
    toast(error.message, true);
  }
}

async function jumpTo(workId, unitId) {
  setView('stage');
  await selectWork(workId, unitId);
}

let searchController;
function hideSearch() {
  searchController?.abort();
  searchResults.hidden = true;
  searchInput.setAttribute('aria-expanded', 'false');
}
async function search() {
  const q = searchInput.value.trim();
  hideSearch();
  if (!q || !$('#search-form').contains(document.activeElement)) return;
  const controller = searchController = new AbortController();
  searchResults.replaceChildren(empty('正在搜索…'));
  searchResults.hidden = false;
  searchInput.setAttribute('aria-expanded', 'true');
  try {
    const hits = await api('/search?' + new URLSearchParams({ q, limit: 20 }), { signal: controller.signal });
    if (controller.signal.aborted || q !== searchInput.value.trim()) return;
    const rows = hits.map(unit => {
      const title = state.works.get(unit.work_id)?.title ?? '作品 #' + unit.work_id;
      const node = button('', () => {
        hideSearch();
        void jumpTo(unit.work_id, unit.id);
      });
      node.append(el('span', {}, title), el('span', { class: 'readout' }, unitNumber(unit)));
      return node;
    });
    searchResults.replaceChildren(...(rows.length ? rows : [empty('没有匹配的视觉单元。')]));
  } catch (error) {
    if (error.name !== 'AbortError') searchResults.replaceChildren(empty(error.message));
  }
}

let cardsRevision = 0;
let cardsController;
const queryCards = debounce(renderCards, 280);
async function renderCards() {
  const revision = ++cardsRevision;
  cardsController?.abort();
  const controller = cardsController = new AbortController();
  if (state.view !== 'cards') return;
  const root = $('#cards-wall');
  const all = $('#cards-scope').value === 'all';
  const q = $('#cards-query').value.trim();
  const onlyStarred = $('#cards-star').checked;
  const onlyHigh = $('#cards-score').checked;
  const kind = $('#cards-kind').value;
  try {
    let units;
    const unitsByWork = new Map(state.work ? [[state.work.id, state.units]] : []);
    if (!all && !state.work) units = [];
    else if (q) {
      const params = new URLSearchParams({ q, limit: 200 });
      if (!all) params.set('work_id', state.work.id);
      units = await api('/search?' + params, { signal: controller.signal });
      const otherWorks = new Set(units.filter(unit => !unit.four_lens_view && !unitsByWork.has(unit.work_id)).map(unit => unit.work_id));
      await Promise.all([...otherWorks].map(async workId => {
        try {
          const list = await api('/works/' + workId + '/units', { signal: controller.signal });
          unitsByWork.set(workId, list.map(unit => prepareUnit(unit, state.works.get(workId), list)));
        } catch (error) {
          if (error.name === 'AbortError') throw error;
        }
      }));
      units = units.map(hit => {
        const neighbors = unitsByWork.get(hit.work_id);
        return neighbors?.find(unit => unit.id === hit.id) ?? prepareUnit(hit, state.works.get(hit.work_id), neighbors ?? units);
      });
    } else if (all) {
      const works = [...state.works.values()].filter(work => work.unit_count > 0);
      await Promise.all(works.filter(work => !unitsByWork.has(work.id)).map(async work => {
        const list = await api('/works/' + work.id + '/units', { signal: controller.signal });
        unitsByWork.set(work.id, list.map(unit => prepareUnit(unit, work, list)));
      }));
      units = works.flatMap(work => unitsByWork.get(work.id));
    } else units = state.units;
    if (revision !== cardsRevision || state.view !== 'cards') return;
    units = units.filter(unit => (!onlyStarred || unit.starred) && (!onlyHigh || unit.repro_score >= 4) &&
      (!kind || unit.unit_type === kind));
    cardsWall.render(units, { q, unitsByWork });
  } catch (error) {
    if (revision === cardsRevision && error.name !== 'AbortError') root.replaceChildren(empty(error.message));
  }
}

for (const node of $$('[data-view]')) node.onclick = () => setView(node.dataset.view);
for (const node of $$('[data-import]')) node.onclick = () => ops.open();
for (const node of $$('[data-close]')) node.onclick = () => node.closest('dialog').close();
workSelect.onchange = () => {
  const id = Number(workSelect.value);
  if (id !== state.work?.id) void selectWork(id);
};
$('#theme-toggle').onclick = () => {
  const root = document.documentElement;
  root.dataset.theme = root.dataset.theme === 'rhodes' ? 'endfield' : 'rhodes';
  try { localStorage.setItem('mz.theme', root.dataset.theme); } catch {}
};
$('#export-share').onclick = async event => {
  const trigger = event.currentTarget;
  const downloads = $('#share-downloads');
  trigger.disabled = true;
  downloads.replaceChildren(el('p', { role: 'status' }, '正在打包工作台与故事板…'));
  $('#share-dialog').showModal();
  try {
    const result = await api('/export-share', { method: 'POST' });
    const link = (url, text) => el('a', { class: 'button', href: url, download: '' }, text);
    downloads.replaceChildren(
      link(result.html_url, '离线工作台 HTML'),
      link(result.overview_url, '作品总览 JPEG'),
      ...result.storyboards.map(item => link(item.url, item.title + ' · 故事板 JPEG')));
  } catch (error) {
    downloads.replaceChildren(el('p', { class: 'error-text', role: 'status' }, error.message));
  } finally { trigger.disabled = false; }
};
$('#blind-toggle').onclick = () => {
  const inPractice = state.view === 'cards' && cardsWall.mode === 'practice';
  if (inPractice) {
    cardsWall.setMode('overview');
  } else {
    cardsWall.setMode('practice');
    setView('cards');
  }
  syncPracticeShortcut();
};
for (const selector of ['#cards-scope', '#cards-star', '#cards-score', '#cards-kind']) $(selector).onchange = renderCards;
$('#cards-query').oninput = queryCards;
const debouncedSearch = debounce(search, 260);
$('#search-form').onsubmit = event => { event.preventDefault(); void search(); };
searchInput.oninput = () => {
  hideSearch();
  debouncedSearch();
};
searchInput.onfocus = () => { if (searchInput.value.trim()) debouncedSearch(); };
$('#search-form').addEventListener('keydown', event => {
  if (event.key === 'Escape') {
    hideSearch();
    searchInput.focus();
  }
  const list = $$('button', searchResults);
  if (searchResults.hidden || !list.length || !['ArrowDown', 'ArrowUp'].includes(event.key)) return;
  event.preventDefault();
  const current = list.indexOf(document.activeElement);
  if (event.key === 'ArrowDown') list[(current + 1) % list.length].focus();
  else (list[current - 1] ?? searchInput).focus();
});
document.addEventListener('pointerdown', event => { if (!event.target.closest('#search-form')) hideSearch(); });
$('#search-form').addEventListener('focusout', event => {
  if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) hideSearch();
});

async function start() {
  try {
    const works = await refreshWorks();
    if (works.length && !state.work) await selectWork((works.find(work => work.unit_count > 0) ?? works[0]).id);
  } catch (error) {
    $('#library-count').textContent = '片库连接失败';
    toast(error.message, true);
  }
  if (!isOfflineBundle()) await ops.loadJobs();
}

void start();
