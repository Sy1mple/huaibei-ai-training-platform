const STEPS = [
  {title: '任务认知', subtitle: '明确目标与提交要求', tab: 'overview',
    instruction: '了解本次实训的操作流程。你将使用 Ubuntu 命令管理文件、检查系统与网络，并为开发板建立一份设备档案。',
    criteria: '阅读实训目标与成果要求，确认后进入操作练习。'},
  {title: '目录与文件操作', subtitle: '创建、复制与读取文件', tab: 'files',
    instruction: '在本组实训目录下创建 task01，写入 note.txt，再复制为 note_copy.txt。读取文件并核对内容，在 Ubuntu 环境中将原文件权限设为 640。',
    criteria: 'task01 目录和两份非空文件存在，文件内容一致。Ubuntu 环境中原文件权限为 640。'},
  {title: '系统环境检查', subtitle: '识别系统与计算资源', tab: 'diagnostics',
    instruction: '采集操作系统、CPU 架构、处理器、内存和存储信息。记录 Python 与 JetPack / L4T 版本，遇到缺失命令时查看原始输出。',
    criteria: '报告中操作系统、CPU 架构、处理器、内存和存储五项命令执行成功。'},
  {title: '网络状态检查', subtitle: '查看接口地址与路由', tab: 'diagnostics',
    instruction: '查看开发板的网络接口、IP 地址与路由。区分回环、以太网和无线接口，记录当前局域网通信使用的接口。',
    criteria: '网络接口与路由两项命令执行成功，保留原始输出。'},
  {title: 'USB 与外设识别', subtitle: '核对相机、音频与串口', tab: 'devices',
    instruction: '通过 USB 枚举与设备节点核对 RGB 相机、深度传感器、音频与串口。将实际发现的设备、节点和待验证情况填写到外设观察记录。',
    criteria: 'USB 枚举命令执行成功，并填写外设观察记录。实际采集能力将在后续任务验证。'},
  {title: '实验报告与提交', subtitle: '整理结果并保存报告', tab: 'report',
    instruction: '核对前五步的完成情况，填写姓名、学号、实验结论和问题处理记录。提交后可在实验记录中下载本次报告，后续修改会保留已有提交版本。',
    criteria: '前五步完成，必填字段齐全，报告成功保存到本机服务。'},
];

let state;
let draft;
let draftVersion = 0;
let savedVersion = 0;
let saveTimer;
let activeTab = 'overview';
let activeView = 'lab';
let commandHistoryIndex = 0;
let collecting = false;

const {$, escapeHtml, icon, dateText, paintIcons, toast, request, post} = window.EdgeLab;

async function persistDraft() {
  clearTimeout(saveTimer);
  if (draftVersion === savedVersion) return;
  const version = draftVersion;
  const data = {profile: {...draft.profile}, notes: {...draft.notes}};
  setSaveLabel('正在保存');
  try {
    state = await post('/api/state', data);
    savedVersion = version;
    updateSummary();
    setSaveLabel(savedVersion === draftVersion ? '草稿已保存' : '正在保存');
  } catch (error) {
    setSaveLabel('保存失败，点击保存草稿重试', true);
    throw error;
  }
}

function setSaveLabel(text, error = false) {
  const element = $('#draft-label');
  if (element) {
    element.textContent = text;
    element.classList.toggle('error', error);
  }
}

function statusBadge(entry) {
  if (!entry) return '<span class="badge neutral">待检测</span>';
  const labels = {passed: ['success', '已完成'], failed: ['warning', '需确认'],
    command_missing: ['warning', '工具缺失'], timeout: ['warning', '超时']};
  const [kind, title] = labels[entry.status] || ['neutral', '待确认'];
  return `<span class="badge ${kind}">${title}</span>`;
}

