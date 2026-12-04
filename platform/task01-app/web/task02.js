const {$, escapeHtml, icon, dateText, paintIcons, toast, request, post} = window.EdgeLab;

const STEPS = [
  {title: '任务认知', subtitle: '明确框架与计算目标', tab: 'overview',
    instruction: '认识 PaddlePaddle、PyTorch 与 TensorFlow 的用途。以 PaddlePaddle 为主完成张量运算和模型推理，并记录其他框架的环境状态。',
    criteria: '阅读任务目标，确认后开始框架环境检查。'},
  {title: '框架环境检查', subtitle: '核对解释器与框架版本', tab: 'environment',
    instruction: '检查三种框架的导入、版本、解释器和 GPU 可见情况。PaddlePaddle 主环境需要可用，其他框架的缺失与错误同样保留为检查记录。',
    criteria: '三种框架均有检查记录，PaddlePaddle 可以导入。'},
  {title: '张量运算实验', subtitle: '编辑并执行矩阵乘法', tab: 'code', case: 'tensor',
    instruction: '在 PaddlePaddle CPU 环境运行 2×2 矩阵乘法。核对输出形状、数据类型和数值，再尝试修改代码观察变化。最终结果张量使用变量名 result。',
    criteria: '当前 PaddlePaddle CPU 代码运行成功，结果为 [[7,10],[15,22]]。'},
  {title: 'CPU 与 GPU 验证', subtitle: '比较设备与计算结果', tab: 'compare',
    instruction: '使用同一份张量代码分别请求 CPU 与 GPU 执行，核对真实设备与结果。GPU 不可用时保留检测结果，并说明当前环境的验证范围。',
    criteria: '保留 CPU 成功记录和 GPU 检查记录，并填写设备对比说明。GPU 不可用会明确记入报告。'},
  {title: '线性模型推理', subtitle: '运行一个完整前向计算', tab: 'code', case: 'linear',
    instruction: '建立 y = 0.5 × x1 − x2 + 0.25 的线性层。设置权重与偏置，切换推理模式，核对两个样本的预测值。',
    criteria: '当前 PaddlePaddle CPU 线性模型代码运行成功，输出为 [[-1.25],[-2.25]]。'},
  {title: '实验报告与提交', subtitle: '整理环境与执行证据', tab: 'report',
    instruction: '汇总框架状态、源码、运行结果和设备对比。填写实验结论与问题处理记录，提交到本机服务，并保存可复查的报告版本。',
    criteria: '前五步完成，姓名、学号及四项实验记录齐全。'},
];

const FRAMEWORK_LABELS = {paddle: 'PaddlePaddle', torch: 'PyTorch', tensorflow: 'TensorFlow'};
const CASE_LABELS = {tensor: '张量矩阵乘法', linear: '线性模型推理'};
let state;
let draft;
let draftVersion = 0;
let savedVersion = 0;
let saveTimer;
let activeTab = 'overview';
let activeView = 'lab';
let busy = false;

function codeKey() {
  return state.selected_framework + '.' + state.selected_case;
}

function codeValue(framework = state.selected_framework, exercise = state.selected_case) {
  return draft.codes[framework + '.' + exercise] ?? state.templates[framework][exercise];
}

function latest(framework, exercise, device) {
  return state.runs.slice().reverse().find(item => item.framework === framework && item.case === exercise && item.requested_device === device);
}

function recordBadge(record) {
  if (!record) return '<span class="badge neutral">待检查</span>';
  if (record.kind === 'environment') {
    const labels = {available: ['success', '可用'], missing: ['warning', '未安装'], failed: ['warning', '需处理'], timeout: ['warning', '超时']};
    const [kind, text] = labels[record.status] || ['warning', '需确认'];
    return `<span class="badge ${kind}">${text}</span>`;
  }
  if (record.verified) return '<span class="badge success">结果一致</span>';
  if (record.error_code === 'gpu_unavailable') return '<span class="badge neutral">GPU 不可用</span>';
  return `<span class="badge warning">${record.status === 'executed' ? '结果需核对' : '运行失败'}</span>`;
}

