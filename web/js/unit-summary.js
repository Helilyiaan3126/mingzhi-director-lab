const ALL_BLOCK_KEYS = [
  'B01_medium_style', 'B02_subject_identity', 'B03_wardrobe_material', 'B04_gaze_microexpr',
  'B05_composition_optics', 'B06_lighting_atmosphere', 'B07_space_props', 'B08_action_kinetics',
  'B09_camera_motion', 'B10_audio_edit_logic',
];

const STILL_BLOCK_KEYS = ALL_BLOCK_KEYS.slice(0, 7);

export const LENSES = [['idea', '想法'], ['shoot', '拍法'], ['edit', '剪法'], ['aigc', 'AIGC']];

export const DIRECTOR_CARDS = {
  D01: '全片定位与承接', D02: '核心目的与观众心理', D03: '信息取舍与调度巧思',
  S01: '景别与光学焦段', S02: '构图与空间层次', S03: '布光影调与质感',
  S04: '机位运镜与起落幅', S05: '人物表演与微调度',
  E01: '动势抓取与选材点', E02: '切点节奏与声画关系', E03: '调色风格与影调衔接',
  E04: '视觉包装与动势反推',
};

const BLOCK_TITLES = [
  '媒介与风格', '主体与骨相', '服装与材质', '视线与微表情', '构图与光学',
  '光线与氛围', '空间与道具', '动作与受力', '运镜与焦点', '声音与剪辑',
];
export const BLOCKS = ALL_BLOCK_KEYS.map((key, index) => [key, BLOCK_TITLES[index]]);

const TEMPERATURES = { warm: '偏暖', neutral: '中性', cool: '偏冷' };
const CARD_PERSPECTIVES = { D: 'idea', S: 'shoot', E: 'edit', B: 'aigc' };
const PHYSICAL_TEXT = /展[台板位]|讲台|演讲台|球衣|队服|胸牌|标牌|门头|横幅|指示牌|纸张|产品外壳|实景屏幕|印在|印有|印着|喷印|绣有|绣着/;
const GRAPHIC = /后期.{0,12}(?:叠加|图形|动画|动效)|全息.{0,8}(?:UI|界面|扫描|投影)|\bHUD\b|\bSuper\b|商业大字|(?:黄|白)色大字|花字|信息图层|数据卡片|图文卡|(?:全画幅|全屏).{0,6}图文|二维.{0,6}(?:数字字幕卡|画布)|动态名条|lower third|叠化.{0,5}(?:纯黑|黑底)|片尾.{0,8}(?:落版|动效|图文|Logo|品牌标志)|品牌标志.{0,5}浮现|(?:黑底|悬浮).{0,8}(?:Logo|品牌标志)|(?:显式|动态|叠加).{0,6}(?:图形|包装)/i;
const POST_GRAPHIC = /后期.{0,12}(?:叠加|图形|动画|动效)|(?:叠加|浮现|弹出|入场|落版).{0,10}(?:\bHUD\b|\bSuper\b|UI|花字|大字|数据卡|动态图形|Logo|品牌标志)|(?:\bHUD\b|\bSuper\b|UI|花字|大字|数据卡|动态图形|Logo|品牌标志).{0,10}(?:叠加|浮现|弹出|入场|落版)|(?:叠化|转入).{0,5}(?:纯黑|黑底)/i;

export const PRACTICE_FIELDS = [
  { key: 'shot_size', label: '景别', type: 'input', ph: '如：中近景 / 特写 / 全景' },
  { key: 'focal_feel', label: '焦段', type: 'input', ph: '如：35mm / 50mm / 85mm' },
  { key: 'camera_angle', label: '角度', type: 'input', ph: '如：平视 / 低角度仰拍 / 俯拍' },
  { key: 'composition', label: '构图', type: 'input', ph: '如：三分法 / 过肩 / 框式遮挡' },
  { key: 'camera_motion', label: '运镜', type: 'input', ph: '如：固定 / 缓慢推镜 / 跟拍' },
  { key: 'lighting', label: '光影风格', type: 'input', ph: '如：漫射顶光 / 冷暖对比 / 胶片感' },
  { key: 'subject_action', label: '主体与动作', type: 'textarea', ph: '填写主体外貌服装、神态、动作动词与方向…' },
  { key: 'space_audio', label: '空间与声剪', type: 'textarea', ph: '填写前中后景环境、道具、台词与切点逻辑…' },
];

