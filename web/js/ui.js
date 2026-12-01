import {
  LENSES, effectiveFullPrompt, effectiveLensOverview, effectiveOverview, extractCardSpecs,
  firstClause, lensCards, resolveFourLens,
} from './unit-summary.js';

export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const bundleData = $('#mz-bundle-data');
const __MZ_BUNDLE__ = bundleData ? JSON.parse(bundleData.textContent) : null;
const offlineWorks = new Map(__MZ_BUNDLE__?.works.map(work => [work.id, work]));
const offlineUnits = new Map(__MZ_BUNDLE__?.units.map(unit => [unit.id, unit]));
const offlineEditsKey = 'mz.share.' + __MZ_BUNDLE__?.id;
const offlineEdits = __MZ_BUNDLE__ ? readLocal(offlineEditsKey, {}) : {};
export const isOfflineBundle = () => __MZ_BUNDLE__ !== null;
export const assetUrl = url => url?.startsWith('asset://') ? __MZ_BUNDLE__?.assets[url.slice(8)] : url;

function offlineApi(path, method, patch) {
  const [route, query] = path.split('?');
  const params = new URLSearchParams(query);
  const unitId = Number(/^\/units\/(\d+)$/.exec(route)?.[1]);
  const workId = Number(/^\/works\/(\d+)(?:\/units)?$/.exec(route)?.[1]);
  const getUnit = id => ({ ...offlineUnits.get(id), ...offlineEdits[id] });
  const unitsFor = id => [...offlineUnits.values()].filter(unit => !id || unit.work_id === id).map(unit => getUnit(unit.id));
  if (method === 'PATCH' && offlineUnits.has(unitId)) {
    const previous = getUnit(unitId);
    const changes = { ...offlineEdits[unitId], ...patch };
    if (patch.overview_json) {
      const current = previous.overview_json;
      changes.overview_json = { ...current, ...patch.overview_json };
      if (patch.overview_json.overviews) {
        changes.overview_json.overviews = { ...current?.overviews, ...patch.overview_json.overviews };
      }
    }
    if ('lego_blocks_json' in patch) changes.compiled_prompts_json = {};
    offlineEdits[unitId] = changes;
    writeLocal(offlineEditsKey, offlineEdits);
    return getUnit(unitId);
  }
  if (method !== 'GET') throw new Error('此操作需要连接明知分析台服务。分享包支持本地手记、星标与练习。');
  if (route === '/works') return __MZ_BUNDLE__.works;
  if (offlineWorks.has(workId)) return route.endsWith('/units') ? unitsFor(workId) : offlineWorks.get(workId);
  if (offlineUnits.has(unitId)) return getUnit(unitId);
  if (route === '/jobs' || route === '/proposals') return [];
  if (route === '/ontology') return __MZ_BUNDLE__.ontology.filter(term =>
    ['status', 'perspective'].every(field => !params.has(field) || params.get(field) === term[field]));
  if (route === '/patterns') return __MZ_BUNDLE__.patterns;
  if (route === '/search') {
    const words = (params.get('q') ?? '').toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return [];
    return unitsFor(Number(params.get('work_id'))).filter(unit => {
      const text = [offlineWorks.get(unit.work_id)?.title, unit.user_notes, unit.repro_note,
        JSON.stringify([unit.lego_blocks_json, unit.analysis_cards_json, unit.overview_json, unit.terms_json, unit.transcript_json]),
      ].join(' ').toLowerCase();
      return words.every(word => text.includes(word));
    }).slice(0, Number(params.get('limit') ?? 50));
  }
  throw Object.assign(new Error('分享包中没有这条记录。'), { status: 404 });
}

export const isSharedUnit = id => !isOfflineBundle() || offlineUnits.has(id);

export function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value == null || value === false) continue;
    if (name === 'class') node.className = value;
    else node.setAttribute(name, value === true ? '' : value);
  }
  node.append(...children.flat().filter(child => child != null));
  return node;
}

export function button(text, action, className = 'button', attributes = {}) {
  const node = el('button', { type: 'button', class: className, ...attributes }, text);
  node.addEventListener('click', action);
  return node;
}

