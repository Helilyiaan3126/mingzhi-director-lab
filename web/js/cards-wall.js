import { $, $$, assetUrl, bindImageRecovery, button, copyText, el, empty, flowMaximum, isVideo, numeric, overviewCard, readLocal, timecode, toast, unitNumber, writeLocal } from './ui.js';
import {
  PRACTICE_FIELDS,
  assemblePracticePrompt,
  countPracticeFilled,
  derivePracticeAnswers,
  getPracticeState,
  pickThreeFrames,
} from './unit-summary.js';

export class CardsWall {
  constructor({ edits, getWorksMap, openUnit, onModeChange, onStarUnit }) {
    this.edits = edits;
    this.getWorksMap = getWorksMap;
    this.openUnit = openUnit;
    this.onModeChange = onModeChange;
    this.onStarUnit = onStarUnit;

    const savedMode = readLocal('mz.cards.mode', 'overview');
    this.mode = savedMode === 'practice' ? 'practice' : 'overview';
    const savedCols = Number(readLocal('mz.cards.cols', 2));
    this.cols = [1, 2, 3].includes(savedCols) ? savedCols : 2;
    this.thirds = false;
    this.practiceFilter = 'all';
    this.revealed = new Set();
    this.peeks = new Map();
    this.answerViews = new Map();
    this.timers = new Map();
    this.lastUnits = [];
    this.activeUnitId = null;

    for (const btn of $$('#cards-mode-switch [data-cards-mode]')) {
      btn.onclick = () => this.setMode(btn.dataset.cardsMode);
    }
    $('#cards-lens').onchange = () => {
      if (this.mode === 'overview') this.render(this.lastUnits, this.lastMeta);
    };
    $('#practice-filter').onchange = event => {
      this.practiceFilter = event.target.value;
      this.render(this.lastUnits, this.lastMeta);
    };
    $('#practice-cols').onclick = () => {
      this.cols = this.cols === 2 ? 3 : this.cols === 3 ? 1 : 2;
      writeLocal('mz.cards.cols', this.cols);
      this.syncToolbar();
    };
    $('#practice-thirds').onclick = () => {
      this.thirds = !this.thirds;
      this.syncToolbar();
    };
    $('#practice-toggle-all-ans').onclick = () => this.toggleAllAnswers();
    $('#practice-export').onclick = () => this.exportPracticeMarkdown();

    document.addEventListener('keydown', event => this.handleKeydown(event));
    this.syncToolbar();
  }

  setMode(mode) {
    const next = mode === 'practice' ? 'practice' : 'overview';
    if (this.mode === next) return;
    this.stopAllPlayback();
    this.mode = next;
    writeLocal('mz.cards.mode', next);
    this.syncToolbar();
    this.onModeChange?.(next);
    this.render(this.lastUnits, this.lastMeta);
  }

  syncToolbar() {
    for (const btn of $$('#cards-mode-switch [data-cards-mode]')) {
      const active = btn.dataset.cardsMode === this.mode;
      btn.setAttribute('aria-pressed', active);
      btn.classList.toggle('primary', active);
    }
    const isPractice = this.mode === 'practice';
    $('#cards-lens').closest('label').hidden = isPractice;
    $('#practice-toolbar').hidden = !isPractice;
    const wall = $('#cards-wall');
    wall.classList.toggle('is-practice', isPractice);
    wall.classList.toggle('cols-1', isPractice && this.cols === 1);
    wall.classList.toggle('cols-2', isPractice && this.cols === 2);
    wall.classList.toggle('cols-3', isPractice && this.cols === 3);
    wall.classList.toggle('show-thirds', isPractice && this.thirds);

    $('#practice-cols').textContent = this.cols === 3 ? '▦ 3列紧凑' : this.cols === 1 ? '▦ 单列精排' : '▦ 2列视图';
    const thirdsBtn = $('#practice-thirds');
    thirdsBtn.setAttribute('aria-pressed', this.thirds);
    this.syncAllAnswerButton();
  }

  syncAllAnswerButton() {
    const allOpen = this.lastUnits.length > 0 && this.lastUnits.every(unit => this.revealed.has(unit.id));
    const allBtn = $('#practice-toggle-all-ans');
    allBtn.setAttribute('aria-pressed', allOpen);
    allBtn.textContent = allOpen ? '🙈 全部隐藏' : '👁 全部答案';
    allBtn.disabled = !this.lastUnits.length;
  }

  stopAllPlayback() {
    for (const timer of this.timers.values()) clearTimeout(timer);
    this.timers.clear();
    for (const btn of $$('#cards-wall .p-play-btn')) {
      btn.setAttribute('aria-pressed', 'false');
      btn.textContent = '▶ 动效';
    }
  }