function updateSummary() {
  const completed = state.progress.steps.filter(Boolean).length;
  $('#stat-progress').innerHTML = `${completed} <small>/ 6 步</small>`;
  $('#mini-progress').style.width = `${completed / 6 * 100}%`;
  $('#stat-checks').innerHTML = `${state.progress.passed_checks} <small>/ ${state.progress.total_checks} 项</small>`;
  $('#stat-commands').innerHTML = `${state.history.length} <small>条</small>`;
  $('#steps-count').textContent = `${completed} / 6`;
  $('#record-count').textContent = state.submissions.length;
  $('#stat-save').textContent = state.progress.submitted ? '已提交' : (state.revision ? '草稿已保存' : '待开始');
  $('#save-time').textContent = state.revision ? dateText(state.updated_at) : '开始实训后自动保存';
  $('#host-label').textContent = `${state.host.system} 本机服务`;
  $('#sidebar-host').textContent = state.host.system === 'Linux' ? state.host.hostname : 'Windows 本地预览';
  const status = $('#task-status');
  status.textContent = state.progress.submitted ? '已提交' : (state.submissions.length ? '已修改 · 待提交' : '未提交');
  status.className = `badge ${state.progress.submitted ? 'success' : 'neutral'}`;
  const submit = $('#submit-report');
  if (submit) {
    submit.disabled = !state.progress.ready_to_submit || state.progress.submitted;
    submit.textContent = state.progress.submitted ? '已提交' : '提交实验报告';
  }
  document.querySelectorAll('.step-item').forEach((button, index) => {
    button.classList.toggle('done', state.progress.steps[index]);
    button.querySelector('.step-number').innerHTML = state.progress.steps[index] ? icon('check') : String(index + 1).padStart(2, '0');
    button.querySelector('.step-text small').textContent = state.progress.steps[index] ? '已完成' : STEPS[index].subtitle;
  });
  const stepState = $('#step-state');
  stepState.textContent = state.progress.steps[state.active_step] ? '已完成' : '进行中';
  stepState.className = `badge ${state.progress.steps[state.active_step] ? 'success' : 'blue'}`;
}

function renderSteps() {
  $('#step-list').innerHTML = STEPS.map((step, index) => `
    <button class="step-item ${index === state.active_step ? 'selected' : ''}" data-step="${index}" ${index === state.active_step ? 'aria-current="step"' : ''}>
      <span class="step-number">${String(index + 1).padStart(2, '0')}</span>
      <span class="step-text"><strong>${step.title}</strong><small>${step.subtitle}</small></span>
      ${index === state.active_step ? `<span class="step-chevron">${icon('chevron-right')}</span>` : ''}
    </button>`).join('');
  const current = STEPS[state.active_step];
  $('#instruction-number').textContent = String(state.active_step + 1).padStart(2, '0');
  $('#instruction-title').textContent = current.title;
  $('#instruction-text').textContent = current.instruction;
  $('#step-criteria').textContent = current.criteria;
  $('#step-position').textContent = `第 ${state.active_step + 1} 步，共 6 步`;
  $('#previous-step').disabled = state.active_step === 0;
  $('#next-step').hidden = state.active_step === 5;
  $('#next-step').disabled = false;
  updateSummary();
}

function renderOverview() {
  return `<div class="content-heading"><h3>本次实训要完成什么</h3><span class="badge blue">Ubuntu 边缘设备</span></div>
    <p class="intro-lead">为你的开发板建立一份可复查的环境档案，为后续模型部署准备运行环境。</p>
    <ul class="goals">
      <li>${icon('check')}<span>掌握目录、文本文件与权限的基本操作，核对每次命令的执行结果。</span></li>
      <li>${icon('check')}<span>识别系统版本、CPU 架构和计算资源，查看网络接口与路由信息。</span></li>
      <li>${icon('check')}<span>找到 USB 外设及设备节点，保存检测输出、观察结论和问题处理记录。</span></li>
    </ul>
    <div class="course-facts"><div><span>运行环境</span><strong>NVIDIA Jetson / Ubuntu</strong></div><div><span>提交成果</span><strong>设备档案与实验报告</strong></div><div><span>操作方式</span><strong>步骤引导与命令练习</strong></div></div>
    <div class="intro-actions"><button class="button primary" data-action="begin">${icon('terminal')}${state.intro_confirmed ? '继续文件操作' : '确认目标，开始实训'}</button><span class="muted">共 6 个步骤，可随时切换复查</span></div>`;
}