function setSaveLabel(text, error = false) {
  const element = $('#draft-label');
  if (element) {
    element.textContent = text;
    element.classList.toggle('error', error);
  }
}

async function saveDraft() {
  clearTimeout(saveTimer);
  if (draftVersion === savedVersion) return;
  const version = draftVersion;
  const payload = {profile: {...draft.profile}, notes: {...draft.notes}, codes: {...draft.codes}};
  try {
    state = await post('/api/task02/state', payload);
    savedVersion = version;
    updateSummary();
    setSaveLabel(savedVersion === draftVersion ? '草稿已保存' : '正在保存');
  } catch (error) {
    setSaveLabel('保存失败，请点击保存草稿重试', true);
    throw error;
  }
}

function updateSummary() {
  const completed = state.progress.steps.filter(Boolean).length;
  $('#stat-progress').innerHTML = `${completed} <small>/ 6 步</small>`;
  $('#mini-progress').style.width = `${completed / 6 * 100}%`;
  $('#stat-checks').innerHTML = `${state.progress.checked_frameworks} <small>/ 3 个</small>`;
  $('#stat-commands').innerHTML = `${state.runs.length} <small>次</small>`;
  $('#stat-save').textContent = state.progress.submitted ? '已提交' : state.revision ? '草稿已保存' : '待开始';
  $('#save-time').textContent = state.revision ? dateText(state.updated_at) : '开始实训后自动保存';
  $('#steps-count').textContent = `${completed} / 6`;
  $('#record-count').textContent = state.submissions.length;
  $('#host-label').textContent = '本机框架实验';
  $('#sidebar-host').textContent = state.probes.paddle?.version ? `PaddlePaddle ${state.probes.paddle.version}` : '选择环境后检查';
  $('#task-status').textContent = state.progress.submitted ? '已提交' : state.submissions.length ? '已修改 · 待提交' : '未提交';
  $('#task-status').className = `badge ${state.progress.submitted ? 'success' : 'neutral'}`;
  document.querySelectorAll('.step-item').forEach((button, index) => {
    button.classList.toggle('done', state.progress.steps[index]);
    button.querySelector('.step-number').innerHTML = state.progress.steps[index] ? icon('check') : String(index + 1).padStart(2, '0');
    button.querySelector('.step-text small').textContent = state.progress.steps[index] ? '已完成' : STEPS[index].subtitle;
  });
  $('#step-state').textContent = state.progress.steps[state.active_step] ? '已完成' : '进行中';
  $('#step-state').className = `badge ${state.progress.steps[state.active_step] ? 'success' : 'blue'}`;
  const submit = $('#submit-report');
  if (submit) {
    submit.disabled = busy || !state.progress.ready_to_submit || state.progress.submitted;
    submit.textContent = state.progress.submitted ? '已提交' : '提交实验报告';
  }
}

function renderSteps() {
  $('#step-list').innerHTML = STEPS.map((step, index) => `<button class="step-item ${index === state.active_step ? 'selected' : ''}" data-step="${index}" ${index === state.active_step ? 'aria-current="step"' : ''}><span class="step-number">${String(index + 1).padStart(2, '0')}</span><span class="step-text"><strong>${step.title}</strong><small>${step.subtitle}</small></span></button>`).join('');
  const current = STEPS[state.active_step];
  $('#instruction-number').textContent = String(state.active_step + 1).padStart(2, '0');
  $('#instruction-title').textContent = current.title;
  $('#instruction-text').textContent = current.instruction;
  $('#step-criteria').textContent = current.criteria;
  $('#step-position').textContent = `第 ${state.active_step + 1} 步，共 6 步`;
  $('#previous-step').disabled = state.active_step === 0;
  $('#next-step').hidden = state.active_step === 5;
  $('#next-step').disabled = false;
}

function frameworkSelect() {
  return `<label class="inline-select-label">计算框架<select data-setting="selected_framework" aria-label="计算框架" ${busy ? 'disabled' : ''}>${Object.entries(FRAMEWORK_LABELS).map(([key, name]) => `<option value="${key}" ${state.selected_framework === key ? 'selected' : ''}>${name}</option>`).join('')}</select></label>`;
}

