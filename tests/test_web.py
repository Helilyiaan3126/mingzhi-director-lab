import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from mz.config import Settings
from mz.server import create_app


WEB = Path(__file__).resolve().parents[1] / "web"
MODULES = sorted((WEB / "js").glob("*.js"))
FONTS = sorted(path for path in (WEB / "assets" / "fonts").iterdir() if path.suffix in {".ttf", ".woff2"})


def test_frontend_assets_are_served(tmp_path):
    assert WEB.joinpath("js/app.js") in MODULES
    assert WEB.joinpath("js/unit-summary.js") in MODULES
    assert WEB.joinpath("js/cards-wall.js") in MODULES
    assert len(FONTS) >= 5
    styles = ["/styles/tokens.css", "/styles/app.css"]
    with TestClient(create_app(Settings(tmp_path))) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert page.headers["content-type"].startswith("text/html")
        assert '<title>明知分析台</title>' in page.text
        assert '<strong>明知分析台</strong>' in page.text
        assert "明知维新" not in page.text
        assert 'data-theme="rhodes"' in page.text
        assert "/js/app.js" in page.text
        assert 'id="cards-lens"' in page.text
        assert 'id="term-perspective"' in page.text
        for route in styles + ["/" + path.relative_to(WEB).as_posix() for path in MODULES + FONTS]:
            response = client.get(route)
            assert response.status_code == 200, route
            assert response.content, route


def test_frontend_modules_pass_node_check():
    node = shutil.which("node")
    assert node, "Node.js is required to syntax-check the frontend modules"
    assert MODULES, "No JavaScript modules found"
    for path in MODULES:
        result = subprocess.run(
            [node, "--input-type=module", "--check"], input=path.read_bytes(),
            capture_output=True, timeout=15,
        )
        assert result.returncode == 0, f"{path.name}: {result.stderr.decode('utf-8', errors='replace')}"


def test_frontend_ui_contracts():
    inspector = (WEB / "js/inspector.js").read_text(encoding="utf-8")
    cards_wall = (WEB / "js/cards-wall.js").read_text(encoding="utf-8")
    styles = (WEB / "styles/app.css").read_text(encoding="utf-8")
    ui = (WEB / "js/ui.js").read_text(encoding="utf-8")
    for forbidden in ("大白话科普", "翻牌核对", "背面作答", "块级提示词编辑", "皮相与人设", "空间与光影", "时间与视听",
                      "AIGC 极简", "实拍技巧"):
        assert forbidden not in inspector
    for token in ("section-fold-head", "镜头概况", "要素卡片池", "整镜汇总与我的评价", "完整中英文提示词",
                  "积木锁定与换皮", "lens-tabs", "bundle-split", "analyze-lenses", "compile-packaging",
                  "model_used", "lego_model_used"):
        assert token in inspector
    assert "models_used_json" in (WEB / "js/operations.js").read_text(encoding="utf-8")
    summary = (WEB / "js/unit-summary.js").read_text(encoding="utf-8")
    assert "export const LENSES" in summary
    for token in ("resolveFourLens", "effectiveLensOverview", "assembleUnitBundle", "effectiveBundle"):
        assert f"export function {token}" in summary
    for token in (".lens-tabs", ".lens-tab", ".card-meta-badges", ".card-triplet", ".bundle-split", ".e04-spec-box"):
        assert token in styles
    assert "repeat(2, minmax(0, 1fr))" in styles
    assert ".bundle-split { grid-template-columns: minmax(0, 1fr); }" in styles
    for token in ("手写对答案", "速览模式", "偷看", "看答案", "起幅", "导出"):
        assert token in (cards_wall + summary + (WEB / "index.html").read_text(encoding="utf-8"))
    assert "# 明知分析台 · 抽帧手写拉片复盘记录" in cards_wall
    assert "明知分析台_手写拉片复盘_" in cards_wall
    assert "p-peek-box" in cards_wall
    assert "p-ans-grid" in cards_wall
    assert "p-field-pair" not in cards_wall
    assert "p-field-pair" not in styles
    assert "minmax(0, 1fr) minmax(0, 2fr)" in styles
    assert "calc(33.3333% + 9.3333px)" in styles
    assert "overflow-x: hidden" in styles
    assert "repeat(auto-fill, minmax(min(100%, 420px), 1fr))" in styles
    assert "minmax(0, 5fr) minmax(0, 4fr)" not in styles
    assert "overviewCard" in ui
    assert "bindImageRecovery" in ui


