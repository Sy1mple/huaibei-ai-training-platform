const {$, escapeHtml: esc, icon, dateText, paintIcons, toast, request, post} = window.EdgeLab;
const API = '/api/task06/';
const ACTIONS = {reference: '参考图准备', model: '像素模型训练', baseline: '基线检测', stress: '干扰对照', test: '独立评估', sample: '上传样本检测'};
const NOTES = {
  setup: ['工位与合格标准', '记录参考图来源、工位条件、ROI 和所关注的缺陷。'],
  calibration: ['阈值与干扰分析', '说明采用的阈值，写下光照或位置变化造成的差异。'],
  localization: ['缺陷位置与掩码', '挑选一个样本，比较两种方法和人工标注的重合情况。'],
  evaluation: ['独立评估与改进', '记录误报、漏检的分子与分母，说明下一步改进。'],
};
const STEPS = [
  {title: '工位与参考图', subtitle: '确定合格对照与检测范围', tab: 'overview', instruction: '准备固定工位的合格图，作为待测产品的参考。可使用平台生成的金属工件或上传自己的图像。', criteria: '当前会话有一张可追溯的合格参考图。'},
  {title: '合格与缺陷基线', subtitle: '对照 OK / NG 和差分掩码', tab: 'baseline', instruction: '对照同工位合格图和样本的像素差，查看算法判定、掩码以及定位框。', criteria: '运行教学基线，或在上传工位完成一个有人工 OK 标签的样本试测。'},
  {title: '干扰与阈值定标', subtitle: '检查光照和工件偏移', tab: 'stress', instruction: '使用调试样本改变像素差和面积阈值，观察漏掉的细划伤和误报的合格件。', criteria: '以当前参数运行教学干扰对照，或对上传工位的 OK 与 NG 样本试测。'},
  {title: '缺陷像素分割', subtitle: '用标注掩码训练模型', tab: 'model', instruction: '训练像素分割模型，再与基础差分方法比较掩码。通过缺陷掩码统计位置和像素面积。', criteria: '完成教学像素模型训练并保存参数。'},
  {title: '独立批次评估', subtitle: '统计误报、漏检和交并比', tab: 'test', instruction: '锁定参考图、模型和参数，用独立样本评估两种方法。上传样本中只把有人工标签的图像计入误报或漏检。', criteria: '锁定当前版本并评估包含合格件与缺陷件的独立批次。'},
  {title: '实验报告与提交', subtitle: '解释错误样本与改进方向', tab: 'report', instruction: '整理工位、参数、掩码和评估证据，说明本次结果适用的拍摄条件。', criteria: '完成前五步并填写姓名、学号和四项实验记录。'},
];
let state;
let draft;
let tab = 'overview';
let view = 'lab';
let draftVersion = 0;
let savedVersion = 0;
let saveTimer;
let pollTimer;
let sending = false;
const percent = value => Number.isFinite(value) ? `${(value * 100).toFixed(1)}%` : '—';
const asset = (job, name) => `${API}assets/${job.id}/${name}`;
const disabled = condition => condition ? 'disabled' : '';
const running = () => sending || state.progress.running;
const current = action => state.current[action];

async function saveDraft() {
  clearTimeout(saveTimer);
  if (savedVersion === draftVersion) return;
  const version = draftVersion;
  try {
    state = await post(API + 'state', {profile: {...draft.profile}, notes: {...draft.notes}});
    savedVersion = version;
    updateSummary();
  } catch (error) {
    const label = $('#draft-label');
    if (label) label.textContent = '保存失败，请点击保存草稿重试';
    throw error;
  }
}