function overview() {
  return `<div class="content-heading"><h3>把同一段计算交给不同框架</h3><span class="badge blue">PaddlePaddle 主环境</span></div>
    <p class="intro-lead">从一次矩阵乘法开始，核对框架、解释器与计算设备，再运行一个具有确定权重的线性模型。</p>
    <ul class="goals"><li>${icon('check')}<span>检查三种框架的实际版本与运行环境，保留缺失或失败原因。</span></li><li>${icon('check')}<span>编辑 Python 代码，核对张量形状、数值和真实设备。</span></li><li>${icon('check')}<span>完成 CPU / GPU 检查和模型前向推理，保存源码与运行证据。</span></li></ul>
    <div class="course-facts"><div><span>矩阵乘法参考值</span><strong>[[7, 10], [15, 22]]</strong></div><div><span>线性推理参考值</span><strong>[[-1.25], [-2.25]]</strong></div></div>
    <button class="button primary" data-action="begin">${icon('terminal')}${state.intro_confirmed ? '继续环境检查' : '确认目标，开始实训'}</button>`;
}

function environment() {
  return `<div class="hint">${icon('info')}<div>每种框架使用服务端配置的 Python 解释器。点击检查后显示实际导入结果，配置路径可在 frameworks.json 中调整。</div></div>
    <div class="content-heading"><h3>框架与解释器</h3><div class="toolbar"><button class="button" data-action="import" ${busy ? 'disabled' : ''}>导入框架报告</button><button class="button primary ${busy ? 'loading' : ''}" data-action="probe-all" ${busy ? 'disabled' : ''}>${busy ? '正在检查' : '检查全部框架'}</button></div></div>
    <div class="table-wrap"><table class="data-table"><thead><tr><th>框架</th><th>版本</th><th>GPU</th><th>状态</th><th>操作</th></tr></thead><tbody>${Object.entries(FRAMEWORK_LABELS).map(([key, label]) => {
      const record = state.probes[key];
      return `<tr><td><strong>${label}</strong></td><td>${escapeHtml(record?.version || '—')}</td><td>${record?.status === 'available' ? (record.gpu_count ? record.gpu_count + ' 个' : '未发现') : '—'}</td><td>${recordBadge(record)}</td><td><button class="text-button" data-probe="${key}" ${busy ? 'disabled' : ''}>检查</button> <button class="text-button" data-probe-detail="${key}" ${record ? '' : 'disabled'}>详情</button></td></tr>`;
    }).join('')}</tbody></table></div>
    <div class="environment-paths">${Object.entries(state.environments).map(([key, item]) => `<div><span>${item.label}</span><code>${escapeHtml(item.python)}</code>${item.error ? `<span class="error-text">${escapeHtml(item.error)}</span>` : ''}</div>`).join('')}</div>
    <p class="muted">框架导入成功后，继续运行张量实验，核对实际算子执行。</p>`;
}

