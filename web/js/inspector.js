import { $, $$, api, badge, button, copyText, details, download, el, empty, isOfflineBundle, metrics, numeric, readLocal, table, timecode, toast, unitNumber, writeLocal } from './ui.js';
import { physicalMetrics } from './stage.js';
import {
  BLOCKS, LENSES, effectiveBundle, effectiveFullPrompt, firstClause,
  inferUnitMode, lensCards, lensOverviewOverride, resolveFourLens,
} from './unit-summary.js';

export { BLOCKS };
const targets = [
  ['static_asset', '通用静态 + 4 槽'], ['minimax_h3', 'MiniMax H3 四块硬骨'], ['seedance_25', 'SD2.5 多图 + 方块白模'],
];
const saveLabels = { idle: '—', dirty: '待保存', saving: '保存中', saved: '✓ 已保存', error: '保存失败 · 重试' };

function editor(label, value, onInput, attrs = {}) {
  const input = el('textarea', attrs);
  input.value = value ?? '';
  input.oninput = () => onInput(input.value);
  return el('label', { class: 'prompt-editor' }, el('span', {}, label), input);
}

function autoGrow(textarea) {
  textarea.style.height = 'auto';
  textarea.style.height = Math.max(72, textarea.scrollHeight + 2) + 'px';
}

function summaryAction(label, action, attrs) {
  return button(label, event => {
    event.preventDefault();
    event.stopPropagation();
    action();
  }, 'button compact', attrs);
}

function copyIfPresent(text, description) {
  if (!text?.trim()) return toast('暂无内容可复制');
  return copyText(text.trim(), description);
}

function specList(title, value, summarize) {
  const rows = (Array.isArray(value) ? value : [value]).filter(Boolean)
    .map(row => typeof row === 'string' ? row : summarize(row)).filter(Boolean);
  return rows.length ? el('section', {}, el('h4', {}, title), el('ul', {}, rows.map(row => el('li', {}, row)))) : null;
}

function layerSummary(layer) {
  return [layer.role || layer.label || layer.name || layer.id, layer.copy || layer.text, layer.description, layer.treatment]
    .filter(Boolean).join(' · ');
}

function timelineSummary(step) {
  const interval = step.time_range_sec ?? (step.start_sec != null && step.end_sec != null ? [step.start_sec, step.end_sec] : null);
  const timing = interval ? interval.join('–') + 's' : step.frames ? step.frames.join('–') + ' 帧' : '';
  return [timing, step.phase, step.action || step.summary_zh || step.description, step.easing_hyperframes || step.easing_remotion]
    .filter(Boolean).join(' · ');
}

function textSection(heading, content) {
  return el('div', { class: 'copy-block' }, el('h3', {}, heading), el('pre', {}, content || '—'));
}

function seconds(time) { return numeric(time, 3) + ' s'; }

function references(slots) {
  if (!slots.length) return el('p', { class: 'muted' }, '当前编译没有绑定参考图。');
  return table(['槽位', '职责', '参考说明'], slots.map(slot => [
    String(slot.slot), slot.role, slot.guidance_zh ?? slot.label ??
    (slot.unit_id ? '单元 ' + slot.unit_id + (slot.frame_index == null ? '' : ' / 帧 ' + slot.frame_index)
      : slot.optional ? '可选' : '—'),
  ]));
}

function lintReport(issues, blocked = false, message = '') {
  const error = blocked || issues.some(issue => issue.severity === 'error');
  const header = error ? badge('Lint 拦截', 'danger') : issues.length ? badge('Lint 警告', 'signal') : badge('Lint 通过', 'ok');
  return el('div', { class: 'metrics' }, header, message ? el('p', { class: 'error-text' }, message) : null,
    issues.length ? el('ul', { class: 'lint-list' }, issues.map(issue => el('li', {
      class: issue.severity === 'error' ? 'error-text' : '',
    }, issue.message, ' ', el('small', { class: 'muted' }, issue.code)))) : null);
}

function renderResult(result) {
  const sections = [lintReport(result.lint)];
  const slotSection = el('section', {}, el('h3', {}, '参考槽位'), references(result.reference_slots));
  if (result.target === 'minimax_h3') {
    const spec = result.render_spec;
    sections.push(el('section', { class: 'metrics' }, el('h3', {}, '风格技能与帧网格'),
      metrics([['推荐技能', result.style_route], ['基线', result.baseline],
        ['规格', spec.width + ' × ' + spec.height + ' / ' + spec.fps + ' fps'],
        ['帧数', String(spec.frames)], ['输出 / 请求', seconds(spec.duration_sec) + ' / ' + seconds(spec.requested_sec)],
        ['参考尺寸', spec.ref_image_size], ['字数', String([...result.prompt_zh.replace(/\s/g, '')].length)]]),
      result.style_routes.length > 1 ? details('其他可用风格技能', el('p', {}, result.style_routes.slice(1).join(' / '))) : null));
    for (const [heading, text] of Object.entries(result.sections)) sections.push(textSection(heading, text));
    for (const warning of result.warnings) sections.push(el('p', { class: 'muted' }, warning));
    if (result.reference_slots.length) sections.push(slotSection);
    return sections;
  }
  sections.push(el('div', { class: 'prompt-columns' },
    textSection('中文提示词', result.prompt_zh), textSection('English Prompt', result.prompt_en)), slotSection);
  if (result.target === 'static_asset') {
    const remix = result.remix_template;
    sections.push(el('div', { class: 'prompt-columns' },
      textSection('中文换皮模板', remix.template_zh), textSection('English Remix', remix.template_en)),
    el('div', { class: 'metrics' }, metrics([
      ['主体 / 中文', remix.subject.zh], ['主体 / EN', remix.subject.en],
      ['风格 / 中文', remix.style.zh], ['风格 / EN', remix.style.en],
    ])));
  } else {
    const script = result.blocking_script;
    sections.push(el('section', {}, el('h3', {}, '方块白模时间轴'),
      el('p', { class: 'muted' }, '总时长 ' + seconds(script.duration_sec) + ' / ' +
        Object.entries(script.axes).map(([axis, label]) => axis.toUpperCase() + ' ' + label).join(' / ')),
      table(['时间区间', '方块', '坐标起 → 止', '动作'], script.cues.map(cue => [
        seconds(cue.start_sec) + ' – ' + seconds(cue.end_sec), cue.actor,
        cue.from_xyz.join(', ') + ' → ' + cue.to_xyz.join(', '), cue.action,
      ])), details('白模对象与相机',
        table(['对象', '几何', '尺寸'], script.shapes.map(shape => [shape.id, shape.geometry, shape.size.join(' × ')])),
        el('p', {}, script.camera.instruction), table(['时刻', '机位', '注视点'], script.camera.keyframes.map(frame => [
          seconds(frame.time_sec), frame.position.join(', '), frame.look_at.join(', '),
        ])))));
  }
  return sections;
}