const PRESETS = [
  ['查看目录', 'pwd'], ['创建目录', 'mkdir -p task01'],
  ['写入文本', "printf 'Ubuntu edge lab\\n' > task01/note.txt"],
  ['复制文件', 'cp task01/note.txt task01/note_copy.txt'],
  ['读取文本', 'cat task01/note_copy.txt'], ['设置权限', 'chmod 640 task01/note.txt'],
];

function renderFiles() {
  const exercise = state.progress.exercise;
  const checks = [[exercise.folder, '任务目录'], [exercise.original, '练习文本'], [exercise.copy, '复制与内容核对']];
  if (state.host.system === 'Linux') checks.push([exercise.permission === '0o640', '权限 640']);
  return `<div class="content-heading"><h3>实训命令行</h3><span class="muted">服务端独立练习目录</span></div>
    <div class="hint">${icon('info')}<div>支持 pwd、ls、cd、mkdir、printf、cp、cat、chmod。点击下方操作填入命令，按 Enter 执行。${state.host.system !== 'Linux' ? '<br>当前文件操作发生在 Windows 服务端，Linux 权限练习需在 Ubuntu 运行。' : ''}</div></div>
    <div class="command-steps">${PRESETS.map(([label], index) => `<button class="button" data-preset="${index}" ${index === 5 && state.host.system !== 'Linux' ? 'disabled title="请在 Ubuntu 中练习 Linux 文件权限"' : ''}>${label}</button>`).join('')}</div>
    <div class="terminal"><div class="terminal-header"><span>${icon('terminal')}task01-lab / ${escapeHtml(state.host.system)}</span><span>本组实训目录</span></div>
      <div class="terminal-output" id="terminal-output">${state.history.length ? state.history.map(entry => `
        <div class="terminal-entry"><div class="terminal-command"><span class="prompt">lab:${escapeHtml(entry.cwd)} $ </span>${escapeHtml(entry.command)}</div><div class="${entry.success ? '' : 'terminal-error'}">${escapeHtml(entry.output)}</div></div>`).join('') : '<div class="terminal-message">输入 pwd 查看当前实训目录。<br>输入 help 可查看课程支持的命令格式。</div>'}</div>
      <form class="terminal-line" id="command-form"><span>$</span><input id="command-input" aria-label="实训命令" autocomplete="off" spellcheck="false" placeholder="输入命令，按 Enter 执行"><button type="submit" id="run-command">执行</button></form>
    </div>
    <div class="exercise-checks">${checks.map(([passed, label]) => `<span class="${passed ? 'passed' : ''}">${icon(passed ? 'check' : 'info')}${label}</span>`).join('')}</div>`;
}

function environmentHint() {
  if (!state.host.live_collection) return `<div class="hint">${icon('info')}<div><strong>当前运行在 Windows 本地预览环境。</strong><br>在 Jetson 上运行本服务即可直接检测，也可下载采集脚本，在 Ubuntu 中运行 <code>python3 collector.py</code> 后导入生成的 JSON。</div></div>`;
  return `<div class="hint">${icon('info')}<div>检测本服务所在的 Linux 主机。请确认服务已运行在本组 Jetson 开发板上，结果会保留命令输出与采集时间。</div></div>`;
}

function collectionButtons() {
  return `<button class="button ${state.host.live_collection ? 'primary' : ''} ${collecting ? 'loading' : ''}" data-action="collect" ${!state.host.live_collection || collecting ? 'disabled' : ''}>${icon('monitor')}${collecting ? '正在检测' : '检测设备'}</button>
    <button class="button ${state.host.live_collection ? '' : 'primary'}" data-action="import">${icon('export')}导入设备报告</button>`;
}

