const {$, escapeHtml: esc, icon, dateText, paintIcons, toast, request, post} = window.EdgeLab;
const API = '/api/task08/';
const NOTES = {
  design: ['票号与业务字段', '记录唯一票号、票种、场次和有效期，以及重复登记的结果。'],
  scan: ['二维码识读', '记录二维码内容和识读来源，说明识码结果如何关联票务记录。'],
  states: ['核销与异常响应', '记录首次、重复和未知票号的响应，可补充过期和场次不匹配。'],
  concurrency: ['并发核销验证', '记录并发请求数、成功数、重复拦截数，说明条件更新的作用。'],
};
const STEPS = [
  {title:'登记与管理票号', subtitle:'核对唯一票号与业务字段', tab:'issue', instruction:'登记一张体验票并生成对应二维码。用相同票号再登记一次，检查原票种、场次和使用状态。', criteria:'账本保留至少一次登记成功与一次重复登记。'},
  {title:'从二维码读出票号', subtitle:'识读图片或相机画面', tab:'scan', instruction:'读取页面生成的二维码，或选择本地图片、相机画面。核对识读字符串与账本票号。', criteria:'保留至少一次成功识读的票号。'},
  {title:'查票与首次核销', subtitle:'核对状态并写入使用时间', tab:'verify', instruction:'从扫码带入票号，先查票再确认核销。首次成功后核对 SQLite 中的使用状态与时间。', criteria:'至少一张普通票从未使用转为已核销。'},
  {title:'验证异常票号', subtitle:'区分重复、未知与过期', tab:'exceptions', instruction:'再次核销已使用的票，再尝试一张未登记的票。也可设置过期时间和不同工位场次检查结果。', criteria:'流水包含普通票重复核销和未知票号两类记录。'},
  {title:'并发核销练习', subtitle:'检查数据库原子更新', tab:'race', instruction:'对一张新票发起并发核销，检查成功次数、重复拦截和最终流水。', criteria:'至少一组并发试验全部返回，且只有一次核销成功。'},
  {title:'实验报告与提交', subtitle:'整理票码、状态和并发证据', tab:'report', instruction:'比较扫码成功与业务核销的区别，整理票号、异常状态及并发结果。', criteria:'完成前五步，填写姓名、学号及四项实验记录。'},
];
let state;
let draft;
let tab = 'issue';
let view = 'lab';
let draftVersion = 0;
let savedVersion = 0;
let saveTimer;
let sending = false;
const disabled = condition => condition ? 'disabled' : '';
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
  $('#stat-checks').innerHTML = `${state.counts.issued} <small>张</small>`;
  $('#stat-commands').textContent = state.counts.used + ' 张';
  const dirty = savedVersion !== draftVersion;
  $('#stat-save').textContent = dirty ? '正在保存' : state.progress.submitted ? '已提交' : state.revision ? '草稿已保存' : '待开始';
  $('#save-time').textContent = state.revision ? dateText(state.updated_at) : '开始实训后自动保存';
  $('#steps-count').textContent = `${done} / 6`;
  $('#record-count').textContent = state.submissions.length;
  $('#host-label').textContent = '产品票务管理';
  $('#sidebar-host').textContent = '本机 SQLite';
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
    submit.disabled = sending || dirty || !state.progress.ready_to_submit || state.progress.submitted;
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

const statuses = {
  issued:'登记成功', already_exists:'已登记 · 保留原记录', decoded:'已读出票号', unreadable:'未读到二维码',
  invalid_ticket:'不是实训票号', available:'可核销', accepted:'核销成功', already_used:'已核销 · 拒绝重复使用',
  unknown:'未登记票号', expired:'票已过期', wrong_session:'场次不匹配',
};
const methods = {manual:'手工输入', demo:'示例票', demo_qr:'生成的二维码', scanned:'识码票号',
  image:'本地图片', camera:'开发板SDK图像', repeat_demo:'重复核销练习', unknown_demo:'未知票练习', race:'并发工位'};