function normalizedOverview(unit, work, patch = {}) {
  const current = unit.overview_json ?? {};
  return {
    mode: inferUnitMode(unit, work),
    summary_zh: '',
    full_prompt_zh: '',
    full_prompt_en: '',
    bundle_zh: '',
    ...current,
    ...patch,
    overviews: { ...current.overviews, ...patch.overviews },
  };
}

export class Inspector {
  constructor({ edits, getWork, getUnits, lookupTerm, previewTerm, onFeedback, onAnalyzed }) {
    this.edits = edits;
    this.getWork = getWork ?? (() => null);
    this.getUnits = getUnits ?? (() => []);
    this.lookupTerm = lookupTerm;
    this.previewTerm = previewTerm;
    this.onFeedback = onFeedback;
    this.onAnalyzed = onAnalyzed;
    this.analyzing = new Set();
    this.target = 'static_asset';
    this.remixes = new Map();
    this.compiles = new Map();
    this.compiling = new Set();
    this.compileVersion = new Map();
    this.tabs = $$('.inset-tabs [role=tab]');
    for (const [index, tab] of this.tabs.entries()) {
      tab.onclick = () => this.activateTab(index);
      tab.onkeydown = event => {
        const next = { ArrowLeft: (index + 2) % 3, ArrowRight: (index + 1) % 3, Home: 0, End: 2 }[event.key];
        if (next == null) return;
        event.preventDefault();
        this.activateTab(next);
        this.tabs[next].focus();
      };
    }
    $('#save-state').onclick = () => { if (this.unit) void edits.flush(this.unit.id).catch(error => toast(error.message, true)); };
    $('.inspector-scroll').addEventListener('focusout', () => {
      setTimeout(() => {
        if (this.followingUnit && !this.isEditing()) {
          this.setUnit(this.followingUnit);
          this.followingUnit = null;
        }
      }, 0);
    });
  }

  activateTab(index) {
    this.tabs.forEach((tab, i) => {
      tab.tabIndex = i === index ? 0 : -1;
      tab.setAttribute('aria-selected', i === index);
      document.getElementById(tab.getAttribute('aria-controls')).hidden = i !== index;
    });
    if (index === 0) this.resizeOverview?.();
  }

  isEditing() {
    return !!document.activeElement?.closest('.inspector-scroll textarea:not([readonly]), .inspector-scroll input[type="text"]');
  }

  selectUnit(unit, { follow, retain } = {}) {
    if (follow && this.isEditing()) {
      this.followingUnit = unit;
      return;
    }
    this.followingUnit = null;
    this.setUnit(unit, { retain });
  }

  setUnit(unit, { retain = false } = {}) {
    if (retain && this.unit?.id === unit?.id) {
      this.unit = unit;
      return;
    }
    const work = this.getWork();
    const workId = work?.id ?? unit?.work_id;
    if (workId !== this.lensWorkId || !this.currentLens) {
      this.lensWorkId = workId;
      this.currentLens = Number(work?.track) === 2 ? 'idea' : 'aigc';
    }
    this.unit = unit;
    const number = unit ? unitNumber(unit) : '—';
    $('#inspector-unit').textContent = number;
    $('#unit-kind').textContent = unit ? (unit.unit_type === 'still' ? '静态视觉单元' : '视频镜头') : '视觉单元';
    this.updateSave(unit?.id, unit ? this.edits.status(unit.id) : 'idle');
    this.renderLego();
    this.renderCompiler();
    this.renderNotes();
    $('.inspector-scroll').scrollTop = 0;
  }

  updateSave(id, status) {
    if (this.unit?.id !== id) return;
    const node = $('#save-state');
    node.textContent = saveLabels[status];
    node.dataset.state = status;
    node.disabled = status !== 'error';
  }

  remix(unit) {
    if (!this.remixes.has(unit.id)) {
      this.remixes.set(unit.id, readLocal('mz.remix.' + unit.id, { locks: {}, enabled: {}, overrides: {} }));
    }
    return this.remixes.get(unit.id);
  }

  saveRemix(unit) {
    writeLocal('mz.remix.' + unit.id, this.remix(unit));
    this.invalidateResult(unit);
  }

  invalidateResult(unit) {
    this.compileVersion.set(unit.id, (this.compileVersion.get(unit.id) ?? 0) + 1);
    this.compiles.set(unit.id, {});
    if (this.unit?.id === unit.id) this.showResult();
  }