function updateSummary() {
  const done = state.progress.steps.filter(Boolean).length;
  $('#stat-progress').innerHTML = `${done} <small>/ 6 步</small>`;
  $('#mini-progress').style.width = `${done / 6 * 100}%`;
  $('#stat-checks').innerHTML = `${(state.demo_metrics.difference?.total || 0) + (state.upload_metrics.difference?.total || 0)} <small>件</small>`;
  $('#stat-commands').textContent = percent((state.demo_metrics.difference || state.upload_metrics.difference)?.fnr);
  const dirty = savedVersion !== draftVersion || configDirty;
  $('#stat-save').textContent = dirty ? '正在保存' : state.progress.submitted ? '已提交' : state.revision ? '草稿已保存' : '待开始';
  $('#save-time').textContent = state.revision ? dateText(state.updated_at) : '开始实训后自动保存';
  $('#steps-count').textContent = `${done} / 6`;
  $('#record-count').textContent = state.submissions.length;
  $('#host-label').textContent = '产品质量检测';
  $('#sidebar-host').textContent = current('reference') ? (isDemo() ? '教学工件 · 固定参考' : '上传工件 · 固定参考') : '等待合格参考图';
  $('#task-status').textContent = state.progress.submitted && !dirty ? '已提交' : state.submissions.length ? '已修改 · 待提交' : '未提交';
  $('#task-status').className = `badge ${state.progress.submitted && !dirty ? 'success' : 'neutral'}`;
  document.querySelectorAll('.step-item').forEach((element, index) => {
    element.classList.toggle('done', state.progress.steps[index]);
    element.querySelector('.step-number').innerHTML = state.progress.steps[index] ? icon('check') : String(index + 1).padStart(2, '0');
    element.querySelector('.step-text small').textContent = state.progress.steps[index] ? '已完成' : STEPS[index].subtitle;
  });
  $('#step-state').textContent = state.progress.steps[state.active_step] ? '已完成' : '进行中';
  $('#step-state').className = `badge ${state.progress.steps[state.active_step] ? 'success' : 'blue'}`;
  const label = $('#draft-label');
  if (label) label.textContent = dirty ? '正在保存' : '草稿已保存';
  const submit = $('#submit-report');
  if (submit) {
    submit.disabled = running() || dirty || !state.progress.ready_to_submit || state.progress.submitted;
    submit.textContent = state.progress.submitted && !dirty ? '已提交' : '提交实验报告';
  }
}

function renderSteps() {
  $('#step-list').innerHTML = STEPS.map((step, index) => `<button class="step-item ${index === state.active_step ? 'selected' : ''}" data-step="${index}" ${index === state.active_step ? 'aria-current="step"' : ''}><span class="step-number">${String(index + 1).padStart(2, '0')}</span><span class="step-text"><strong>${step.title}</strong><small>${step.subtitle}</small></span></button>`).join('');
  const step = STEPS[state.active_step];
  $('#instruction-number').textContent = String(state.active_step + 1).padStart(2, '0');
  $('#instruction-title').textContent = step.title;
  $('#instruction-text').textContent = step.instruction;
  $('#step-criteria').textContent = step.criteria;
  $('#previous-step').disabled = state.active_step === 0;
  $('#next-step').hidden = state.active_step === 5;
  $('#next-step').disabled = false;
  $('#step-position').textContent = `第 ${state.active_step + 1} 步，共 6 步`;
}

function hint(text) {
  return `<div class="hint">${icon('info')}<div>${text}</div></div>`;
}

function metric(label, value, suffix = '') {
  return `<div class="metric-card"><span>${label}</span><strong>${value} <small>${suffix}</small></strong></div>`;
}

function empty(text) {
  return `<div class="algorithm-empty">${text}</div>`;
}

function jobBanner() {
  const job = state.jobs.at(-1);
  if (!job) return '';
  if (job.status === 'running') {
    const progress = job.progress;
    return `<div class="job-progress" role="status">${esc(ACTIONS[job.action])}正在运行${progress ? `，第 ${progress.epoch} / ${progress.epochs} 轮` : '，正在准备环境'}。可切换步骤，刷新后会恢复进度。<progress ${progress ? `value="${progress.epoch}" max="${progress.epochs}"` : ''}></progress></div>`;
  }
  if (job.status === 'failed') return `<div class="job-progress job-error" role="alert">${esc(ACTIONS[job.action])}失败：${esc(job.error)}<button class="text-button" data-log="${job.id}">查看运行日志</button></div>`;
  return '';
}