const operations = {issue:'登记', scan:'识码', redeem:'核销'};
const issueDraft = {code:'LAB-DEMO-0001', category:'产品体验票', session_name:'教学场次', expires_at:''};
const verifyDraft = {code:'', session_name:''};
let selectedCode = '';
let scannedCode = '';
let issuedResult;
let scanResult;
let ticketResult;
let exceptionResult;
let scanPreview = null;
let raceAttempts = 2;
let filterCode = '';
let filterOperation = '';
let cameraStream;
let cameraTimer;
let cameraRequest = 0;

function ticketTable() {
  if (!state.tickets.length) return empty('登记后的票号和使用状态会显示在这里。');
  return `<div class="table-wrap"><table class="data-table ticket-table"><thead><tr><th>票号</th><th>票种 / 场次</th><th>使用状态</th><th>有效期</th></tr></thead>
    <tbody>${state.tickets.map(ticket => `<tr><td><button class="text-button ticket-code" data-pick="${ticket.code}" aria-label="查看 ${ticket.code} 的二维码">${ticket.code}</button></td>
      <td>${esc(ticket.category || '—')}<small>${esc(ticket.session_name || '—')}</small></td>
      <td>${badge(ticket.status)}${ticket.used_at ? `<small>${dateText(ticket.used_at)}</small>` : ''}</td>
      <td>${ticket.expires_at ? dateText(ticket.expires_at) : '未设置'}</td></tr>`).join('')}</tbody></table></div>`;
}

function badge(status) {
  const style = ['issued','decoded','accepted','available'].includes(status) ? 'success'
    : ['unknown','expired','wrong_session','invalid_ticket','unreadable','already_used'].includes(status) ? 'warning' : 'neutral';
  return `<span class="badge ${style}">${statuses[status] || '—'}</span>`;
}

function receipt(result) {
  if (!result) return '';
  const ticket = result.ticket;
  const code = ticket?.code || result.code;
  const time = ticket?.used_at;
  return `<div class="ticket-receipt" role="status">${badge(result.status)}
    ${code ? `<strong class="ticket-code">${esc(code)}</strong>` : ''}
    ${ticket ? `<span>${esc(ticket.category || '未设票种')} · ${esc(ticket.session_name || '未设场次')}</span>` : ''}
    ${time ? `<span>核销 ${dateText(time)}</span>` : ''}
    ${result.ticket_status ? `<small>账本查询 · ${statuses[result.ticket_status]}</small>` : ''}</div>`;
}

function qrCard(code) {
  if (!code) return empty('先登记票号，再生成对应二维码。');
  return `<div class="qr-card">
    <canvas data-qr-ticket="${code}" role="img" aria-label="票号 ${code} 的二维码"></canvas>
    <div><span>二维码载荷</span><strong class="ticket-code">${code}</strong>
      <button class="button" data-qr-download="${code}">${icon('download')}保存二维码 PNG</button></div></div>`;
}

function issue() {
  return `<div class="content-heading"><h3>登记唯一票号</h3><button class="button" data-action="demo">登记示例票</button></div>
    <p class="algorithm-help">可直接登记示例票，再用同一票号登记一次。票号使用 4–40 位大写字母、数字或短横线。</p>
    <form id="issue-form" class="ticket-form">
      <label>票号<input name="code" maxlength="40" pattern="[A-Z0-9][A-Z0-9\\-]{3,39}" value="${esc(issueDraft.code)}" required></label>
      <label>票种<input name="category" maxlength="60" value="${esc(issueDraft.category)}"></label>
      <label>场次<input name="session_name" maxlength="60" value="${esc(issueDraft.session_name)}"></label>
      <label>有效期（选填）<input name="expires_at" type="datetime-local" value="${esc(issueDraft.expires_at)}"></label>
      <button class="button primary" type="submit">登记票号</button>
    </form>
    ${receipt(issuedResult)}
    ${qrCard(selectedCode)}
    ${selectedCode ? '<div class="toolbar"><button class="button" data-goto="1">进入二维码识读</button></div>' : ''}
    <h4 class="ticket-section-title">已登记票务 · 最近 100 条</h4>${ticketTable()}`;
}