  renderLego() {
    const root = $('#drawer-lego');
    const unit = this.unit;
    this.refreshLens = null;
    this.updateLensToolbar = null;
    this.resizeOverview = null;
    this.bundleNotes = null;
    if (!unit) {
      root.replaceChildren(empty('选择视觉单元，查看镜头概况、要素拆解和提示词。'));
      return;
    }

    const work = this.getWork();
    const panels = new Map();
    let visible;
    let view = resolveFourLens(unit, work, this.getUnits());
    const summary = this.bundleSection(unit, work, () => updateOverview());
    const deep = button('✨ 深度四视角', () => void this.analyzeLenses(unit), 'button compact lens-analyze', { 'data-online-only': true });
    const tabs = LENSES.map(([lens, label]) => [lens, label, button('', () => showLens(lens), 'button compact lens-tab')]);
    const toolbar = el('div', { class: 'lens-tabs', role: 'group', 'aria-label': '镜头视角' },
      tabs.map(([, , tab]) => tab), deep);

    const updateToolbar = () => {
      const aigc = new Set(lensCards(view, 'aigc').map(card => card.type_id ?? card.id));
      for (const [lens, label, tab] of tabs) {
        const count = lens === 'aigc'
          ? BLOCKS.filter(([key], index) => (index < 7 || unit.unit_type === 'shot') &&
            (unit.lego_blocks_json?.[key] || aigc.has(key.slice(0, 3)))).length
          : lensCards(view, lens).length;
        tab.textContent = label + ' (' + count + ')';
        tab.setAttribute('aria-pressed', lens === this.currentLens);
      }
      deep.disabled = this.analyzing.has(unit.id);
      deep.textContent = deep.disabled ? '正在精拆…' : '✨ 深度四视角';
    };

    const updateOverview = () => {
      if (view.source === 'projected') view = resolveFourLens(unit, work, this.getUnits());
      visible.overview.sync(view);
    };

    const showLens = lens => {
      if (visible?.lens === lens) return;
      this.currentLens = lens;
      const scroll = $('.inspector-scroll');
      const scrollTop = scroll.scrollTop;
      if (visible) {
        visible.overview.finish();
        visible.overview.node.remove();
        visible.elements.remove();
      }
      const label = LENSES.find(([key]) => key === lens)[1];
      const overview = panels.get(lens)?.overview ?? this.lensOverviewSection(unit, work, lens, label, () => summary.syncBundle());
      const elements = panels.get(lens)?.elements ?? this.lensElementsSection(unit, view, lens, label);
      panels.set(lens, { overview, elements });
      visible = { lens, overview, elements };
      summary.node.before(overview.node, elements);
      overview.sync(view);
      updateToolbar();
      scroll.scrollTop = scrollTop;
    };

    root.replaceChildren(toolbar, summary.node);
    showLens(this.currentLens);
    this.resizeOverview = () => visible.overview.resize();
    this.refreshLens = () => {
      view = resolveFourLens(unit, work, this.getUnits());
      for (const lens of panels.keys()) {
        if (lens !== this.currentLens) panels.delete(lens);
      }
      const scroll = $('.inspector-scroll');
      const scrollTop = scroll.scrollTop;
      const label = LENSES.find(([key]) => key === this.currentLens)[1];
      const next = this.lensElementsSection(unit, view, this.currentLens, label, visible.elements);
      visible.elements.replaceWith(next);
      visible.elements = next;
      panels.get(this.currentLens).elements = next;
      visible.overview.sync(view);
      updateToolbar();
      summary.syncBundle();
      scroll.scrollTop = scrollTop;
    };
    this.updateLensToolbar = updateToolbar;
  }