const CASES = {ok: '合格对照', scratch: '划伤', chip: '缺口', stain: '污渍', fine: '细划伤', light: '合格 · 光照变化', shift: '合格 · 工件偏移'};
const METHODS = {difference: '参考图差分', segmentation: '像素分割模型'};
const selection = {};
const sampleDraft = {trial: {id: 'CAL-001', label: 'unknown'}, test: {id: 'TEST-001', label: 'unknown'}};
const stateAsset = (id, name) => `${API}assets/${id}/${name}`;
const isDemo = () => current('reference')?.result.source === 'demo';
const resultLabel = label => ({OK: 'OK 合格', NG: 'NG 缺陷', unknown: '未标注'})[label];
const rowLabel = (job, row) => job.action === 'sample' ? row.case : CASES[row.case];
let configDraft;
let customROI = false;
let configDirty = false;

function overview() {
  const reference = current('reference');
  const ref = reference?.result;
  return `<div class="content-heading"><h3>建立合格参考图</h3></div>
    <p class="intro-lead">固定相机、光照和工件位置。用一张合格图做参考，检测同工位图像上的划伤、缺口或污渍。</p>
    <div class="toolbar"><button class="button primary" data-run="reference" ${disabled(running())}>生成教学参考图</button>
      <label class="inspection-upload">上传合格参考图<input id="reference-upload" type="file" accept="image/png,image/jpeg" ${disabled(running())}></label></div>
    <p class="algorithm-help">PNG / JPEG · 单张 700 KB、100 万像素以内。待测图与参考图须尺寸一致并对齐。更换参考会解除原参数锁定。</p>
    ${ref ? `<figure class="inspection-reference"><img src="${asset(reference,'reference.png')}" alt="当前合格参考图">
      <figcaption>${isDemo() ? '教学金属工件' : '上传的合格参考'} · ${ref.width} × ${ref.height} px · 版本 ${reference.id.slice(0,8)}</figcaption></figure>
      <button class="button" data-goto="1">进入差分基线</button>` : empty('先生成教学参考，或上传同工位合格参考图。')}`;
}

function pair(label, id, file, download = false) {
  if (!file) return '';
  const url = stateAsset(id, file);
  return `<figure class="evidence-picture"><img loading="lazy" src="${url}" alt="${esc(label)}">
    <figcaption>${esc(label)}${download ? ` <a class="text-button" href="${url}" download="${file}">下载</a>` : ''}</figcaption></figure>`;
}

function resultTable(job, rows = job.result.rows) {
  return `<div class="table-wrap"><table class="data-table inspection-table"><thead><tr><th>样本</th><th>标注</th><th>参考图差分</th><th>像素分割模型</th></tr></thead>
    <tbody>${rows.map(row => `<tr><td><button class="text-button" data-evidence="${job.id}:${row.key}" aria-label="查看${esc(rowLabel(job,row))}证据">${esc(rowLabel(job,row))}</button></td>
      <td>${resultLabel(row.label)}</td>
      ${Object.keys(METHODS).map(method => {
        const result = row.methods[method];
        if (!result) return '<td>—</td>';
        const differs = row.label !== 'unknown' && row.label !== result.decision;
        const verdict = differs ? (result.decision === 'NG' ? '误报' : '漏检') : result.decision;
        return `<td><span class="badge ${differs ? 'warning' : result.decision === 'NG' ? 'blue' : 'success'}">${verdict}</span>
          <small>标记面积 ${(result.changed_ratio * 100).toFixed(2)}%${result.iou !== null ? ` · IoU ${percent(result.iou)}` : ''}</small></td>`;
      }).join('')}</tr>`).join('')}</tbody></table></div>`;
}

