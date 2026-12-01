import { $, api, badge, button, details, el, empty, isOfflineBundle, isSharedUnit, percent, toast } from './ui.js';
import { BLOCKS, DIRECTOR_CARDS, LENSES } from './unit-summary.js';

const statusLabels = { candidate: '隔离观察区', canonical: '标准术语', archived: '已归档' };
const lensLabels = new Map(LENSES);
const termGroups = [...Object.entries(DIRECTOR_CARDS), ...BLOCKS.map(([key, name]) => [key.slice(0, 3), name])];
const groupCodes = new Set(termGroups.map(([code]) => code));
const lensByPrefix = { D: 'idea', S: 'shoot', E: 'edit', B: 'aigc' };

function termPlacement(term) {
  const code = (term.card_code || term.block || '').match(/^[A-Z]\d{2}/i)?.[0].toUpperCase() ?? '';
  const lens = lensLabels.has(term.perspective) ? term.perspective :
    (groupCodes.has(code) ? lensByPrefix[code[0]] : '');
  return { code, lens };
}

function describeTerm(term) {
  return [
    el('p', {}, term.definition_zh || '该术语尚未补充释义。'),
    term.aigc_tip ? el('p', { class: 'muted' }, '实操 / ' + term.aigc_tip) : null,
    term.aliases_json.length ? el('p', { class: 'muted' }, '别名 / ' + term.aliases_json.join('、')) : null,
    term.mutex_group ? el('p', { class: 'muted' }, '互斥组 / ' + term.mutex_group) : null,
  ].filter(Boolean);
}

export class Lexicon {
  constructor({ openUnit, onChange }) {
    this.openUnit = openUnit;
    this.onChange = onChange;
    $('#term-status').onchange = () => this.loadTerms();
    $('#term-perspective').onchange = () => this.loadTerms();
    $('#cluster').onclick = () => this.cluster();
    window.addEventListener('resize', () => this.preview());
    document.addEventListener('scroll', () => this.preview(), true);
    $('#merge-form').onsubmit = event => {
      event.preventDefault();
      void this.transition(this.mergeTerm, 'merge', { target_id: Number($('#merge-target').value) });
    };
  }

  load() { return Promise.allSettled([this.loadTerms(true), this.loadPatterns()]); }

  terms(refresh = false) {
    if (refresh || !this.termRequest) {
      const request = api('/ontology').catch(error => {
        if (this.termRequest === request) this.termRequest = null;
        throw error;
      });
      this.termRequest = request;
    }
    return this.termRequest;
  }

  async findTerm(name) {
    const list = await this.terms();
    const query = name.trim().toLowerCase();
    return list.find(item => item.canonical.trim().toLowerCase() === query) ??
      list.find(item => item.status !== 'archived' && item.aliases_json.some(alias => alias.trim().toLowerCase() === query));
  }

  async preview(name, anchor) {
    const output = $('#term-preview');
    this.previewAnchor = anchor;
    output.hidden = true;
    if (!anchor) return;
    try {
      const term = await this.findTerm(name);
      if (!term || this.previewAnchor !== anchor || !anchor.isConnected || !anchor.matches(':hover')) return;
      output.replaceChildren(el('strong', {}, term.canonical), ...describeTerm(term));
      output.hidden = false;
      const origin = anchor.getBoundingClientRect();
      const box = output.getBoundingClientRect();
      output.style.left = Math.max(12, Math.min(origin.left, innerWidth - box.width - 12)) + 'px';
      output.style.top = (origin.bottom + box.height + 14 <= innerHeight
        ? origin.bottom + 6 : Math.max(8, origin.top - box.height - 6)) + 'px';
    } catch { /* A failed lookup remains available in the click dialog. */ }
  }

  async lookup(name) {
    void this.preview();
    const dialog = $('#term-dialog');
    const output = $('#term-detail');
    $('#term-title').textContent = name;
    output.replaceChildren(el('p', { class: 'muted' }, '正在读取术语释义…'));
    dialog.showModal();
    try {
      const term = await this.findTerm(name);
      if (!dialog.open || $('#term-title').textContent !== name) return;
      output.replaceChildren(...(term ? describeTerm(term) : [el('p', {}, '术语库中暂无这条释义。')]));
    } catch (error) { output.replaceChildren(el('p', { class: 'error-text' }, error.message)); }
  }