function cleanText(text) {
  return String(text ?? '').replace(/\s+/g, ' ').trim();
}

export function firstClause(text) {
  const clean = cleanText(text);
  if (!clean) return '';
  const cut = clean.split(/[。！？\n]/)[0].trim();
  return cut.replace(/[，,、；;：:]+$/, '');
}

function stripEndPunctuation(text) {
  return cleanText(text).replace(/[。！？.!?,，；;]+$/, '');
}

function dedupeParts(parts) {
  const seen = new Set();
  const result = [];
  for (const part of parts) {
    const item = stripEndPunctuation(part);
    if (!item) continue;
    const key = item.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    result.push(item);
  }
  return result;
}

function blockText(blocks, key, preferPrompt = false) {
  const block = blocks?.[key];
  if (!block) return '';
  return cleanText(preferPrompt ? (block.prompt_zh || block.summary_zh) : (block.summary_zh || block.prompt_zh));
}

export function inferUnitMode(unit, work) {
  const explicit = unit?.overview_json?.mode;
  if (explicit === 'aigc' || explicit === 'live_action') return explicit;
  const b01 = cleanText(unit?.lego_blocks_json?.B01_medium_style?.summary_zh + ' ' +
    unit?.lego_blocks_json?.B01_medium_style?.prompt_zh).toLowerCase();
  const hasLive = /实拍|纪录片|现场|真机|手机|纪实|vlog|摄影/.test(b01);
  const hasCg = /aigc|cg|3d|三维渲染|动画|插画|概念|赛博|虚幻|特效/.test(b01);
  if (hasLive && !hasCg) return 'live_action';
  if (hasCg && !hasLive) return 'aigc';
  return work?.track === 2 ? 'live_action' : 'aigc';
}

export function deriveShotOverview(unit, work, mode = inferUnitMode(unit, work)) {
  const blocks = unit?.lego_blocks_json;
  if (!blocks || !Object.keys(blocks).length) return '';
  const isShot = unit.unit_type === 'shot';
  if (mode === 'aigc') {
    const keys = isShot
      ? ['B05_composition_optics', 'B02_subject_identity', 'B08_action_kinetics', 'B09_camera_motion', 'B01_medium_style', 'B06_lighting_atmosphere']
      : ['B05_composition_optics', 'B02_subject_identity', 'B03_wardrobe_material', 'B06_lighting_atmosphere', 'B01_medium_style'];
    const clauses = dedupeParts(keys.map(key => firstClause(blockText(blocks, key, true))));
    return clauses.length ? clauses.join('，') + '。' : '';
  }

  const b05 = blocks.B05_composition_optics ?? {};
  const paramItems = dedupeParts([
    b05.shot_size, b05.focal_feel, b05.camera_angle, b05.composition,
    isShot && Number.isFinite(unit.end_sec - unit.start_sec) ? `${(unit.end_sec - unit.start_sec).toFixed(2)}s` : '',
  ]);
  const paramText = paramItems.length ? paramItems.join(' · ') : firstClause(blockText(blocks, 'B05_composition_optics'));
  const cameraText = firstClause(blockText(blocks, isShot ? 'B09_camera_motion' : 'B07_space_props'));
  const lightText = firstClause(blockText(blocks, 'B06_lighting_atmosphere'));
  const shootText = dedupeParts([cameraText, lightText]).join('；');
  const b10 = blocks.B10_audio_edit_logic ?? {};
  const editText = isShot
    ? firstClause(b10.cut_plain_zh || blockText(blocks, 'B10_audio_edit_logic'))
    : firstClause(blockText(blocks, 'B04_gaze_microexpr') || blockText(blocks, 'B02_subject_identity'));

  const lines = [];
  if (paramText) lines.push(`参数：${paramText}`);
  if (shootText) lines.push(`拍法：${shootText}`);
  if (editText) lines.push(`${isShot ? '剪法' : '重点'}：${editText}`);
  return lines.join('\n');
}