function matrix(value) {
  if (!value) return '<span class="muted">暂无数值结果</span>';
  return `<table class="matrix-table" aria-label="输出数值"><tbody>${value.map(row => `<tr>${row.map(number => `<td>${escapeHtml(number)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
}

function executionResult(record) {
  if (!record) return `<div class="empty-state compact"><h3>${busy ? '正在执行代码' : '等待执行代码'}</h3><p>${busy ? '正在导入所选框架并执行示例，结果将在完成后显示。' : '选择框架与计算设备，点击“运行代码”查看实际输出。'}</p></div>`;
  const changed = record.code !== codeValue(record.framework, record.case);
  return `<div class="result-heading"><h3>运行结果</h3>${recordBadge(record)}<span id="source-stale" class="badge warning" ${changed ? '' : 'hidden'}>源码已有修改</span><button class="text-button" data-run-detail="${record.id}">查看日志与源码</button></div>
    ${record.result ? `<div class="result-grid"><div>${matrix(record.result)}</div><dl><div><dt>真实设备</dt><dd>${escapeHtml(record.actual_device)}</dd></div><div><dt>张量形状</dt><dd>[${escapeHtml(record.shape.join(', '))}]</dd></div><div><dt>数据类型</dt><dd>${escapeHtml(record.dtype)}</dd></div><div><dt>示例执行</dt><dd>${record.elapsed_ms} ms</dd></div></dl></div>` : `<p class="error-text">${escapeHtml(record.error || '请查看运行日志。')}</p>`}
    <div class="provenance"><span>${FRAMEWORK_LABELS[record.framework]} ${escapeHtml(record.version || '')}</span><span>来源 ${record.source === 'local' ? '本机执行' : '手动导入'}</span><span>${escapeHtml(dateText(record.collected_at))}</span></div>`;
}

function codeExperiment() {
  const record = latest(state.selected_framework, state.selected_case, state.selected_device);
  return `<div class="experiment-toolbar">${frameworkSelect()}<label class="inline-select-label">实验类型<select data-setting="selected_case" aria-label="实验类型">${Object.entries(CASE_LABELS).map(([key, name]) => `<option value="${key}" ${state.selected_case === key ? 'selected' : ''}>${name}</option>`).join('')}</select></label><label class="inline-select-label">计算设备<select data-setting="selected_device" aria-label="计算设备"><option value="cpu" ${state.selected_device === 'cpu' ? 'selected' : ''}>CPU</option><option value="gpu" ${state.selected_device === 'gpu' ? 'selected' : ''}>GPU</option></select></label></div>
    <div class="code-caption"><span>Python 代码 · 输出张量命名为 result</span><button class="text-button" data-action="sample" ${busy ? 'disabled' : ''}>载入示例</button><button class="text-button" data-action="download-code">下载代码</button></div>
    <textarea class="code-editor" id="code-editor" aria-label="Python 实验代码" spellcheck="false" maxlength="20000" ${busy ? 'readonly' : ''}>${escapeHtml(codeValue())}</textarea>
    <div class="code-actions"><span class="muted">参考输出 ${escapeHtml(JSON.stringify(state.expected[state.selected_case]))}</span><button class="button primary ${busy ? 'loading' : ''}" data-action="execute" ${busy ? 'disabled' : ''}>${icon('terminal')}${busy ? '正在运行' : '运行代码'}</button></div>
    <div class="hint subtle">${icon('info')}<div>代码在所选服务端 Python 环境实际执行，单次运行最长 60 秒。执行耗时包含示例初始化与结果读取。</div></div>
    ${executionResult(record)}`;
}

function compare() {
  const cpu = latest(state.selected_framework, 'tensor', 'cpu');
  const gpu = latest(state.selected_framework, 'tensor', 'gpu');
  return `<div class="content-heading"><h3>同一份矩阵乘法代码</h3><div class="toolbar">${frameworkSelect()}<button class="button primary ${busy ? 'loading' : ''}" data-action="compare" ${busy ? 'disabled' : ''}>${busy ? '正在验证' : '运行 CPU / GPU 验证'}</button></div></div>
    <div class="table-wrap"><table class="data-table"><thead><tr><th>请求设备</th><th>真实设备</th><th>输出 / 状态</th><th>执行耗时</th></tr></thead><tbody>${[['CPU', cpu], ['GPU', gpu]].map(([label, item]) => `<tr><td>${label}</td><td>${escapeHtml(item?.actual_device || '—')}</td><td>${recordBadge(item)}${item?.result ? `<div class="mono">${escapeHtml(JSON.stringify(item.result))}</div>` : ''}${item?.error ? `<div class="muted">${escapeHtml(item.error)}</div>` : ''}</td><td>${item?.result ? item.elapsed_ms + ' ms' : '—'}</td></tr>`).join('')}</tbody></table></div>
    <p class="muted">本实验使用小矩阵核对设备和数值。GPU 不可用时会保存检查结果，报告将标记为 CPU 验证范围。</p>
    <div class="section-separator"></div><div class="form-field"><label for="device-analysis">CPU 与 GPU 对比说明<span class="required">*</span></label><textarea id="device-analysis" data-section="notes" data-field="device_analysis" maxlength="10000" placeholder="结合真实设备、计算结果和 GPU 可用情况，说明本次验证范围。">${escapeHtml(draft.notes.device_analysis)}</textarea></div>`;
}

function report() {
  const labels = {environment: '框架环境比较', device_analysis: 'CPU 与 GPU 对比说明', conclusion: '实验结论', troubleshooting: '问题与处理记录'};
  const scopeLabel = {cpu_gpu: 'CPU 与 GPU 已验证', cpu_only: '当前为 CPU 验证范围', pending: '等待计算验证'};
  return `<div class="content-heading"><h3>实验报告</h3><span class="badge ${state.progress.verification_scope === 'cpu_gpu' ? 'success' : 'neutral'}">${scopeLabel[state.progress.verification_scope]}</span></div>
    <div class="report-checks">${STEPS.slice(0, 5).map((step, index) => `<span class="${state.progress.steps[index] ? 'passed' : ''}">${state.progress.steps[index] ? '✓ ' : ''}${step.title}</span>`).join('')}</div>
    <div class="form-row">${[['name', '姓名', true], ['student_id', '学号', true], ['group', '班级 / 组别', false]].map(([key, label, required]) => `<div class="form-field"><label for="profile-${key}">${label}${required ? '<span class="required">*</span>' : ''}</label><input type="text" id="profile-${key}" data-section="profile" data-field="${key}" value="${escapeHtml(draft.profile[key])}" maxlength="200" placeholder="请输入${label}"></div>`).join('')}</div>
    ${Object.entries(labels).map(([key, label]) => `<div class="form-field"><label for="note-${key}">${label}<span class="required">*</span></label><textarea id="note-${key}" data-section="notes" data-field="${key}" maxlength="10000" placeholder="根据本次检查与运行结果填写。">${escapeHtml(draft.notes[key])}</textarea></div>`).join('')}
    <div class="report-actions"><span class="saved-label" id="draft-label">${draftVersion === savedVersion ? '草稿已保存' : '正在保存'}</span><div class="toolbar"><button class="button" data-action="save">保存草稿</button><button class="button primary" id="submit-report" data-action="submit" ${state.progress.ready_to_submit && !state.progress.submitted && !busy ? '' : 'disabled'}>${state.progress.submitted ? '已提交' : '提交实验报告'}</button></div></div>`;
}

function renderWork() {
  document.querySelectorAll('[data-tab]').forEach(button => {
    const selected = button.dataset.tab === activeTab;
    button.classList.toggle('active', selected);
    button.setAttribute('aria-selected', String(selected));
    button.tabIndex = selected ? 0 : -1;
    button.disabled = false;
  });
  const renderers = {overview, environment, code: codeExperiment, compare, report};
  $('#work-content').innerHTML = renderers[activeTab]();
  $('#work-content').querySelectorAll('select').forEach(element => { element.disabled = busy; });
}

function renderRecords() {
  const submissions = state.submissions.slice().reverse();
  $('#records-content').innerHTML = `<div class="records-body"><div class="content-heading"><h3>已提交报告</h3><span class="muted">${submissions.length} 个版本</span></div><div class="table-wrap"><table class="data-table"><thead><tr><th>版本</th><th>提交时间</th><th>操作</th></tr></thead><tbody>${submissions.map((item, index) => `<tr><td>第 ${submissions.length - index} 次提交</td><td>${escapeHtml(dateText(item.time))}</td><td><a class="text-button" href="/api/task02/submissions/${encodeURIComponent(item.id)}">下载报告</a></td></tr>`).join('') || '<tr><td colspan="3">尚无提交记录</td></tr>'}</tbody></table></div>
    <div class="section-separator"></div><div class="content-heading"><h3>代码运行记录</h3><span class="muted">保留最近 40 次</span></div><div class="table-wrap"><table class="data-table"><thead><tr><th>运行时间</th><th>框架与实验</th><th>请求设备</th><th>结果</th><th>操作</th></tr></thead><tbody>${state.runs.slice().reverse().map(item => `<tr><td>${escapeHtml(dateText(item.collected_at))}</td><td>${FRAMEWORK_LABELS[item.framework]}<br>${CASE_LABELS[item.case]}</td><td>${item.requested_device.toUpperCase()}</td><td>${recordBadge(item)}</td><td><button class="text-button" data-run-detail="${item.id}">日志与源码</button></td></tr>`).join('') || '<tr><td colspan="5">尚无代码运行记录</td></tr>'}</tbody></table></div></div>`;
}

function render() {
  renderSteps();
  renderWork();
  updateSummary();
  $('#lab-view').hidden = activeView !== 'lab';
  $('#records-view').hidden = activeView !== 'records';
  document.querySelectorAll('[data-view]').forEach(button => {
    button.disabled = false;
    button.classList.toggle('selected', button.dataset.view === activeView);
  });
  if (activeView === 'records') renderRecords();
}

async function switchStep(index) {
  await saveDraft();
  const step = Math.max(0, Math.min(5, index));
  const payload = {active_step: step};
  if (STEPS[step].case) {
    payload.selected_case = STEPS[step].case;
    payload.selected_device = 'cpu';
  }
  state = await post('/api/task02/state', payload);
  activeTab = STEPS[step].tab;
  activeView = 'lab';
  render();
}

function detail(record) {
  if (!record) return;
  $('#dialog-title').textContent = `${FRAMEWORK_LABELS[record.framework]} ${record.kind === 'environment' ? '环境检查' : CASE_LABELS[record.case]}`;
  $('#dialog-meta').textContent = `${record.executable || ''}\n${dateText(record.collected_at)}　${record.source === 'local' ? '本机执行' : '手动导入'}`;
  $('#dialog-output').textContent = [record.error, record.log, record.code ? '\n运行源码\n' + record.code : '', '\n结构化结果\n' + JSON.stringify({...record, code: undefined, log: undefined}, null, 2)].filter(Boolean).join('\n');
  $('#check-dialog').showModal();
}

async function runExperiment(exercise = state.selected_case, device = state.selected_device) {
  state = await post('/api/task02/execute', {framework: state.selected_framework, case: exercise,
    device, code: codeValue(state.selected_framework, exercise)});
}

async function busyAction(action) {
  await saveDraft();
  busy = true;
  renderWork();
  try {
    await action();
  } finally {
    busy = false;
    render();
  }
}

document.addEventListener('click', async event => {
  const button = event.target.closest('button');
  if (!button || button.disabled || !state) return;
  try {
    if (button.dataset.step !== undefined) return await switchStep(Number(button.dataset.step));
    if (button.dataset.tab) {
      await saveDraft();
      activeTab = button.dataset.tab;
      renderWork();
    }
    if (button.dataset.view) {
      await saveDraft();
      activeView = button.dataset.view;
      render();
    }
    if (button.id === 'previous-step') await switchStep(state.active_step - 1);
    if (button.id === 'next-step') await switchStep(state.active_step + 1);
    if (button.id === 'close-dialog') $('#check-dialog').close();
    if (button.dataset.probe) await busyAction(async () => {
      state = await post('/api/task02/probe', {framework: button.dataset.probe});
    });
    if (button.dataset.probeDetail) detail(state.probes[button.dataset.probeDetail]);
    if (button.dataset.runDetail) detail(state.runs.find(item => item.id === button.dataset.runDetail));
    switch (button.dataset.action) {
      case 'begin':
        state = await post('/api/task02/state', {intro_confirmed: true});
        await switchStep(1);
        break;
      case 'probe-all':
        await busyAction(async () => {
          for (const framework of Object.keys(FRAMEWORK_LABELS)) {
            state = await post('/api/task02/probe', {framework});
            updateSummary();
            renderWork();
          }
        });
        break;
      case 'execute':
        await busyAction(() => runExperiment());
        break;
      case 'compare':
        await busyAction(async () => {
          await runExperiment('tensor', 'cpu');
          renderWork();
          await runExperiment('tensor', 'gpu');
        });
        break;
      case 'sample':
        draft.codes[codeKey()] = state.templates[state.selected_framework][state.selected_case];
        draftVersion += 1;
        await saveDraft();
        renderWork();
        break;
      case 'download-code': {
        const url = URL.createObjectURL(new Blob([codeValue()], {type: 'text/x-python;charset=utf-8'}));
        const link = document.createElement('a');
        link.href = url;
        link.download = `${state.selected_framework}_${state.selected_case}.py`;
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        break;
      }
      case 'import':
        $('#framework-file').value = '';
        $('#framework-file').click();
        break;
      case 'save':
        await saveDraft();
        toast('实验草稿已保存。');
        break;
      case 'submit':
        await saveDraft();
        state = await post('/api/task02/submit', {});
        render();
        toast('任务2报告已提交，可在实验记录中下载。');
        break;
    }
  } catch (error) {
    toast(error.message, true);
    updateSummary();
  }
});

document.addEventListener('input', event => {
  const element = event.target;
  if (element.id === 'code-editor') {
    draft.codes[codeKey()] = element.value;
    const record = latest(state.selected_framework, state.selected_case, state.selected_device);
    const marker = $('#source-stale');
    if (marker && record) marker.hidden = record.code === element.value;
  }
  else if (element.dataset.section) draft[element.dataset.section][element.dataset.field] = element.value;
  else return;
  draftVersion += 1;
  setSaveLabel('正在保存');
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => saveDraft().catch(error => toast(error.message, true)), 700);
});

document.addEventListener('change', async event => {
  const setting = event.target.dataset.setting;
  if (!setting) return;
  try {
    await saveDraft();
    state = await post('/api/task02/state', {[setting]: event.target.value});
    renderWork();
  } catch (error) {
    toast(error.message, true);
  }
});

document.addEventListener('keydown', event => {
  if (event.target.dataset.tab && ['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) {
    event.preventDefault();
    const tabs = Array.from(document.querySelectorAll('[data-tab]'));
    const current = tabs.indexOf(event.target);
    let target = current;
    if (event.key === 'ArrowLeft') target = (current + tabs.length - 1) % tabs.length;
    if (event.key === 'ArrowRight') target = (current + 1) % tabs.length;
    if (event.key === 'Home') target = 0;
    if (event.key === 'End') target = tabs.length - 1;
    tabs[target].click();
    tabs[target].focus();
    return;
  }
  if (event.target.id === 'code-editor' && event.key === 'Tab') {
    event.preventDefault();
    const element = event.target;
    element.setRangeText('    ', element.selectionStart, element.selectionEnd, 'end');
    element.dispatchEvent(new Event('input', {bubbles: true}));
  }
  if (event.target.id === 'code-editor' && event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    if (!busy) busyAction(() => runExperiment()).catch(error => toast(error.message, true));
  }
});

$('#framework-file').addEventListener('change', async event => {
  const file = event.target.files[0];
  if (!file) return;
  try {
    if (file.size > 1_900_000) throw new Error('报告超过 1.9 MB，请选择原始框架报告。');
    const value = JSON.parse(await file.text());
    await saveDraft();
    state = await post('/api/task02/import', {report: value});
    draft.codes = {...state.codes};
    render();
    toast('框架报告已导入，采集时间与来源已保留。');
  } catch (error) {
    toast(error instanceof SyntaxError ? 'JSON 文件无法解析。' : error.message, true);
  }
});

$('#export-report').addEventListener('click', async event => {
  event.preventDefault();
  try {
    await saveDraft();
    window.location.href = '/api/task02/export';
  } catch (error) {
    toast(error.message, true);
  }
});

window.addEventListener('beforeunload', event => {
  if (draftVersion !== savedVersion) {
    event.preventDefault();
    event.returnValue = '';
  }
});

async function init() {
  paintIcons();
  state = await request('/api/task02/state');
  draft = {profile: {...state.profile}, notes: {...state.notes}, codes: {...state.codes}};
  activeTab = STEPS[state.active_step].tab;
  render();
}

init().catch(error => {
  $('#work-content').innerHTML = '<div class="empty-state"><h3>框架实训服务暂时无法连接</h3><p>请确认 server.py 正在运行，然后刷新页面。</p></div>';
  toast(error.message, true);
});