  async loadTerms(refresh = false) {
    const root = $('#term-list');
    const revision = this.termsRevision = (this.termsRevision ?? 0) + 1;
    try {
      const terms = await this.terms(refresh);
      if (revision !== this.termsRevision) return;
      const status = $('#term-status').value;
      const perspective = $('#term-perspective').value;
      const groups = new Map(termGroups.map(([key, name]) => [key, { name, terms: [] }]));
      groups.set('', { name: '未分组', terms: [] });
      for (const term of terms) {
        if (term.status !== status) continue;
        const { code, lens } = termPlacement(term);
        if (perspective && lens !== perspective) continue;
        (groups.get(code) ?? groups.get('')).terms.push(term);
      }
      const rendered = [];
      for (const [key, group] of groups) {
        if (!group.terms.length) continue;
        rendered.push(el('h3', { class: 'group-title' }, key ? el('span', { class: 'eyebrow' }, key) : null, group.name));
        rendered.push(...group.terms.map(term => this.termRecord(term, terms)));
      }
      root.replaceChildren(...(rendered.length ? rendered : [empty('这个分区暂时没有术语。')]));
    } catch (error) { if (revision === this.termsRevision) root.replaceChildren(empty(error.message)); }
  }

  termRecord(term, all) {
    const controls = el('div', { class: 'button-row' });
    if (term.status === 'candidate' && !isOfflineBundle()) {
      controls.append(button('收编转正', () => this.transition(term, 'promote'), 'button primary'),
        button('合并别名', () => this.merge(term, all)), button('归档', () => this.transition(term, 'archive')));
    }
    const examples = term.evidence_unit_ids_json.filter(isSharedUnit);
    const { code, lens } = termPlacement(term);
    const placement = [lensLabels.get(lens), code].filter(Boolean).join(' · ');
    return el('article', { class: 'record' },
      el('header', { class: 'record-head' }, el('h3', {}, term.canonical),
        el('span', { class: 'card-meta-badges' }, badge(statusLabels[term.status]), placement ? badge(placement) : null)),
      describeTerm(term), controls,
      examples.length ? details(term.seen_count + ' 个命中单元', this.exampleLinks(examples)) : null);
  }

  exampleLinks(ids) {
    const links = ids.filter(isSharedUnit);
    return links.length ? el('div', { class: 'button-row' }, links.map(id => button('单元 #' + id, () => this.openUnit(id))))
      : el('p', { class: 'muted' }, '当前片库没有收录例片。');
  }

  merge(term, list) {
    const targets = list.filter(item => item.id !== term.id && item.status !== 'archived');
    if (!targets.length) return toast('需要另一个有效术语作为合并目标。');
    this.mergeTerm = term;
    $('#merge-title').textContent = '合并别名 / ' + term.canonical;
    $('#merge-error').textContent = '';
    $('#merge-target').replaceChildren(...targets.map(item =>
      el('option', { value: item.id }, item.canonical + ' / ' + statusLabels[item.status])));
    $('#merge-dialog').showModal();
  }

  async transition(term, action, json) {
    if (this.transitioning) return;
    this.transitioning = true;
    try {
      await api('/ontology/' + term.id + '/' + action, { method: 'POST', json });
      if ($('#merge-dialog').open) $('#merge-dialog').close();
      await this.loadTerms(true);
      this.onChange();
      toast('术语已更新');
    } catch (error) {
      if ($('#merge-dialog').open) $('#merge-error').textContent = error.message;
      else toast(error.message, true);
    } finally { this.transitioning = false; }
  }

  async loadPatterns() {
    const root = $('#pattern-list');
    const revision = this.patternRevision = (this.patternRevision ?? 0) + 1;
    try {
      const list = await api('/patterns');
      if (revision === this.patternRevision) this.renderPatterns(list);
    } catch (error) { if (revision === this.patternRevision) root.replaceChildren(empty(error.message)); }
  }

  renderPatterns(list) {
    $('#pattern-list').replaceChildren(...(list.length ? list.map(pattern =>
      el('article', { class: 'record' },
        el('header', { class: 'record-head' }, el('h3', {}, pattern.title),
          badge(pattern.trial_count ? '实战胜率 ' + percent(pattern.win_rate) : '待复刻')),
        el('p', {}, pattern.summary),
        el('p', { class: 'record-stats' }, '出现 ' + pattern.unit_ids_json.length + ' 次 / 实战 ' +
          pattern.win_count + ' 胜 / ' + pattern.trial_count + ' 次评分'),
        pattern.terms_json.length ? el('p', { class: 'muted' }, pattern.terms_json.join(' / ')) : null,
        details('例片与证据', this.exampleLinks(pattern.unit_ids_json))))
      : [empty('暂无跨片招式卡。分析多部作品后可触发聚类。')]));
  }

  async cluster() {
    const trigger = $('#cluster');
    trigger.disabled = true;
    trigger.textContent = '正在聚类…';
    this.patternRevision = (this.patternRevision ?? 0) + 1;
    try {
      const patterns = await api('/patterns/cluster', { method: 'POST', json: { use_llm: true } });
      this.renderPatterns(patterns);
      this.onChange();
      toast('聚类完成 / ' + patterns.length + ' 张招式卡');
    } catch (error) { toast(error.message, true); }
    finally {
      trigger.disabled = false;
      trigger.textContent = '↯ 触发招式聚类';
    }
  }
}