def test_four_lenses_project_legacy_units_and_preserve_server_data():
    node = shutil.which("node")
    assert node, "Node.js is required to test lens projection"
    checks = r"""
        import assert from 'node:assert/strict';
        import { readFileSync } from 'node:fs';
        const source = readFileSync(process.argv[2]);
        const { LENSES, resolveFourLens, effectiveLensOverview, lensCards, assembleUnitBundle, effectiveBundle } =
            await import('data:text/javascript;base64,' + source.toString('base64'));
        assert.deepEqual(LENSES.map(([key]) => key), ['idea', 'shoot', 'edit', 'aigc']);

        const work = {
            id: 3,
            track: 2,
            unit_count: 10,
            commercial_blueprint_json: {
                track_role: '记录展会',
                structure_axis: [{ shots: '#2–#4', phase: '演示段', purpose_plain_zh: '让观众先看效果' }],
            },
            packaging_notes_json: { subtitle_packaging: '仅 3.0–4.0s 有双语字幕，另有片尾落版' },
        };
        const unit = {
            id: 2, work_id: 3, source_id: 1, ordinal: 2, unit_type: 'shot', start_sec: 1, end_sec: 2.5,
            physics_json: { temperature: 'warm', contrast: 0.7 },
            transcript_json: { text: '欢迎来到展会' },
            lego_blocks_json: {
                B01_medium_style: { summary_zh: '展会实拍' },
                B02_subject_identity: { summary_zh: '一位工程师', prompt_zh: '工程师站在展位', prompt_en: 'An engineer at the booth' },
                B05_composition_optics: { shot_size: '中景', focal_feel: '35mm', terms: ['中景'] },
                B06_lighting_atmosphere: { summary_zh: '柔和顶光' },
                B07_space_props: { summary_zh: '白色展台，印有黄色大字。讲台印有 ACME LOGO。球衣印着 30 号字样。' },
                B10_audio_edit_logic: { cut_plain_zh: '手抬起后切出' },
            },
        };
        const neighbors = [{ work_id: 3, source_id: 1, ordinal: 1, physics_json: { temperature: 'cool', contrast: 0.3 } }];
        const view = resolveFourLens(unit, work, neighbors);
        assert.equal(view.source, 'projected');
        assert.equal(view.status, 'ready');
        assert.match(view.overviews.idea, /演示段.*让观众先看效果/);
        assert.match(view.overviews.shoot, /中景.*35mm/);
        assert.match(view.overviews.edit, /手抬起后切出.*偏冷 → 偏暖/);
        assert.ok(view.cards.some(card => card.type_id === 'E03'));
        assert.equal(view.e04_status, 'none');
        assert.ok(!view.cards.some(card => card.type_id === 'E04'));

        const timed = { ...unit, start_sec: 3.1, end_sec: 3.8 };
        const timedView = resolveFourLens(timed, work);
        assert.equal(timedView.e04_status, 'subtitle_only');
        assert.ok(!timedView.cards.some(card => card.type_id === 'E04'));
        const withGraphic = { ...unit, lego_blocks_json: { ...unit.lego_blocks_json,
            B10_audio_edit_logic: { summary_zh: '后期叠加全息扫描 HUD' },
        } };
        const graphicView = resolveFourLens(withGraphic, work);
        assert.equal(graphicView.e04_status, 'active');
        assert.match(graphicView.cards.find(card => card.type_id === 'E04').payload.remotion_prompt, /Remotion/);
        assert.ok(lensCards(graphicView, 'edit').some(card => card.type_id === 'E04'));
        assert.match(assembleUnitBundle(withGraphic, work), /【HyperFrames 包装反推】/);
        assert.match(assembleUnitBundle(unit, work), /【想法】[\s\S]*【拍法】[\s\S]*【剪法】[\s\S]*【AIGC】/);
        assert.match(assembleUnitBundle(unit, work), /【中文提示词】\n工程师站在展位/);
        assert.match(assembleUnitBundle(unit, work), /【English Prompt】\nAn engineer at the booth/);

        const deep = {
            source: 'deep_v1', e04_status: 'none', overviews: { idea: '深度本镜意图', aigc: '深度原语' }, cards: [],
            model_used: 'codex/gpt-6.2-sol', repaired_by: 'group/dsv4.1flash', analyzed_at: '2026-11-26T12:00:00Z',
        };
        const enriched = { ...unit, four_lens_view: deep,
            overview_json: { mode: 'live_action', summary_zh: '旧实拍手记', overviews: { idea: '我改的想法' }, bundle_zh: '我的综合简述' },
        };
        assert.strictEqual(resolveFourLens(enriched, work), deep);
        assert.equal(resolveFourLens(enriched, work).model_used, 'codex/gpt-6.2-sol');
        assert.equal(effectiveLensOverview(enriched, work, 'idea'), '我改的想法');
        assert.equal(effectiveLensOverview(enriched, work, 'shoot'), '旧实拍手记');
        assert.equal(effectiveBundle(enriched, work), '我的综合简述');

        const echoed = { ...enriched,
            four_lens_view: { ...deep, overviews: { ...deep.overviews, idea: '我改的想法' } },
            analysis_cards_json: { overviews: deep.overviews },
        };
        echoed.four_lens_view = resolveFourLens(echoed, work);
        assert.equal(echoed.four_lens_view.model_used, 'codex/gpt-6.2-sol');
        assert.equal(echoed.four_lens_view.repaired_by, 'group/dsv4.1flash');
        assert.equal(echoed.four_lens_view.analyzed_at, '2026-11-26T12:00:00Z');
        echoed.overview_json.overviews = { idea: '', aigc: '' };
        assert.equal(effectiveLensOverview(echoed, work, 'idea'), '深度本镜意图');
        assert.equal(effectiveLensOverview(echoed, work, 'aigc'), '深度原语');
    """
    result = subprocess.run(
        [node, "--input-type=module", "-", str(WEB / "js/unit-summary.js")],
        input=checks.encode("utf-8"), capture_output=True, timeout=15,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")

def test_share_stage_controls_and_offline_asset_handlers():
    page = (WEB / "index.html").read_text(encoding="utf-8")
    stage = (WEB / "js/stage.js").read_text(encoding="utf-8")
    for control in ("export-share", "share-dialog", "storyboard-open", "storyboard-dialog", "work-blueprint"):
        assert f'id="{control}"' in page
    for source in ("structure_axis", "rhythm_profile", "overall_metrics", "phase_pace_summary",
                   "recurring_motifs", "beats", "packaging_notes_json", "canvas://", "this.flipbook"):
        assert source in stage
    assert ':root[data-offline="1"] [data-online-only]' in (WEB / "styles/app.css").read_text(encoding="utf-8")


def test_single_file_bundle_runs_offline_in_node(tmp_path):
    import re

    from mz.db import Database
    from mz.exports import export_share_bundle

    db = Database(tmp_path / "mz.db")
    db.initialize()
    result = export_share_bundle(db, tmp_path)
    page = Path(result["html_path"]).read_text(encoding="utf-8")
    data = re.search(r'<script id="mz-bundle-data" type="application/json">(.*?)</script>', page).group(1)
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert len(scripts) == 1
    node = shutil.which("node")
    assert node
    source = "\n".join(scripts).rstrip()
    check = subprocess.run([node, "--check"], input=source.encode("utf-8"), capture_output=True, timeout=15)
    assert check.returncode == 0, check.stderr.decode("utf-8", errors="replace")

    setup = r"""
        const assert = require('node:assert/strict');
        class Node {
          constructor() {
            this.dataset = {};
            this.classList = { toggle() {} };
            this.children = [];
            this.content = { firstElementChild: this };
          }
          cloneNode() { return new Node(); }
          setAttribute() {}
          addEventListener() {}
          append(...children) { this.children.push(...children); }
          replaceChildren(...children) { this.children = children; }
          closest() { return new Node(); }
          querySelector() { return new Node(); }
        }
        const nodes = new Map();
        const find = selector => {
          if (!nodes.has(selector)) nodes.set(selector, new Node());
          return nodes.get(selector);
        };
        const contents = JSON.parse(BUNDLE_DATA);
        contents.assets.a0 = 'data:image/webp;base64,test';
        contents.units.push({ id: 2, work_id: 1, overview_json: { overviews: { shoot: '原拍法' } } });
        find('#mz-bundle-data').textContent = JSON.stringify(contents);
        globalThis.window = globalThis;
        globalThis.addEventListener = () => {};
        globalThis.document = {
          documentElement: new Node(), querySelector: find, querySelectorAll: () => [],
          createElement: () => new Node(), addEventListener() {},
        };
        globalThis.ResizeObserver = class { observe() {} };
        const storage = new Map();
        globalThis.localStorage = { getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value) };
        globalThis.fetch = () => { throw new Error('Offline boot attempted a network request'); };
    """
    probe = r"""
        void (async () => {
          const { api, assetUrl } = modules['ui.js'];
          assert.equal(assetUrl('asset://a0'), 'data:image/webp;base64,test');
          assert.deepEqual(await api('/works'), []);
          assert.deepEqual(await api('/jobs'), []);
          assert.deepEqual(await api('/proposals'), []);
          await api('/units/2', { method: 'PATCH', json: {
            user_notes: '离线手记', starred: true, quiz_progress_json: { idea: '我的答案' },
            overview_json: { overviews: { idea: '本镜想法' } },
          } });
          const unit = await api('/units/2');
          assert.deepEqual(unit.overview_json.overviews, { shoot: '原拍法', idea: '本镜想法' });
          assert.equal(unit.quiz_progress_json.idea, '我的答案');
          assert.equal(JSON.parse(storage.get('mz.share.' + contents.id))[2].starred, true);
          assert.equal((await api('/search?q=' + encodeURIComponent('离线手记')))[0].id, 2);
          await assert.rejects(api('/patterns/cluster', { method: 'POST' }), /需要连接/);
          assert.equal(document.documentElement.dataset.offline, '1');
          assert.equal(find('#library-count').textContent, '0 部作品 / 0 个视觉单元');
        })();
    """
    import json

    source = setup.replace("BUNDLE_DATA", json.dumps(data)) + source.removesuffix("})();") + probe + "\n})();"
    smoke = subprocess.run([node, "-"], input=source.encode("utf-8"), capture_output=True, timeout=15)
    assert smoke.returncode == 0, smoke.stderr.decode("utf-8", errors="replace")
