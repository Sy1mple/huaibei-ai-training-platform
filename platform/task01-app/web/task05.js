const {$, escapeHtml: esc, icon, dateText, paintIcons, toast, request, post} = window.EdgeLab;
const API = '/api/task05/';
const ACTIONS = {prepare: '模型准备', batch: '批次识别', single: '单件识别'};
const NOTES = {
  mapping: ['产品类别与料箱映射', '说明模型类别、输入要求、料箱映射与当前规则版本。'],
  calibration: ['阈值校准与拒识分析', '比较验证批次的覆盖率、正确率和复核比例，说明阈值选择依据。'],
  results: ['独立测试与执行结果', '记录测试样本数、指标分母、软件分拣完成情况，并区分识别与实物执行。'],
  exceptions: ['重复与异常处理', '分析空画面、多目标、遮挡、未知产品和重复产品编号，记录复核及问题处理。'],
};
const STEPS = [
  {title: '任务认知与模型', subtitle: '准备产品分类模型', tab: 'overview', instruction: '复用已有CNN或训练教学模型，识别三类几何外形产品。明确输入、模型类别、软件分拣及实物执行的验证范围。', criteria: '确认任务目标，完成真实模型准备。'},
  {title: '配置分拣规则', subtitle: '建立类别与料箱映射', tab: 'rules', instruction: '为三个类别配置不同料箱，设置人工复核区和自动处理得分阈值。图像数量、前景比例和类别得分差共同参与判断。', criteria: '保存当前模型对应的分拣规则，三个料箱与复核区名称各不相同。'},
  {title: '验证与阈值校准', subtitle: '比较覆盖率和错误', tab: 'calibration', instruction: '运行独立验证批次，比较不同阈值的自动覆盖率、自动处理正确率和复核比例。根据验证结果锁定阈值与映射。', criteria: '完成验证批次，并锁定当前规则版本。'},
  {title: '产品识别与决策', subtitle: '运行独立测试或单件识别', tab: 'sorting', instruction: '对另一组教学测试产品生成分拣决策。查看每个产品的图像、预测、检查原因和预期料箱，也可上传单件图片检查真实输入。', criteria: '当前模型与锁定规则完成一次独立测试批次，产品编号和证据齐全。'},
  {title: '执行确认与复核', subtitle: '检查软件执行和重复触发', tab: 'feedback', instruction: '执行当前测试批次的软件分拣，对复核队列逐项选择类别或未知拒收。重复触发检查不会产生第二次软件动作。此版本未连接实物执行机构。', criteria: '当前测试产品全部形成软件执行或人工复核记录，准确区分软件完成与实物反馈。'},
  {title: '实验报告与提交', subtitle: '整理指标与处理记录', tab: 'report', instruction: '整理类别映射、阈值选择、测试指标、分拣和复核记录。分析遮挡及未知产品的限制，保留可复查的提交版本。', criteria: '前五步完成，填写姓名、学号和四项实验记录。'},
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
let ruleDraft;
let rulesDirty = false;
let productId = 'ITEM-001';
const reviewChoices = {};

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
  $('#stat-checks').innerHTML = `${state.metrics.total} <small>件</small>`;
  $('#stat-commands').textContent = percent(state.metrics.review_ratio);
  const dirty = savedVersion !== draftVersion || rulesDirty;
  $('#stat-save').textContent = dirty ? '正在保存' : state.progress.submitted ? '已提交' : state.revision ? '草稿已保存' : '待开始';
  $('#save-time').textContent = state.revision ? dateText(state.updated_at) : '开始实训后自动保存';
  $('#steps-count').textContent = `${done} / 6`;
  $('#record-count').textContent = state.submissions.length;
  $('#host-label').textContent = '产品智能分拣';
  $('#sidebar-host').textContent = current('model') ? '本地CNN · 软件分拣' : '等待模型准备';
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

function overview() {
  const model = current('model');
  return `<div class="content-heading"><h3>把识别结果变成分拣决策</h3><span class="badge blue">模型 → 规则 → 软件执行</span></div>
    <p class="intro-lead">识别圆形、方形和三角形教学产品，按规则送往三个料箱；无法自动判断的产品进入人工复核区。</p>
    <div class="sorting-flow"><span>产品图像</span><b>→</b><span>类别与得分</span><b>→</b><span>料箱 / 人工复核</span><b>→</b><span>执行记录</span></div>
    ${hint('复用实验三或四的几何图形模型，输入为固定浅色背景的单个产品。已知类别模型对未知产品仍可能给出高分，阈值和图像检查无法保证拒绝所有未知物。')}
    <div class="toolbar"><button class="button primary" data-action="begin">${state.intro_confirmed ? '已确认任务目标' : '确认目标，开始实训'}</button></div>
    <h4 class="sort-section-title">准备真实分类模型</h4><div class="toolbar">${state.available_models.map(model => `<button class="button" data-model="${model.task}" ${disabled(running())}>复用实验${model.task === 'task03' ? '三' : '四'}模型</button>`).join('')}<button class="button" data-model="demo" ${disabled(running())}>训练并准备教学模型</button></div>
    ${model ? `<div class="metric-row">${metric('模型类别', '3', '类')}${metric('模型来源', {task03: '实验三', task04: '实验四', trained_in_task05: '本实验训练'}[model.result.source] || '本地模型')}${metric('权重版本', model.id.slice(0, 8))}</div><div class="model-spec">标签顺序 ${model.result.labels.join(' / ')}<br>SHA-256 ${esc(model.result.model_sha256)}</div><button class="button" data-action="continue">下一步：配置料箱映射</button>` : empty('准备模型会复用真实权重或执行6轮训练，未准备完成前无法运行识别。')}`;
}

function rules() {
  return `<div class="content-heading"><h3>建立类别与料箱映射</h3><span id="rule-draft-label" class="muted">${rulesDirty ? '规则有未保存修改' : '规则草稿'}</span></div>
    <div class="sort-bin-grid">${Object.entries(state.classes).map(([key, label], index) => `<label class="sort-bin"><span>料箱 ${String.fromCharCode(65 + index)} · ${label}</span><input aria-label="${label}目标料箱" data-rule="${key}" value="${esc(ruleDraft.mapping[key])}" maxlength="30"></label>`).join('')}<label class="sort-bin review-bin"><span>需要人工判断的产品</span><input aria-label="人工复核区名称" data-rule="review_bin" value="${esc(ruleDraft.review_bin)}" maxlength="30"></label></div>
    <div class="sort-threshold"><label for="sorting-threshold">自动分拣得分阈值</label><input id="sorting-threshold" type="number" min="0.5" max="0.999" step="0.01" data-rule="threshold" value="${ruleDraft.threshold}"><span>推荐先比较 0.50、0.70、0.90、0.95 的验证结果</span></div>
    <div class="model-spec">自动处理条件：最高类别得分 ≥ 阈值，前两类得分差 ≥ 0.15，前景比例在 0.03–0.85 之间，前景目标数量为1。<br>任一检查不通过时进入人工复核区，记录具体原因。</div>
    ${hint('保存修改会解除旧规则锁定。先在验证批次上比较阈值，再锁定规则并运行独立测试；历史产品记录始终保留当时的规则和模型。')}
    <button class="button primary" data-action="save-rules" ${disabled(running() || !state.model_id)}>保存分拣规则</button>`;
}

function calibrating() {
  const batch = current('validation');
  return `<div class="content-heading"><h3>用验证批次选择分拣阈值</h3><button class="button primary" data-batch="validation" ${disabled(running() || !state.model_id || rulesDirty)}>运行验证批次</button></div>
    <p class="algorithm-help">验证批次独立于模型训练，包含正常产品、遮挡产品、空画面、多目标和满画面样例。下表用同一组真实预测结果比较阈值，其他检查条件保持一致。</p>
    ${batch ? `<p class="image-caption">教学验证批次 ${batch.id.slice(0, 8)} · ${batch.result.items.length} 个样例 · 实际设备 ${esc(batch.result.device)}</p><div class="table-wrap"><table class="data-table"><thead><tr><th>类别得分阈值</th><th>自动覆盖率</th><th>自动处理正确率</th><th>复核比例</th></tr></thead><tbody>${state.calibration.map(row => `<tr class="${row.threshold === state.config.threshold ? 'selected-threshold' : ''}"><td>${row.threshold.toFixed(3)}${row.threshold === state.config.threshold ? ' · 当前' : ''}</td><td>${percent(row.auto_coverage)} (${row.auto_count}/${row.total})</td><td>${percent(row.auto_accuracy)} (${row.auto_correct}/${row.auto_labeled_count})</td><td>${percent(row.review_ratio)}</td></tr>`).join('')}</tbody></table></div><p class="algorithm-help">自动处理正确率的分母是有真值标签且被自动处理的样例。未知产品被自动送入已知类别料箱时计为错误。上传单件没有真值，不加入此指标。</p>` : empty('先保存分拣规则，再运行验证批次，查看覆盖率与错误之间的关系。')}
    <div class="toolbar"><button class="button primary" data-action="lock" ${disabled(running() || rulesDirty || !batch || !state.progress.steps[1] || !!state.locked_config)}>${state.locked_config ? '当前规则已锁定' : '锁定当前阈值与料箱映射'}</button><button class="button" data-goto="1">调整阈值</button></div>
    ${state.locked_config ? `<div class="model-spec">规则版本 ${state.locked_config.id.slice(0, 8)} · 阈值 ${state.locked_config.config.threshold} · 校准时间 ${dateText(state.locked_config.time)}</div>` : ''}`;
}

function productTable(rows, feedback = false) {
  if (!rows.length) return empty('当前尚无产品记录。');
  return `<div class="table-wrap"><table class="data-table sorting-table"><thead><tr><th>产品与输入</th><th>识别结果</th><th>决策与去向</th><th>${feedback ? '执行 / 复核' : '证据'}</th></tr></thead><tbody>${rows.map(row => {
    const execution = row.execution;
    const label = state.classes[row.label] || row.label;
    const choices = reviewChoices[row.id] ?? execution.reviewed_label ?? '';
    let action = `<button class="text-button" data-record="${row.id}">查看记录</button>`;
    if (feedback && row.decision === 'auto') action = `<span class="badge ${execution.status === 'simulated' ? 'success' : 'neutral'}">${execution.status === 'simulated' ? '软件已分拣' : '待软件执行'}</span><button class="text-button" data-simulate="${row.id}" ${disabled(running())}>${execution.status === 'simulated' ? '重复触发验证' : '软件分拣'}</button>`;
    if (feedback && row.decision === 'review') action = `<select aria-label="${esc(row.product_id)}复核类别" data-review-choice="${row.id}" ${disabled(running())}><option value="">选择复核结论</option>${[...Object.entries(state.classes), ['unknown', '未知 / 拒收']].map(([key, value]) => `<option value="${key}" ${choices === key ? 'selected' : ''}>${value}</option>`).join('')}</select><button class="text-button" data-review="${row.id}" ${disabled(running())}>${execution.status === 'reviewed' ? '更正复核' : '保存人工复核'}</button>${execution.status === 'reviewed' ? `<small class="sort-small">已记录：${esc(execution.actual_bin)}</small>` : ''}`;
    const shortId = row.product_id.startsWith('TEST-') ? `TEST-${row.job_id.slice(0, 8)}-${String(row.index).padStart(3, '0')}` : row.product_id;
    return `<tr><td><div class="product-cell"><img src="${API}assets/${row.job_id}/${row.image}" alt="${esc(shortId)}产品图像"><div><strong title="${esc(row.product_id)}">${esc(shortId)}</strong><small>${row.actual ? `教学标签：${state.classes[row.actual] || '未知'}` : '上传文件 · 真值待人工核对'}</small></div></div></td><td>${label}<small class="sort-small">最高得分 ${percent(row.score)}</small></td><td><span class="badge ${row.decision === 'auto' ? 'blue' : 'warning'}">${row.decision === 'auto' ? '自动处理' : '需要复核'}</span><small class="sort-small">${esc(row.target_bin)}</small>${row.reasons.length ? `<small class="sort-small">${row.reasons.map(esc).join('；')}</small>` : ''}</td><td>${action}</td></tr>`;
  }).join('')}</tbody></table></div>`;
}

function singleRows() {
  return state.records.filter(row => state.locked_config && row.config_id === state.locked_config.id && row.source === 'uploaded_image').slice().reverse();
}

function sorting() {
  const batch = current('test');
  return `<div class="content-heading"><h3>识别产品并生成可追溯决策</h3><button class="button primary" data-batch="test" ${disabled(running() || rulesDirty || !state.locked_config)}>运行独立测试批次</button></div>
    ${hint('独立测试使用另一组教学样本。每个产品有唯一编号、输入图像、预测得分、规则版本与预期料箱。此步骤生成分拣决策，软件执行和人工复核在下一步完成。')}
    ${batch ? `<div class="sort-metrics">${metric('测试产品', state.metrics.total, '件')}${metric('自动覆盖率', percent(state.metrics.auto_coverage))}${metric('自动处理正确率', percent(state.metrics.auto_accuracy))}${metric('复核比例', percent(state.metrics.review_ratio))}</div><p class="image-caption">测试批次 ${batch.id.slice(0, 8)} · 规则 ${batch.config_id.slice(0, 8)} · CPU · 正确数/自动有标签样本数 ${state.metrics.auto_correct}/${state.metrics.auto_labeled_count}</p>${productTable(state.current_records)}` : empty('完成阈值校准并锁定规则后，运行独立测试批次。')}
    <h4 class="sort-section-title">上传单件产品</h4><p class="algorithm-help">使用不超过1MB、400万像素的PNG/JPEG。产品编号应唯一，同一编号与相同图片、规则重复提交会复用原结果；图片或规则不同则提示编号冲突。</p><div class="algorithm-toolbar"><label>产品编号<input type="text" aria-label="产品编号" id="product-id" value="${esc(productId)}" maxlength="40" placeholder="例如 ITEM-001" ${disabled(running())}></label><button class="button" data-action="upload-product" ${disabled(running() || rulesDirty || !state.locked_config)}>${icon('folder')}选择图片并识别</button></div>${productTable(singleRows())}`;
}

function feedback() {
  const rows = [...state.current_records, ...singleRows()];
  const event = state.simulation_events.at(-1);
  const count = bin => rows.filter(row => row.execution.actual_bin === bin && row.execution.status !== 'pending').length;
  return `<div class="content-heading"><h3>完成软件分拣与人工复核</h3><span class="badge neutral">软件运行模式</span></div>
    <p class="algorithm-help">自动处理产品在虚拟料箱中记录一次软件执行；待复核产品由学生核对图像并选择类别或“未知/拒收”。页面没有连接机械执行机构，记录不代表实物到位反馈。</p>
    <div class="sort-bin-grid">${Object.entries(state.config.mapping).map(([key, bin]) => `<div class="sort-bin"><span>${state.classes[key]} · ${esc(bin)}</span><strong>${count(bin)} <small>件软件记录</small></strong></div>`).join('')}<div class="sort-bin review-bin"><span>待人工复核</span><strong>${rows.filter(row => row.decision === 'review' && row.execution.status !== 'reviewed').length} <small>件</small></strong></div></div>
    <div class="toolbar"><button class="button primary" data-action="simulate-all" ${disabled(running() || !state.current_records.some(row => row.decision === 'auto'))}>执行当前测试批次的软件分拣</button><a class="button" href="${API}records.csv">${icon('download')}导出分拣 CSV</a></div>
    ${event ? `<p class="image-caption">最近一次软件触发：新增动作 ${event.new_actions} 次，跳过已执行产品 ${event.skipped_duplicates} 件。重复触发不会重复增加料箱记录。</p>` : ''}
    <div class="model-spec">当前测试批次软件完成 ${state.metrics.completed_count}/${state.metrics.total} 件 · 完成率 ${percent(state.metrics.software_completion)}。完成包括软件自动分拣与人工复核记录，不包含实物执行统计。</div>${productTable(rows, true)}`;
}

function report() {
  const labels = {name: '姓名 *', student_id: '学号 *', group: '小组'};
  return `<div class="content-heading"><h3>整理产品智能分拣报告</h3><span id="draft-label" class="muted">草稿已保存</span></div><div class="student-grid">${Object.entries(labels).map(([key, label]) => `<label for="profile-${key}">${label}<input id="profile-${key}" data-section="profile" data-field="${key}" value="${esc(draft.profile[key])}" maxlength="10000" ${key !== 'group' ? 'required' : ''}></label>`).join('')}</div><div class="model-spec">规则 ${state.locked_config?.id.slice(0, 8) || '待锁定'} · 测试产品 ${state.metrics.total} 件<br>自动覆盖率 ${percent(state.metrics.auto_coverage)} · 自动处理正确率 ${percent(state.metrics.auto_accuracy)} · 复核比例 ${percent(state.metrics.review_ratio)}<br>软件完成 ${state.metrics.completed_count}/${state.metrics.total} 件，实物分拣待连接验证。</div><div class="algorithm-notes">${Object.entries(NOTES).map(([key, [title, placeholder]]) => `<label for="note-${key}">${title} *<textarea id="note-${key}" data-section="notes" data-field="${key}" placeholder="${placeholder}" maxlength="10000" required>${esc(draft.notes[key])}</textarea></label>`).join('')}</div>${hint('报告保留模型、阈值比较、规则快照、产品证据、复核更正和重复触发记录。提交后保存独立版本，修改当前记录不会改写原报告。')}<div class="toolbar"><button class="button" data-action="save">${icon('save')}保存草稿</button><button class="button primary" id="submit-report" data-action="submit" disabled>提交实验报告</button></div>`;
}

function history() {
  if (!state.jobs.length) return '';
  return `<details class="job-history"><summary>运行记录（${state.jobs.length} 次）</summary><div class="table-wrap"><table class="data-table"><thead><tr><th>操作</th><th>时间</th><th>状态</th><th>日志</th></tr></thead><tbody>${state.jobs.slice().reverse().map(job => `<tr><td>${ACTIONS[job.action]}<small class="muted"> · ${job.id.slice(0, 8)}</small></td><td>${dateText(job.started_at)}</td><td>${{running: '运行中', completed: '已完成', failed: '失败'}[job.status]}</td><td><button class="text-button" data-log="${job.id}">详情</button></td></tr>`).join('')}</tbody></table></div></details>`;
}

function renderWork() {
  const content = {overview, rules, calibration: calibrating, sorting, feedback, report};
  $('#work-content').innerHTML = (rulesDirty ? '<div class="rule-warning">规则有未保存修改，请先到分拣规则保存，再校准和运行新的分拣。</div>' : '') + jobBanner() + content[tab]() + history();
  document.querySelectorAll('[data-tab]').forEach(button => {
    button.disabled = false;
    button.classList.toggle('active', button.dataset.tab === tab);
    button.setAttribute('aria-selected', String(button.dataset.tab === tab));
    button.tabIndex = button.dataset.tab === tab ? 0 : -1;
  });
  updateSummary();
}

function renderRecords() {
  $('#records-content').innerHTML = state.submissions.length ? state.submissions.slice().reverse().map((item, index) => `<div class="record-card"><div><strong>任务 5 · 产品智能分拣报告 ${state.submissions.length - index}</strong><p>${dateText(item.time)} · 版本 ${item.revision} · 本地提交快照</p></div><a class="button" href="${API}submissions/${item.id}">${icon('download')}下载报告</a></div>`).join('') : empty('尚未提交报告。完成实训并填写报告后，本页显示保存的提交版本。');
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
  const params = {};
  sending = true;
  renderWork();
  try {
    state = await post(API + action, {...params, ...extra});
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
      if (tab !== 'report') renderWork();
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

document.addEventListener('click', async event => {
  const button = event.target.closest('button');
  if (!button || button.disabled || !state) return;
  try {
    if (button.dataset.step !== undefined) return await switchStep(Number(button.dataset.step));
    if (button.id === 'previous-step') return await switchStep(state.active_step - 1);
    if (button.id === 'next-step') return await switchStep(state.active_step + 1);
    if (button.dataset.tab) {
      return await switchStep(STEPS.findIndex(step => step.tab === button.dataset.tab));
    }
    if (button.dataset.view) {
      await saveDraft();
      view = button.dataset.view;
      render();
    }
    if (button.dataset.goto) return await switchStep(Number(button.dataset.goto));
    if (button.dataset.model) return await run('prepare', {source: button.dataset.model});
    if (button.dataset.batch) return await run('batch', {role: button.dataset.batch});
    if (button.dataset.simulate) {
      state = await post(API + 'simulate', {record_id: button.dataset.simulate});
      render();
    }
    if (button.dataset.review) {
      const label = reviewChoices[button.dataset.review];
      if (!label) throw new Error('请先选择复核类别或未知拒收。');
      state = await post(API + 'review', {record_id: button.dataset.review, label});
      render();
    }
    if (button.dataset.record) {
      const row = state.records.find(item => item.id === button.dataset.record);
      $('#dialog-title').textContent = row.product_id;
      $('#dialog-meta').textContent = '完整识别、规则与执行证据';
      $('#dialog-output').textContent = JSON.stringify(row, null, 2);
      $('#check-dialog').showModal();
    }
    if (button.dataset.log) {
      const job = state.jobs.find(item => item.id === button.dataset.log);
      $('#dialog-title').textContent = ACTIONS[job.action] + ' · ' + job.id.slice(0, 8);
      $('#dialog-meta').textContent = dateText(job.started_at) + ' · ' + job.status;
      $('#dialog-output').textContent = [job.error, JSON.stringify(job.params, null, 2), job.result ? JSON.stringify(job.result, null, 2) : '', job.log || '暂无日志'].filter(Boolean).join('\n\n');
      $('#check-dialog').showModal();
    }
    if (button.id === 'close-dialog') $('#check-dialog').close();
    if (button.dataset.action === 'begin') {
      state = await post(API + 'state', {intro_confirmed: true});
      render();
    }
    if (button.dataset.action === 'continue') await switchStep(1);
    if (button.dataset.action === 'save-rules') {
      state = await post(API + 'config', {config: ruleDraft});
      ruleDraft = structuredClone(state.config);
      rulesDirty = false;
      render();
      toast('分拣规则已保存，请用验证批次校准后锁定。');
    }
    if (button.dataset.action === 'lock') {
      state = await post(API + 'lock', {});
      render();
    }
    if (button.dataset.action === 'simulate-all') {
      state = await post(API + 'simulate', {});
      render();
    }
    if (button.dataset.action === 'upload-product') {
      $('#product-file').value = '';
      $('#product-file').click();
    }
    if (button.dataset.action === 'save') {
      await saveDraft();
      toast('实验草稿已保存。');
    }
    if (button.dataset.action === 'submit') {
      await saveDraft();
      state = await post(API + 'submit', {});
      render();
      toast('任务5报告已提交，可在实验记录中下载。');
    }
  } catch (error) {
    toast(error.message, true);
  }
});

document.addEventListener('input', event => {
  const element = event.target;
  if (element.id === 'product-id') productId = element.value;
  if (element.dataset.rule) {
    const key = element.dataset.rule;
    if (key in ruleDraft.mapping) ruleDraft.mapping[key] = element.value;
    else ruleDraft[key] = key === 'threshold' ? Number(element.value) : element.value;
    rulesDirty = JSON.stringify(ruleDraft) !== JSON.stringify(state.config);
    const marker = $('#rule-draft-label');
    if (marker) marker.textContent = rulesDirty ? '规则有未保存修改' : '规则草稿';
  }
  if (element.dataset.reviewChoice) reviewChoices[element.dataset.reviewChoice] = element.value;
  if (!element.dataset.section) return;
  draft[element.dataset.section][element.dataset.field] = element.value;
  draftVersion += 1;
  updateSummary();
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => saveDraft().catch(error => toast(error.message, true)), 700);
});

document.addEventListener('keydown', event => {
  if (!event.target.dataset.tab || !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
  event.preventDefault();
  const tabs = Array.from(document.querySelectorAll('[data-tab]'));
  const index = tabs.indexOf(event.target);
  const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : (index + (event.key === 'ArrowLeft' ? -1 : 1) + tabs.length) % tabs.length;
  tabs[next].click();
  tabs[next].focus();
});

document.addEventListener('change', event => {
  if (event.target.dataset.reviewChoice) reviewChoices[event.target.dataset.reviewChoice] = event.target.value;
});

$('#product-file').addEventListener('change', async event => {
  const file = event.target.files[0];
  if (!file) return;
  try {
    if (file.size > 1_000_000 || !['image/png','image/jpeg'].includes(file.type)) throw new Error('请选择1MB以内的PNG或JPEG。');
    const content = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error('图片读取失败。'));
      reader.readAsDataURL(file);
    });
    await run('single', {product_id: productId, file: content});
  } catch (error) {
    toast(error.message, true);
  }
});

$('#export-report').addEventListener('click', async event => {
  event.preventDefault();
  try {
    await saveDraft();
    if (rulesDirty) throw new Error('请先保存分拣规则，再导出当前报告。');
    window.location.href = API + 'export';
  } catch (error) {
    toast(error.message, true);
  }
});

window.addEventListener('beforeunload', event => {
  if (savedVersion !== draftVersion || rulesDirty) {
    event.preventDefault();
    event.returnValue = '';
  }
});

async function init() {
  paintIcons();
  state = await request(API + 'state');
  draft = {profile: {...state.profile}, notes: {...state.notes}};
  ruleDraft = structuredClone(state.config);
  tab = STEPS[state.active_step].tab;
  render();
}

init().catch(error => {
  $('#work-content').innerHTML = empty('智能分拣实训服务暂时无法连接，请确认 server.py 正在运行，然后刷新页面。');
  toast(error.message, true);
});
