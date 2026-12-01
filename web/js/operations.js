import { $, $$, api, badge, button, details, download, el, empty, jobIsActive, percent, toast } from './ui.js';

const jobLabels = { queued: '排队', running: '运行中', completed: '已完成', failed: '失败' };
const proposalLabels = { term_promotion: '术语晋升', pattern_promotion: '招式规则', skill_patch: 'Skill 补丁' };
const statusLabels = { pending_review: '待审批', approved: '已审批', withdrawn: '已撤回', archived: '已归档', merged: '已合并' };

export class Operations {
  constructor({ openWork, onComplete, workName }) {
    this.openWork = openWork;
    this.onComplete = onComplete;
    this.workName = workName;
    this.jobs = new Map();
    this.proposals = new Map();

    this.dialog = $('#import-dialog');
    this.form = $('#import-template').content.firstElementChild.cloneNode(true);
    $('#import-home').append(this.form);
    this.dialog.addEventListener('close', () => {
      $('#import-home').append(this.form);
      $('#jobs-home').append($('#jobs-dock'));
    });
    this.form.onchange = event => {
      if (event.target.name === 'source') this.updateSource();
      if (event.target.name === 'files') this.setFiles([...event.target.files]);
    };
    this.form.onsubmit = event => {
      event.preventDefault();
      void this.submit(false);
    };
    $('.inbox-button', this.form).onclick = () => this.submit(true);
    this.files = [];
    const zone = $('.file-zone', this.form);
    zone.addEventListener('dragover', event => {
      if (!event.dataTransfer.types.includes('Files')) return;
      event.preventDefault();
      zone.classList.add('is-dragging');
      event.dataTransfer.dropEffect = 'copy';
    });
    zone.addEventListener('dragleave', event => {
      if (!zone.contains(event.relatedTarget)) zone.classList.remove('is-dragging');
    });
    zone.addEventListener('drop', event => {
      event.preventDefault();
      zone.classList.remove('is-dragging');
      this.form.elements.files.value = '';
      this.setFiles([...event.dataTransfer.files]);
    });
    $('#proposal-list').onchange = () => this.updateProposalSelection();
    $('#select-proposals').onchange = event => {
      for (const field of this.proposals.values()) field.checked = event.target.checked;
      this.updateProposalSelection();
    };
    $('#export-proposals').onclick = () => this.exportProposals();
  }

  open() {
    $('#import-modal').append(this.form);
    $('#import-jobs').append($('#jobs-dock'));
    this.dialog.showModal();
  }

  updateSource() {
    const mode = this.form.elements.source.value;
    for (const section of $$('[data-source]', this.form)) section.hidden = section.dataset.source !== mode;
    for (const name of ['path', 'url']) {
      this.form.elements[name].disabled = name !== mode;
      this.form.elements[name].required = name === mode;
    }
  }

  setFiles(files) {
    this.files = files;
    $('.file-readout', this.form).textContent = files.length
      ? files.length + ' 个文件 / ' + files.map(file => file.name).join('、') : '未选择文件';
  }

  setStatus(message, error = false) {
    const node = $('.import-status', this.form);
    node.classList.toggle('error-text', error);
    node.textContent = message;
  }