  render(units, meta = {}) {
    this.lastUnits = units ?? [];
    this.lastMeta = meta;
    this.answerViews.clear();
    this.stopAllPlayback();
    this.syncToolbar();

    const root = $('#cards-wall');
    const works = this.getWorksMap();
    const qNote = meta.q ? ' / 检索最多返回 200 条' : '';

    if (this.mode === 'overview') {
      $('#cards-count').value = `${this.lastUnits.length} 个单元${qNote}`;
      const maxFlow = flowMaximum(this.lastUnits);
      const lens = $('#cards-lens').value;
      const cards = this.lastUnits.map(unit => overviewCard(unit, {
        work: works.get(unit.work_id),
        lens,
        units: meta.unitsByWork?.get(unit.work_id) ?? this.lastUnits,
        onOpen: () => this.openUnit(unit.work_id, unit.id),
        onStar: target => this.onStarUnit?.(target),
        maxFlow,
      }));
      root.replaceChildren(...(cards.length ? cards : [empty('当前范围没有符合筛选条件的视觉单元。')]));
      return;
    }

    this.updateStats(this.lastUnits);
    const filtered = this.lastUnits.filter(unit => {
      if (this.practiceFilter === 'incomplete') return countPracticeFilled(unit) < PRACTICE_FIELDS.length;
      const st = getPracticeState(unit).status;
      if (this.practiceFilter === 'review') return st === 'review';
      if (this.practiceFilter === 'mastered') return st === 'mastered';
      return true;
    });
    $('#cards-count').value = `${filtered.length} / ${this.lastUnits.length} 镜 · 手写对答案${qNote}`;
    const cards = filtered.map(unit => this.practiceCard(unit, works.get(unit.work_id)));
    root.replaceChildren(...(cards.length ? cards : [empty('当前筛选条件下没有镜头，切换到「全部镜头」或调整上方筛选。')]));
  }

  updateStats(units = this.lastUnits) {
    const total = units.length;
    let started = 0;
    let mastered = 0;
    let review = 0;
    for (const unit of units) {
      if (countPracticeFilled(unit) > 0) started += 1;
      const st = getPracticeState(unit).status;
      if (st === 'mastered') mastered += 1;
      else if (st === 'review') review += 1;
    }
    const pct = total ? Math.round((started / total) * 100) : 0;
    $('#p-stat-filled').textContent = `${started}/${total}`;
    $('#p-stat-mastered').textContent = String(mastered);
    $('#p-stat-review').textContent = String(review);
    $('#p-stat-bar').style.width = `${pct}%`;
  }

  savePractice(unit, patch) {
    const prevQuiz = unit.quiz_progress_json ?? {};
    const prevPractice = getPracticeState(unit);
    const nextPractice = {
      entries: patch.entries ?? prevPractice.entries,
      status: patch.status !== undefined ? patch.status : prevPractice.status,
    };
    this.edits.change(unit, { quiz_progress_json: { ...prevQuiz, practice: nextPractice } });
  }