function provenance() {
  if (!state.report) return '';
  return `<div class="provenance"><span>来源 ${state.report_source === 'local' ? '本机实时采集' : '手动导入'}</span><span>采集于 ${escapeHtml(dateText(state.report.collected_at))}</span><span>主机 ${escapeHtml(state.report.hostname || '原报告未记录')}</span></div>`;
}

function renderDiagnostics() {
  const networkOnly = state.active_step === 3;
  const keys = networkOnly ? ['interfaces', 'routes'] : ['os', 'architecture', 'cpu', 'memory', 'storage', 'jetpack'];
  const entries = state.report?.commands || {};
  const rows = keys.map(key => {
    const entry = entries[key];
    const text = entry?.stdout?.trim().split('\n').find(Boolean) || entry?.stderr?.trim().split('\n')[0] || '等待检测';
    return `<tr><td>${state.check_labels[key]}</td><td class="check-output" title="${escapeHtml(text)}">${escapeHtml(text)}</td><td>${statusBadge(entry)}</td><td><button class="text-button" data-check="${key}" ${entry ? '' : 'disabled'}>查看输出</button></td></tr>`;
  }).join('');
  return `${environmentHint()}<div class="content-heading"><h3>${networkOnly ? '网络接口与路由' : '系统与计算资源'}</h3><div class="toolbar">${collectionButtons()}</div></div>
    <div class="table-wrap"><table class="data-table"><thead><tr><th>检测项目</th><th>检测输出</th><th>状态</th><th>操作</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${state.report?.python && !networkOnly ? `<div class="table-summary"><span>Python ${escapeHtml(state.report.python.split('\n')[0])}</span><span>解释器 ${escapeHtml(state.report.executable)}</span></div>` : ''}
    ${provenance()}
    ${!state.report ? '<div class="table-summary">导入实际设备报告后，检测结果会更新到本页。</div>' : ''}`;
}

function renderDevices() {
  const entries = state.report?.commands || {};
  const devices = (entries.usb?.stdout || '').split('\n').map(line => line.match(/^Bus\s+(\d+)\s+Device\s+(\d+):\s+ID\s+([0-9a-f:]+)\s*(.*)$/i)).filter(Boolean);
  const rows = devices.map(device => `<tr><td>${escapeHtml(device[4] || '未提供名称')}</td><td class="mono">${escapeHtml(device[3])}</td><td class="mono">${escapeHtml(device[1])} / ${escapeHtml(device[2])}</td><td><span class="badge success">已枚举</span></td></tr>`).join('');
  const nodes = state.report?.nodes || {};
  const allNodes = Object.values(nodes).flat();
  return `<div class="content-heading"><h3>USB 设备列表</h3><div class="toolbar">${collectionButtons()}</div></div>
    ${state.report ? `<div class="table-wrap"><table class="data-table"><thead><tr><th>设备名称</th><th>USB ID</th><th>Bus / Device</th><th>识别结果</th></tr></thead><tbody>${rows || '<tr><td colspan="4">未读取到 USB 设备条目，请查看 USB 检测输出。</td></tr>'}</tbody></table></div>` : '<div class="empty-state"><div class="empty-icon">' + icon('server') + '</div><h3>等待开发板设备报告</h3><p>完成设备检测或导入报告后，这里将显示 USB 设备、视频节点和串口节点。</p></div>'}
    <div class="toolbar device-outputs">${['usb', 'usb_tree', 'cameras', 'audio_capture', 'audio_playback'].map(key => `<button class="text-button" data-check="${key}" ${entries[key] ? '' : 'disabled'}>${state.check_labels[key]}输出</button>`).join('')}</div>
    <div class="section-separator"></div><div class="content-heading"><h3>视频与串口节点</h3><span class="muted">按设备报告显示</span></div>
    <div class="device-nodes">${allNodes.length ? allNodes.map(node => `<span class="node">${escapeHtml(node)}</span>`).join('') : '<span class="muted">尚未发现或尚未采集设备节点</span>'}</div>
    <div class="form-field"><label for="device-notes">外设观察记录<span class="required">*</span></label><textarea id="device-notes" data-section="notes" data-field="devices" maxlength="10000" placeholder="记录设备名称、节点、用途与待确认情况。例如 RGB 相机对应哪个节点，音频设备是否支持录音。">${escapeHtml(draft.notes.devices)}</textarea><div class="help">结合真实输出填写。USB 枚举结果用于确认设备发现。</div></div>${provenance()}`;
}