export function deriveFullPrompt(unit) {
  const blocks = unit?.lego_blocks_json;
  if (!blocks || !Object.keys(blocks).length) return { zh: '', en: '' };
  const keys = unit.unit_type === 'shot' ? ALL_BLOCK_KEYS : STILL_BLOCK_KEYS;
  const zhParts = keys.map(key => stripEndPunctuation(blocks[key]?.prompt_zh)).filter(Boolean);
  const enParts = keys.map(key => stripEndPunctuation(blocks[key]?.prompt_en)).filter(Boolean);
  return {
    zh: zhParts.length ? zhParts.join('。') + '。' : '',
    en: enParts.length ? enParts.join('. ') + '.' : '',
  };
}

export function effectiveOverview(unit, work) {
  const mode = inferUnitMode(unit, work);
  const autoText = deriveShotOverview(unit, work, mode);
  const custom = cleanText(unit?.overview_json?.summary_zh);
  const isAuto = !custom;
  return {
    mode,
    text: isAuto ? autoText : unit.overview_json.summary_zh,
    isAuto,
    autoText,
  };
}

export function effectiveFullPrompt(unit) {
  const auto = deriveFullPrompt(unit);
  const ov = unit?.overview_json ?? {};
  const hasZh = !!cleanText(ov.full_prompt_zh);
  const hasEn = !!cleanText(ov.full_prompt_en);
  return {
    zh: hasZh ? ov.full_prompt_zh : auto.zh,
    en: hasEn ? ov.full_prompt_en : auto.en,
    isAutoZh: !hasZh,
    isAutoEn: !hasEn,
    autoZh: auto.zh,
    autoEn: auto.en,
  };
}

function observed(sentences) {
  return dedupeParts(sentences).join('；');
}