function evidence(job, row) {
  const diff = row.methods.difference;
  const seg = row.methods.segmentation;
  return `<div class="inspection-evidence">
    <h4>${esc(rowLabel(job, row))} · ${resultLabel(row.label)}</h4>
    <div class="evidence-grid">${pair('合格参考图', job.reference_id, 'reference.png')}
      ${pair('待测图', job.id, row.image)}
      ${pair('检测 ROI', job.id, job.result.roi)}
      ${pair('缺陷标注掩码', job.id, row.truth, true)}
      ${pair('差分叠加', job.id, diff.overlay)}
      ${pair('差分掩码', job.id, diff.mask, true)}
      ${seg ? pair('分割模型叠加', job.id, seg.overlay) + pair('模型掩码', job.id, seg.mask, true) : ''}
    </div>
    <p class="image-caption">ROI 共 ${diff.roi_pixels} 像素。差分标记 ${diff.changed_pixels} 像素${seg ? `，模型标记 ${seg.changed_pixels} 像素` : ''}。面积以 ROI 内的像素比例表示。</p>
    <p class="image-caption">像素差阈值 ${job.config.pixel_delta} · 面积阈值 ${job.config.area_percent}% · ${row.truth ? 'IoU 在 ROI 内按预测与标注掩码的交并比计算。' : '当前样本无人工掩码。'}</p></div>`;
}

function batchView(job) {
  const row = job.result.rows.find(item => item.key === selection[job.id]) || job.result.rows[0];
  return resultTable(job) + `<div data-evidence-panel="${job.id}">${evidence(job, row)}</div>`;
}

function uploadForm(phase) {
  const draft = sampleDraft[phase];
  return `<form class="inspection-form" data-sample-phase="${phase}">
    <label>样本编号<input name="sample_id" required maxlength="40" value="${esc(draft.id)}"></label>
    <label>人工标签<select name="label">
      ${['unknown','OK','NG'].map(label => `<option value="${label}" ${draft.label === label ? 'selected' : ''}>${resultLabel(label)}</option>`).join('')}
    </select></label>
    <label>待测图<input name="file" type="file" accept="image/png,image/jpeg" required></label>
    <label>人工掩码（选填）<input name="mask" type="file" accept="image/png"></label>
    <button class="button primary" type="submit" ${disabled(running() || configDirty || !state.reference_id || (phase === 'test' && !state.locked))}>
      ${phase === 'test' ? '加入独立评估' : '检测上传样本'}</button></form>
    <p class="algorithm-help">人工掩码使用同尺寸黑白 PNG，白色标记缺陷。上传前按实际情况给出标签。独立评估请使用未参与调试的样本。</p>`;
}

function uploadResults(jobs) {
  return jobs.length ? `<div class="inspection-upload-list">${jobs.slice().reverse().map((job, index) =>
    `<details ${index === 0 ? 'open' : ''}><summary>${esc(job.sample_id)} · ${resultLabel(job.result.rows[0].label)} · ${dateText(job.finished_at)}</summary>${batchView(job)}</details>`).join('')}</div>` : '';
}

function baseline() {
  const job = current('baseline');
  return `<div class="content-heading"><h3>用合格件与缺陷件核对差分基线</h3></div>
    <p class="algorithm-help">像素的 RGB 通道最大差达到阈值时，进入差分掩码。ROI 内差异像素占比达到面积阈值时，整件判为 NG。</p>
    ${isDemo() ? `<button class="button primary" data-run="baseline" ${disabled(running() || configDirty)}>检测合格、划伤与缺口样本</button>` : ''}
    ${job ? batchView(job) : isDemo() ? empty('运行教学样本，查看算法标记与已知缺陷是否重合。') : ''}
    <details class="inspection-details" ${!isDemo() ? 'open' : ''}><summary>上传同工位样本试测</summary>${uploadForm('trial')}${uploadResults(state.trials)}</details>`;
}

function configForm() {
  const roi = configDraft.roi || [0,0,100,100];
  return `<form class="inspection-form" id="inspection-config">
    <label>像素差阈值<input name="pixel_delta" type="number" min="1" max="255" step="1" value="${configDraft.pixel_delta}" required></label>
    <label>NG 面积阈值（%）<input name="area_percent" type="number" min="0.01" max="100" step="any" value="${configDraft.area_percent}" required></label>
    <label class="inspection-checkbox"><input name="custom_roi" type="checkbox" ${customROI ? 'checked' : ''}> 自定义 ROI</label>
    <div class="inspection-roi" ${customROI ? '' : 'hidden'}>${['左','上','右','下'].map((label,i) => `<label>${label}边界（%）<input name="roi_${i}" type="number" min="0" max="100" step="1" value="${roi[i]}" ${customROI ? 'required' : 'disabled'}></label>`).join('')}</div>
    <button class="button" type="submit" ${disabled(running())}>保存检测参数</button><span id="config-save-marker" class="muted">${configDirty ? '参数未保存' : '当前参数已保存'}</span>
    </form>`;
}