  lensOverviewSection(unit, work, lens, label, onChange) {
    const blocks = unit.lego_blocks_json ?? {};
    const p = unit.physics_json ?? {};
    const b05 = blocks.B05_composition_optics ?? {};
    const tempLabel = { warm: '偏暖', neutral: '中性', cool: '偏冷' }[p.temperature];
    const metaChips = [
      p.aspect_ratio,
      unit.unit_type === 'shot' && Number.isFinite(unit.end_sec - unit.start_sec)
        ? numeric(unit.end_sec - unit.start_sec, 2) + 's' : (p.width && p.height ? p.width + '×' + p.height : ''),
      b05.shot_size, b05.focal_feel, b05.camera_angle, tempLabel,
    ].filter(Boolean).map(value => badge(value));
    const origin = badge('');
    const overviewText = el('p', { class: 'overview-text' });
    const input = el('textarea', {
      class: 'overview-textarea', rows: 3, hidden: true, 'aria-label': label + '镜头概况',
      placeholder: '留空时恢复自动提炼',
    });
    let editing = false;
    let currentView;
    let overview = '';
    const storeOverview = value => {
      this.edits.change(unit, { overview_json: normalizedOverview(unit, work, { overviews: { [lens]: value } }) });
      sync(currentView, editing);
      onChange();
    };
    const reset = button('↺ 恢复提炼', () => {
      storeOverview('');
      input.value = overview;
      resize();
    }, 'button compact');
    const edit = summaryAction('编辑', () => {
      editing = !editing;
      if (editing) node.open = true;
      sync(currentView);
      if (editing) input.focus();
    });
    const copy = summaryAction('复制', () => void copyIfPresent(overview, '已复制镜头概况'));
    const node = el('details', { class: 'stage-section overview-panel', open: true },
      el('summary', { class: 'section-fold-head' },
        el('span', { class: 'section-fold-title' }, el('span', { class: 'eyebrow' }, '01 / '),
          el('b', {}, '镜头概况 · ' + label), origin),
        el('span', { class: 'button-row' }, edit, copy)),
      el('div', { class: 'section-fold-body' },
        el('div', { class: 'overview-subbar' }, el('div', { class: 'overview-meta' }, metaChips), reset),
        overviewText, input));

    const resize = () => { if (editing && node.open) autoGrow(input); };
    const sync = (view, preserveInput = false) => {
      currentView = view;
      const custom = lensOverviewOverride(unit, lens);
      const edited = !!custom.trim();
      overview = edited ? custom : view.auto_overviews?.[lens] ?? view.overviews?.[lens] ?? '';
      const modelUsed = view.source === 'deep_v1' ? (view.model_used || '') : (unit.lego_model_used || '');
      const repairedBy = view.source === 'deep_v1' ? (view.repaired_by || '') : '';
      const analyzedAt = view.source === 'deep_v1' ? (view.analyzed_at || '') : '';
      const provenanceParts = [
        modelUsed ? '模型：' + modelUsed : '',
        repairedBy ? 'JSON修复：' + repairedBy : '',
        analyzedAt ? '时间：' + analyzedAt : '',
      ].filter(Boolean);
      if (edited) {
        origin.textContent = '已编辑';
      } else if (view.source === 'deep_v1') {
        origin.textContent = modelUsed ? 'AI 精拆 · ' + modelUsed : 'AI 精拆';
      } else {
        origin.textContent = modelUsed ? '自动拼合 · ' + modelUsed : '自动拼合';
      }
      origin.title = provenanceParts.length
        ? (edited ? '底层来源｜' : '') + provenanceParts.join(' ｜ ')
        : (view.source === 'deep_v1' ? 'AI 精拆（无模型记录）' : '基于旧积木自动拼合（未记录模型）');
      origin.classList.toggle('ok', edited);
      reset.hidden = !edited;
      edit.textContent = editing ? '完成' : '编辑';
      edit.setAttribute('aria-pressed', editing);
      overviewText.hidden = editing;
      input.hidden = !editing;
      overviewText.textContent = overview || '暂无拆解概况。';
      overviewText.classList.toggle('muted', !overview);
      if (!preserveInput && document.activeElement !== input) input.value = overview;
      resize();
    };
    input.oninput = () => storeOverview(input.value);
    return { node, sync, resize, finish: () => { editing = false; sync(currentView); } };
  }

  lensElementsSection(unit, view, lens, label, previous) {
    const active = lensCards(view, lens);
    const blocks = unit.lego_blocks_json ?? {};
    const cards = lens === 'aigc' ? BLOCKS.map(([key, name], index) => {
      const card = active.find(item => (item.type_id ?? item.id) === key.slice(0, 3));
      const videoOnly = index >= 7 && unit.unit_type === 'still';
      const block = blocks[key] ?? (card && {
        summary_zh: card.observation_zh, prompt_zh: card.takeaway_zh, terms: card.terms,
      });
      return this.elementCard(key, name, videoOnly ? null : block, videoOnly);
    }) : active.map(card => this.directorCard(unit, card));

    if (previous) {
      const open = new Set($$('.element-card[open]', previous).map(card => card.dataset.cardCode));
      for (const card of cards) card.open = open.has(card.dataset.cardCode);
    }
    const terms = new Set(active.flatMap(card => card.terms ?? []));
    if (lens === 'aigc') {
      for (const [key] of BLOCKS.slice(0, unit.unit_type === 'still' ? 7 : undefined)) {
        for (const term of blocks[key]?.terms ?? []) terms.add(term);
      }
    }
    const toggleCards = open => {
      node.open = true;
      for (const card of cards) card.open = open;
    };
    const note = lens === 'edit' && view.e04_status !== 'active'
      ? el('span', { class: 'badge', title: view.e04_note }, view.e04_status === 'subtitle_only' ? '仅对白字幕' : '无复杂包装')
      : null;
    const node = el('details', { class: 'stage-section elements-panel', open: previous?.open ?? true },
      el('summary', { class: 'section-fold-head' },
        el('span', { class: 'section-fold-title' }, el('span', { class: 'eyebrow' }, '02 / '),
          el('b', {}, '要素卡片池 · ' + label), badge('命中 ' + terms.size + ' 术语'), note),
        el('span', { class: 'button-row' }, summaryAction('全部展开', () => toggleCards(true)),
          summaryAction('全部收起', () => toggleCards(false)))),
      el('div', { class: 'section-fold-body' }, cards.length
        ? el('div', { class: 'elements-list' }, cards) : empty('当前视角暂无要素卡片。')));
    return node;
  }