function scan() {
  return `<div class="content-heading"><h3>让识码器读取票号</h3></div>
    <p class="algorithm-help">读取生成的票码、从图片识读，或开发板SDK拍照。识读结果先查询账本，确认后再到核销页操作。</p>
    ${qrCard(selectedCode)}
    <div class="toolbar ticket-capture">
      <button class="button primary" data-action="decode-demo" ${disabled(!selectedCode)}>读取当前二维码</button>
      <label class="ticket-file">选择二维码图片<input type="file" id="ticket-image" accept="image/png,image/jpeg,image/webp,image/gif,image/bmp"></label>
      <button class="button" data-action="open-camera">开发板SDK拍照</button>
      <button class="button" data-action="stop-camera" hidden>关闭采集预览</button>
    </div>
    <div id="camera-panel" class="camera-panel" hidden><p>正在通过修改版SDK读取开发板摄像头，请稍候…</p>
      <p id="camera-status" class="image-caption" role="status">请将二维码置于镜头前。</p></div>
    ${scanPreview ? `<img class="ticket-preview" src="${scanPreview}" alt="本次识码图像">` : ''}
    ${receipt(scanResult)}
    ${scannedCode ? '<button class="button" data-action="carry-scan">带入识读票号并查票</button>' : ''}
    ${hint('上传图片由浏览器读取；SDK拍照使用开发板上的摄像头，图片从开发板返回。实训账本保存识码结果和来源，二维码中的网址不会打开。')}`;
}

function verify() {
  return `<div class="content-heading"><h3>核对票务状态，再执行核销</h3></div>
    <form id="verify-form" class="ticket-form">
      <label>待核销票号<input name="code" maxlength="40" pattern="[A-Z0-9][A-Z0-9\\-]{3,39}" value="${esc(verifyDraft.code)}" required></label>
      <label>当前工位场次（选填）<input name="session_name" maxlength="60" value="${esc(verifyDraft.session_name)}"></label>
      <button class="button" type="submit" value="lookup">查询票务</button>
      <button class="button primary" type="submit" value="redeem">确认核销</button>
    </form>
    ${receipt(ticketResult)}
    ${scannedCode ? `<p class="image-caption">扫码带入候选 ${scannedCode}</p>` : ''}
    ${hint('首次核销成功后记录 UTC 时间。重复核销会返回原使用时间。票有有效期时会在核销时校验，填写工位场次时须与登记场次一致。')}`;
}

function eventRows() {
  const matches = state.events.filter(row => (!filterCode || row.code?.includes(filterCode))
                                           && (!filterOperation || row.operation === filterOperation));
  if (!matches.length) return '<tr><td colspan="5">当前筛选无记录。</td></tr>';
  return matches.map(row => `<tr><td>#${row.id} · ${dateText(row.time)}</td><td>${operations[row.operation]}</td>
    <td class="ticket-code">${row.code || '—'}</td><td>${badge(row.status)}</td><td>${methods[row.method] || '—'}</td></tr>`).join('');
}

function exceptions() {
  const used = state.events.find(row => row.operation === 'redeem' && row.status === 'accepted' && !row.race_id);
  return `<div class="content-heading"><h3>验证异常响应并核对流水</h3><a class="button" href="${API}events.csv">${icon('download')}导出流水 CSV</a></div>
    <div class="toolbar"><button class="button" data-action="repeat" data-code="${used?.code || ''}" ${disabled(!used)}>再次核销最近票号</button>
      <button class="button" data-action="unknown">核销未知样例票</button></div>
    <p class="algorithm-help">重复验证使用最近一张普通核销成功的票。未知样例使用未登记的新票号。有效期和场次也可在登记与核销页设置并验证。</p>
    ${receipt(exceptionResult)}
    <div class="ticket-form ticket-filters">
      <label>按票号筛选<input id="filter-code" type="search" maxlength="40" value="${esc(filterCode)}"></label>
      <label>操作<select id="filter-operation"><option value="">全部</option>
        ${Object.entries(operations).map(([key,label]) => `<option value="${key}" ${key === filterOperation ? 'selected' : ''}>${label}</option>`).join('')}</select></label>
    </div>
    <div class="table-wrap"><table class="data-table ticket-table"><thead><tr><th>流水号 / 时间</th><th>操作</th><th>票号</th><th>结果</th><th>来源</th></tr></thead>
      <tbody id="ticket-events">${eventRows()}</tbody></table></div>
    <p class="image-caption">显示最近 150 条流水。下载 CSV 可查询全部记录。</p>`;
}