  async submit(inbox) {
    if (this.submitting) return;
    const form = this.form.elements;
    const mode = form.source.value;
    const analyze = form.tier.value !== 'physical';
    const metadata = form.metadata.value.trim();
    const title = form.title.value.trim();
    const options = { asr_engine: form.asr.value, analyze };
    if (analyze) options.tier = form.tier.value;
    if (metadata) options.source_metadata_path = metadata;
    if (!inbox && mode === 'files' && !this.files.length) return this.setStatus('请先选择媒体文件。', true);

    const controls = $$('input,select,button', this.form).filter(node => !node.disabled);
    const queued = [];
    const errors = [];
    this.submitting = true;
    for (const control of controls) control.disabled = true;
    this.setStatus(inbox ? '正在扫描 Inbox…' : '正在提交导入…');
    const track = job => {
      queued.push(job);
      this.trackJob({ ...job, id: job.job_id, stage: '排队中', progress: 0 });
    };
    try {
      if (inbox) {
        const hits = await api('/works/inbox/scan', { method: 'POST', json: options });
        for (const job of hits) track(job);
      } else if (mode === 'files') {
        const files = this.files;
        const failed = [];
        for (const [index, file] of files.entries()) {
          this.setStatus('正在上传 ' + (index + 1) + ' / ' + files.length + ' / ' + file.name);
          const params = new URLSearchParams({ ...options, filename: file.name });
          if (title) params.set('title', files.length > 1 ? (title + ' / ' + file.name).slice(0, 300) : title);
          try {
            track(await api('/works/upload?' + params, { method: 'POST', body: file,
              headers: { 'Content-Type': 'application/octet-stream' } }));
          } catch (error) { failed.push(file); errors.push(file.name + ' / ' + error.message); }
        }
        form.files.value = '';
        this.setFiles(failed);
      } else {
        const source = form[mode].value.trim();
        if (!source) throw new Error('请输入有效的素材来源。');
        track(await api('/works/ingest', { method: 'POST',
          json: { [mode]: source, ...options, ...(title && { title }) } }));
      }
      if (errors.length) this.setStatus((queued.length ? '已排队 ' + queued.length + ' 项。' : '') + errors.join('；'), true);
      else this.setStatus(queued.length ? '已排队 ' + queued.length + ' 项，可查看导入任务。' : 'Inbox 没有待导入素材。');
    } catch (error) {
      this.setStatus(error.message, true);
    } finally {
      this.submitting = false;
      for (const control of controls) control.disabled = false;
    }
  }

  async loadJobs() {
    try {
      const jobs = await api('/jobs?limit=200');
      for (const job of jobs.slice().reverse()) this.trackJob(job);
      if (!this.jobs.size) $('#jobs-list').replaceChildren(empty('提交导入后，可在这里查看进度。'));
    } catch (error) {
      if (!this.jobs.size) $('#jobs-list').replaceChildren(empty(error.message));
    }
  }

  trackJob(job) {
    if (this.jobs.has(job.id)) return;
    const progress = el('progress', { max: '1', 'aria-label': '导入进度' });
    const caption = el('span', { class: 'readout' });
    const name = el('b', {}, this.workName(job.work_id) ?? '作品 #' + job.work_id);
    const next = button('打开作品', () => this.openCompleted(job.work_id), 'button compact', { hidden: true });
    const notes = el('ul', { class: 'lint-list muted', hidden: true });
    const node = el('div', { class: 'job' }, el('div', { class: 'record-head' }, name, caption), progress,
      notes, el('div', { class: 'button-row' }, next));
    if (!this.jobs.size) $('#jobs-list').replaceChildren();
    $('#jobs-list').prepend(node);
    this.jobs.set(job.id, { job, name, progress, caption, next, notes });
    this.updateJob(job);
    this.schedule();
  }

  updateJob(job) {
    const row = this.jobs.get(job.id);
    row.job = job;
    row.progress.value = job.progress;
    const models = Array.isArray(job.models_used_json) && job.models_used_json.length
      ? ' / 模型: ' + job.models_used_json.join(', ')
      : '';
    row.caption.textContent = (jobLabels[job.status] ?? job.status) + ' / ' + percent(job.progress) + ' / ' + job.stage + models;
    row.caption.classList.toggle('error-text', job.status === 'failed');
    if (jobIsActive(job)) return;
    row.next.hidden = job.status !== 'completed';
    const messages = [job.error, ...(job.warnings_json ?? [])].filter(Boolean);
    row.notes.hidden = !messages.length;
    row.notes.replaceChildren(...messages.map(message => el('li', {}, message)));
  }

  schedule() {
    const active = [...this.jobs.values()].filter(row => jobIsActive(row.job));
    $('#jobs-count').textContent = active.length + ' 运行中或排队';
    if (!this.timer && !this.polling && active.length) {
      this.timer = setTimeout(() => {
        this.timer = null;
        void this.poll();
      }, 1050);
    }
  }