function renderReport() {
  return `<div class="content-heading"><h3>实验信息与结果</h3><span class="muted">带 * 的项目为必填</span></div>
    <div class="report-checks">${STEPS.slice(0, 5).map((step, index) => `<span class="${state.progress.steps[index] ? 'passed' : ''}">${state.progress.steps[index] ? '✓ ' : ''}${step.title}</span>`).join('')}</div>
    <div class="form-row">${[['name', '姓名', true], ['student_id', '学号', true], ['group', '班级 / 组别', false]].map(([key, label, required]) => `<div class="form-field"><label for="profile-${key}">${label}${required ? '<span class="required">*</span>' : ''}</label><input type="text" id="profile-${key}" data-section="profile" data-field="${key}" maxlength="200" value="${escapeHtml(draft.profile[key])}" placeholder="请输入${label}"></div>`).join('')}</div>
    <div class="form-field"><label for="report-devices">外设观察记录<span class="required">*</span></label><textarea id="report-devices" data-section="notes" data-field="devices" maxlength="10000" placeholder="记录 USB 外设名称与设备节点。">${escapeHtml(draft.notes.devices)}</textarea></div>
    <div class="form-field"><label for="report-conclusion">实验结论<span class="required">*</span></label><textarea id="report-conclusion" data-section="notes" data-field="conclusion" maxlength="10000" placeholder="说明系统版本、CPU 架构、资源状态、网络接口与本次操作结果。">${escapeHtml(draft.notes.conclusion)}</textarea></div>
    <div class="form-field"><label for="report-troubleshooting">问题与处理记录<span class="required">*</span></label><textarea id="report-troubleshooting" data-section="notes" data-field="troubleshooting" maxlength="10000" placeholder="填写遇到的问题、处理步骤和复查结果。未遇到问题时请记录已完成的复查项目。">${escapeHtml(draft.notes.troubleshooting)}</textarea></div>
    ${provenance()}<div class="report-actions"><span class="saved-label" id="draft-label">${savedVersion === draftVersion ? '草稿已保存' : '正在保存'}</span><div class="toolbar"><button class="button" data-action="save">保存草稿</button><button class="button primary" id="submit-report" data-action="submit" ${!state.progress.ready_to_submit || state.progress.submitted ? 'disabled' : ''}>${state.progress.submitted ? '已提交' : '提交实验报告'}</button></div></div>`;
}

function renderWork() {
  document.querySelectorAll('[data-tab]').forEach(button => {
    const selected = button.dataset.tab === activeTab;
    button.classList.toggle('active', selected);
    button.setAttribute('aria-selected', String(selected));
    button.tabIndex = selected ? 0 : -1;
    button.disabled = false;
  });
  const renderers = {overview: renderOverview, files: renderFiles, diagnostics: renderDiagnostics, devices: renderDevices, report: renderReport};
  $('#work-content').innerHTML = renderers[activeTab]();
  if (activeTab === 'files') {
    $('#terminal-output').scrollTop = $('#terminal-output').scrollHeight;
    commandHistoryIndex = state.history.length;
  }
}