function stress() {
  const job = current('stress');
  return `<div class="content-heading"><h3>观察光照、偏移与细小缺陷</h3></div>
    <p class="algorithm-help">用调试样本比较阈值。默认 ROI 对教学参考覆盖工件主体，对上传参考使用整幅图；也可按边界百分比自定义。修改设置会解除评估参数锁定。</p>
    ${configForm()}
    ${isDemo() ? `<div class="toolbar"><button class="button primary" data-run="stress" ${disabled(running() || configDirty)}>运行干扰对照</button>${state.current.model ? '' : '<button class="button" data-goto="3">准备模型后比较两种方法</button>'}</div>` : hint('使用已知合格和缺陷的同工位图完成调试，并记录光照、偏移或摆放条件。')}
    ${job ? batchView(job) : isDemo() ? empty('运行后比较正常、光照变化、工件偏移、细划伤和污渍。') : ''}
    ${!isDemo() ? uploadForm('trial') + uploadResults(state.trials) : ''}`;
}

function model() {
  const job = current('model');
  return `<div class="content-heading"><h3>用缺陷像素标注训练分割模型</h3></div>
    <p class="intro-lead">模型先估计 ROI 内的整体亮度变化，再根据参考残差判断每个像素。模型用带掩码的教学图训练，在评估页面与原始差分对照。</p>
    <button class="button primary" data-run="model" ${disabled(running())}>${job ? '重新训练像素模型' : '训练像素分割模型'}</button>
    ${job ? `<div class="metric-row">${metric('训练图像', job.result.training_images, '张')}${metric('采样像素', job.result.sampled_pixels)}${metric('训练损失', job.result.loss.at(-1).loss.toFixed(3))}</div>
      <p class="image-caption">损失从 ${job.result.loss[0].loss.toFixed(3)} 降至 ${job.result.loss.at(-1).loss.toFixed(3)} · 训练种子 ${job.result.seed} · 模型 ${job.id.slice(0,8)}</p>
      <div class="toolbar"><a class="button" href="${asset(job,'pixel_model.json')}">${icon('download')}下载模型参数</a>
      ${isDemo() ? '<button class="button" data-goto="2">回到干扰对照</button>' : ''}</div>` : ''}
    ${hint('这是参考图辅助的教学像素模型。对上传工件的效果请用同工位图像和人工掩码另行评估。位置偏移也可能被标成缺陷。')}`;
}

function metricsTable(label, results) {
  if (!Object.keys(results).length) return '';
  return `<h4 class="inspection-title">${label}</h4><div class="table-wrap"><table class="data-table inspection-table"><thead><tr><th>检测方法</th><th>已标注 / 总数</th><th>误报率（误报 / 合格）</th><th>漏检率（漏检 / 缺陷）</th><th>缺陷平均 IoU</th></tr></thead>
    <tbody>${Object.entries(results).map(([key, item]) => `<tr><td>${METHODS[key]}</td><td>${item.labeled} / ${item.total}</td>
      <td>${percent(item.fpr)} <small>${item.fp} / ${item.negatives}</small></td><td>${percent(item.fnr)} <small>${item.fn} / ${item.positives}</small></td>
      <td>${percent(item.mean_iou)} <small>${item.iou_count} 张有缺陷掩码</small></td></tr>`).join('')}</tbody></table></div>`;
}

