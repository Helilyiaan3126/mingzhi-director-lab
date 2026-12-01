import { $, assetUrl, badge, bindImageRecovery, button, copyText, el, flowMaximum, isOfflineBundle, isVideo, metrics, numeric, percent, probeBackendOffline, shotCard, table, timecode, toast, updateCardFlags } from './ui.js';

const video = $('#stage-video');
const picture = $('#stage-image');
const viewport = $('#viewport');
const plane = $('#media-plane');
const canvas = $('#composition');
const seekBar = $('#seek');

const temperature = { warm: '偏暖', neutral: '中性', cool: '偏冷' };

export function physicalMetrics(physics) {
  return [
    ['分辨率', physics.width ? physics.width + ' × ' + physics.height : '—'],
    ['画幅比', physics.aspect_ratio], ['色温倾向', temperature[physics.temperature]],
    ['明暗对比度', percent(physics.contrast, 1)], ['冷暖指数', numeric(physics.warmth, 4)],
    ['源帧率', physics.fps ? numeric(physics.fps, 2) + ' fps' : '—'],
    ['视频编码', physics.codec], ['镜头时长', physics.shot_duration == null ? '—' : numeric(physics.shot_duration, 3) + ' s'],
    ['光流均值', numeric(physics.motion_energy_mean, 5)], ['光流峰值', numeric(physics.motion_energy_peak, 5)],
    ['音轨', typeof physics.has_audio === 'boolean' ? (physics.has_audio ? '有音轨' : '无音轨') : '—'],
  ];
}