function renderRecords() {
  const submissions = state.submissions.slice().reverse();
  $('#records-content').innerHTML = `<div class="records-body"><div class="content-heading"><h3>已提交报告</h3><span class="muted">${submissions.length} 个版本</span></div>
    ${submissions.length ? `<div class="table-wrap"><table class="data-table"><thead><tr><th>版本</th><th>提交时间</th><th>报告修订</th><th>操作</th></tr></thead><tbody>${submissions.map((item, index) => `<tr><td>第 ${submissions.length - index} 次提交</td><td>${escapeHtml(dateText(item.time))}</td><td>${item.revision}</td><td><a class="text-button" href="/api/submissions/${encodeURIComponent(item.id)}">下载报告</a></td></tr>`).join('')}</tbody></table></div>` : '<div class="empty-state"><div class="empty-icon">' + icon('save') + '</div><h3>还没有提交记录</h3><p>完成实训并提交报告后，可以在这里回查每次保存的报告。</p><button class="button" data-action="back-lab">返回实训</button></div>'}
    <div class="section-separator"></div><div class="content-heading"><h3>命令操作记录</h3><span class="muted">保留最近 200 条</span></div>
    <div class="table-wrap"><table class="data-table"><thead><tr><th>执行时间</th><th>命令</th><th>结果</th></tr></thead><tbody>${state.history.length ? state.history.slice().reverse().map(item => `<tr><td>${escapeHtml(dateText(item.time))}</td><td class="mono">${escapeHtml(item.command)}</td><td><span class="badge ${item.success ? 'success' : 'warning'}">${item.success ? '成功' : '需处理'}</span></td></tr>`).join('') : '<tr><td colspan="3">尚无命令操作记录</td></tr>'}</tbody></table></div></div>`;
}

function render() {
  renderSteps();
  renderWork();
  updateSummary();
  $('#lab-view').hidden = activeView !== 'lab';
  $('#records-view').hidden = activeView !== 'records';
  document.querySelectorAll('[data-view]').forEach(button => {
    button.classList.toggle('selected', button.dataset.view === activeView);
    button.disabled = false;
  });
  if (activeView === 'records') renderRecords();
}

async function switchStep(index) {
  await persistDraft();
  state = await post('/api/state', {active_step: Math.max(0, Math.min(5, index))});
  activeTab = STEPS[state.active_step].tab;
  activeView = 'lab';
  render();
}

function showCheck(key) {
  const entry = state.report?.commands[key];
  if (!entry) return;
  $('#dialog-title').textContent = state.check_labels[key];
  $('#dialog-meta').textContent = `$ ${entry.command.join(' ')}　返回码 ${entry.returncode ?? '—'}`;
  $('#dialog-output').textContent = [entry.stdout, entry.stderr ? '\n错误输出\n' + entry.stderr : ''].filter(Boolean).join('\n') || '命令输出为空。';
  $('#check-dialog').showModal();
}

async function collectDevice() {
  await persistDraft();
  collecting = true;
  renderWork();
  try {
    state = await post('/api/collect', {});
    render();
    toast('设备检测完成，请核对原始输出。');
  } finally {
    collecting = false;
    renderWork();
  }
}

async function submitCommand() {
  const input = $('#command-input');
  const command = input.value.trim();
  if (!command) return;
  if (command === 'help') {
    $('#dialog-title').textContent = '实训命令格式';
    $('#dialog-meta').textContent = '命令在本组服务端实训目录中操作文件。';
    $('#dialog-output').textContent = 'pwd\nls -l\ncd task01\nmkdir -p task01\nprintf \'Ubuntu edge lab\\n\' > task01/note.txt\ncp task01/note.txt task01/note_copy.txt\ncat task01/note_copy.txt\nchmod 640 task01/note.txt';
    $('#check-dialog').showModal();
    return;
  }
  $('#run-command').disabled = true;
  try {
    await persistDraft();
    state = await post('/api/command', {command});
    render();
    $('#command-input')?.focus();
  } finally {
    const button = $('#run-command');
    if (button) button.disabled = false;
  }
}