export const badge = (text, kind = '') => el('span', { class: 'badge ' + kind }, text);
export const empty = text => el('p', { class: 'empty' }, text);
export const numeric = (value, digits = 2) => Number.isFinite(value) ? value.toFixed(digits) : '—';
export const percent = (value, digits = 0) => Number.isFinite(value) ? numeric(value * 100, digits) + '%' : '—';
export const unitNumber = unit => 'U' + String(unit.ordinal).padStart(2, '0');
export const isVideo = unit => unit?.unit_type === 'shot';
export const jobIsActive = job => job.status === 'queued' || job.status === 'running';

export function timecode(seconds, fps) {
  if (!Number.isFinite(seconds)) return '--:--:--';
  const time = Math.max(0, seconds);
  const whole = Math.floor(time);
  const parts = [Math.floor(whole / 3600), Math.floor(whole / 60) % 60, whole % 60];
  if (fps > 0) parts.push(Math.min(Math.ceil(fps) - 1, Math.floor((time - whole) * fps + 1e-6)));
  return parts.map(part => String(part).padStart(2, '0')).join(':');
}

export function debounce(callback, milliseconds) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => callback(...args), milliseconds);
  };
}

export async function api(path, { method = 'GET', json, body, headers, signal, keepalive } = {}) {
  if (isOfflineBundle()) {
    signal?.throwIfAborted();
    return offlineApi(path, method, json);
  }
  const response = await fetch('/api' + path, {
    method, signal, keepalive,
    headers: json === undefined ? headers : { 'Content-Type': 'application/json', ...headers },
    body: json === undefined ? body : JSON.stringify(json),
  });
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (response.ok && data !== null) return data;
  const detail = data?.detail;
  const message = Array.isArray(detail)
    ? detail.map(item => item.msg).join(' / ')
    : detail || '请求失败（HTTP ' + response.status + '）';
  throw Object.assign(new Error(message), { status: response.status, data });
}

let toastTimer;
export function toast(message, error = false) {
  const node = $('#toast');
  node.textContent = message;
  node.classList.toggle('error-text', error);
  node.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { node.hidden = true; }, error ? 5800 : 2600);
}

export async function copyText(text, description = '已复制') {
  try {
    await navigator.clipboard.writeText(text);
    toast(description);
  } catch {
    toast('剪贴板不可用，请选中文本后手动复制。', true);
  }
}

export function readLocal(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; }
  catch { return fallback; }
}

export function writeLocal(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); }
  catch { /* The current session can still use the setting. */ }
}

export function details(title, ...children) {
  return el('details', {}, el('summary', {}, title), ...children);
}

export function table(headers, rows) {
  return el('div', { class: 'table-wrap' }, el('table', {},
    el('thead', {}, el('tr', {}, headers.map(head => el('th', { scope: 'col' }, head)))),
    el('tbody', {}, rows.map(row => el('tr', {}, row.map(cell => el('td', {}, cell ?? '—')))))));
}

export function metrics(pairs) {
  return el('dl', { class: 'metrics-grid' }, pairs.flatMap(([label, value]) => [
    el('dt', {}, label), el('dd', {}, value ?? '—'),
  ]));
}

let lastProbeAt = 0;
let probingOffline = false;
export function probeBackendOffline() {
  if (isOfflineBundle()) return;
  const now = Date.now();
  if (probingOffline || now - lastProbeAt < 8000) return;
  lastProbeAt = now;
  probingOffline = true;
  fetch('/api/health', { cache: 'no-store' })
    .then(response => { if (!response.ok) throw new Error('HTTP ' + response.status); })
    .catch(() => {
      toast('本地服务 (127.0.0.1:8194) 未连接，请运行「启动明知分析台.bat」后重试', true);
    })
    .finally(() => { probingOffline = false; });
}

function appendRetryParam(url, token) {
  if (url.startsWith('data:')) return url;
  const clean = String(url).replace(/([?&])_r=[^&]+&?/, '$1').replace(/[?&]$/, '');
  return clean + (clean.includes('?') ? '&' : '?') + '_r=' + encodeURIComponent(token);
}