function drawGrid(width, height) {
  const mode = $('#grid-mode').value;
  canvas.hidden = !mode;
  if (!mode) return;
  const scale = Math.min(window.devicePixelRatio || 1, 2160 / Math.max(width, height));
  canvas.width = Math.max(1, Math.round(width * scale));
  canvas.height = Math.max(1, Math.round(height * scale));
  const ctx = canvas.getContext('2d');
  ctx.scale(scale, scale);
  ctx.beginPath();
  const line = (x1, y1, x2, y2) => {
    ctx.moveTo(x1 * width, y1 * height);
    ctx.lineTo(x2 * width, y2 * height);
  };
  if (mode === 'thirds') {
    for (const division of [1 / 3, 2 / 3]) {
      line(division, 0, division, 1);
      line(0, division, 1, division);
    }
  } else if (mode === 'diagonal') {
    line(0, 0, 1, 1);
    line(0, 1, 1, 0);
  } else if (mode === 'center') {
    line(.5, 0, .5, 1);
    line(0, .5, 1, .5);
  } else {
    const phi = (1 + Math.sqrt(5)) / 2;
    const centerX = .68;
    const centerY = .59;
    for (let step = 0; step <= 160; step++) {
      const angle = step * Math.PI / 32;
      const radius = Math.pow(phi, -angle / (Math.PI / 2));
      const x = (centerX + Math.cos(angle + Math.PI) * radius * .68) * width;
      const y = (centerY + Math.sin(angle + Math.PI) * radius * .82) * height;
      if (step === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
  }
  ctx.lineWidth = 2.7;
  ctx.strokeStyle = '#151515c7';
  ctx.stroke();
  ctx.lineWidth = 1.12;
  ctx.strokeStyle = '#ffffffe0';
  ctx.stroke();
}

function renderWorkBlueprint(work) {
  const panel = $('#work-blueprint');
  const blueprint = work?.commercial_blueprint_json ?? {};
  const packaging = work?.packaging_notes_json ?? {};
  panel.hidden = !Object.keys(blueprint).length && !Object.keys(packaging).length;
  const display = value => {
    if (value == null) return '';
    if (Array.isArray(value)) return value.map(display).filter(Boolean).join('；');
    if (typeof value === 'object') {
      return Object.entries(value).map(([k, v]) => `${k}: ${display(v)}`).join(' · ');
    }
    return String(value);
  };
  const fields = (object, labels) => Object.entries(object)
    .filter(([key, value]) => labels[key] !== '' && value != null && value !== '' &&
      !(Array.isArray(value) && !value.length) && !(typeof value === 'object' && !Array.isArray(value) && !Object.keys(value).length))
    .map(([key, value]) => [labels[key] ?? key, display(value)]);
  const pills = (object, labels) => el('div', { class: 'blueprint-pills' },
    fields(object, labels).map(([label, value]) => badge(label + ' ' + value)));
  const summary = fields(blueprint, {
    track_role: '赛道定位', summary_zh: '结构概述', target_audience: '目标受众', hook_3s: '前 3 秒钩子',
    rhythm_profile: '', structure_axis: '', beats: '', recurring_motifs: '', schema_version: '',
    analyzed_at: '', analysis_v1: '', model_used: '分析模型', audio_edit_manual_zh: '视听剪辑',
  });
  const rhythm = blueprint.rhythm_profile ?? {};
  const rhythmCore = rhythm.overall_metrics ?? rhythm;
  const rhythmPills = fields(rhythmCore, {
    duration_sec: '总时长（秒）', total_duration_sec: '总时长（秒）',
    shot_count: '镜头数', total_shots: '镜头数',
    mean_shot_sec: '平均镜长（秒）', mean_shot_duration_sec: '平均镜长（秒）',
    median_shot_sec: '中位镜长（秒）', median_shot_duration_sec: '中位镜长（秒）',
    min_shot_duration_sec: '最短（秒）', min_shot_ref: '最短镜',
    max_shot_duration_sec: '最长（秒）', max_shot_ref: '最长镜',
    sub_1s_shots: '<1秒', shots_1_to_3s: '1–3秒', shots_3_to_6s: '3–6秒', shots_gt_6s: '>6秒',
    temperature_distribution: '色温分布', tonal_key_distribution: '影调分布',
    motion_energy_peaks: '', phase_pace_summary: '', overall_metrics: '',
  });
  const notes = fields(packaging, {
    platform_metrics: '', caption_and_hook: '标题与钩子文案', aspect_and_carrier: '画幅与载体',
    subtitle_packaging: '字幕与屏幕包装', viral_driver_zh: '流量复盘',
  });
  const platform = packaging.platform_metrics ?? {};
  $('#work-blueprint-content').replaceChildren(...[
    summary.length ? metrics(summary) : null,
    rhythmPills.length ? el('div', { class: 'blueprint-pills' }, rhythmPills.map(([k, v]) => badge(k + ' ' + v))) : null,
    Array.isArray(rhythm.phase_pace_summary) && rhythm.phase_pace_summary.length
      ? table(['分幕节奏', '镜号', '镜数', '均镜（秒）', '节奏特征'], rhythm.phase_pace_summary.map(row =>
        ['phase', 'shots', 'shot_count', 'avg_sec', 'character'].map(k => display(row?.[k]))))
      : null,
    Array.isArray(rhythm.motion_energy_peaks) && rhythm.motion_energy_peaks.length
      ? table(['动势峰值镜', '平均光流', '说明'], rhythm.motion_energy_peaks.map(row => [
        row?.ordinal != null ? '#' + row.ordinal : display(row?.shot), display(row?.mean), display(row?.note),
      ]))
      : null,
    Array.isArray(blueprint.structure_axis) && blueprint.structure_axis.length
      ? table(['阶段', '区间', '镜号', '作用', '剪辑逻辑'], blueprint.structure_axis.map(phase =>
        ['phase', 'time_range', 'shots', 'purpose_plain_zh', 'edit_logic_zh'].map(key => display(phase?.[key]))))
      : null,
    Array.isArray(blueprint.beats) && blueprint.beats.length
      ? table(['镜号 / 区间', '核心节拍', '实证分析'], blueprint.beats.map(beat =>
        ['shot_ref', 'beat_name', 'evidence_zh'].map(key => display(beat?.[key]))))
      : null,
    Array.isArray(blueprint.recurring_motifs) && blueprint.recurring_motifs.length
      ? table(['贯穿母题', '跨镜实证'], blueprint.recurring_motifs.map(item =>
        ['motif', 'evidence_zh'].map(key => display(item?.[key]))))
      : null,
    notes.length ? metrics(notes) : null,
    Object.keys(platform).length ? pills(platform, {
      digg: '点赞', comment: '评论', share: '转发', collect: '收藏',
      comment_to_digg_pct: '评论/赞 %', share_to_digg_pct: '转发/赞 %', collect_to_digg_pct: '收藏/赞 %',
    }) : null,
  ].filter(Boolean));
}

async function frameContactSheet(frames) {
  const images = await Promise.all(frames.filter(frame => assetUrl(frame.url)).map(frame => new Promise(resolve => {
    const image = new Image();
    image.onload = () => resolve({ image, frame });
    image.onerror = () => resolve(null);
    image.src = assetUrl(frame.url);
  })));
  const loaded = images.filter(Boolean);
  if (!loaded.length) return null;
  const sheet = el('canvas');
  const columns = Math.min(4, loaded.length);
  const width = 300;
  const height = 194;
  sheet.width = columns * width;
  sheet.height = Math.ceil(loaded.length / columns) * height;
  const ctx = sheet.getContext('2d');
  ctx.fillStyle = '#191B1F';
  ctx.fillRect(0, 0, sheet.width, sheet.height);
  ctx.font = '16px monospace';
  for (const [index, { image, frame }] of loaded.entries()) {
    const x = (index % columns) * width;
    const y = Math.floor(index / columns) * height;
    const scale = Math.min((width - 12) / image.width, (height - 34) / image.height);
    const w = image.width * scale;
    const h = image.height * scale;
    ctx.drawImage(image, x + (width - w) / 2, y + (height - 24 - h) / 2, w, h);
    ctx.fillStyle = '#F0F2F5';
    ctx.fillText('#' + String(index + 1).padStart(2, '0') + '  ' + numeric(frame.time_sec, 2) + 's', x + 10, y + height - 10);
  }
  return sheet.toDataURL('image/jpeg', .9);
}

export class Stage {
  constructor(onUnit) {
    this.onUnit = onUnit;
    this.units = [];
    this.cards = new Map();
    this.sources = new Map();
    this.sourceShots = new Map();
    this.rate = 1;
    this.loop = false;
    this.videoFallback = false;
    this.resetPosition();

    $('#play').onclick = () => this.togglePlayback();
    $('#prev-frame').onclick = () => this.step(-1);
    $('#next-frame').onclick = () => this.step(1);
    $('#loop').onclick = event => {
      this.loop = !this.loop;
      event.currentTarget.setAttribute('aria-pressed', this.loop);
    };
    $('#rate').onchange = event => { video.playbackRate = this.rate = Number(event.target.value); };
    $('#grid-mode').onchange = () => this.layout();
    $('#zoom-in').onclick = () => this.zoomBy(1.25);
    $('#zoom-out').onclick = () => this.zoomBy(.8);
    $('#fit-native').onclick = () => {
      this.native = !this.native;
      this.zoom = 1;
      this.x = this.y = 0;
      this.layout();
    };
    $('#sheet-image').addEventListener('error', () => {
      toast('联排图加载失败。', true);
      probeBackendOffline();
    });
    $('#sheet-open').onclick = async () => {
      const unit = this.unit;
      const dialog = $('#sheet-dialog');
      const image = $('#sheet-image');
      const request = this.sheetRequest = Symbol();
      image.removeAttribute('src');
      $('#sheet-title').textContent = isOfflineBundle() ? '关键帧联排图' : '带水印联排图';
      dialog.showModal();
      const url = unit.contact_sheet_url.startsWith('canvas://')
        ? await frameContactSheet(unit.keyframes_json) : assetUrl(unit.contact_sheet_url);
      if (!dialog.open || request !== this.sheetRequest) return;
      if (url) image.src = url;
      else toast('当前镜头暂无可用的关键帧联排图。', true);
    };
    $('#storyboard-open').onclick = () => {
      $('#storyboard-image').src = assetUrl(this.work.storyboard_url);
      $('#storyboard-dialog').showModal();
    };
    $('#storyboard-image').onerror = () => toast('整片缩略图加载失败。', true);
    seekBar.oninput = () => {
      const time = Number(seekBar.value);
      if (this.thumbnailOnly && this.loop) {
        this.seek(Math.max(this.unit.start_sec, Math.min(time, this.unit.end_sec)));
        return;
      }
      const match = this.shotAt(time);
      if (match && match.id !== this.unit.id) this.choose(match, { follow: true });
      this.seek(time);
    };
    video.addEventListener('loadedmetadata', () => {
      if (this.thumbnailOnly || !isVideo(this.unit)) return;
      if (video.videoWidth === 0) {
        this.enableVideoFrameFallback('当前浏览器不支持该视频编码画面，已自动启用拐点帧预览');
        return;
      }
      this.videoFallback = false;
      video.hidden = false;
      picture.hidden = true;
      this.updatePlaybackButton();
      video.playbackRate = this.rate;
      if (this.pendingSeek != null) {
        this.seek(this.pendingSeek);
      }
      this.layout();
      this.updatePlayback();
    });
    video.addEventListener('timeupdate', () => this.updatePlayback());
    video.addEventListener('seeked', () => this.updatePlayback());
    video.addEventListener('play', () => {
      this.updatePlaybackButton();
      this.monitorFrames();
    });
    video.addEventListener('pause', () => this.updatePlaybackButton());
    video.addEventListener('ended', () => {
      if (!this.thumbnailOnly && this.loop && isVideo(this.unit)) {
        this.seek(this.unit.start_sec);
        this.togglePlayback();
      }
    });
    video.addEventListener('error', () => {
      if (this.thumbnailOnly || !isVideo(this.unit)) return;
      if (this.unit.thumbnail_url || this.unit.keyframes_json?.length) {
        this.enableVideoFrameFallback('视频解码受限，已自动启用拐点帧预览');
      } else {
        this.showMediaMessage('当前浏览器无法播放这份源文件。', true);
      }
    });
    picture.addEventListener('load', () => this.layout());
    picture.addEventListener('error', () => {
      if (!this.unit || (isVideo(this.unit) && !this.videoFallback)) return;
      this.showMediaMessage(this.videoFallback ? '关键帧加载失败，请点击下方对应帧重试。' : '当前浏览器无法预览这张原图。', true);
      probeBackendOffline();
    });
    viewport.addEventListener('wheel', event => {
      if (!this.unit || (isVideo(this.unit) && !this.videoFallback) || picture.hidden) return;
      event.preventDefault();
      const rect = viewport.getBoundingClientRect();
      this.zoomBy(event.deltaY < 0 ? 1.16 : 1 / 1.16, event.clientX - rect.left - rect.width / 2, event.clientY - rect.top - rect.height / 2);
    }, { passive: false });
    viewport.addEventListener('pointerdown', event => {
      if (!viewport.classList.contains('is-pannable') || event.button !== 0 || event.target.closest('a,button')) return;
      this.drag = { id: event.pointerId, x: event.clientX - this.x, y: event.clientY - this.y };
      viewport.setPointerCapture(event.pointerId);
      viewport.classList.add('is-dragging');
    });
    viewport.addEventListener('pointermove', event => {
      if (this.drag?.id !== event.pointerId) return;
      this.x = event.clientX - this.drag.x;
      this.y = event.clientY - this.drag.y;
      this.layout();
    });
    const release = () => {
      this.drag = null;
      viewport.classList.remove('is-dragging');
    };
    viewport.addEventListener('lostpointercapture', release);
    new ResizeObserver(() => this.layout()).observe(viewport);
    document.addEventListener('keydown', event => {
      if ($('#view-stage').hidden || !isVideo(this.unit) || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
          $('dialog[open]') || event.target.closest('input,select,textarea,button,a,summary,[contenteditable]')) return;
      if (!['ArrowLeft', 'ArrowRight', ' '].includes(event.key)) return;
      event.preventDefault();
      if (event.key === ' ') { if (!event.repeat) this.togglePlayback(); }
      else this.step(event.key === 'ArrowLeft' ? -1 : 1);
    });
  }

  resetPosition() {
    this.zoom = 1;
    this.native = false;
    this.x = this.y = 0;
  }

  viewerBaseState(unit) {
    return unit
      ? [this.sources.get(unit.source_id)?.original_name, unit.physics_json.aspect_ratio].filter(Boolean).join(' / ')
      : '待载入';
  }

  enableVideoFrameFallback(reason) {
    const unit = this.unit;
    if (!unit || !isVideo(unit)) return;
    if (!unit.keyframes_json?.length && !unit.thumbnail_url) {
      this.showMediaMessage('当前浏览器无法播放这份源文件。', true);
      return;
    }
    const time = this.pendingSeek ?? video.currentTime;
    this.videoFallback = true;
    this.pendingSeek = null;
    video.pause();
    video.hidden = true;
    picture.hidden = false;
    this.seek(time >= unit.start_sec && time < unit.end_sec ? time : unit.start_sec);
    const base = this.viewerBaseState(unit);
    $('#viewer-state').textContent = base ? `${base}（已切拐点帧预览）` : '已切拐点帧预览';
    if (reason && !this.fallbackNotified) {
      this.fallbackNotified = true;
      toast(reason);
    }
    this.layout();
  }

  setWork(work, units, unitId, retain = false) {
    this.work = work;
    $('#storyboard-open').hidden = !work?.storyboard_url;
    renderWorkBlueprint(work);
    this.units = units;
    this.sources = new Map((work?.sources ?? []).map(source => [source.id, source]));
    this.sourceShots.clear();
    this.fallbackNotified = false;
    for (const unit of units.filter(isVideo)) {
      if (!this.sourceShots.has(unit.source_id)) this.sourceShots.set(unit.source_id, []);
      this.sourceShots.get(unit.source_id).push(unit);
    }
    $('#stage-work').textContent = work?.title ?? '尚未选择作品';
    $('#strip-count').textContent = units.length + ' 个单元';
    const maxFlow = flowMaximum(units);
    this.cards = new Map(units.map(unit => [unit.id, shotCard(unit, {
      title: this.sources.size > 1 ? this.sources.get(unit.source_id)?.original_name : null,
      onOpen: () => this.choose(unit),
      maxFlow,
    })]));
    $('#filmstrip').replaceChildren(...(units.length ? this.cards.values() : [el('p', { class: 'muted' }, '当前作品没有视觉单元。')]));
    const selected = units.find(unit => unit.id === unitId) ?? units[0] ?? null;
    this.choose(selected, { retain: retain && selected?.id === this.unit?.id });
  }

  choose(unit, { follow = false, retain = false } = {}) {
    if (follow && unit?.id === this.unit?.id) return;
    const previous = this.unit;
    this.unit = unit;
    this.cards.get(previous?.id)?.removeAttribute('aria-current');
    const active = this.cards.get(unit?.id);
    if (active) {
      active.setAttribute('aria-current', 'true');
      const strip = $('#filmstrip');
      if (!$('#view-stage').hidden) {
        const bounds = strip.getBoundingClientRect();
        const card = active.getBoundingClientRect();
        if (card.left < bounds.left) strip.scrollLeft += card.left - bounds.left - 7;
        if (card.right > bounds.right) strip.scrollLeft += card.right - bounds.right + 7;
      }
    }
    this.renderFrames();
    if ((!follow || this.thumbnailOnly) && !retain) this.loadMedia(unit);
    else if (retain) this.updatePlayback();
    this.onUnit(unit, { retain, follow });
  }

  loadMedia(unit) {
    const videoMode = isVideo(unit);
    const reuseFallback = this.videoFallback && video.getAttribute('src') === unit?.media_url;
    this.thumbnailOnly = !!unit && (unit.media_mode === 'thumbnail_only' || !unit.media_url);
    this.videoFallback = videoMode && this.thumbnailOnly;
    this.stopFlipbook();
    this.fallbackTime = null;
    $('#play').disabled = false;
    this.showMediaMessage(unit ? null : '尚无素材可供审片');
    video.hidden = !videoMode || this.thumbnailOnly;
    picture.hidden = !unit || (videoMode && !this.thumbnailOnly);
    $('#video-controls').hidden = seekBar.hidden = !videoMode;
    $('#image-controls').hidden = !unit || videoMode;
    $('#grid-mode').disabled = !unit;
    viewport.classList.toggle('is-still', !!unit && !videoMode);
    $('#timecode').hidden = !!unit && !videoMode;
    $('#original-link').removeAttribute('href');
    if (unit?.media_url && !this.thumbnailOnly) $('#original-link').href = unit.media_url;
    $('#viewer-state').textContent = this.viewerBaseState(unit);
    this.resetPosition();
    if (videoMode && !this.thumbnailOnly) {
      if (unit.thumbnail_url) video.poster = assetUrl(unit.thumbnail_url);
      else video.removeAttribute('poster');
      if (reuseFallback) {
        this.pendingSeek = unit.start_sec;
        this.enableVideoFrameFallback();
      } else if (video.getAttribute('src') !== unit.media_url || video.error) {
        video.pause();
        this.pendingSeek = unit.start_sec;
        video.src = unit.media_url;
        video.load();
      } else if (video.readyState > 0 && video.videoWidth === 0) {
        this.enableVideoFrameFallback();
      } else {
        this.seek(unit.start_sec);
      }
    } else {
      video.pause();
      video.removeAttribute('poster');
      if (video.hasAttribute('src')) {
        this.pendingSeek = null;
        video.removeAttribute('src');
        video.load();
      }
      if (this.thumbnailOnly && videoMode) {
        this.fallbackTime = unit.start_sec;
        $('#viewer-state').textContent = [this.viewerBaseState(unit), '关键帧预览'].filter(Boolean).join(' / ');
      } else if (unit) {
        const preview = assetUrl(unit.media_url || unit.thumbnail_url);
        if (preview && picture.getAttribute('src') !== preview) picture.src = preview;
        if (!preview) {
          picture.removeAttribute('src');
          this.showMediaMessage('当前单元暂无缩略图。', true);
        }
      } else picture.removeAttribute('src');
    }
    this.layout();
    this.updatePlayback();
  }

  showMediaMessage(message, error = false) {
    plane.hidden = !!message;
    $('#media-empty').hidden = !message;
    $('#media-message').textContent = message ?? '';
    $('#original-link').hidden = !error || this.thumbnailOnly;
    $('[data-import]', $('#media-empty')).hidden = error;
  }

  updatePlaybackButton() {
    const paused = this.videoFallback ? this.flipbook == null : video.paused;
    $('#play').disabled = this.videoFallback && !this.unit?.keyframes_json.some(frame => assetUrl(frame.url));
    $('#play').textContent = paused ? '▶' : 'Ⅱ';
    $('#play').setAttribute('aria-label', paused ? '播放' : '暂停');
  }

  async togglePlayback() {
    if (!isVideo(this.unit)) return;
    if (this.videoFallback) {
      if (this.flipbook != null) return this.stopFlipbook();
      if (!this.unit.keyframes_json.some(frame => assetUrl(frame.url))) return;
      const { start_sec: start, end_sec: end } = this.unit;
      if (this.fallbackTime >= end) this.seek(start);
      let last = performance.now();
      const tick = now => {
        const time = (this.fallbackTime ?? start) + (now - last) * this.rate / 1000;
        last = now;
        if (time >= end && !(this.loop && end > start)) {
          this.stopFlipbook();
          this.seek(end);
          return;
        }
        this.seek(time < end ? time : start + (time - start) % (end - start));
        this.flipbook = requestAnimationFrame(tick);
      };
      this.flipbook = requestAnimationFrame(tick);
      this.updatePlaybackButton();
      return;
    }
    if (!video.paused) return video.pause();
    try { await video.play(); }
    catch (error) { if (error.name !== 'AbortError') toast('无法播放当前视频。', true); }
  }

  stopFlipbook() {
    if (this.flipbook == null) return;
    cancelAnimationFrame(this.flipbook);
    this.flipbook = null;
    this.updatePlaybackButton();
  }

  pause() {
    this.stopFlipbook();
    video.pause();
  }

  seek(time) {
    if (this.videoFallback) {
      this.fallbackTime = time;
      this.updatePlayback();
      return;
    }
    if (video.readyState === 0) {
      this.pendingSeek = time;
      return;
    }
    this.pendingSeek = null;
    video.currentTime = Math.max(0, Math.min(time, Number.isFinite(video.duration) ? video.duration : time));
  }

  step(direction) {
    if (!isVideo(this.unit)) return;
    if (this.videoFallback) {
      const frames = this.unit.keyframes_json.filter(frame => assetUrl(frame.url));
      const current = frames.findIndex(frame => frame.index === this.activeFrame);
      const next = frames[current + direction] ?? (this.loop ? frames.at(direction > 0 ? 0 : -1) : null);
      if (next) this.selectKeyframe(next);
      return;
    }
    video.pause();
    const fps = this.unit.physics_json.fps;
    if (!(fps > 0)) return toast('当前素材没有帧率数据。');
    const frame = Math.round(video.currentTime * fps) + direction;
    const next = Math.max(0, frame / fps);
    if (this.loop && (next < this.unit.start_sec || next >= this.unit.end_sec)) {
      this.seek(direction > 0 ? this.unit.start_sec : Math.max(this.unit.start_sec, this.unit.end_sec - 1 / fps));
    } else this.seek(next);
  }

  shotAt(time) {
    const shots = this.sourceShots.get(this.unit?.source_id);
    if (!shots?.length) return null;
    let low = 0;
    let high = shots.length;
    while (low < high) {
      const mid = (low + high) >>> 1;
      if (shots[mid].start_sec <= time + .00001) low = mid + 1;
      else high = mid;
    }
    return shots[Math.max(0, low - 1)];
  }

  monitorFrames() {
    if (this.videoFramePending) return;
    this.videoFramePending = true;
    const advance = () => {
      this.videoFramePending = false;
      if (video.paused || !isVideo(this.unit)) return;
      this.updatePlayback();
      this.monitorFrames();
    };
    if ('requestVideoFrameCallback' in video) video.requestVideoFrameCallback(advance);
    else requestAnimationFrame(advance);
  }

  updatePlayback() {
    if (!isVideo(this.unit)) return;
    const time = this.videoFallback ? this.fallbackTime ?? this.unit.start_sec : this.pendingSeek ?? video.currentTime;
    const total = !this.videoFallback && Number.isFinite(video.duration) ? video.duration :
      this.unit.physics_json.duration ?? this.sourceShots.get(this.unit.source_id)?.at(-1)?.end_sec;
    const fps = this.unit.physics_json.fps;
    $('#timecode').textContent = timecode(time, fps) + ' / ' + timecode(total, fps);
    seekBar.max = Number.isFinite(total) && total > 0 ? total : 1;
    seekBar.value = time;
    seekBar.setAttribute('aria-valuetext', timecode(time, fps));
    if (this.videoFallback) {
      const frame = this.syncFrameAt(time);
      const preview = assetUrl(frame?.url ?? this.unit.thumbnail_url);
      if (preview) {
        this.showMediaMessage(null);
        if (picture.getAttribute('src') !== preview) picture.src = preview;
      } else {
        picture.removeAttribute('src');
        this.showMediaMessage('当前镜头暂无关键帧可供预览。', true);
      }
      this.updatePlaybackButton();
      return;
    }
    if (this.pendingSeek != null || !video.readyState || video.seeking) return;
    if (!video.paused && this.loop && time >= this.unit.end_sec) {
      this.seek(this.unit.start_sec);
      return;
    }
    const match = this.shotAt(time);
    if (match && match.id !== this.unit.id) this.choose(match, { follow: true });
    this.syncFrameAt(time);
  }

  syncFrameAt(time) {
    const frames = this.unit.keyframes_json.filter(frame => assetUrl(frame.url));
    let current = frames[0];
    for (const frame of frames) if (frame.time_sec <= time + .001) current = frame;
    if (this.activeFrame !== current?.index) {
      this.frameButtons?.get(this.activeFrame)?.removeAttribute('aria-current');
      this.frameButtons?.get(current?.index)?.setAttribute('aria-current', 'true');
      this.activeFrame = current?.index;
    }
    return current;
  }

  selectKeyframe(frame) {
    this.frameButtons?.get(this.activeFrame)?.removeAttribute('aria-current');
    this.frameButtons?.get(frame.index)?.setAttribute('aria-current', 'true');
    this.activeFrame = frame.index;
    if (this.videoFallback && picture.getAttribute('src') === assetUrl(frame.url) && picture.complete && !picture.naturalWidth) {
      picture.removeAttribute('src');
    }
    this.seek(frame.time_sec);
  }

  renderFrames() {
    const unit = this.unit;
    const strip = $('#frame-strip');
    const palette = $('#palette');
    const still = !!unit && !isVideo(unit);
    $('#frames-title').replaceChildren(still ? '五色主色板' : '动作拐点', el('span', { class: 'eyebrow' }, still ? '/ PALETTE' : '/ KEYFRAMES'));
    $('#sheet-open').hidden = !unit?.contact_sheet_url;
    strip.hidden = still;
    palette.hidden = !still;
    if (still) {
      const colors = unit.physics_json.palette ?? [];
      $('#frames-count').textContent = physicalMetrics(unit.physics_json).slice(0, 4).filter(([name]) => name !== '画幅比')
        .map(([, value]) => value ?? '—').join(' / ');
      palette.replaceChildren(...colors.map(color => {
        const swatch = button('', () => copyText(color.hex, '已复制 ' + color.hex), 'swatch', { title: '复制 ' + color.hex });
        const fill = el('i');
        fill.style.backgroundColor = color.hex;
        swatch.append(fill, el('span', {}, color.hex, el('b', {}, percent(color.ratio))));
        return swatch;
      }));
      if (!colors.length) palette.append(emptyPalette());
      return;
    }
    const frames = (unit?.keyframes_json ?? []).filter(frame => assetUrl(frame.url));
    const curve = unit?.physics_json.motion_curve ?? [];
    const peak = curve.reduce((best, point) => !best || point.energy > best.energy ? point : best, null);
    const peakFrame = peak?.energy > 0 ? frames.reduce((best, frame) => !best ||
      Math.abs(frame.time_sec - peak.time_sec) < Math.abs(best.time_sec - peak.time_sec) ? frame : best, null) : null;
    $('#frames-count').textContent = unit ? frames.length + ' 帧' : '—';
    this.activeFrame = null;
    this.frameButtons = new Map(frames.map(frame => {
      const high = peakFrame === frame;
      const title = high ? '峰值光流 ' + numeric(peak.energy, 5) + ' @ ' + numeric(peak.time_sec, 3) + ' s' : '跳到源片 ' + numeric(frame.time_sec, 3) + ' s';
      const node = button('', () => this.selectKeyframe(frame), 'frame-card', { title });
      const img = el('img', { src: assetUrl(frame.url), alt: '', decoding: 'async' });
      bindImageRecovery(img, frame.url, { container: node });
      node.append(img, el('span', { class: 'frame-caption' },
        numeric(frame.time_sec, 2) + ' s', high ? el('span', { class: 'frame-peak' }, '峰') : null));
      return [frame.index, node];
    }));
    strip.replaceChildren(...(frames.length ? this.frameButtons.values() : [el('p', { class: 'muted' }, '载入镜头后显示动作拐点。')]));
  }

  updateFlags(unit) { updateCardFlags(this.cards.get(unit.id), unit); }

  baseScale() {
    const physics = this.unit.physics_json;
    const videoMode = isVideo(this.unit) && !this.videoFallback;
    const width = (videoMode ? video.videoWidth : picture.naturalWidth) || physics.width || 16;
    const height = (videoMode ? video.videoHeight : picture.naturalHeight) || physics.height || 9;
    const fit = Math.min(viewport.clientWidth / width, viewport.clientHeight / height);
    return { width, height, fit };
  }

  zoomBy(factor, anchorX = 0, anchorY = 0) {
    if (!this.unit || (isVideo(this.unit) && !this.videoFallback)) return;
    const previous = this.zoom;
    this.zoom = Math.max(.15, Math.min(12, this.zoom * factor));
    const ratio = this.zoom / previous;
    this.x = anchorX + (this.x - anchorX) * ratio;
    this.y = anchorY + (this.y - anchorY) * ratio;
    this.layout();
  }

  layout() {
    if (!this.unit || !viewport.clientWidth) return;
    const { width, height, fit } = this.baseScale();
    const still = !isVideo(this.unit) || this.videoFallback;
    const scale = !isVideo(this.unit) ? (this.native ? 1 : fit) * this.zoom : fit;
    const w = width * scale;
    const h = height * scale;
    const maxX = Math.max(0, (w - viewport.clientWidth) / 2);
    const maxY = Math.max(0, (h - viewport.clientHeight) / 2);
    this.x = Math.max(-maxX, Math.min(maxX, this.x));
    this.y = Math.max(-maxY, Math.min(maxY, this.y));
    plane.style.width = w + 'px';
    plane.style.height = h + 'px';
    plane.style.left = 'calc(50% + ' + this.x + 'px)';
    plane.style.top = 'calc(50% + ' + this.y + 'px)';
    viewport.classList.toggle('is-pannable', !isVideo(this.unit) && (maxX > 1 || maxY > 1));
    $('#zoom-level').value = percent(scale);
    $('#fit-native').textContent = this.native ? '原图像素' : '适应视口';
    $('#fit-native').setAttribute('aria-pressed', this.native);
    drawGrid(w, h);
  }
}

const emptyPalette = () => badge('没有可用的颜色数据');