document.addEventListener('click', async event => {
  const button = event.target.closest('button');
  if (!button || button.disabled || !state) return;
  try {
    if (button.dataset.step !== undefined) return await switchStep(Number(button.dataset.step));
    if (button.dataset.tab) {
      await persistDraft();
      activeTab = button.dataset.tab;
      renderWork();
    }
    if (button.dataset.view) {
      await persistDraft();
      activeView = button.dataset.view;
      render();
    }
    if (button.dataset.preset !== undefined) {
      $('#command-input').value = PRESETS[Number(button.dataset.preset)][1];
      $('#command-input').focus();
    }
    if (button.dataset.check) showCheck(button.dataset.check);
    if (button.id === 'previous-step') await switchStep(state.active_step - 1);
    if (button.id === 'next-step') await switchStep(state.active_step + 1);
    if (button.id === 'close-dialog') $('#check-dialog').close();
    switch (button.dataset.action) {
      case 'begin':
        state = await post('/api/state', {intro_confirmed: true});
        await switchStep(1);
        break;
      case 'collect':
        await collectDevice();
        break;
      case 'import':
        $('#report-file').value = '';
        $('#report-file').click();
        break;
      case 'save':
        await persistDraft();
        toast('实验草稿已保存。');
        break;
      case 'submit':
        button.disabled = true;
        await persistDraft();
        state = await post('/api/submit', {});
        render();
        toast('实验报告已提交，可在实验记录中下载。');
        break;
      case 'back-lab':
        activeView = 'lab';
        render();
        break;
    }
  } catch (error) {
    toast(error.message, true);
    updateSummary();
  }
});

document.addEventListener('input', event => {
  const element = event.target;
  if (!element.dataset.section) return;
  draft[element.dataset.section][element.dataset.field] = element.value;
  draftVersion += 1;
  setSaveLabel('正在保存');
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => persistDraft().catch(error => toast(error.message, true)), 600);
});

document.addEventListener('submit', event => {
  if (event.target.id !== 'command-form') return;
  event.preventDefault();
  submitCommand().catch(error => toast(error.message, true));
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
  if (event.target.id !== 'command-input' || !['ArrowUp', 'ArrowDown'].includes(event.key)) return;
  event.preventDefault();
  commandHistoryIndex = Math.max(0, Math.min(state.history.length,
    commandHistoryIndex + (event.key === 'ArrowUp' ? -1 : 1)));
  event.target.value = state.history[commandHistoryIndex]?.command || '';
});

$('#report-file').addEventListener('change', async event => {
  const file = event.target.files[0];
  if (!file) return;
  try {
    if (file.size > 1_900_000) throw new Error('报告超过 1.9 MB，请选择采集脚本生成的原始 JSON。');
    const report = JSON.parse(await file.text());
    await persistDraft();
    state = await post('/api/import', {report});
    if (activeTab === 'overview') activeTab = 'diagnostics';
    render();
    toast('设备报告已导入，来源与采集时间已保留。');
  } catch (error) {
    toast(error instanceof SyntaxError ? 'JSON 文件无法解析，请检查文件内容。' : error.message, true);
  }
});

$('#export-report').addEventListener('click', async event => {
  event.preventDefault();
  try {
    await persistDraft();
    window.location.href = '/api/export';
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
  state = await request('/api/state');
  draft = {profile: {...state.profile}, notes: {...state.notes}};
  activeTab = STEPS[state.active_step].tab;
  render();
}

init().catch(error => {
  $('#host-label').textContent = '本地服务连接失败';
  $('#work-content').innerHTML = '<div class="empty-state"><h3>暂时无法连接实训服务</h3><p>请确认 server.py 正在运行，然后刷新本页面。</p></div>';
  toast(error.message, true);
});