export function bindImageRecovery(img, src, { container, fallbackSrc, onRetry } = {}) {
  src = assetUrl(src);
  fallbackSrc = assetUrl(fallbackSrc);
  if (!img || !src) return;
  const host = container ?? img.parentElement;
  let attempts = 0;
  let timer = null;
  let usedFallback = false;

  const clearBroken = () => {
    host?.classList.remove('is-img-broken');
    host?.querySelector(':scope > .img-broken-hint')?.remove();
  };

  const retryLoad = event => {
    event?.preventDefault?.();
    event?.stopPropagation?.();
    clearTimeout(timer);
    attempts = 0;
    usedFallback = false;
    clearBroken();
    img.src = appendRetryParam(src, Date.now());
    onRetry?.();
  };

  img.addEventListener('load', () => {
    clearTimeout(timer);
    clearBroken();
  });

  img.addEventListener('error', () => {
    if (img.dataset.hoverPreview === '1') {
      delete img.dataset.hoverPreview;
      img.src = src;
      return;
    }
    if (attempts < 2) {
      attempts += 1;
      const delay = attempts === 1 ? 600 : 1800;
      clearTimeout(timer);
      timer = setTimeout(() => {
        if (img.isConnected) img.src = appendRetryParam(src, attempts);
      }, delay);
      return;
    }
    if (fallbackSrc && !usedFallback && fallbackSrc !== src) {
      usedFallback = true;
      img.src = fallbackSrc;
      return;
    }
    if (host) {
      host.classList.add('is-img-broken');
      if (!host.querySelector(':scope > .img-broken-hint')) {
        const hint = el('span', { class: 'img-broken-hint', role: 'button', tabindex: '0' }, '加载失败 · 点击重试');
        hint.addEventListener('click', retryLoad);
        hint.addEventListener('keydown', event => {
          if (event.key === 'Enter' || event.key === ' ') retryLoad(event);
        });
        host.append(hint);
      }
    }
    probeBackendOffline();
  });
}

function attachSafeHoverFrames(trigger, image, thumb, keyframes, onFrameLabel) {
  keyframes = keyframes?.filter(frame => assetUrl(frame.url));
  if (!image || !keyframes || keyframes.length < 2) return;
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  let timer;
  let frameIndex = 0;
  let active = false;

  const advance = () => {
    if (!active || !trigger.isConnected || reducedMotion.matches) return;
    const idx = frameIndex++ % keyframes.length;
    const next = keyframes[idx];
    const probe = new Image();
    probe.onload = () => {
      if (!active || !trigger.isConnected) return;
      image.dataset.hoverPreview = '1';
      image.src = assetUrl(next.url);
      onFrameLabel?.(idx + 1, keyframes.length);
      timer = setTimeout(advance, 560);
    };
    probe.onerror = () => {
      if (active && trigger.isConnected) timer = setTimeout(advance, 560);
    };
    probe.src = assetUrl(next.url);
  };

  trigger.addEventListener('pointerenter', event => {
    if (event.pointerType !== 'mouse' || reducedMotion.matches) return;
    active = true;
    frameIndex = 0;
    timer = setTimeout(advance, 260);
  });
  trigger.addEventListener('pointerleave', () => {
    active = false;
    clearTimeout(timer);
    delete image.dataset.hoverPreview;
    image.src = thumb;
    onFrameLabel?.(0, keyframes.length);
  });
}

export function shotCard(unit, { title, onOpen, maxFlow, hover = false } = {}) {
  const video = isVideo(unit);
  const thumb = assetUrl(unit.thumbnail_url ?? unit.keyframes_json[0]?.url);
  const image = thumb && el('img', { src: thumb, alt: '', loading: 'lazy', decoding: 'async' });
  const flags = el('span', { class: 'shot-flags' },
    el('span', { class: 'star-flag', title: '已星标', hidden: !unit.starred }, '★'),
    el('span', { class: 'badge score-flag', title: '复刻评分', hidden: unit.repro_score == null },
      unit.repro_score == null ? '' : numeric(unit.repro_score, 1) + '/5'));
  const timing = video
    ? timecode(unit.start_sec) + ' / ' + numeric(unit.end_sec - unit.start_sec, 2) + ' s'
    : unit.physics_json.aspect_ratio ?? '静图';
  const flow = unit.physics_json.motion_energy_mean;
  const bar = video && el('span', { class: 'flow-bar', title: '镜头平均光流 ' + numeric(flow, 4) }, el('i'));
  if (bar) {
    bar.style.display = 'block';
    bar.firstElementChild.style.width = percent(maxFlow > 0 ? flow / maxFlow : 0);
  }
  const thumbWrap = el('span', { class: 'shot-thumb' }, image || null, flags);
  if (image) {
    bindImageRecovery(image, thumb, { container: thumbWrap, fallbackSrc: unit.keyframes_json[0]?.url });
  }
  const card = button('', onOpen, 'shot-card', { 'data-unit': unit.id, title: title || unitNumber(unit) });
  card.append(thumbWrap,
    el('span', { class: 'shot-info' }, title ? el('span', { class: 'shot-source' }, title) : null,
      el('span', { class: 'shot-timing' }, el('b', {}, unitNumber(unit)), el('span', {}, timing)), bar || null));
  if (hover && video) attachSafeHoverFrames(card, image, thumb, unit.keyframes_json);
  return card;
}