function chapterFor(unit, blueprint) {
  const chapters = blueprint.structure_axis ?? [];
  const match = chapters.find(chapter => {
    const [, start, end = start] = cleanText(chapter.shots).match(/^#?(\d+)(?:\s*[–—~-]\s*#?(\d+))?/) ?? [];
    return unit.ordinal >= Number(start) && unit.ordinal <= Number(end);
  });
  if (match) return match;
  let best = 0;
  let phase;
  for (const chapter of chapters) {
    const [, start, end] = cleanText(chapter.time_range).match(/(\d+(?:\.\d+)?)\s*[–—~-]\s*(\d+(?:\.\d+)?)/) ?? [];
    const overlap = Math.min(unit.end_sec, Number(end)) - Math.max(unit.start_sec, Number(start));
    if (overlap > best) {
      best = overlap;
      phase = chapter;
    }
  }
  return phase;
}

function neighborGrade(unit, units) {
  const physics = unit.physics_json ?? {};
  const adjacent = units.filter(other => other.work_id === unit.work_id && other.source_id === unit.source_id &&
    Math.abs(other.ordinal - unit.ordinal) === 1);
  return [-1, 1].map(direction => {
    const neighbor = adjacent.find(other => other.ordinal === unit.ordinal + direction)?.physics_json;
    if (!neighbor) return '';
    const [from, to] = direction < 0 ? [neighbor, physics] : [physics, neighbor];
    const temperature = TEMPERATURES[from.temperature] && TEMPERATURES[to.temperature] && from.temperature !== to.temperature
      ? `${TEMPERATURES[from.temperature]} → ${TEMPERATURES[to.temperature]}` : '';
    const contrast = Number.isFinite(from.contrast) && Number.isFinite(to.contrast) &&
      Math.abs(from.contrast - to.contrast) >= .25
      ? `对比度 ${from.contrast.toFixed(2)} → ${to.contrast.toFixed(2)}` : '';
    const change = [temperature, contrast].filter(Boolean).join(' · ');
    return change ? `${direction < 0 ? '从上一镜切入' : '切向下一镜'}：${change}` : '';
  }).filter(Boolean);
}

function projectedPackagingPrompt(engine, evidence) {
  return `使用 ${engine} 复现本镜后期包装。以源镜画面为底板，将图文独立分层：${evidence}。逐帧对齐原镜的入场、停留与出场，保留原始画幅和字幕安全区。`;
}

function projectPackaging(unit, work, blockKeys) {
  const blocks = unit.lego_blocks_json ?? {};
  const policy = cleanText(work?.packaging_notes_json?.subtitle_packaging);
  const evidence = blockKeys.flatMap(key => {
    const block = blocks[key] ?? {};
    return [block.summary_zh, block.plain_why_zh, block.prompt_zh, block.composition, block.cut_plain_zh]
      .flatMap(text => String(text ?? '').split(/[。！？；;\n]/).map(cleanText).filter(Boolean));
  });
  const physical = evidence.some(line => PHYSICAL_TEXT.test(line) && /字样|大字|文字|字母|Logo|标志|标语|HUD/i.test(line));
  const graphic = evidence.flatMap(line => line.split(/[，,]/).map(clause => ({ clause, line })))
    .find(({ clause, line }) => GRAPHIC.test(clause) && (!(physical || PHYSICAL_TEXT.test(line)) || POST_GRAPHIC.test(clause)) &&
      !/(?:没有|未见|不含|无明显|无复杂|无后期|非后期).{0,10}(?:包装|叠加|动效|图形|HUD|花字)/i.test(clause))?.clause;
  if (graphic) {
    const layers = [
      { label: '底层', description: '原始画面或图文底板' },
      { label: '图文层', description: graphic },
    ];
    return {
      status: 'active', note: graphic.trim(),
      payload: {
        layer_stack: layers,
        motion_timeline: [{ phase: '核对可见区间', action: '逐帧确认入场、停留和出场。' }],
        hyperframes_prompt: projectedPackagingPrompt('HyperFrames', graphic.trim()),
        remotion_prompt: projectedPackagingPrompt('Remotion', graphic.trim()),
      },
    };
  }
  const timedSubtitle = [...policy.matchAll(/(\d+(?:\.\d+)?)\s*[–—~-]\s*(\d+(?:\.\d+)?)\s*(?:s\b|秒)/gi)]
    .some(([, start, end]) => Math.min(unit.end_sec, Number(end)) - Math.max(unit.start_sec, Number(start)) > .1);
  const dialogue = cleanText(unit.transcript_json?.text) || unit.transcript_json?.segments?.some(segment => cleanText(segment.text));
  const localSubtitle = evidence.some(line => /对白字幕|口播字幕|双语.{0,5}字幕|底[部缘].{0,12}(?:字幕|小字)/.test(line) &&
    !/(?:无|没有|不含|未见).{0,8}字幕/.test(line));
  const hasSubtitle = unit.unit_type === 'shot' && (
    localSubtitle || (timedSubtitle && /字幕|双语|小字/.test(policy)) ||
    (/全程.{0,20}(?:字幕|小字)/.test(policy) && dialogue)
  );
  return hasSubtitle
    ? { status: 'subtitle_only', note: '伴随底部对白字幕（非复杂包装）' }
    : { status: 'none', note: '无复杂包装' };
}

function projectedLens(unit, work, units) {
  const blocks = unit.lego_blocks_json ?? {};
  const p = unit.physics_json ?? {};
  const workBlueprint = work?.commercial_blueprint_json ?? {};
  const blueprint = { ...workBlueprint.analysis_v1, ...workBlueprint };
  const phase = chapterFor(unit, blueprint) ?? {};
  const rhythm = blueprint.rhythm_profile ?? {};
  const isShot = unit.unit_type === 'shot';
  const [medium, subject, wardrobe, gaze, optics, light, space, action, camera, sound] =
    ALL_BLOCK_KEYS.map(key => blocks[key] ?? {});
  const text = block => block.summary_zh || block.prompt_zh || '';
  const transcript = unit.transcript_json ?? {};
  const dialogue = cleanText(transcript.text) || (transcript.segments ?? []).map(segment => cleanText(segment.text)).filter(Boolean).join(' ');
  const packagingKeys = ALL_BLOCK_KEYS.filter(key => ['B01', 'B05', 'B07', 'B10'].includes(key.slice(0, 3)));
  const packaging = projectPackaging(unit, work, packagingKeys);
  const cards = [];
  function add(code, observation, inference, takeaway, sources, kind = 'standard', payload = null) {
    if (kind !== 'standard' && !observation && !inference) return;
    const terms = [...new Set(sources.flatMap(source => source.terms ?? []).filter(Boolean))];
    const evidence = Object.entries(blocks).filter(([, block]) => sources.includes(block)).map(([key]) => key);
    cards.push({
      id: code, type_id: code, perspective: CARD_PERSPECTIVES[code[0]], kind,
      title_zh: DIRECTOR_CARDS[code], observation_zh: observation || '', inference_zh: inference || '',
      takeaway_zh: takeaway || '', terms, evidence_refs: evidence, payload,
    });
  }

  const hook = cleanText(blueprint.hook_3s);
  const isHook = isShot && (unit.start_sec < 3 || new RegExp(`#${unit.ordinal}(?!\\d)`).test(hook));
  const total = work?.unit_count ?? units.filter(other => other.work_id === unit.work_id).length;
  const ordinal = unit.ordinal ? `第 ${unit.ordinal} ${isShot ? '镜' : '张'}${total > 1 ? ` / 共 ${total} ${isShot ? '镜' : '张'}` : ''}` : '';
  const role = observed([blueprint.track_role, phase.phase && `${phase.phase} ${phase.shots || phase.time_range || ''}`, ordinal]);
  const longShots = rhythm.longest_shots ?? (rhythm.longest_shot ? [rhythm.longest_shot] : []);
  const accent = [...(rhythm.motion_energy_peaks ?? []), ...longShots]
    .find(item => Number(String(item.ordinal ?? item.shot ?? item.shot_index ?? item.shot_ordinal).replace(/^#/, '')) === unit.ordinal)?.note;
  add('D01', role, isHook ? hook : '', phase.purpose_plain_zh, [medium]);
  add('D02', observed([accent, text(subject)]), phase.purpose_plain_zh || medium.plain_why_zh,
    blueprint.target_audience ? `目标受众：${blueprint.target_audience}` : '', [medium, subject]);
  const selection = observed([optics.plain_why_zh, space.plain_why_zh, gaze.plain_why_zh]);
  if (/取舍|遮挡|留白|隐藏|悬念|反差|调度|引导|构成焦点|视线落点/.test(selection)) {
    add('D03', observed([optics.composition, text(space)]), selection, '', [optics, space, gaze], 'on_demand');
  }

  const opticalSpecs = observed([optics.shot_size, optics.focal_feel, optics.camera_distance, optics.camera_angle, p.aspect_ratio]);
  add('S01', opticalSpecs || text(optics), optics.plain_why_zh, '', [optics]);
  add('S02', observed([optics.composition, text(space)]), space.plain_why_zh, '', [optics, space]);
  add('S03', observed([text(light), TEMPERATURES[p.temperature], Number.isFinite(p.contrast) ? `对比度 ${p.contrast.toFixed(2)}` : '',
    text(wardrobe)]), light.plain_why_zh, '', [light, medium, wardrobe]);
  const cameraText = text(camera);
  const moving = isShot && /推|拉镜|摇|移|跟拍|环绕|升降|手持|运镜|焦点|变焦|推进|后退/.test(cameraText) &&
    !/^(?:固定机位|固定镜头|无运镜)[。；;，,\s]*$|始终固定|完全固定|无(?:明显)?运镜/.test(cameraText);
  if (moving) add('S04', cameraText, camera.plain_why_zh, '', [camera], 'on_demand');
  if (text(gaze) && !/无人物|无表情|无人出镜|无可见人物/.test(text(gaze)) &&
      /人物|角色|眼|视线|面部|表情|嘴|眉|头|手|身体|姿态/.test(text(gaze))) {
    add('S05', observed([text(gaze), isShot ? text(action) : '']), gaze.plain_why_zh, '', [subject, gaze, action], 'on_demand');
  }

  const seconds = p.shot_duration ?? (unit.end_sec - unit.start_sec);
  const pace = Number.isFinite(seconds) && seconds > 0 && isShot
    ? `${seconds.toFixed(2)} 秒${rhythm.mean_shot_sec > 0 ? ` · 全片均镜长的 ${(seconds / rhythm.mean_shot_sec).toFixed(2)} 倍` : ''}` : '';
  add('E01', isShot ? observed([pace, text(action)]) : observed([text(gaze), text(subject)]),
    isShot ? sound.cut_plain_zh : '', '', [action, sound]);
  add('E02', isShot ? observed([text(sound), dialogue ? `转写「${firstClause(dialogue)}」` : p.has_audio === false ? '源镜无音轨' : '']) : '静态画面',
    phase.edit_logic_zh, '', [sound]);
  const grade = neighborGrade(unit, units);
  const style = /调色|胶片|影调|冷暖对比|高反差|低反差|去饱和/.test(observed([text(medium), text(light)]));
  if (grade.length || style) add('E03', observed([...grade, style ? text(light) || text(medium) : '']),
    style ? medium.plain_why_zh : '', '', [medium, light], 'on_demand');
  if (packaging.status === 'active') add('E04', packaging.note, '', '将包装图文独立分层，按源镜对齐进出场。',
    packagingKeys.map(key => blocks[key]).filter(Boolean), 'on_demand', packaging.payload);

  cards.push(...aigcCards(unit));
  const overviews = {
    idea: observed([role, firstClause(accent || phase.purpose_plain_zh || medium.plain_why_zh || text(subject)), isHook ? firstClause(hook) : '']),
    shoot: observed([opticalSpecs, firstClause(text(light)), firstClause(moving ? cameraText : optics.composition || text(space))]),
    edit: observed([pace, firstClause(sound.cut_plain_zh || phase.edit_logic_zh || text(sound)), grade[0],
      packaging.status === 'none' ? '' : firstClause(packaging.note)]),
    aigc: deriveShotOverview(unit, work, 'aigc'),
  };
  return {
    source: 'projected', status: Object.values(overviews).every(Boolean) ? 'ready' : 'partial', cards, overviews,
    e04_status: packaging.status, e04_note: packaging.note,
    bundle_zh: formatBundle(unit, overviews, packaging.payload),
  };
}

export function resolveFourLens(unit, work, units = []) {
  const view = unit?.four_lens_view;
  if (!view) return projectedLens(unit ?? {}, work, units);
  if (view.auto_overviews) return view;

  // Some responses also apply the user's edits to four_lens_view.overviews.
  const overview = unit.overview_json ?? {};
  const legacyLens = overview.mode === 'live_action' ? 'shoot' : overview.mode || 'aigc';
  const echoed = LENSES.filter(([lens]) => {
    const custom = overview.overviews?.[lens] ?? (lens === legacyLens ? overview.summary_zh : undefined);
    return typeof custom === 'string' && cleanText(custom) === cleanText(view.overviews?.[lens]);
  });
  if (!echoed.length) return view;
  const auto_overviews = { ...view.overviews };
  const raw = unit.analysis_cards_json?.overviews;
  const projection = view.source === 'projected' ? projectedLens(unit, work, units).overviews : {};
  for (const [lens] of echoed) {
    const observedCards = observed(lensCards(view, lens).map(card => firstClause(card.observation_zh || card.inference_zh)));
    auto_overviews[lens] = projection[lens] ?? raw?.[lens] ?? observedCards;
  }
  return { ...view, auto_overviews };
}

function aigcCards(unit) {
  const activeBlocks = unit.unit_type === 'shot' ? BLOCKS : BLOCKS.slice(0, STILL_BLOCK_KEYS.length);
  return activeBlocks.flatMap(([key, name]) => {
    const block = unit.lego_blocks_json?.[key];
    if (!block) return [];
    const code = key.slice(0, 3);
    return [{
      id: code, type_id: code, perspective: 'aigc', kind: 'standard', title_zh: name,
      observation_zh: block.summary_zh || block.prompt_zh || '', inference_zh: '', takeaway_zh: block.prompt_zh || '',
      terms: block.terms ?? [], evidence_refs: [key], payload: null,
    }];
  });
}

export function lensCards(view, lens, unit) {
  const cards = (view.cards ?? []).filter(card => card.perspective === lens &&
    ((card.type_id ?? card.id) !== 'E04' || view.e04_status === 'active'));
  if (lens !== 'aigc' || !unit) return cards;
  const codes = new Set(cards.map(card => card.type_id ?? card.id));
  return [...cards, ...aigcCards(unit).filter(card => !codes.has(card.type_id))];
}

export function lensOverviewOverride(unit, lens) {
  const overview = unit?.overview_json ?? {};
  const overrides = overview.overviews ?? {};
  // An explicitly cleared lens must stay cleared even if the old shared summary still exists.
  if (Object.hasOwn(overrides, lens)) return overrides[lens] ?? '';
  const legacyLens = overview.mode === 'live_action' ? 'shoot' : (overview.mode || 'aigc');
  if (lens === legacyLens) return overview.summary_zh ?? '';
  return '';
}

export function effectiveLensOverview(unit, work, lens, units = []) {
  const custom = lensOverviewOverride(unit, lens);
  if (cleanText(custom)) return custom;
  const view = resolveFourLens(unit, work, units);
  return view.auto_overviews?.[lens] ?? view.overviews?.[lens] ?? '';
}

function formatBundle(unit, overviews, packaging) {
  const prompt = effectiveFullPrompt(unit);
  const sections = [
    ...LENSES.map(([lens, label]) => [label, overviews[lens]]),
    ['中文提示词', prompt.zh], ['English Prompt', prompt.en],
    ['HyperFrames 包装反推', packaging?.hyperframes_prompt], ['Remotion 包装反推', packaging?.remotion_prompt],
  ];
  return sections.filter(([, value]) => cleanText(value)).map(([label, value]) => `【${label}】\n${value.trim()}`).join('\n\n');
}

export function assembleUnitBundle(unit, work, units = []) {
  const view = resolveFourLens(unit, work, units);
  const overviews = Object.fromEntries(LENSES.map(([lens]) => {
    const custom = lensOverviewOverride(unit, lens);
    return [lens, cleanText(custom) ? custom : view.auto_overviews?.[lens] ?? view.overviews?.[lens] ?? ''];
  }));
  const packaging = lensCards(view, 'edit').find(card => (card.type_id ?? card.id) === 'E04');
  const evidence = cleanText(packaging?.observation_zh || view.e04_note);
  const payload = packaging && {
    hyperframes_prompt: packaging.payload?.hyperframes_prompt ||
      (evidence && projectedPackagingPrompt('HyperFrames', evidence)),
    remotion_prompt: packaging.payload?.remotion_prompt ||
      (evidence && projectedPackagingPrompt('Remotion', evidence)),
  };
  const bundle = formatBundle(unit, overviews, payload);
  return bundle || view.auto_bundle_zh || (unit?.overview_json?.bundle_zh == null ? view.bundle_zh : '') || '';
}

export function effectiveBundle(unit, work, units = []) {
  const custom = unit?.overview_json?.bundle_zh;
  return cleanText(custom) ? custom : assembleUnitBundle(unit, work, units);
}

export function getPracticeState(unit) {
  const practice = unit?.quiz_progress_json?.practice;
  return {
    entries: practice && typeof practice.entries === 'object' && practice.entries ? practice.entries : {},
    status: practice?.status === 'mastered' || practice?.status === 'review' ? practice.status : '',
  };
}

export function countPracticeFilled(unit) {
  const { entries } = getPracticeState(unit);
  return PRACTICE_FIELDS.reduce((count, field) => count + (cleanText(entries[field.key]) ? 1 : 0), 0);
}

export function derivePracticeAnswers(unit, work) {
  const blocks = unit?.lego_blocks_json ?? {};
  const isShot = unit?.unit_type === 'shot';
  const b01 = blocks.B01_medium_style ?? {};
  const b02 = blocks.B02_subject_identity ?? {};
  const b03 = blocks.B03_wardrobe_material ?? {};
  const b04 = blocks.B04_gaze_microexpr ?? {};
  const b05 = blocks.B05_composition_optics ?? {};
  const b06 = blocks.B06_lighting_atmosphere ?? {};
  const b07 = blocks.B07_space_props ?? {};
  const b08 = blocks.B08_action_kinetics ?? {};
  const b09 = blocks.B09_camera_motion ?? {};
  const b10 = blocks.B10_audio_edit_logic ?? {};
  const transcriptText = cleanText(unit?.transcript_json?.text);
  const fp = effectiveFullPrompt(unit);
  const ov = effectiveOverview(unit, work);

  const fallback = '暂无参考拆解';
  return {
    shot_size: cleanText(b05.shot_size) || firstClause(b05.summary_zh) || fallback,
    focal_feel: cleanText(b05.focal_feel) || firstClause(b05.prompt_zh) || fallback,
    camera_angle: cleanText(b05.camera_angle) || fallback,
    composition: cleanText(b05.composition) || firstClause(b05.summary_zh) || fallback,
    camera_motion: (isShot ? firstClause(b09.summary_zh || b09.prompt_zh) : '静图无运镜') || fallback,
    lighting: dedupeParts([firstClause(b06.summary_zh || b06.prompt_zh), firstClause(b01.summary_zh || b01.prompt_zh)]).join('；') || fallback,
    subject_action: dedupeParts([
      cleanText(b02.summary_zh),
      cleanText(b03.summary_zh),
      cleanText(isShot ? b08.summary_zh : b04.summary_zh),
    ]).join('；') || fallback,
    space_audio: dedupeParts([
      cleanText(b07.summary_zh),
      isShot ? cleanText(b10.cut_plain_zh || b10.summary_zh) : '',
      transcriptText ? `对白：「${transcriptText}」` : '',
    ]).join('；') || fallback,
    overview: ov.text || fallback,
    prompt_zh: fp.zh || fallback,
    prompt_en: fp.en || 'No English prompt available.',
  };
}

export function assemblePracticePrompt(entries) {
  if (!entries) return '';
  const head = ['shot_size', 'focal_feel', 'camera_angle', 'camera_motion']
    .map(key => stripEndPunctuation(entries[key]))
    .filter(Boolean);
  const parts = [];
  if (head.length) parts.push(head.join('，'));
  const comp = stripEndPunctuation(entries.composition);
  if (comp) parts.push(comp.includes('构图') ? comp : `${comp}构图`);
  const light = stripEndPunctuation(entries.lighting);
  if (light) parts.push(light);
  const subject = stripEndPunctuation(entries.subject_action);
  if (subject) parts.push(subject);
  const space = stripEndPunctuation(entries.space_audio);
  if (space) parts.push(space);
  return parts.join('；');
}

export function pickThreeFrames(unit) {
  const kfs = unit?.keyframes_json ?? [];
  if (kfs.length >= 3) {
    return [
      { ...kfs[0], label: '起幅' },
      { ...kfs[Math.floor(kfs.length / 2)], label: '中幅' },
      { ...kfs[kfs.length - 1], label: '落幅' },
    ];
  }
  if (kfs.length === 2) {
    return [
      { ...kfs[0], label: '起幅' },
      { ...kfs[1], label: '落幅' },
    ];
  }
  if (kfs.length === 1) {
    return [{ ...kfs[0], label: '单帧' }];
  }
  if (unit?.thumbnail_url) {
    return [{ index: 1, time_sec: unit.start_sec ?? 0, url: unit.thumbnail_url, label: unit.unit_type === 'still' ? '原图' : '缩略图' }];
  }
  return [];
}

export function extractCardSpecs(unit) {
  const blocks = unit?.lego_blocks_json ?? {};
  const b05 = blocks.B05_composition_optics ?? {};
  const optics = dedupeParts([b05.shot_size, b05.focal_feel, b05.camera_angle, b05.composition]).join(' · ')
    || firstClause(blockText(blocks, 'B05_composition_optics'));
  const isShot = unit?.unit_type === 'shot';
  const camera = isShot ? firstClause(blockText(blocks, 'B09_camera_motion')) : '';
  const lighting = firstClause(blockText(blocks, 'B06_lighting_atmosphere'));
  const subject = firstClause(blockText(blocks, 'B02_subject_identity'));
  const action = firstClause(blockText(blocks, isShot ? 'B08_action_kinetics' : 'B07_space_props'));
  const transcriptText = cleanText(unit?.transcript_json?.text);
  const dialogue = transcriptText || (isShot ? firstClause(blocks.B10_audio_edit_logic?.cut_plain_zh || blockText(blocks, 'B10_audio_edit_logic')) : '');
  const terms = Array.isArray(unit?.terms_json) ? unit.terms_json.filter(Boolean) : [];
  const practiceCount = countPracticeFilled(unit);
  return {
    optics,
    camera,
    lighting,
    subject,
    action,
    dialogue,
    hasTranscript: !!transcriptText,
    terms: terms.slice(0, 6),
    totalTerms: terms.length,
    quizFilledCount: practiceCount,
    totalCards: PRACTICE_FIELDS.length,
    notes: cleanText(unit?.user_notes),
  };
}