function test() {
  const job = current('test');
  return `<div class="content-heading"><h3>锁定参数后评估独立样本</h3></div>
    <div class="toolbar"><button class="button" data-action="lock" ${disabled(running() || configDirty || !state.progress.can_lock || !!state.locked)}>${state.locked ? '当前参数已锁定' : '锁定当前参数'}</button>
      ${isDemo() ? `<button class="button primary" data-run="test" ${disabled(running() || configDirty || !state.locked || !!job)}>运行独立教学批次</button>` : ''}
      <a class="button" href="${API}records.csv">${icon('download')}导出检测 CSV</a></div>
    <p class="algorithm-help">${state.locked ? `评估版本 ${state.locked.id.slice(0,8)} · 像素差 ${state.locked.config.pixel_delta} · 面积阈值 ${state.locked.config.area_percent}%` : '使用当前参考和参数完成基线、干扰试测并训练模型后即可锁定。'} 教学生成和上传评估分别统计。</p>
    ${metricsTable('独立教学批次', state.demo_metrics)}
    ${job ? batchView(job) : ''}
    <details class="inspection-details" ${!isDemo() ? 'open' : ''}><summary>上传独立评估样本</summary>${uploadForm('test')}
      ${metricsTable('上传样本评估', state.upload_metrics)}${uploadResults(state.uploads)}</details>`;
}

function report() {
  const labels = {name: '姓名 *', student_id: '学号 *', group: '小组'};
  return `<div class="content-heading"><h3>整理产品质量检测报告</h3><span id="draft-label" class="muted">草稿已保存</span></div>
    <div class="student-grid">${Object.entries(labels).map(([key,label]) => `<label for="profile-${key}">${label}<input id="profile-${key}" data-section="profile" data-field="${key}" value="${esc(draft.profile[key])}" maxlength="10000"></label>`).join('')}</div>
    ${metricsTable('独立教学批次', state.demo_metrics)}${metricsTable('上传样本评估', state.upload_metrics)}
    <div class="algorithm-notes">${Object.entries(NOTES).map(([key,[title,placeholder]]) => `<label for="note-${key}">${title} *<textarea id="note-${key}" data-section="notes" data-field="${key}" placeholder="${placeholder}" maxlength="10000">${esc(draft.notes[key])}</textarea></label>`).join('')}</div>
    <div class="toolbar"><button class="button" data-action="save">保存草稿</button><button class="button primary" id="submit-report" data-action="submit" disabled>提交实验报告</button></div>`;
}

function history() {
  if (!state.jobs.length) return '';
  return `<details class="job-history"><summary>运行记录（${state.jobs.length} 次）</summary><div class="table-wrap"><table class="data-table"><thead><tr><th>操作</th><th>时间</th><th>状态</th><th>日志</th></tr></thead><tbody>${state.jobs.slice().reverse().map(job => `<tr><td>${ACTIONS[job.action]}<small class="muted"> · ${job.id.slice(0, 8)}</small></td><td>${dateText(job.started_at)}</td><td>${{running: '运行中', completed: '已完成', failed: '失败'}[job.status]}</td><td><button class="text-button" data-log="${job.id}">详情</button></td></tr>`).join('')}</tbody></table></div></details>`;
}

function renderWork() {
  const content = {overview, baseline, stress, model, test, report};
  $('#work-content').innerHTML = (configDirty ? '<div class="rule-warning">检测参数有未保存修改，请先到干扰与定标保存。</div>' : '') + jobBanner() + content[tab]() + history();
  document.querySelectorAll('[data-tab]').forEach(button => {
    button.disabled = false;
    button.classList.toggle('active', button.dataset.tab === tab);
    button.setAttribute('aria-selected', String(button.dataset.tab === tab));
    button.tabIndex = button.dataset.tab === tab ? 0 : -1;
  });
  updateSummary();
}

function renderRecords() {
  $('#records-content').innerHTML = state.submissions.length ? state.submissions.slice().reverse().map((item, index) => `<div class="record-card"><div><strong>任务 6 · 产品质量检测报告 ${state.submissions.length - index}</strong><p>${dateText(item.time)} · 版本 ${item.revision} · 本地提交快照</p></div><a class="button" href="${API}submissions/${item.id}">${icon('download')}下载报告</a></div>`).join('') : empty('尚未提交报告。完成实训并填写报告后，本页显示保存的提交版本。');
}