function cardExcerpt(value, limit = 100) {
  const line = value?.split('\n').map(part => part.trim()).find(part => part && !/^【[^】]+】$/.test(part));
  const text = firstClause(line);
  return text.length > limit ? text.slice(0, limit - 1) + '…' : text;
}

export function overviewCard(unit, { work, lens = 'default', units = [], onOpen, onStar, maxFlow } = {}) {
  const video = isVideo(unit);
  const frames = unit.keyframes_json ?? [];
  const physics = unit.physics_json ?? {};
  const thumb = assetUrl(unit.thumbnail_url ?? frames[0]?.url);
  const title = work?.title ?? '作品 #' + unit.work_id;
  const view = resolveFourLens(unit, work, units);
  const summaryUnit = unit.four_lens_view === view ? unit : { ...unit, four_lens_view: view };
  const currentLens = LENSES.find(([key]) => key === lens);
  const lensName = currentLens?.[1];
  const highlights = lensName ? [] : LENSES.map(([key]) => cardExcerpt(effectiveLensOverview(summaryUnit, work, key), 48));
  const overview = lensName ? effectiveLensOverview(summaryUnit, work, lens) :
    cardExcerpt(unit.overview_json?.bundle_zh) || [...new Set(highlights.filter(Boolean))].join(' · ') || effectiveOverview(unit, work).text;
  const cards = lensName ? lensCards(view, lens, unit).filter(card => card.observation_zh || card.inference_zh || card.takeaway_zh).slice(0, 3) : [];
  const specs = extractCardSpecs(unit);
  const timing = video
    ? timecode(unit.start_sec) + ' – ' + timecode(unit.end_sec) + ' · ' + numeric(unit.end_sec - unit.start_sec, 2) + 's'
    : (physics.width ? physics.width + '×' + physics.height : '静图');

  const starBtn = button(unit.starred ? '★ 已星标' : '☆ 星标', event => {
    event.stopPropagation();
    onStar?.(unit);
  }, 'button compact ov-star star-flag', { 'aria-pressed': !!unit.starred, title: '切换星标' });

  const scoreBadge = el('span', { class: 'badge ok score-flag', hidden: unit.repro_score == null },
    unit.repro_score == null ? '' : '复刻 ' + numeric(unit.repro_score, 1) + '/5');

  const head = el('header', { class: 'ov-head' },
    el('div', { class: 'ov-id' },
      el('b', { class: 'ov-num' }, unitNumber(unit)),
      el('span', { class: 'ov-timing' }, timing),
      badge(lensName || '默认概况', lensName ? 'signal' : ''),
    ),
    el('div', { class: 'ov-head-actions' }, scoreBadge, starBtn));

  const image = thumb && el('img', { src: thumb, alt: title + ' ' + unitNumber(unit), loading: 'lazy', decoding: 'async' });
  const kfCount = frames.length;
  const frameTag = el('span', { class: 'ov-frame-tag' }, video ? (kfCount ? kfCount + ' 拐点' : '视频镜') : '静图');
  const flow = physics.motion_energy_mean;
  const flowBar = video ? el('span', { class: 'flow-bar', title: '镜头平均光流 ' + numeric(flow, 4) }, el('i')) : null;
  if (flowBar) {
    flowBar.style.display = 'block';
    flowBar.firstElementChild.style.width = percent(maxFlow > 0 ? flow / maxFlow : 0);
  }
  const mediaTrigger = button('', onOpen, 'ov-media', { title: '进入大屏精拆' });
  mediaTrigger.append(image || el('span', { class: 'muted' }, '暂无预览图'), frameTag);
  if (image) {
    bindImageRecovery(image, thumb, { container: mediaTrigger, fallbackSrc: frames[0]?.url });
    if (video) {
      attachSafeHoverFrames(mediaTrigger, image, thumb, frames, (current, total) => {
        frameTag.textContent = current ? `帧 ${current}/${total}` : `${total} 拐点`;
      });
    }
  }

  const specPills = [
    physics.aspect_ratio ? el('span', { class: 'ov-spec-pill' }, physics.aspect_ratio) : null,
    specs.optics ? el('span', { class: 'ov-spec-pill' }, specs.optics) : null,
    specs.camera ? el('span', { class: 'ov-spec-pill' }, '运镜：' + specs.camera) : null,
    specs.lighting ? el('span', { class: 'ov-spec-pill' }, '光影：' + specs.lighting) : null,
  ].filter(Boolean);

  const detailRows = lensName ? cards.map(card => {
    const code = card.type_id ?? card.id;
    return el('div', { class: 'ov-detail-row' }, el('b', { class: 'element-code' }, code),
      el('span', {}, el('strong', {}, card.title_zh), ' · ',
        cardExcerpt(card.observation_zh || card.inference_zh || card.takeaway_zh)));
  }) : [
    specs.subject ? el('div', { class: 'ov-detail-row' }, el('b', {}, '主体'), el('span', {}, specs.subject)) : null,
    specs.action ? el('div', { class: 'ov-detail-row' }, el('b', {}, video ? '动作' : '空间'), el('span', {}, specs.action)) : null,
    specs.dialogue ? el('div', { class: 'ov-detail-row' }, el('b', {}, specs.hasTranscript ? '台词' : '剪点'), el('span', {}, specs.dialogue)) : null,
  ].filter(Boolean);

  const termChips = !lensName && specs.terms.length
    ? el('div', { class: 'ov-terms' },
        specs.terms.map(term => el('span', { class: 'badge' }, term)),
        specs.totalTerms > specs.terms.length ? el('span', { class: 'readout' }, '+' + (specs.totalTerms - specs.terms.length)) : null)
    : null;

  const progressRow = (specs.quizFilledCount > 0 || specs.notes)
    ? el('div', { class: 'ov-note-bar' },
        specs.quizFilledCount > 0 ? badge(`练习 ${specs.quizFilledCount}/${specs.totalCards}`, 'ok') : null,
        specs.notes ? el('span', { class: 'ov-note-preview' }, '手记：' + specs.notes) : null)
    : null;

  const body = el('div', { class: 'ov-body' },
    el('div', { class: 'ov-work-title' }, title),
    el('div', { class: 'ov-overview' },
      el('div', { class: 'ov-label' }, lensName ? '镜头概况 · ' + lensName : '整镜亮点'),
      el('p', { class: 'ov-summary' }, overview || '暂无拆解概况，进入大屏后可补充或查看物理指标。')),
    specPills.length ? el('div', { class: 'ov-specs' }, specPills) : null,
    detailRows.length ? el('div', { class: 'ov-details' }, detailRows) : null,
    termChips,
    progressRow);

  const copyOverview = button('复制概况', () => {
    if (!overview) return toast('当前镜头暂无概况可复制');
    void copyText(overview, '已复制镜头概况');
  }, 'button compact');

  const copyFull = button('复制完整提示词', () => {
    const prompts = effectiveFullPrompt(unit);
    const merged = [prompts.zh, prompts.en].filter(Boolean).join('\n\n');
    if (!merged) return toast('当前镜头暂无提示词可复制');
    void copyText(merged, '已复制完整提示词');
  }, 'button compact');

  const enterStage = button('进入大屏 →', onOpen, 'button compact primary');

  const foot = el('footer', { class: 'ov-foot' }, copyOverview, copyFull, enterStage);

  return el('article', { class: 'overview-card', 'data-unit': unit.id }, head, mediaTrigger, flowBar, body, foot);
}

export const flowMaximum = units => units.reduce((max, unit) => Math.max(max, unit.physics_json.motion_energy_mean ?? 0), 0);

export function updateCardFlags(card, unit) {
  if (!card) return;
  const star = $('.star-flag', card);
  if (star) {
    if (card.classList.contains('overview-card')) {
      star.textContent = unit.starred ? '★ 已星标' : '☆ 星标';
      star.setAttribute('aria-pressed', !!unit.starred);
    } else {
      star.hidden = !unit.starred;
    }
  }
  const score = $('.score-flag', card);
  if (score) {
    score.hidden = unit.repro_score == null;
    score.textContent = unit.repro_score == null
      ? ''
      : (card.classList.contains('overview-card') ? '复刻 ' : '') + numeric(unit.repro_score, 1) + '/5';
  }
}

export function download(url, filename = '') {
  const link = el('a', { href: url, download: filename });
  document.body.append(link);
  link.click();
  link.remove();
}