function race() {
  const trial = state.races[0];
  return `<div class="content-heading"><h3>同一票号同时申请核销</h3></div>
    <p class="intro-lead">每次先登记一张新的并发练习票。多个独立的 SQLite 连接从同一同步点尝试更新同一行，查看谁先获得核销成功。</p>
    <form id="race-form" class="ticket-form"><label>同时请求数<input name="attempts" type="number" min="2" max="8" value="${raceAttempts}" required></label>
      <button id="race-run" class="button primary" type="submit">运行并发核销</button></form>
    ${trial ? `<div class="metric-row">${metric('实际请求',trial.completed,'次')}${metric('核销成功',trial.accepted,'次')}${metric('重复拦截',trial.duplicates,'次')}</div>
      <div class="model-spec"><strong class="ticket-code">${trial.code}</strong> · ${trial.passed ? '验证通过' : '本次请求未全部完成'} · ${dateText(trial.time)}
      <br>最终账本 ${state.tickets.find(ticket => ticket.code === trial.code)?.used_at ? '已核销 · ' + dateText(state.tickets.find(ticket => ticket.code === trial.code).used_at) : '查看完整流水'}</div>
      <div class="table-wrap"><table class="data-table ticket-table"><thead><tr><th>落账顺序</th><th>流水号</th><th>结果</th><th>记录时间</th></tr></thead><tbody>
      ${trial.events.map((row,i) => `<tr><td>${i+1}</td><td>#${row.id}</td><td>${badge(row.status)}</td><td>${dateText(row.time)}</td></tr>`).join('')}</tbody></table></div>` : empty('运行后展示真实数据库请求的流水和最终核销状态。')}
    ${state.races.length > 1 ? `<p class="image-caption">此前已保存 ${state.races.length-1} 组并发记录，可在流水和报告中核对。</p>` : ''}`;
}

function reportView() {
  const labels = {name:'姓名 *', student_id:'学号 *', group:'小组'};
  return `<div class="content-heading"><h3>整理产品票务实验报告</h3><span id="draft-label" class="muted">草稿已保存</span></div>
    <div class="student-grid">${Object.entries(labels).map(([key,label]) => `<label for="profile-${key}">${label}<input id="profile-${key}" data-section="profile" data-field="${key}" value="${esc(draft.profile[key])}" maxlength="10000"></label>`).join('')}</div>
    <div class="metric-row">${metric('登记票数',state.counts.issued,'张')}${metric('完成核销',state.counts.used,'张')}${metric('通过的并发验证',state.races.filter(row=>row.passed).length,'组')}</div>
    <div class="algorithm-notes">${Object.entries(NOTES).map(([key,[title,placeholder]]) => `<label for="note-${key}">${title} *<textarea id="note-${key}" data-section="notes" data-field="${key}" placeholder="${placeholder}" maxlength="10000">${esc(draft.notes[key])}</textarea></label>`).join('')}</div>
    <div class="toolbar"><button class="button" data-action="save">保存草稿</button><button class="button primary" id="submit-report" data-action="submit" disabled>提交实验报告</button></div>`;
}

function renderWork() {
  const views = {issue, scan, verify, exceptions, race, report: reportView};
  $('#work-content').innerHTML = views[tab]();
  document.querySelectorAll('[data-tab]').forEach(button => {
    const active = button.dataset.tab === tab;
    button.disabled = false;
    button.classList.toggle('active', active);
    button.setAttribute('aria-selected', String(active));
    button.tabIndex = active ? 0 : -1;
  });
  drawTicketCodes();
  updateSummary();
}