  practiceCard(unit, work) {
    const frames = pickThreeFrames(unit);
    const initialIdx = frames.length >= 3 ? 1 : 0;
    const title = work?.title ?? `作品 #${unit.work_id}`;
    const timing = isVideo(unit)
      ? `${timecode(unit.start_sec)} · ${numeric(unit.end_sec - unit.start_sec, 2)}s`
      : (unit.physics_json.aspect_ratio ?? '静图');

    const frameViews = frames.map((frame, idx) => {
      const img = el('img', { src: assetUrl(frame.url), alt: `${title} ${unitNumber(unit)} ${frame.label}`, loading: 'lazy', decoding: 'async' });
      const view = el('div', { class: 'p-frame-view', hidden: idx !== initialIdx }, img);
      bindImageRecovery(img, frame.url, { container: view });
      return view;
    });

    const frameBtns = frames.map((frame, idx) => button(frame.label, event => {
      event.stopPropagation();
      this.stopCardPlayback(unit.id);
      setFrame(idx);
    }, 'button compact p-frame-pill', {
      'aria-pressed': String(idx === initialIdx),
      title: `源时间 ${numeric(frame.time_sec, 2)}s`,
    }));

    const setFrame = idx => {
      frameViews.forEach((view, i) => { view.hidden = i !== idx; });
      frameBtns.forEach((btn, i) => btn.setAttribute('aria-pressed', i === idx));
    };

    const playBtn = button('▶ 动效', event => {
      event.stopPropagation();
      this.toggleCardPlayback(unit.id, frames, setFrame, playBtn);
    }, 'button compact p-play-btn', {
      'aria-pressed': 'false',
      hidden: frames.length < 2,
      title: '轮播起/中/落关键帧 (Alt+P)',
    });

    const zoomBtn = button('🔍 进大屏', event => {
      event.stopPropagation();
      this.openUnit(unit.work_id, unit.id);
    }, 'button compact');

    const media = el('div', { class: 'p-media' },
      frameViews.length ? frameViews : el('div', { class: 'p-frame-view muted' }, '暂无预览图'),
      el('div', { class: 'card-grid-overlay', 'aria-hidden': 'true' }),
      el('div', { class: 'p-media-top' },
        el('div', { class: 'p-shot-tag' }, el('b', {}, unitNumber(unit)), el('span', {}, timing)),
        el('div', { class: 'button-row' }, playBtn, zoomBtn)),
      el('div', { class: 'p-frame-bar' },
        el('div', { class: 'button-row' }, frameBtns),
        el('span', { class: 'p-work-pill', title }, title)));
    const practice = getPracticeState(unit);
    const answers = derivePracticeAnswers(unit, work);
    const entries = { ...practice.entries };
    const peekedFields = this.peeks.get(unit.id) ?? new Set();
    let status = practice.status;

    const meter = el('span', { class: 'p-meter' });
    const promptText = el('div', { class: 'p-prompt-text' });

    const refreshMeterAndPrompt = () => {
      const filled = PRACTICE_FIELDS.reduce((n, f) => n + ((entries[f.key] ?? '').trim() ? 1 : 0), 0);
      meter.textContent = `已填 ${filled}/${PRACTICE_FIELDS.length}`;
      meter.classList.toggle('is-done', filled === PRACTICE_FIELDS.length);
      const assembled = assemblePracticePrompt(entries);
      promptText.textContent = assembled || '填写后自动合成';
      promptText.classList.toggle('is-empty', !assembled);
    };

    const renderField = field => {
      const val = entries[field.key] ?? '';
      const fieldId = `practice-${unit.id}-${field.key}`;
      const wrap = el('div', { class: 'p-field' + (val.trim() ? ' is-filled' : '') });
      const peekBox = el('div', { class: 'p-peek-box', id: `${fieldId}-peek`, hidden: true },
        el('span', { class: 'p-peek-label' }, '参考'),
        el('span', { class: 'p-peek-value' }, answers[field.key]));
      const peekBtn = button('偷看', () => {
        const open = peekBox.hidden;
        if (open) peekedFields.add(field.key);
        else peekedFields.delete(field.key);
        if (peekedFields.size) this.peeks.set(unit.id, peekedFields);
        else this.peeks.delete(unit.id);
        peekBox.hidden = !open;
        peekBtn.textContent = open ? '隐藏' : '偷看';
        peekBtn.setAttribute('aria-expanded', open);
      }, 'p-peek-btn', { 'aria-controls': peekBox.id, 'aria-expanded': 'false', title: `${field.label}参考答案` });

      if (peekedFields.has(field.key)) {
        peekBox.hidden = false;
        peekBtn.textContent = '隐藏';
        peekBtn.setAttribute('aria-expanded', 'true');
      }

      const input = field.type === 'textarea'
        ? el('textarea', { id: fieldId, class: 'p-field-input', rows: 2, placeholder: field.ph })
        : el('input', { id: fieldId, class: 'p-field-input', type: 'text', placeholder: field.ph, autocomplete: 'off' });
      input.value = val;
      input.onfocus = () => { this.activeUnitId = unit.id; };
      input.oninput = () => {
        this.activeUnitId = unit.id;
        entries[field.key] = input.value;
        wrap.classList.toggle('is-filled', !!input.value.trim());
        this.savePractice(unit, { entries: { ...entries } });
        refreshMeterAndPrompt();
        this.updateStats();
      };

      wrap.append(
        el('div', { class: 'p-field-head' }, el('label', { for: fieldId }, field.label), peekBtn),
        input,
        peekBox,
      );
      return wrap;
    };

    const fields = PRACTICE_FIELDS.map(renderField);
    const grid6 = el('div', { class: 'practice-grid-6' }, fields.slice(0, 6));
    const grid2 = el('div', { class: 'practice-grid-2' }, fields.slice(6));

    const promptStrip = el('div', { class: 'p-prompt-strip' },
      el('div', { class: 'p-prompt-content' }, el('span', { class: 'p-face-label' }, '我的合成提示词'), promptText),
      button('复制', () => {
        const text = assemblePracticePrompt(entries);
        if (!text) return toast('先填写几项要素再复制');
        void copyText(text, `已复制 ${unitNumber(unit)} 合成提示词`);
      }, 'button compact'));

    const card = el('article', {
      class: 'practice-card' + (status === 'mastered' ? ' status-mastered' : status === 'review' ? ' status-review' : ''),
      'data-unit': unit.id,
    });

    const masteredBtn = button('✓ 掌握', () => toggleStatus('mastered'), 'button compact p-status-btn', {
      'aria-pressed': status === 'mastered',
    });
    const reviewBtn = button('↺ 待复盘', () => toggleStatus('review'), 'button compact p-status-btn is-review', {
      'aria-pressed': status === 'review',
    });
    const toggleStatus = nextStatus => {
      status = status === nextStatus ? '' : nextStatus;
      this.savePractice(unit, { status });
      masteredBtn.setAttribute('aria-pressed', status === 'mastered');
      reviewBtn.setAttribute('aria-pressed', status === 'review');
      card.classList.toggle('status-mastered', status === 'mastered');
      card.classList.toggle('status-review', status === 'review');
      this.updateStats();
    };

    const ansDrawer = el('div', { class: 'p-ans-drawer', hidden: true });
    const ansBtn = button('👁 看答案', () => {
      this.setCardAnswer(unit.id, !this.revealed.has(unit.id));
      this.syncAllAnswerButton();
    }, 'button compact p-ans-btn', { title: '快捷键 Alt+A' });

    const syncAnswers = () => {
      const expanded = this.revealed.has(unit.id);
      ansBtn.textContent = expanded ? '收起答案' : '👁 看答案';
      ansBtn.setAttribute('aria-expanded', expanded);
      if (expanded && !ansDrawer.childElementCount) this.populateAnswerDrawer(unit, ansDrawer, answers);
      ansDrawer.hidden = !expanded;
    };
    this.answerViews.set(unit.id, syncAnswers);
    syncAnswers();

    const foot = el('footer', { class: 'p-card-foot' },
      meter,
      el('div', { class: 'button-row' }, masteredBtn, reviewBtn, ansBtn));
    refreshMeterAndPrompt();
    card.append(media, el('div', { class: 'p-body' }, grid6, grid2, promptStrip, foot), ansDrawer);
    card.addEventListener('pointerdown', () => { this.activeUnitId = unit.id; });
    return card;
  }