function render() {
  renderSteps();
  renderWork();
  renderRecords();
  document.querySelectorAll('[data-view]').forEach(button => {
    button.disabled = false;
    button.classList.toggle('selected', button.dataset.view === view);
  });
  $('#lab-view').hidden = view !== 'lab';
  $('#records-view').hidden = view !== 'records';
  schedulePoll();
}

async function switchStep(index) {
  await saveDraft();
  state = await post(API + 'state', {active_step: index});
  tab = STEPS[index].tab;
  render();
}

async function run(action, extra = {}) {
  if (running()) return;
  await saveDraft();
  sending = true;
  renderWork();
  try {
    state = await post(API + action, extra);
    if (state.notice) toast(state.notice);
  } finally {
    sending = false;
    render();
  }
}

function schedulePoll() {
  clearTimeout(pollTimer);
  if (!state.progress.running) return;
  pollTimer = setTimeout(async () => {
    try {
      const previous = state.jobs.at(-1);
      state = await request(API + 'state');
      if (!state.progress.running && tab !== 'report') renderWork();
      else updateSummary();
      renderRecords();
      if (!state.progress.running) {
        const job = state.jobs.find(item => item.id === previous.id);
        toast(job.status === 'completed' ? `${ACTIONS[job.action]}已完成。` : job.error, job.status !== 'completed');
      }
    } catch (error) {
      toast(`读取进度失败：${error.message}，正在重试。`, true);
    }
    schedulePoll();
  }, 800);
}

function readImage(file, pngOnly = false) {
  const types = pngOnly ? ['image/png'] : ['image/png', 'image/jpeg'];
  if (!file || file.size > 700_000 || !types.includes(file.type)) {
    throw new Error(pngOnly ? '请选择 700 KB 内的 PNG 掩码。' : '请选择 700 KB 内的 PNG 或 JPEG。');
  }
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error('读取图片失败。'));
    reader.readAsDataURL(file);
  });
}

function updateConfig(form) {
  customROI = form.elements.custom_roi.checked;
  const area = form.querySelector('.inspection-roi');
  area.hidden = !customROI;
  for (const input of area.querySelectorAll('input')) {
    input.disabled = !customROI;
    input.required = customROI;
  }
  const value = name => form.elements[name].valueAsNumber;
  configDraft = {pixel_delta: value('pixel_delta'), area_percent: value('area_percent'),
                 roi: customROI ? [0,1,2,3].map(index => value(`roi_${index}`)) : null};
  configDirty = JSON.stringify(configDraft) !== JSON.stringify(state.config);
  $('#config-save-marker').textContent = configDirty ? '参数未保存' : '当前参数已保存';
  const button = $('[data-run="stress"]');
  if (button) button.disabled = running() || configDirty;
  const trial = $('[data-sample-phase="trial"] button[type="submit"]');
  if (trial) trial.disabled = running() || configDirty || !state.reference_id;
}

document.addEventListener('click', async event => {
  const button = event.target.closest('button');
  if (!state || !button || button.disabled) return;
  try {
    if (button.dataset.step !== undefined) return await switchStep(Number(button.dataset.step));
    if (button.dataset.goto) return await switchStep(Number(button.dataset.goto));
    if (button.id === 'previous-step') return await switchStep(state.active_step - 1);
    if (button.id === 'next-step') return await switchStep(state.active_step + 1);
    if (button.dataset.tab) return await switchStep(STEPS.findIndex(step => step.tab === button.dataset.tab));
    if (button.dataset.view) {
      await saveDraft();
      view = button.dataset.view;
      render();
    }
    if (button.dataset.run) {
      const action = button.dataset.run;
      return await run(action, action === 'reference' ? {source: 'demo'} : {});
    }
    if (button.dataset.evidence) {
      const [id, key] = button.dataset.evidence.split(':');
      const job = state.jobs.find(item => item.id === id);
      const row = job.result.rows.find(item => item.key === key);
      selection[id] = key;
      const panel = document.querySelector(`[data-evidence-panel="${id}"]`);
      panel.innerHTML = evidence(job, row);
      panel.scrollIntoView({block: 'nearest'});
    }
    if (button.dataset.log) {
      const job = state.jobs.find(item => item.id === button.dataset.log);
      $('#dialog-title').textContent = ACTIONS[job.action];
      $('#dialog-meta').textContent = dateText(job.started_at) + ' · ' + job.id;
      $('#dialog-output').textContent = [job.error, JSON.stringify(job.result, null, 2), job.log].filter(Boolean).join('\n\n');
      $('#check-dialog').showModal();
    }
    if (button.id === 'close-dialog') $('#check-dialog').close();
    if (button.dataset.action === 'lock') {
      state = await post(API + 'lock', {});
      render();
      toast('已锁定参考图、模型与检测参数。');
    }
    if (button.dataset.action === 'save') {
      await saveDraft();
      toast('实验草稿已保存。');
    }
    if (button.dataset.action === 'submit') {
      await saveDraft();
      state = await post(API + 'submit', {});
      render();
      toast('任务6报告已提交，可在实验记录中下载。');
    }
  } catch (error) {
    toast(error.message, true);
  }
});