  async poll() {
    this.polling = true;
    const active = [...this.jobs.values()].filter(row => jobIsActive(row.job));
    const responses = await Promise.allSettled(active.map(row => api('/jobs/' + row.job.id)));
    const completed = new Set();
    for (const [index, response] of responses.entries()) {
      const row = active[index];
      if (response.status === 'rejected') {
        if (response.reason.status === 404) this.updateJob({ ...row.job, status: 'failed', stage: '任务已移除', error: response.reason.message });
        else row.caption.textContent = '进度读取失败，等待重试';
        continue;
      }
      const job = response.value;
      this.updateJob(job);
      if (job.status === 'completed') completed.add(job.work_id);
      if (job.status === 'failed') toast('导入失败 / ' + (job.error || job.stage), true);
    }
    this.polling = false;
    this.schedule();
    if (!completed.size) return;
    try { await this.onComplete(completed); }
    catch (error) { toast('任务已完成，刷新作品列表失败 / ' + error.message, true); }
    for (const row of this.jobs.values()) {
      row.name.textContent = this.workName(row.job.work_id) ?? '作品 #' + row.job.work_id;
    }
    const links = $('.import-links', this.form);
    links.hidden = false;
    for (const id of completed) {
      if ($('[data-completed="' + id + '"]', links)) continue;
      links.prepend(button('打开 / ' + (this.workName(id) ?? '作品 #' + id),
        () => this.openCompleted(id), 'button', { 'data-completed': id }));
    }
    this.setStatus('导入完成，可打开作品审片。');
    toast(completed.size + ' 部作品导入完成');
  }

  openCompleted(id) {
    if (this.dialog.open) this.dialog.close();
    void this.openWork(id);
  }

  async loadProposals() {
    const root = $('#proposal-list');
    try {
      const records = await api('/proposals');
      const previouslySelected = new Set(this.selectedProposals());
      this.proposals.clear();
      const rows = records.map(proposal => {
        const check = el('input', { type: 'checkbox' });
        check.checked = previouslySelected.has(proposal.id);
        this.proposals.set(proposal.id, check);
        return el('article', { class: 'record' }, el('div', { class: 'record-head' },
          el('label', { class: 'check' }, check, proposal.title),
          badge(statusLabels[proposal.status] ?? proposal.status, proposal.status === 'pending_review' ? 'danger' : '')),
          el('p', { class: 'record-stats' }, [proposalLabels[proposal.proposal_type] ?? proposal.proposal_type,
            proposal.created_at].join(' / ')),
          details('提案详情', el('pre', { class: 'detail-json' }, JSON.stringify(proposal.payload_json, null, 2))));
      });
      root.replaceChildren(...(rows.length ? rows : [empty('目前没有自演进提案。')]));
      this.updateProposalSelection();
    } catch (error) { root.replaceChildren(empty(error.message)); }
  }

  selectedProposals() {
    return [...this.proposals].filter(([, selection]) => selection.checked).map(([id]) => id);
  }

  updateProposalSelection() {
    const count = this.selectedProposals().length;
    const selectAll = $('#select-proposals');
    selectAll.disabled = !this.proposals.size;
    selectAll.checked = count > 0 && count === this.proposals.size;
    selectAll.indeterminate = count > 0 && count < this.proposals.size;
    $('#export-proposals').disabled = this.exporting || !count;
  }

  async exportProposals() {
    const proposal_ids = this.selectedProposals();
    if (!proposal_ids.length || this.exporting) return;
    this.exporting = true;
    this.updateProposalSelection();
    try {
      const result = await api('/proposals/export', { method: 'POST', json: { proposal_ids } });
      const files = [['Markdown', result.markdown_url], ['JSON', result.json_url]];
      $('#proposal-downloads').replaceChildren(...files.map(([label, url]) =>
        el('a', { class: 'button', href: url, download: '' }, '下载 ' + label)));
      for (const [, url] of files) download(url);
      toast('已生成 ' + result.count + ' 项提案的审批单');
    } catch (error) { toast(error.message, true); }
    finally {
      this.exporting = false;
      this.updateProposalSelection();
    }
  }
}