  populateAnswerDrawer(unit, drawer, answers) {
    const hideBtn = button('收起答案', () => {
      this.setCardAnswer(unit.id, false);
      this.syncAllAnswerButton();
    }, 'button compact');
    const copyZh = button('复制中文总提示词', () => void copyText(answers.prompt_zh, `已复制 ${unitNumber(unit)} 参考中文提示词`), 'button compact');
    const copyEn = button('复制 EN', () => void copyText(answers.prompt_en, `已复制 ${unitNumber(unit)} 参考英文提示词`), 'button compact');

    const ansGrid = el('div', { class: 'p-ans-grid' }, PRACTICE_FIELDS.map(field =>
      el('div', { class: 'p-ans-item' + (field.type === 'textarea' ? ' is-wide' : '') },
        el('b', {}, `${field.label}：`),
        el('span', {}, answers[field.key]))));

    drawer.replaceChildren(
      el('div', { class: 'p-ans-head' }, el('span', {}, '本镜参考答案'), hideBtn),
      ansGrid,
      el('div', { class: 'p-ans-overview' }, el('b', {}, '镜头概况'), el('p', {}, answers.overview)),
      el('div', { class: 'p-ans-prompt' },
        el('div', { class: 'p-ans-prompt-head' }, el('span', {}, '参考总提示词'), el('div', { class: 'button-row' }, copyZh, copyEn)),
        el('p', {}, answers.prompt_zh),
        el('p', { class: 'muted', lang: 'en' }, answers.prompt_en)));
  }

  setCardAnswer(unitId, expanded) {
    if (expanded) this.revealed.add(unitId);
    else this.revealed.delete(unitId);
    this.answerViews.get(unitId)?.();
  }

  toggleAllAnswers() {
    const expand = this.lastUnits.some(unit => !this.revealed.has(unit.id));
    for (const unit of this.lastUnits) this.setCardAnswer(unit.id, expand);
    this.syncAllAnswerButton();
  }

  stopCardPlayback(unitId) {
    const timer = this.timers.get(unitId);
    if (timer) {
      clearTimeout(timer);
      this.timers.delete(unitId);
    }
    const card = $(`#cards-wall [data-unit="${unitId}"]`);
    const btn = card ? $('.p-play-btn', card) : null;
    if (btn) {
      btn.setAttribute('aria-pressed', 'false');
      btn.textContent = '▶ 动效';
    }
  }