  bundleSection(unit, work, onBlockChange) {
    const blocks = unit.lego_blocks_json ?? {};
    const saveOverview = patch => this.edits.change(unit, { overview_json: normalizedOverview(unit, work, patch) });
    const bundleText = () => effectiveBundle(unit, work, this.getUnits());
    const bundle = el('textarea', { rows: 8, id: 'unit-bundle', placeholder: '留空时按四视角与提示词自动拼合' });
    bundle.oninput = () => saveOverview({ bundle_zh: bundle.value });
    const syncBundle = (force = false) => {
      if (force || document.activeElement !== bundle) bundle.value = bundleText();
    };
    bundle.onblur = () => syncBundle(true);
    const copyBundle = () => void copyIfPresent(bundleText(), '已复制整镜综合简述');
    const resetBundle = button('↺ 重拼', () => {
      saveOverview({ bundle_zh: '' });
      syncBundle(true);
    }, 'button compact');
    const note = editor('我的评价 / 评论区', unit.user_notes, value => this.changeNotes(unit, value), { rows: 8 });
    this.bundleNotes = $('textarea', note);
    const split = el('div', { class: 'bundle-split' },
      el('div', { class: 'bundle-box' }, el('div', { class: 'bundle-head' },
        el('label', { for: 'unit-bundle' }, '整镜综合简述'),
        el('div', { class: 'button-row' }, resetBundle, button('复制', copyBundle, 'button compact'))), bundle),
      el('div', { class: 'bundle-box' }, note));

    const zh = editor('中文总提示词', '', value => {
      saveOverview({ full_prompt_zh: value });
      syncPrompts();
    }, { rows: 4, placeholder: '留空时按卡片自动合并中文提示词' });
    const en = editor('English Full Prompt', '', value => {
      saveOverview({ full_prompt_en: value });
      syncPrompts();
    }, { rows: 4, placeholder: 'Leave empty to assemble English block prompts' });
    const zhInput = $('textarea', zh);
    const enInput = $('textarea', en);
    zhInput.onblur = () => { zhInput.value = effectiveFullPrompt(unit).zh; };
    enInput.onblur = () => { enInput.value = effectiveFullPrompt(unit).en; };
    const promptOrigin = badge('');
    const resetPrompts = button('↺ 按积木重拼', () => {
      saveOverview({ full_prompt_zh: '', full_prompt_en: '' });
      syncPrompts();
    }, 'button compact');
    const syncPrompts = () => {
      const prompt = effectiveFullPrompt(unit);
      const auto = prompt.isAutoZh && prompt.isAutoEn;
      if (document.activeElement !== zhInput) zhInput.value = prompt.zh;
      if (document.activeElement !== enInput) enInput.value = prompt.en;
      resetPrompts.hidden = auto;
      promptOrigin.textContent = auto ? '自动拼合' : '已自定义';
      syncBundle();
    };
    const blockEditors = BLOCKS.flatMap(([key, name]) => {
      const block = blocks[key];
      if (!block) return [];
      const patch = field => value => {
        const current = unit.lego_blocks_json;
        this.edits.change(unit, { lego_blocks_json: { ...current, [key]: { ...current[key], [field]: value } } });
        this.invalidateResult(unit);
        onBlockChange();
        syncPrompts();
      };
      return [el('div', { class: 'block-prompt-item' },
        el('div', { class: 'block-prompt-title' }, el('span', { class: 'eyebrow' }, key.slice(0, 3)), name),
        editor('中文词条', block.prompt_zh, patch('prompt_zh'), { rows: 2 }),
        editor('English', block.prompt_en, patch('prompt_en'), { rows: 2 }))];
    });
    const promptFold = el('details', { class: 'block-prompts-drawer' },
      el('summary', {}, '完整中英文提示词与按块微调 B01–B10'),
      el('div', { class: 'stack' }, el('div', { class: 'button-row' }, promptOrigin, resetPrompts), zh, en,
        blockEditors.length ? details('按块微调 B01–B10 原始词条', el('div', { class: 'stack' }, blockEditors)) : null));
    const node = el('details', { class: 'stage-section prompt-fold' },
      el('summary', { class: 'section-fold-head' },
        el('span', { class: 'section-fold-title' }, el('span', { class: 'eyebrow' }, '03 / '),
          el('b', {}, '整镜汇总与我的评价')),
        el('span', { class: 'button-row' }, summaryAction('复制整镜', copyBundle),
          summaryAction('复制中文提示词', () => void copyIfPresent(effectiveFullPrompt(unit).zh, '已复制中文总提示词')),
          summaryAction('复制 EN', () => void copyIfPresent(effectiveFullPrompt(unit).en, '已复制英文总提示词')))),
      el('div', { class: 'section-fold-body prompt-fold-body' }, split, promptFold));
    syncPrompts();
    return { node, syncBundle };
  }

  changeNotes(unit, user_notes) {
    this.edits.change(unit, { user_notes });
    for (const field of [this.bundleNotes, this.directorNotes]) {
      if (field && document.activeElement !== field) field.value = user_notes;
    }
    this.onFeedback?.(unit);
  }

  cardTerms(terms) {
    if (!terms.length) return null;
    return el('div', { class: 'button-row card-terms' }, terms.map(term => {
      const chip = button(term, () => this.lookupTerm(term), 'button term-chip', { 'aria-haspopup': 'dialog' });
      chip.onpointerenter = event => { if (event.pointerType === 'mouse') void this.previewTerm(term, chip); };
      chip.onpointerleave = () => this.previewTerm();
      return chip;
    }));
  }

  cardHead(code, title, preview, terms, tags = []) {
    return el('summary', { class: 'element-card-head' },
      el('span', { class: 'element-card-title' }, el('span', { class: 'element-code' }, code), el('b', {}, title)),
      el('span', { class: 'element-preview' }, firstClause(preview) || '—'),
      el('span', { class: 'card-meta-badges' }, tags, badge('术语×' + terms.length)));
  }