function renderRecords() {
  $('#records-content').innerHTML = state.submissions.length ? state.submissions.slice().reverse().map((item, index) => `<div class="record-card"><div><strong>任务 8 · 产品票务管理报告 ${state.submissions.length - index}</strong><p>${dateText(item.time)} · 版本 ${item.revision} · 本地提交快照</p></div><a class="button" href="${API}submissions/${item.id}">${icon('download')}下载报告</a></div>`).join('') : empty('尚未提交报告。完成实训并填写报告后，本页显示保存的提交版本。');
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

}

async function switchStep(step) {
  stopCamera();
  await saveDraft();
  state = await post(API + 'state', {active_step: step});
  tab = STEPS[step].tab;
  render();
}

async function transact(action, values) {
  if (sending) return null;
  sending = true;
  updateSummary();
  try {
    await saveDraft();
    state = await post(API + action, values);
    return state.result;
  } finally {
    sending = false;
    updateSummary();
  }
}

function drawTicketCodes() {
  if (typeof window.qrcode !== 'function') return;
  document.querySelectorAll('[data-qr-ticket]').forEach(canvas => {
    const qr = window.qrcode(0, 'M');
    qr.addData(canvas.dataset.qrTicket, 'Alphanumeric');
    qr.make();
    const modules = qr.getModuleCount();
    const pixels = 8;
    const margin = 4;
    canvas.width = canvas.height = (modules + margin * 2) * pixels;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#fff';
    ctx.fillRect(0,0,canvas.width,canvas.height);
    ctx.fillStyle = '#111';
    for (let y = 0; y < modules; y += 1) {
      for (let x = 0; x < modules; x += 1) {
        if (qr.isDark(y,x)) ctx.fillRect((x+margin)*pixels, (y+margin)*pixels, pixels, pixels);
      }
    }
  });
}

function readCanvas(canvas) {
  if (!canvas || typeof window.jsQR !== 'function') throw new Error('扫码模块未加载，请刷新实训页面。');
  const {width,height} = canvas;
  const pixels = canvas.getContext('2d').getImageData(0,0,width,height);
  return window.jsQR(pixels.data,width,height,{inversionAttempts:'attemptBoth'})?.data || null;
}

function captureImage(source, width, height) {
  const canvas = document.createElement('canvas');
  const scale = Math.min(1, 1000 / Math.max(width,height));
  canvas.width = Math.max(1,Math.round(width * scale));
  canvas.height = Math.max(1,Math.round(height * scale));
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#fff';
  ctx.fillRect(0,0,canvas.width,canvas.height);
  ctx.drawImage(source,0,0,canvas.width,canvas.height);
  return canvas;
}

async function scanCanvas(canvas, method, preview = false) {
  const content = readCanvas(canvas);
  scanPreview = preview ? canvas.toDataURL('image/png') : null;
  await recordScan(content, method);
}

async function recordScan(content, method) {
  const result = await transact('scan', {content: content?.length > 512 ? '(二维码内容超出实训票号长度)' : content, method});
  if (!result) return;
  scanResult = result;
  scannedCode = result.code || '';
  if (scannedCode) {
    verifyDraft.code = scannedCode;
  }
  render();
  toast(statuses[result.status], result.status !== 'decoded');
}

function stopCamera() {
  cameraRequest += 1;
  clearTimeout(cameraTimer);
  if (cameraStream) cameraStream.getTracks().forEach(track => track.stop());
  cameraStream = null;
  const panel = $('#camera-panel');
  if (!panel) return;
  panel.hidden = true;
  const video = panel.querySelector('video');
  if (video) video.srcObject = null;
  $('[data-action="open-camera"]').disabled = false;
  $('[data-action="stop-camera"]').hidden = true;
}