  toggleCardPlayback(unitId, frames, setFrame, btn) {
    if (this.timers.has(unitId)) {
      this.stopCardPlayback(unitId);
      return;
    }
    if (frames.length < 2) return;
    btn.setAttribute('aria-pressed', 'true');
    btn.textContent = '■ 停止';
    let idx = 1;
    const step = () => {
      if (!btn.isConnected) {
        this.timers.delete(unitId);
        return;
      }
      const nextIdx = idx % frames.length;
      idx += 1;
      const currentTimer = this.timers.get(unitId);
      const probe = new Image();
      const resume = loaded => {
        if (this.timers.get(unitId) !== currentTimer || !btn.isConnected) return;
        if (loaded) setFrame(nextIdx);
        this.timers.set(unitId, setTimeout(step, 620));
      };
      probe.onload = () => resume(true);
      probe.onerror = () => resume(false);
      probe.src = assetUrl(frames[nextIdx].url);
    };
    setFrame(0);
    this.timers.set(unitId, setTimeout(step, 520));
  }

  handleKeydown(event) {
    if ($('#view-cards').hidden || this.mode !== 'practice' || $('dialog[open]')) return;
    if (event.altKey && (event.key === 'a' || event.key === 'A')) {
      const targetId = this.activeUnitId ?? this.lastUnits[0]?.id;
      const card = targetId ? $(`#cards-wall [data-unit="${targetId}"]`) : null;
      const btn = card ? $('.p-ans-btn', card) : null;
      if (btn) {
        event.preventDefault();
        btn.click();
      }
      return;
    }
    if (event.altKey && (event.key === 'p' || event.key === 'P')) {
      const targetId = this.activeUnitId ?? this.lastUnits[0]?.id;
      const card = targetId ? $(`#cards-wall [data-unit="${targetId}"]`) : null;
      const btn = card ? $('.p-play-btn', card) : null;
      if (btn && !btn.hidden) {
        event.preventDefault();
        btn.click();
      }
      return;
    }
    const target = event.target;
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && target?.classList?.contains('p-field-input')) {
      event.preventDefault();
      const inputs = $$('#cards-wall .p-field-input');
      const idx = inputs.indexOf(target);
      if (idx >= 0 && idx + 1 < inputs.length) {
        inputs[idx + 1].focus();
        if (inputs[idx + 1].select) inputs[idx + 1].select();
      }
    }
  }

  exportPracticeMarkdown() {
    if (!this.lastUnits.length) return toast('当前列表没有可导出的镜头');
    const works = this.getWorksMap();
    const lines = [
      '# 明知分析台 · 抽帧手写拉片复盘记录',
      '',
      `导出时间：${new Date().toLocaleString()} · 共 ${this.lastUnits.length} 镜`,
      '',
    ];
    for (const unit of this.lastUnits) {
      const work = works.get(unit.work_id);
      const practice = getPracticeState(unit);
      const statusLabel = practice.status === 'mastered' ? '✓ 已掌握' : practice.status === 'review' ? '↺ 待复盘' : '未标记';
      const timing = isVideo(unit) ? `${timecode(unit.start_sec)}–${timecode(unit.end_sec)}` : '静图';
      lines.push(`## ${work?.title ?? '作品 #' + unit.work_id} · ${unitNumber(unit)}（${timing} · ${statusLabel}）`, '');
      for (const field of PRACTICE_FIELDS) {
        const val = (practice.entries[field.key] ?? '').trim() || '（未填）';
        lines.push(`- **${field.label}**：${val}`);
      }
      const assembled = assemblePracticePrompt(practice.entries);
      if (assembled) lines.push('', `> **我的合成提示词**：${assembled}`);
      const answers = derivePracticeAnswers(unit, work);
      lines.push('', '<details><summary>参考答案与总提示词</summary>', '');
      for (const field of PRACTICE_FIELDS) {
        lines.push(`- **${field.label}**：${answers[field.key]}`);
      }
      lines.push(`- **镜头概况**：${answers.overview.replace(/\n/g, ' ｜ ')}`);
      lines.push(`- **参考中文总提示词**：${answers.prompt_zh}`);
      lines.push(`- **参考英文总提示词**：${answers.prompt_en}`, '', '</details>', '', '---', '');
    }
    const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = el('a', { href: url, download: `明知分析台_手写拉片复盘_${new Date().toISOString().slice(0, 10)}.md` });
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast(`已导出 ${this.lastUnits.length} 镜复盘 Markdown`);
  }
}