  directorCard(unit, card) {
    const code = card.type_id ?? card.id;
    const terms = [...new Set(card.terms ?? [])];
    const tag = { on_demand: '按需', topic: '专题' }[card.kind];
    const fields = [
      ['观察', card.observation_zh], ['推演', card.inference_zh], ['可复用', card.takeaway_zh],
    ];
    const seen = new Set();
    const rows = fields.flatMap(([label, value]) => {
      const clauses = (value ?? '').split(/[。！？；;\n]+/).map(clause => clause.trim()).filter(Boolean);
      const unique = clauses.filter(clause => {
        if (seen.has(clause)) return false;
        seen.add(clause);
        return true;
      });
      return unique.length ? [el('div', {}, el('dt', {}, label), el('dd', {}, unique.join('；')))] : [];
    });
    const head = this.cardHead(code, card.title_zh || code, fields.find(([, value]) => value)?.[1], terms, tag ? [badge(tag)] : []);
    const body = el('div', { class: 'element-card-body' },
      rows.length ? el('dl', { class: 'card-triplet' }, rows) : null, this.cardTerms(terms),
      code === 'E04' ? this.packagingSpec(unit, card.payload) : null);
    return el('details', { class: 'element-card', 'data-card-code': card.id ?? code }, head, body);
  }

  elementCard(key, name, block, videoOnly = false) {
    const code = key.slice(0, 3);
    const terms = [...new Set(block?.terms ?? [])];
    const summary = this.cardHead(code, name, block?.summary_zh || block?.prompt_zh, terms,
      videoOnly ? [badge('视频专属')] : []);
    if (!block) {
      return el('details', { class: 'element-card', 'data-card-code': code }, summary,
        el('div', { class: 'element-card-body' }, el('p', { class: 'muted' }, videoOnly ? '此积木适用于视频镜头。' : '暂无拆解')));
    }
    const mainText = block.summary_zh || block.prompt_zh || '—';
    const cutNote = block.cut_plain_zh && !mainText.includes(block.cut_plain_zh)
      ? el('p', { class: 'card-cut-line' }, el('b', {}, '切点'), ' ' + block.cut_plain_zh) : null;
    const opticsRow = key === 'B05_composition_optics'
      ? [block.shot_size, block.focal_feel, block.camera_angle, block.composition].filter(Boolean) : [];
    return el('details', { class: 'element-card', 'data-card-code': code }, summary,
      el('div', { class: 'element-card-body' },
        opticsRow.length ? el('div', { class: 'card-optics-pills' }, opticsRow.map(value => badge(value))) : null,
        el('p', { class: 'face-summary' }, mainText), cutNote, this.cardTerms(terms)));
  }

  packagingSpec(unit, payload = {}) {
    payload ??= {};
    const controls = ['HyperFrames', 'Remotion'].map(label => {
      const engine = label.toLowerCase();
      const text = '复制 ' + label + ' 提示词';
      const control = button(text, async () => {
        control.disabled = true;
        try {
          const local = payload[engine + '_prompt'];
          const prompt = local?.trim() ? local : (await api('/units/' + unit.id + '/compile-packaging', {
            method: 'POST', json: { engine },
          })).prompt_zh;
          await copyIfPresent(prompt, '已复制 ' + label + ' 提示词');
        } catch (error) { toast(error.message, true); }
        finally { control.disabled = false; }
      }, 'button compact', { 'data-online-only': !payload[engine + '_prompt']?.trim() });
      return control;
    });
    return el('div', { class: 'e04-spec-box' }, specList('图层栈', payload.layer_stack, layerSummary),
      specList('动效时间轴', payload.motion_timeline, timelineSummary), el('div', { class: 'button-row' }, controls));
  }

  async analyzeLenses(unit) {
    if (this.analyzing.has(unit.id)) return;
    this.analyzing.add(unit.id);
    this.updateLensToolbar?.();
    const work = this.getWork();
    const units = this.getUnits();
    try {
      await this.edits.flush(unit.id);
      const response = await api('/units/' + unit.id + '/analyze-lenses', { method: 'POST' });
      const updated = response.unit ?? response;
      if (updated.analysis_cards_json !== undefined) unit.analysis_cards_json = updated.analysis_cards_json;
      if (updated.terms_json !== undefined) unit.terms_json = updated.terms_json;
      unit.four_lens_view = resolveFourLens(updated, work, units);
      this.onAnalyzed?.(unit);
      if (this.unit?.id === unit.id) this.refreshLens?.();
      toast('已更新四视角拆解');
    } catch (error) { toast(error.message, true); }
    finally {
      this.analyzing.delete(unit.id);
      this.updateLensToolbar?.();
    }
  }