async function startCamera() {
  stopCamera();
  const key = cameraRequest;
  const panel = $('#camera-panel');
  const start = $('[data-action="open-camera"]');
  start.disabled = true;
  $('[data-action="stop-camera"]').hidden = false;
  panel.hidden = false;
  try {
    const request = await fetch('/api/v2/devices/capture', {method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({task:'rgb_capture',camera_sdk:true,depth_mode:'640x480@30'})});
    let job = await request.json();
    if (!request.ok) throw new Error(job.error || '开发板SDK采集请求失败');
    const id = job.id;
    const deadline = Date.now() + 60000;
    while (!['completed','failed'].includes(job.status)) {
      if (key !== cameraRequest || !panel.isConnected || tab !== 'scan') return;
      if (Date.now() > deadline) throw new Error('SDK采集等待超时，请稍后查询任务，不要连续重复点击');
      await new Promise(resolve => setTimeout(resolve,300));
      const response = await fetch('/api/v2/jobs/' + id, {cache:'no-store'});
      job = await response.json();
      if (!response.ok) throw new Error(job.error || '无法查询采集任务');
    }
    if (job.status === 'failed') throw new Error(job.error || '开发板SDK采集失败');
    if (key !== cameraRequest || !panel.isConnected || tab !== 'scan') return;
    const image = new Image();
    image.src = '/api/v2/jobs/' + id + '/artifacts/camera.jpg';
    await new Promise((resolve,reject) => {image.onload=resolve;image.onerror=()=>reject(new Error('开发板图像读取失败'));});
    if (key !== cameraRequest || !panel.isConnected || tab !== 'scan') return;
    const canvas = captureImage(image,image.naturalWidth,image.naturalHeight);
    scanPreview = canvas.toDataURL('image/png');
    await recordScan(readCanvas(canvas),'camera');
  } finally {
    if (key === cameraRequest && start.isConnected) start.disabled=false;
  }
}

function displayIssue(result) {
  if (!result) return;
  issuedResult = result;
  selectedCode = result.ticket.code;
  verifyDraft.code = selectedCode;
  render();
  toast(statuses[result.status]);
}

document.addEventListener('click', async event => {
  const button = event.target.closest('button');
  if (!state || !button || button.disabled || sending) return;
  try {
    if (button.dataset.step !== undefined) return await switchStep(Number(button.dataset.step));
    if (button.dataset.goto) return await switchStep(Number(button.dataset.goto));
    if (button.id === 'previous-step') return await switchStep(state.active_step - 1);
    if (button.id === 'next-step') return await switchStep(state.active_step + 1);
    if (button.dataset.tab) return await switchStep(STEPS.findIndex(step => step.tab === button.dataset.tab));
    if (button.dataset.view) {
      stopCamera();
      await saveDraft();
      view = button.dataset.view;
      render();
    }
    if (button.dataset.pick) {
      selectedCode = button.dataset.pick;
      renderWork();
    }
    if (button.dataset.qrDownload) {
      const canvas = document.querySelector(`[data-qr-ticket="${button.dataset.qrDownload}"]`);
      if (typeof window.qrcode !== 'function') throw new Error('二维码模块未加载。');
      const link = document.createElement('a');
      link.href = canvas.toDataURL('image/png');
      link.download = button.dataset.qrDownload + '.png';
      link.click();
    }
    const action = button.dataset.action;
    if (action === 'demo') displayIssue(await transact('demo', {}));
    if (action === 'decode-demo') {
      stopCamera();
      await scanCanvas(document.querySelector('[data-qr-ticket]'),'demo_qr');
    }
    if (action === 'open-camera') await startCamera();
    if (action === 'stop-camera') stopCamera();
    if (action === 'carry-scan') {
      verifyDraft.code = scannedCode;
      await switchStep(2);
      ticketResult = await transact('lookup', {code:scannedCode,session_name:verifyDraft.session_name});
      render();
    }
    if (action === 'repeat' || action === 'unknown') {
      exceptionResult = action === 'repeat' ? await transact('redeem', {code:button.dataset.code, method:'repeat_demo'})
        : await transact('unknown', {});
      render();
    }
    if (action === 'save') {
      await saveDraft();
      toast('实验草稿已保存。');
    }
    if (action === 'submit') {
      await transact('submit', {});
      render();
      toast('任务8报告已提交，可在实验记录中下载。');
    }
  } catch (error) {
    toast(error.message,true);
  }
});