document.addEventListener('input', event => {
  if (!state) return;
  const element = event.target;
  if (element.form?.id === 'inspection-config') updateConfig(element.form);
  if (element.form?.dataset.samplePhase) {
    const values = sampleDraft[element.form.dataset.samplePhase];
    if (element.name === 'sample_id') values.id = element.value;
    if (element.name === 'label') values.label = element.value;
  }
  if (!element.dataset.section) return;
  draft[element.dataset.section][element.dataset.field] = element.value;
  draftVersion += 1;
  updateSummary();
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => saveDraft().catch(error => toast(error.message, true)), 700);
});

document.addEventListener('change', async event => {
  if (event.target.id !== 'reference-upload' || !event.target.files.length) return;
  try {
    const file = await readImage(event.target.files[0]);
    await run('reference', {source: 'upload', file});
  } catch (error) {
    toast(error.message, true);
  }
});

document.addEventListener('submit', async event => {
  const form = event.target;
  if (form.id !== 'inspection-config' && !form.dataset.samplePhase) return;
  event.preventDefault();
  try {
    if (form.id === 'inspection-config') {
      updateConfig(form);
      state = await post(API + 'config', {config: configDraft});
      configDraft = structuredClone(state.config);
      configDirty = false;
      render();
      toast('检测参数已保存。');
      return;
    }
    const fields = new FormData(form);
    const maskFile = fields.get('mask');
    const [file, mask] = await Promise.all([
      readImage(fields.get('file')),
      maskFile?.size ? readImage(maskFile, true) : null,
    ]);
    await run('sample', {phase: form.dataset.samplePhase, sample_id: fields.get('sample_id').trim(),
                         label: fields.get('label'), file, mask});
  } catch (error) {
    toast(error.message, true);
  }
});

document.addEventListener('keydown', event => {
  if (!event.target.dataset.tab || !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
  event.preventDefault();
  const tabs = Array.from(document.querySelectorAll('[data-tab]'));
  const index = tabs.indexOf(event.target);
  const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1
    : (index + (event.key === 'ArrowLeft' ? -1 : 1) + tabs.length) % tabs.length;
  tabs[next].click();
  tabs[next].focus();
});

$('#export-report').addEventListener('click', async event => {
  event.preventDefault();
  try {
    await saveDraft();
    if (configDirty) throw new Error('请先保存检测参数，再导出报告。');
    window.location.href = API + 'export';
  } catch (error) {
    toast(error.message, true);
  }
});

window.addEventListener('beforeunload', event => {
  if (savedVersion !== draftVersion || configDirty) {
    event.preventDefault();
    event.returnValue = '';
  }
});

async function init() {
  paintIcons();
  state = await request(API + 'state');
  draft = {profile: {...state.profile}, notes: {...state.notes}};
  configDraft = structuredClone(state.config);
  customROI = !!configDraft.roi;
  tab = STEPS[state.active_step].tab;
  render();
}

init().catch(error => {
  $('#work-content').innerHTML = empty('无法连接质量检测服务，请确认 server.py 正在运行，然后刷新页面。');
  toast(error.message, true);
});