  renderCompiler() {
    const root = $('#drawer-compile');
    const unit = this.unit;
    if (!unit) {
      root.replaceChildren(empty('选择视觉单元后可以编译和导出。'));
      return;
    }
    const select = el('select', { 'aria-label': '编译目标' }, targets.map(([value, label]) => el('option', { value }, label)));
    select.value = this.target;
    const baseline = el('select', {}, el('option', { value: 'local_cobijada' }, '本机 / Cobijada'), el('option', { value: 'cloud_u32' }, '云端 / U32'));
    baseline.value = this.h3Baseline ?? 'local_cobijada';
    const polish = el('input', { type: 'checkbox' });
    polish.checked = !!this.h3Polish;
    const h3 = el('div', { class: 'button-row', hidden: this.target !== 'minimax_h3' },
      el('label', {}, 'H3 基线 ', baseline), el('label', { class: 'check' }, polish, 'LLM 润色'));
    const go = button('↯ 按当前锁定与换皮积木重装编译', () => this.compile(unit), 'button primary', { 'data-online-only': true });
    const output = el('div', { class: 'compile-result', 'aria-live': 'polite' });
    const copy = button('一键复制', () => {
      const result = this.compiles.get(unit.id)?.[this.target];
      if (!result || result.error) return;
      const snippets = [result.prompt_zh, result.prompt_en, result.remix_template?.template_zh, result.remix_template?.template_en,
        result.reference_slots.length ? JSON.stringify(result.reference_slots, null, 2) : null,
        result.blocking_script ? JSON.stringify(result.blocking_script, null, 2) : null];
      void copyText(snippets.filter(Boolean).join('\n\n'), '已复制编译成品');
    });
    const pack = button('导出 AIGC 资产包', () => download('/api/units/' + unit.id + '/export-aigc-pack'));
    const html = button('导出离线 HTML', () => download('/api/works/' + unit.work_id + '/export'));
    for (const control of [pack, html, h3]) control.setAttribute('data-online-only', '');
    const status = el('p', { class: 'muted' });

    const blocks = unit.lego_blocks_json ?? {};
    const remix = this.remix(unit);
    const remixSummary = el('span', {}, '');
    const refreshRemixSummary = () => {
      const overrides = Object.keys(remix.enabled).filter(key => remix.enabled[key] && !remix.locks[key]);
      const locked = Object.values(remix.locks).filter(Boolean).length;
      const text = `${locked} 块锁定 / ${overrides.length} 块启用覆盖`;
      status.textContent = text;
      remixSummary.textContent = `积木锁定与换皮槽位（${text}）`;
    };

    const slotRows = BLOCKS.map(([key, name]) => {
      const block = blocks[key];
      if (!block) return null;
      const overrideEdit = field => value => {
        remix.overrides[key] = { ...remix.overrides[key], [field]: value };
        this.saveRemix(unit);
      };
      const override = el('div', { class: 'block-override stack' },
        el('p', { class: 'muted' }, '可替换维度 / ' + (block.swappable_slot || name)),
        editor('覆盖中文', remix.overrides[key]?.prompt_zh, overrideEdit('prompt_zh'), { rows: 2 }),
        editor('覆盖英文', remix.overrides[key]?.prompt_en, overrideEdit('prompt_en'), { rows: 2 }));
      const lock = button('', () => {
        remix.locks[key] = !remix.locks[key];
        if (remix.locks[key]) remix.enabled[key] = false;
        syncRow();
        this.saveRemix(unit);
        refreshRemixSummary();
      }, 'button compact');
      const swap = button('✎ 换皮', () => {
        remix.enabled[key] = !remix.enabled[key];
        if (remix.enabled[key]) remix.locks[key] = false;
        syncRow();
        this.saveRemix(unit);
        refreshRemixSummary();
        if (remix.enabled[key]) $('textarea', override).focus();
      }, 'button compact');
      const syncRow = () => {
        lock.setAttribute('aria-pressed', !!remix.locks[key]);
        lock.textContent = remix.locks[key] ? '🔒 已锁定' : '🔒 锁定';
        swap.setAttribute('aria-pressed', !!remix.enabled[key]);
        swap.setAttribute('aria-expanded', !!remix.enabled[key]);
        override.hidden = !remix.enabled[key];
      };
      syncRow();
      return el('div', { class: 'remix-slot-row' },
        el('div', { class: 'remix-slot-head' },
          el('span', {}, el('b', { class: 'element-code' }, key.slice(0, 3)), ' ', name),
          el('div', { class: 'button-row' }, lock, swap)),
        override);
    }).filter(Boolean);

    const remixFold = el('details', { class: 'remix-slots-fold' },
      el('summary', {}, remixSummary),
      el('div', { class: 'stack remix-slots-list' },
        slotRows.length ? slotRows : [el('p', { class: 'muted' }, '暂无可锁定或换皮的积木。')]));

    root.replaceChildren(el('div', { class: 'stack compile-workbench' }, el('label', {}, el('span', {}, '编译目标'), select),
      h3, isOfflineBundle() ? null : remixFold, go, isOfflineBundle() ? null : status, el('div', { class: 'button-row' }, copy, pack, html), output));
    this.compileUI = { select, baseline, polish, go, output, copy, status };
    if (!this.compiles.has(unit.id)) this.compiles.set(unit.id, { ...unit.compiled_prompts_json });
    select.onchange = () => {
      this.target = select.value;
      h3.hidden = this.target !== 'minimax_h3';
      this.showResult();
    };
    baseline.onchange = () => { this.h3Baseline = baseline.value; this.clearH3(unit); };
    polish.onchange = () => { this.h3Polish = polish.checked; this.clearH3(unit); };
    refreshRemixSummary();
    this.showResult();
  }

  clearH3(unit) {
    this.compileVersion.set(unit.id, (this.compileVersion.get(unit.id) ?? 0) + 1);
    const results = this.compiles.get(unit.id);
    if (results) delete results.minimax_h3;
    this.showResult();
  }

  showResult() {
    if (!this.unit || !this.compileUI) return;
    const { go, output, copy, status } = this.compileUI;
    const blocks = Object.keys(this.unit.lego_blocks_json ?? {});
    const remix = this.remix(this.unit);
    const overrides = Object.keys(remix.enabled).filter(key => remix.enabled[key] && !remix.locks[key]);
    const locked = Object.values(remix.locks).filter(Boolean).length;
    status.textContent = locked + ' 块锁定 / ' + overrides.length + ' 块启用覆盖';
    const compiling = this.compiling.has(this.unit.id);
    go.disabled = !blocks.length || compiling;
    go.textContent = compiling ? '编译中…' : '↯ 按当前锁定与换皮积木重装编译';
    const result = this.compiles.get(this.unit.id)?.[this.target];
    copy.disabled = !result || !!result.error;
    const nodes = result?.error ? [lintReport(result.lint, true, result.error)] : result ? renderResult(result) :
      [el('p', { class: 'muted' }, isOfflineBundle() ? '分享包中暂无此目标的编译成品。'
        : blocks.length ? '运行编译，查看提示词和规则自检。' : '当前单元没有可编译的积木。')];
    output.replaceChildren(...nodes);
  }

