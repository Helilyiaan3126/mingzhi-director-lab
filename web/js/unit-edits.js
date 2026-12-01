import { api } from './ui.js';

export class UnitEdits {
  constructor(onStatus) {
    this.entries = new Map();
    this.onStatus = onStatus;
    window.addEventListener('pagehide', () => {
      for (const id of this.entries.keys()) void this.flush(id, true).catch(() => {});
    });
  }

  entry(id) {
    if (!this.entries.has(id)) this.entries.set(id, { patch: {}, status: 'idle' });
    return this.entries.get(id);
  }

  status(id) { return this.entries.get(id)?.status ?? 'idle'; }

  overlay(unit) {
    const entry = this.entries.get(unit.id);
    return entry ? { ...unit, ...entry.inflight, ...entry.patch } : unit;
  }

  setStatus(id, entry, state) {
    entry.status = state;
    this.onStatus(id, state);
  }

  change(unit, patch) {
    const entry = this.entry(unit.id);
    Object.assign(unit, patch);
    Object.assign(entry.patch, patch);
    if ('lego_blocks_json' in patch) unit.compiled_prompts_json = {};
    this.setStatus(unit.id, entry, 'dirty');
    clearTimeout(entry.timer);
    entry.timer = setTimeout(() => { void this.flush(unit.id).catch(() => {}); }, 400);
  }

  async flush(id, keepalive = false) {
    const entry = this.entries.get(id);
    if (!entry) return;
    clearTimeout(entry.timer);
    if (entry.request) await entry.request;
    if (!Object.keys(entry.patch).length) return;
    const patch = entry.patch;
    entry.patch = {};
    entry.inflight = patch;
    this.setStatus(id, entry, 'saving');
    entry.request = api('/units/' + id, { method: 'PATCH', json: patch, keepalive }).then(() => {
      this.setStatus(id, entry, Object.keys(entry.patch).length ? 'dirty' : 'saved');
    }).catch(error => {
      entry.patch = { ...patch, ...entry.patch };
      this.setStatus(id, entry, 'error');
      throw error;
    }).finally(() => {
      entry.request = null;
      entry.inflight = null;
    });
    await entry.request;
  }
}