document.addEventListener('submit', async event => {
  const form = event.target;
  if (!['issue-form','verify-form','race-form'].includes(form.id)) return;
  event.preventDefault();
  if (sending) return;
  try {
    const fields = new FormData(form);
    if (form.id === 'issue-form') {
      Object.assign(issueDraft,Object.fromEntries(fields));
      const expiresAt = issueDraft.expires_at ? new Date(issueDraft.expires_at).toISOString() : null;
      displayIssue(await transact('issue',{...issueDraft,expires_at:expiresAt}));
    } else if (form.id === 'verify-form') {
      const code = fields.get('code').trim();
      const action = event.submitter?.value === 'redeem' ? 'redeem' : 'lookup';
      verifyDraft.code = code;
      verifyDraft.session_name = fields.get('session_name');
      ticketResult = await transact(action,{code,session_name:verifyDraft.session_name,
                                           method:code === scannedCode ? 'scanned' : 'manual'});
      render();
    } else {
      raceAttempts = Number(fields.get('attempts'));
      const button = $('#race-run');
      button.disabled = true;
      button.textContent = '并发请求中';
      try {
        const result = await transact('race',{attempts:raceAttempts});
        render();
        if (result) toast(`收到 ${result.results.length} 个响应，成功 ${result.accepted} 次。`);
      } finally {
        button.disabled = false;
        button.textContent = '运行并发核销';
      }
    }
  } catch (error) {
    toast(error.message,true);
  }
});

document.addEventListener('change', async event => {
  if (event.target.id === 'filter-operation') {
    filterOperation = event.target.value;
    $('#ticket-events').innerHTML = eventRows();
    return;
  }
  if (event.target.id !== 'ticket-image' || !event.target.files.length || sending) return;
  stopCamera();
  const file = event.target.files[0];
  try {
    if (file.size > 10_000_000) throw new Error('请选择 10 MB 以内的二维码图片。');
    let image;
    try { image = await createImageBitmap(file); }
    catch (_) {
      scanPreview = null;
      await recordScan(null,'image');
      return;
    }
    try {
      await scanCanvas(captureImage(image,image.width,image.height),'image',true);
    } finally {
      image.close();
    }
  } catch (error) {
    toast(error.message,true);
  }
});

document.addEventListener('input', event => {
  if (!state) return;
  const field = event.target;
  if (field.form?.id === 'verify-form' && field.name in verifyDraft) verifyDraft[field.name] = field.value;
  if (field.form?.id === 'issue-form' && field.name in issueDraft) issueDraft[field.name] = field.value;
  if (field.id === 'filter-code') {
    filterCode = field.value.toUpperCase().trim();
    $('#ticket-events').innerHTML = eventRows();
  }
  if (!field.dataset.section) return;
  draft[field.dataset.section][field.dataset.field] = field.value;
  draftVersion += 1;
  updateSummary();
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => saveDraft().catch(error => toast(error.message,true)),700);
});

document.addEventListener('keydown', event => {
  if (!event.target.dataset.tab || !['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
  event.preventDefault();
  const tabs = [...document.querySelectorAll('[data-tab]')];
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
    window.location.href = API + 'export';
  } catch (error) {
    toast(error.message,true);
  }
});
window.addEventListener('pagehide',stopCamera);
window.addEventListener('beforeunload', event => {
  if (savedVersion !== draftVersion) {
    event.preventDefault();
    event.returnValue = '';
  }
});

async function init() {
  paintIcons();
  state = await request(API + 'state');
  draft = {profile:{...state.profile}, notes:{...state.notes}};
  selectedCode = state.tickets.find(ticket => ticket.code === state.demo_code)?.code || state.tickets[0]?.code || '';
  const lastScan = state.events.find(row=>row.operation === 'scan' && row.status === 'decoded');
  scannedCode = lastScan?.code || '';
  verifyDraft.code = scannedCode || selectedCode;
  tab = STEPS[state.active_step].tab;
  render();
}
init().catch(error => {
  $('#work-content').innerHTML = empty('无法读取实训票务账本，请确认本地服务正在运行。');
  toast(error.message,true);
});