  async compile(unit) {
    const unitId = unit.id;
    const target = this.target;
    if (this.compiling.has(unitId)) return;
    this.compiling.add(unitId);
    const version = this.compileVersion.get(unitId);
    const ui = this.compileUI;
    const remix = this.remix(unit);
    const overrides = {};
    for (const [key, override] of Object.entries(remix.overrides)) {
      if (!remix.enabled[key] || remix.locks[key]) continue;
      const values = Object.fromEntries(Object.entries(override).filter(([, value]) => value.trim()));
      if (Object.keys(values).length) overrides[key] = values;
    }
    const body = { target, locks: { ...remix.locks }, overrides };
    if (target === 'minimax_h3') {
      body.baseline = ui.baseline.value;
      body.polish_with_llm = ui.polish.checked;
    }
    const originalBlocks = unit.lego_blocks_json;
    this.showResult();
    try {
      await this.edits.flush(unitId);
      const result = await api('/units/' + unitId + '/compile', { method: 'POST', json: body });
      if (unit.lego_blocks_json === originalBlocks && version === this.compileVersion.get(unitId)) {
        const results = this.compiles.get(unitId) ?? {};
        this.compiles.set(unitId, { ...results, [target]: result });
        unit.compiled_prompts_json[target] = result;
      }
    } catch (error) {
      if (version === this.compileVersion.get(unitId)) {
        const results = this.compiles.get(unitId) ?? {};
        this.compiles.set(unitId, { ...results, [target]: { error: error.message, lint: error.data?.lint ?? [] } });
      }
    } finally {
      this.compiling.delete(unitId);
      this.showResult();
    }
  }

  renderNotes() {
    const root = $('#drawer-notes');
    const unit = this.unit;
    this.directorNotes = null;
    if (!unit) {
      root.replaceChildren(empty('选择视觉单元后记录手记和复刻反馈。'));
      return;
    }
    const star = button('', () => {
      this.edits.change(unit, { starred: !unit.starred });
      updateStar();
      this.onFeedback(unit);
    });
    const updateStar = () => {
      star.textContent = unit.starred ? '★ 已星标' : '☆ 星标本镜';
      star.setAttribute('aria-pressed', unit.starred);
    };
    updateStar();
    const reproInfo = el('span', { class: 'readout' });
    const scoreButtons = el('div', { class: 'button-row', 'data-online-only': true });
    const note = el('input', { type: 'text', placeholder: '记录一次踩坑或心得' });
    note.value = unit.repro_note ?? '';
    const scores = [
      [5, '👍 实战好用 (5分)'], [4, '👌 勉强可用 (4分)'],
      [1, '👎 实战翻车 (1分)'], [null, '清除评分'],
    ];
    const saveRepro = async score => {
      for (const node of [...scoreButtons.children, note]) node.disabled = true;
      try {
        const updated = await api('/units/' + unit.id + '/repro', { method: 'POST', json: { score, note: note.value } });
        unit.repro_score = updated.repro_score;
        unit.repro_note = updated.repro_note;
        this.onFeedback(unit);
        updateScores();
        toast('已保存复刻反馈');
      } catch (error) { toast(error.message, true); }
      finally { for (const node of [...scoreButtons.children, note]) node.disabled = false; }
    };
    for (const [score, label] of scores) scoreButtons.append(button(label, () => saveRepro(score)));
    const updateScores = () => {
      reproInfo.textContent = unit.repro_score == null ? '未评分' : numeric(unit.repro_score, 1) + ' / 5';
      scores.forEach(([score], index) => scoreButtons.children[index].setAttribute('aria-pressed', score != null && score === unit.repro_score));
    };
    updateScores();
    const transcript = unit.transcript_json ?? {};
    const physics = unit.physics_json ?? {};
    const status = { skipped: '已跳过', unavailable: '转写不可用', silent: '无对白', ok: '已转写', complete: '已转写' }[transcript.status] ?? transcript.status;
    const lines = transcript.segments?.length
      ? el('ol', { class: 'transcript' }, transcript.segments.map(segment => el('li', {},
        el('time', {}, timecode(segment.start) + '–' + timecode(segment.end)), segment.text)))
      : el('p', { class: 'muted' }, transcript.text || '没有转写片段。');
    const directorNote = editor('导演手记', unit.user_notes, user_notes => this.changeNotes(unit, user_notes), { rows: 5 });
    this.directorNotes = $('textarea', directorNote);
    root.replaceChildren(el('div', { class: 'stack' }, el('div', { class: 'button-row' }, star), directorNote,
      el('section', { class: 'stack' }, el('h3', {}, '复刻实战反馈 ', reproInfo),
        isOfflineBundle()
          ? (unit.repro_note ? el('p', {}, unit.repro_note) : null)
          : el('label', {}, el('span', {}, '踩坑 / 心得'), note), scoreButtons),
      el('section', { class: 'metrics' }, el('h3', {}, '源音频转写'),
        el('p', { class: 'muted' }, [status, transcript.engine, transcript.language].filter(Boolean).join(' / ')),
        lines, transcript.warnings?.map(warning => el('p', { class: 'muted' }, warning)) ?? []),
      el('section', { class: 'metrics' }, el('h3', {}, '物理指标'), metrics(physicalMetrics(physics)),
        physics.motion_curve?.length ? details('光流时序', table(['源片时刻', '能量'],
          physics.motion_curve.map(point => [seconds(point.time_sec), numeric(point.energy, 5)]))) : null)));
  }
}
