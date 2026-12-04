const {$, escapeHtml: esc, icon, dateText, paintIcons, toast, request, post} = window.EdgeLab;
const API = '/api/task07/';
const NOTES = {
  zone: ['警戒区与序列来源', '记录摄像头、分辨率、时间依据，以及警戒区的坐标和位置。'],
  rule: ['告警规则与参数', '解释人员落点、置信度、连续确认和解除条件。'],
  evidence: ['告警证据与复核', '写明触发帧、前后帧和复核依据；无告警时说明原因。'],
  evaluation: ['误报、漏报与延迟', '说明人工区间、评估结果及遮挡、短停或重复对结果的影响。'],
};
const STEPS = [
  {title:'载入检测序列', subtitle:'确认数据来源和时间', tab:'source', instruction:'载入教学序列，或导入设备检测结果。核对画面尺寸、摄像头标识与采样时间。', criteria:'当前序列已载入，能回查原始帧号。'},
  {title:'设置警戒区', subtitle:'配置 ROI 与连续帧规则', tab:'zone', instruction:'在画面中划定限制区域。用人员检测框的底边中点判断是否进入，再设置确认帧数和解除条件。', criteria:'保存当前序列的警戒区、置信度和连续帧参数。'},
  {title:'运行与逐帧回放', subtitle:'检查占用、确认和解除', tab:'replay', instruction:'运行规则，使用播放、步进和滑块核对边界点、占用计数、触发帧和清空过程。', criteria:'使用当前源数据和当前规则生成一次回放结果。'},
  {title:'复核告警证据', subtitle:'回看前后帧并记录结论', tab:'events', instruction:'查看告警触发前、触发和触发后的检测框与落点。选择复核结论并填写依据。', criteria:'保存至少一个告警的复核记录，或记录无告警序列的检查结果。'},
  {title:'评估误报与漏报', subtitle:'对照人工区间与采样时间', tab:'evaluation', instruction:'用人工标注区间评估告警。教学场景可比较边界、短停、遮挡和多人占用，导入序列可填写实际区间。', criteria:'当前运行有标注评估，能核对误报、漏报和确认延迟。'},
  {title:'实验报告与提交', subtitle:'保存规则、证据和评价', tab:'report', instruction:'整理警戒区、序列、触发依据及场景评估，说明本次结果适用的条件。', criteria:'完成前五步并填写姓名、学号和四项实验记录。'},
];
let state;
let draft;
let tab = 'source';
let view = 'lab';
let draftVersion = 0;
let savedVersion = 0;
let saveTimer;
let sending = false;
const percent = value => Number.isFinite(value) ? `${(value * 100).toFixed(1)}%` : '—';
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
  $('#stat-checks').innerHTML = `${(state.source?.frame_count || 0)} <small>帧</small>`;
  $('#stat-commands').textContent = state.run ? state.run.result.events.length + ' 次' : '—';
  const dirty = savedVersion !== draftVersion;
  $('#stat-save').textContent = dirty ? '正在保存' : state.progress.submitted ? '已提交' : state.revision ? '草稿已保存' : '待开始';
  $('#save-time').textContent = state.revision ? dateText(state.updated_at) : '开始实训后自动保存';
  $('#steps-count').textContent = `${done} / 6`;
  $('#record-count').textContent = state.submissions.length;
  $('#host-label').textContent = '生产安全监控';
  $('#sidebar-host').textContent = state.source ? kind(state.source) + ' · ' + state.source.camera_id : '等待检测序列';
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

const config = () => state.source?.config;
const kind = source => source.kind === 'import' ? '导入检测数据' : '教学生成';
const milliseconds = time => Number.isFinite(time) ? `${time.toLocaleString('zh-CN')} ms` : '—';
const relativeTime = time => `${(time / 1000).toFixed(3)} s`;
const matchLabel = {matched:'命中标注', false_alarm:'区间外告警', duplicate:'重复告警', unlabeled:'待人工核对'};
const reviewLabel = {confirmed:'确认入区', false_alarm:'核为误报', needs_followup:'需进一步核对'};
const closeLabel = {clear:'连续空帧解除', gap:'采样中断', sequence_end:'序列结束时未解除'};
const frameLabel = {clear:'清空', candidate:'待确认', alarm:'告警中'};
let sequence;
let index = 0;
let selectedEvent;
let roiDraft;
let drag;
let replayTimer;
let playing = false;
const clips = new Map();

async function syncSequence() {
  if (sequence?.id === state.source?.id) return;
  stopPlaying();
  sequence = state.source ? {...await request(API + 'sources/' + state.source.id), id: state.source.id} : null;
  roiDraft = config()?.roi.slice();
  index = 0;
  selectedEvent = null;
}

function sourceView() {
  const source = state.source;
  return `<div class="content-heading"><h3>选择人员检测序列</h3></div>
    <div class="safety-sources">
      <div><strong>基础连续入区</strong><p>同一人员连续进入警戒区，练习从落点到告警的完整链路。</p><button class="button primary" data-demo="basic">载入基础教学序列</button></div>
      <div><strong>边界、短停与遮挡</strong><p>比较边界停留、短暂经过、多人、遮挡和误检。</p><button class="button" data-demo="challenge">载入边界与遮挡序列</button></div>
    </div>
    ${source ? `<div class="model-spec"><strong>${esc(source.name)}</strong> · ${kind(source)} · ${esc(source.camera_id)}
      <br>${source.width} × ${source.height} px · ${source.frame_count} 帧 · ${source.time_basis === 'timestamps' ? '逐帧时间戳' : `${source.fps} FPS 换算`}
      · ${source.truth === null ? '待人工标注' : `${source.truth.length} 个已标注占用区间`}</div>
      <div class="toolbar"><button class="button primary" data-goto="1">设置警戒区</button>
      <a class="button" href="${API}sources/${source.id}/download">${icon('download')}下载当前序列 JSON</a></div>` : ''}
    ${state.sources.length > 1 ? `<label class="saved-sequences">已保存的序列<select id="source-select">${state.sources.map(item => `<option value="${item.id}" ${item.id === source?.id ? 'selected' : ''}>${esc(item.name)} · ${item.frame_count} 帧</option>`).join('')}</select></label>` : ''}
    <details class="safety-details"><summary>导入教师或设备的检测 JSON</summary>
      <form id="source-import" class="safety-form">
        <label>检测 JSON<input name="file" type="file" accept=".json,application/json" required></label>
        <label>原画宽度（无 width 时）<input name="width" type="number" min="1" max="8192" placeholder="640"></label>
        <label>原画高度（无 height 时）<input name="height" type="number" min="1" max="8192" placeholder="480"></label>
        <label>帧率（无时间戳时）<input name="fps" type="number" min=".05" max="240" step="any" placeholder="5"></label>
        <button type="submit" class="button primary">导入检测序列</button>
      </form>
      <p class="algorithm-help">最多 500 帧。每帧提供 frame_id 和 boxes，人员类别用 person，坐标为原画像素 [x1,y1,x2,y2]。可随序列提供 timestamp_ms 或 FPS、camera_id 和人工占用区间 truth。无检测框的帧用空数组保留。</p>
    </details>
    ${hint('此页接收已生成的检测结果，平台在本地执行警戒区规则。教学框为预设场景，导入结果来自你使用的检测器。')}`;
}

function canvas(indexValue, type = 'main') {
  const source = state.source;
  const scale = Math.min(1, 800 / Math.max(source.width, source.height));
  return `<canvas class="safety-canvas ${type === 'zone' ? 'can-draw' : ''}" width="${Math.max(1, Math.round(source.width * scale))}"
    height="${Math.max(1, Math.round(source.height * scale))}"
    data-frame-canvas="${indexValue}" data-canvas-type="${type}" role="img" aria-label="第 ${sequence.frames[indexValue].frame_id} 帧警戒区、检测框和人员落点示意"></canvas>`;
}

function zone() {
  if (!sequence) return empty('先到检测序列载入教学数据或导入检测结果。');
  const start = Math.max(0, sequence.frames.findIndex(frame => frame.boxes.some(box => box.label === 'person')));
  const settings = config();
  return `<div class="content-heading"><h3>设置警戒区和连续帧规则</h3></div>
    <p class="algorithm-help">在示意图上拖画矩形，或填写原画像素坐标。人员框底边中点落在警戒区边界或内部，且置信度达到阈值时，记为一帧占用。</p>
    <div class="safety-stage">${canvas(start, 'zone')}<div class="safety-legend"><span><i></i>警戒区</span><span><i></i>人员落点</span></div></div>
    <form id="zone-form" class="safety-form">
      ${['左边界','上边界','右边界','下边界'].map((label,i) => `<label>${label}（px）<input name="roi_${i}" type="number" min="0" max="${i%2 ? state.source.height : state.source.width}" step="any" value="${roiDraft[i]}" required></label>`).join('')}
      <label>最低置信度<input name="threshold" type="number" min="0" max="1" step="any" value="${settings.threshold}" required></label>
      <label>连续确认（帧）<input name="hold_frames" type="number" min="1" max="30" step="1" value="${settings.hold_frames}" required></label>
      <label>连续解除（帧）<input name="clear_frames" type="number" min="1" max="30" step="1" value="${settings.clear_frames}" required></label>
      <label>最大采样间隔（ms）<input name="max_gap_ms" type="number" min="1" max="60000" step="1" value="${settings.max_gap_ms}" required></label>
      <button class="button primary" type="submit">保存警戒区与规则</button>
    </form>
    <p id="zone-saved" class="image-caption">${state.source.configured ? '当前规则已保存。' : '请保存本序列的规则。'} 超过最大间隔时清除连续计数。</p>
    ${state.source.configured ? '<button class="button" data-goto="2">进入逐帧回放</button>' : ''}`;
}

function replay() {
  if (!sequence) return empty('请先选择检测序列。');
  const source = state.source;
  const run = state.run;
  const markers = run?.result.frames || sequence.frames.map(() => ({state:'clear'}));
  return `<div class="content-heading"><h3>逐帧核对人员落点与告警</h3><button class="button primary" data-action="run" ${disabled(!source.configured)}>运行告警规则</button></div>
    <p class="algorithm-help">${source.kind === 'import' ? '缺少原视频时显示检测框示意图。可选择同机位本地视频，与序列时间对照。' : '教学示意图按预设检测框绘制，可暂停检查人员落点、占用帧数和告警触发。'}</p>
    ${source.kind === 'import' ? '<label class="saved-sequences">选择原视频（仅本机预览）<input id="clip-file" type="file" accept="video/*"></label><p id="clip-status" class="image-caption"></p>' : ''}
    <div class="safety-stage" id="replay-stage">${canvas(index)}</div>
    <div class="replay-control">
      <button class="button" data-frame-step="-1" aria-label="上一帧">上一帧</button>
      <button class="button" id="play-frames" data-action="play">播放</button>
      <button class="button" data-frame-step="1" aria-label="下一帧">下一帧</button>
      <strong id="frame-clock"></strong>
      <input id="frame-slider" type="range" min="0" max="${source.frame_count-1}" value="${index}" aria-label="回放帧">
      <div class="frame-track" aria-hidden="true">${markers.map(frame => `<span class="${frame.state}"></span>`).join('')}</div>
    </div>
    <div id="frame-info"></div>`;
}

function eventTable(run) {
  return `<div class="table-wrap"><table class="data-table safety-table"><thead><tr><th>告警</th><th>触发帧 / 时间</th><th>确认用时</th><th>解除</th><th>标注与复核</th></tr></thead>
    <tbody>${run.result.events.map(event => `<tr><td><button class="text-button" data-event="${event.id}">${event.id}</button></td>
      <td>#${event.trigger_frame} · ${relativeTime(event.trigger_ms)}</td><td>${milliseconds(event.rule_delay_ms)}</td>
      <td>${event.close_frame === null ? '' : `#${event.close_frame} · `}${closeLabel[event.close_reason]}</td>
      <td>${matchLabel[event.match]}<small>${reviewLabel[run.reviews[event.id]?.status] || '未复核'}</small></td></tr>`).join('')}</tbody></table></div>`;
}

function events() {
  const run = state.run;
  if (!run) return empty('请先保存规则并运行告警。');
  const alerts = run.result.events;
  const event = alerts.find(item => item.id === selectedEvent) || alerts[0];
  const review = event ? run.reviews[event.id] : null;
  const evidence = !event ? '' : `<h4 class="safety-title">${event.id} · 摄像头 ${esc(run.camera_id)}</h4>
    <p class="image-caption">首次检测 #${event.start_frame} · 确认 #${event.trigger_frame} · 触发时区内 ${event.people_at_trigger} 人 · ${matchLabel[event.match]}</p>
    <div class="safety-evidence">${[[event.before_index,'触发前'],[event.trigger_index,'触发帧'],[event.after_index,'触发后']].map(([i,label]) =>
      `<figure>${canvas(i,'evidence')}<figcaption>${label} · #${sequence.frames[i].frame_id} · ${relativeTime(sequence.frames[i].timestamp_ms)}</figcaption>
      <button class="text-button" data-jump="${i}">跳转回放</button></figure>`).join('')}</div>`;
  return `<div class="content-heading"><h3>回看证据并记录人工复核</h3><a class="button" href="${API}events.csv">${icon('download')}导出告警 CSV</a></div>
    ${event ? eventTable(run) + evidence : empty('当前规则没有生成告警。请回看序列，记录为什么未触发。')}
    <form class="safety-form review-form" id="review-form" data-event-id="${event?.id || ''}">
      ${event ? `<label>复核结论<select name="status">${Object.entries(reviewLabel).map(([key,label]) =>
        `<option value="${key}" ${review?.status === key ? 'selected' : ''}>${label}</option>`).join('')}</select></label>` : ''}
      <label>${event ? '复核依据或处理说明' : '无告警复核说明'}<textarea name="note" required maxlength="1000">${esc(review?.note || run.no_alert_note)}</textarea></label>
      <button type="submit" class="button primary">保存复核记录</button></form>`;
}

function metrics(run) {
  const values = run?.result.metrics;
  if (!values) return empty('运行规则并提供人工进入区间后，页面会计算误报、漏报和确认延迟。');
  return `<div class="metric-row safety-metrics">
    ${metric('人工占用区间',values.actual,'个')}${metric('规则告警',values.alerts,'次')}${metric('命中区间',values.matched,'个')}
    ${metric('误报告警',values.false_alarms,'次')}${metric('漏报区间',values.missed,'个')}${metric('平均告警延迟',milliseconds(values.mean_delay_ms))}
    </div>
    <p class="algorithm-help">按触发帧是否落在人工区间内匹配，每个区间只匹配首个告警。区间外及重复告警统计为误报。平均延迟为已命中告警相对人工进入帧的时间差。</p>
    ${values.missed_ranges.length ? `<p class="image-caption">漏报区间 ${values.missed_ranges.map(row => `#${row.start_frame}–#${row.end_frame}`).join('、')}</p>` : ''}`;
}

function evaluation() {
  if (!state.source) return empty('请先选择检测序列。');
  const source = state.source;
  const history = state.runs.filter(item => item.source_id === source.id).slice().reverse();
  const text = (source.truth || []).map(row => `${row.start_frame},${row.end_frame}`).join('\n');
  return `<div class="content-heading"><h3>比较规则设置的误报、漏报和延迟</h3>
    <button class="button" data-goto="1">调整规则</button></div>
    ${source.kind === 'import' ? `<form class="safety-form review-form" id="truth-form"><label>人工占用区间（开始帧,结束帧）
    <textarea name="intervals" spellcheck="false" placeholder="例如 2,6">${text}</textarea></label>
    <button class="button" type="submit">保存人工区间</button></form><p class="algorithm-help">每行填写一段，首尾帧均计入。空白保存表示已确认整个序列无人入区。保存后重新运行规则。</p>` :
      `<p class="algorithm-help">教学标注按默认警戒区定义。改变区域位置后，偏差也可能来自标注范围不一致。默认教学场景可用来比较连续帧数和置信度阈值。</p>`}
    ${source.truth === null ? '<p class="image-caption">当前序列未标注。</p>' : `<p class="image-caption">已标注 ${source.truth.length} 个占用区间 ${source.truth.map(row => `#${row.start_frame}–#${row.end_frame}`).join('、')}</p>`}
    ${metrics(state.run)}
    ${source.kind === 'basic' ? '<div class="toolbar"><button class="button" data-demo="challenge">尝试边界与遮挡序列</button></div>' : ''}
    ${history.length ? `<h4 class="safety-title">当前序列的运行记录</h4><div class="table-wrap"><table class="data-table safety-table">
      <thead><tr><th>规则</th><th>确认 / 解除帧</th><th>告警</th><th>误报 / 漏报</th><th>平均延迟</th></tr></thead><tbody>
      ${history.map(row => `<tr><td><button class="text-button" data-run-history="${row.id}">${row.id === state.run?.id ? '当前 · ' : ''}置信度 ${row.config.threshold}</button>
        <small>ROI ${row.config.roi.join('、')} · 最大间隔 ${row.config.max_gap_ms} ms</small></td>
        <td>${row.config.hold_frames} / ${row.config.clear_frames}</td><td>${row.event_count}</td>
        <td>${row.metrics ? `${row.metrics.false_alarms} / ${row.metrics.missed}` : '待标注'}</td><td>${milliseconds(row.metrics?.mean_delay_ms)}</td></tr>`).join('')}
      </tbody></table></div>` : ''}`;
}

function reportView() {
  const labels = {name:'姓名 *', student_id:'学号 *', group:'小组'};
  return `<div class="content-heading"><h3>整理生产安全监控报告</h3><span id="draft-label" class="muted">草稿已保存</span></div>
    <div class="student-grid">${Object.entries(labels).map(([key,label]) => `<label for="profile-${key}">${label}<input id="profile-${key}" data-section="profile" data-field="${key}" value="${esc(draft.profile[key])}" maxlength="10000"></label>`).join('')}</div>
    ${metrics(state.run)}
    <div class="algorithm-notes">${Object.entries(NOTES).map(([key,[title,placeholder]]) => `<label for="note-${key}">${title} *<textarea id="note-${key}" data-section="notes" data-field="${key}" placeholder="${placeholder}" maxlength="10000">${esc(draft.notes[key])}</textarea></label>`).join('')}</div>
    <div class="toolbar"><button class="button" data-action="save">保存草稿</button><button class="button primary" id="submit-report" data-action="submit" disabled>提交实验报告</button></div>`;
}

function draw(canvasEl, frameIndex, box, allowVideo) {
  const source = state.source;
  const frame = sequence.frames[frameIndex];
  const ctx = canvasEl.getContext('2d');
  const width = source.width;
  const height = source.height;
  ctx.setTransform(canvasEl.width / width, 0, 0, canvasEl.height / height, 0, 0);
  const clip = clips.get(source.id);
  const video = clip?.video;
  const target = frame.timestamp_ms / 1000;
  ctx.fillStyle = '#263547';
  ctx.fillRect(0,0,width,height);
  if (allowVideo && video?.readyState >= 2 && !video.seeking && Math.abs(video.currentTime-target) < .08) {
    ctx.drawImage(video, 0, 0, width, height);
  } else {
    ctx.fillStyle = '#35485d';
    ctx.fillRect(0,height*.38,width,height*.62);
    ctx.strokeStyle = '#536a82';
    ctx.lineWidth = width/350;
    for (const fraction of [.13,.87]) {
      ctx.beginPath();
      ctx.moveTo(width*fraction,height);
      ctx.lineTo(width*(.5+(fraction-.5)*.45),height*.38);
      ctx.stroke();
    }
    for (const fraction of [.46,.59,.77,.96]) {
      ctx.beginPath();
      ctx.moveTo(0,height*fraction);
      ctx.lineTo(width,height*fraction);
      ctx.stroke();
    }
  }
  const tick = width/320;
  const row = state.run?.result.frames[frameIndex];
  const [left,top,right,bottom] = box;
  ctx.fillStyle = row?.state === 'alarm' ? '#d6534b38' : '#45a4ff28';
  ctx.strokeStyle = row?.state === 'alarm' ? '#ff8276' : '#81c6ff';
  ctx.lineWidth = tick*1.35;
  ctx.fillRect(left,top,right-left,bottom-top);
  ctx.strokeRect(left,top,right-left,bottom-top);
  for (const [i,item] of frame.boxes.entries()) {
    const [x1,y1,x2,y2] = item.coordinate;
    const person = item.label === 'person';
    const inside = row?.inside.includes(i);
    ctx.strokeStyle = inside ? '#ffd394' : person ? '#8ae3be' : '#99aabf';
    ctx.lineWidth = tick;
    ctx.strokeRect(x1,y1,x2-x1,y2-y1);
    if (person) {
      ctx.fillStyle = '#ffd394';
      ctx.beginPath();
      ctx.arc((x1+x2)/2,y2,tick*2.25,0,Math.PI*2);
      ctx.fill();
    }
  }
  ctx.font = `${tick*8}px sans-serif`;
  ctx.fillStyle = '#e5eef9';
  ctx.fillText(`#${frame.frame_id}  ·  ${relativeTime(frame.timestamp_ms)}`,tick*10,tick*15);
}

function drawAll() {
  if (!sequence) return;
  document.querySelectorAll('[data-frame-canvas]').forEach(element => {
    const zone = element.dataset.canvasType === 'zone';
    draw(element, Number(element.dataset.frameCanvas), zone ? roiDraft : config().roi, element.dataset.canvasType === 'main');
  });
}

function frameDetails() {
  const frame = sequence.frames[index];
  const row = state.run?.result.frames[index];
  const table = frame.boxes.length ? `<div class="table-wrap"><table class="data-table safety-table"><thead><tr><th>检测类别</th><th>置信度</th><th>底边中点 (x, y)</th><th>规则判断</th></tr></thead>
    <tbody>${frame.boxes.map((box,i) => `<tr><td>${esc(box.label)}</td><td>${percent(box.score)}</td>
      <td>(${((box.coordinate[0]+box.coordinate[2])/2).toFixed(1)}, ${box.coordinate[3]})</td><td>${row ? row.inside.includes(i) ? '计入占用' : '未计入' : '待运行规则'}</td></tr>`).join('')}</tbody></table></div>`
    : '<p class="image-caption">此帧没有检测框。</p>';
  return `<p class="frame-summary" role="status">${row ? `${frameLabel[row.state]} · 连续占用 ${row.streak} 帧 · 区内 ${row.inside.length} 人` : '待运行规则'}
    ${row?.event_id ? ` · 触发 ${row.event_id}` : ''}${row?.gap_reset ? ' · 采样中断，计数已重置' : ''}
    ${frame.image ? `<small>原始帧 ${esc(frame.image)}</small>` : ''}</p>${table}`;
}

function updateFrame() {
  if (tab !== 'replay' || !sequence || !$('#frame-slider')) return;
  const frame = sequence.frames[index];
  const canvasEl = $('#replay-stage canvas');
  canvasEl.dataset.frameCanvas = index;
  canvasEl.setAttribute('aria-label', `第 ${frame.frame_id} 帧警戒区、检测框和人员落点`);
  $('#frame-slider').value = index;
  $('#frame-clock').textContent = `第 ${frame.frame_id} 帧 · ${relativeTime(frame.timestamp_ms)}`;
  $('#play-frames').textContent = playing ? '暂停' : '播放';
  $('#frame-info').innerHTML = frameDetails();
  const clip = clips.get(state.source.id);
  if (clip?.video.readyState >= 1 && frame.timestamp_ms/1000 < clip.video.duration) {
    if (Math.abs(clip.video.currentTime-frame.timestamp_ms/1000) >= .04) clip.video.currentTime = frame.timestamp_ms/1000;
  }
  if ($('#clip-status')) $('#clip-status').textContent = clip ? `${clip.name} · 按序列时间定位，超出视频时间时显示示意图` : '';
  drawAll();
}

function stopPlaying() {
  clearTimeout(replayTimer);
  playing = false;
}

function tick() {
  updateFrame();
  if (!playing) return;
  if (index >= sequence.frames.length - 1) {
    stopPlaying();
    updateFrame();
    return;
  }
  const delay = sequence.frames[index+1].timestamp_ms-sequence.frames[index].timestamp_ms;
  replayTimer = setTimeout(() => { index += 1; tick(); }, Math.max(40, Math.min(1800, delay)));
}

function renderWork() {
  const views = {source: sourceView, zone, replay, events, evaluation, report: reportView};
  $('#work-content').innerHTML = views[tab]();
  document.querySelectorAll('[data-tab]').forEach(button => {
    const active = button.dataset.tab === tab;
    button.disabled = false;
    button.classList.toggle('active', active);
    button.setAttribute('aria-selected', String(active));
    button.tabIndex = active ? 0 : -1;
  });
  if (tab === 'replay') updateFrame();
  else drawAll();
  updateSummary();
}

function renderRecords() {
  $('#records-content').innerHTML = state.submissions.length ? state.submissions.slice().reverse().map((item, index) => `<div class="record-card"><div><strong>任务 7 · 生产安全监控报告 ${state.submissions.length - index}</strong><p>${dateText(item.time)} · 版本 ${item.revision} · 本地提交快照</p></div><a class="button" href="${API}submissions/${item.id}">${icon('download')}下载报告</a></div>`).join('') : empty('尚未提交报告。完成实训并填写报告后，本页显示保存的提交版本。');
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
  stopPlaying();
  await saveDraft();
  state = await post(API + 'state', {active_step: step});
  await syncSequence();
  tab = STEPS[step].tab;
  render();
}

async function mutate(action, values, message) {
  if (sending) return;
  sending = true;
  try {
    await saveDraft();
    state = await post(API + action, values);
    await syncSequence();
    if (action === 'config') roiDraft = config().roi.slice();
    if (action === 'run') {
      const event = state.run.result.events[0];
      selectedEvent = event?.id;
      if (event) index = event.trigger_index;
    }
    if (message) toast(message);
  } finally {
    sending = false;
    render();
  }
}

const sourceBody = values => ({source_id: state.source.id, ...values});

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
      stopPlaying();
      await saveDraft();
      view = button.dataset.view;
      render();
    }
    if (button.dataset.demo) {
      await mutate('demo', {scenario: button.dataset.demo}, '已载入教学序列。');
      if (tab !== 'source') await switchStep(1);
    }
    if (button.dataset.event) {
      selectedEvent = button.dataset.event;
      renderWork();
    }
    if (button.dataset.runHistory) {
      const run = await request(API + 'runs/' + button.dataset.runHistory);
      $('#dialog-title').textContent = '历史运行证据';
      $('#dialog-meta').textContent = dateText(run.time) + ' · ' + run.camera_id;
      $('#dialog-output').textContent = JSON.stringify({
        config: run.config, truth: run.truth, metrics: run.result.metrics,
        events: run.result.events, reviews: run.reviews, no_alert_note: run.no_alert_note,
      }, null, 2);
      $('#check-dialog').showModal();
    }
    if (button.id === 'close-dialog') $('#check-dialog').close();
    if (button.dataset.jump !== undefined) {
      index = Number(button.dataset.jump);
      await switchStep(2);
    }
    if (button.dataset.frameStep) {
      stopPlaying();
      index = Math.max(0, Math.min(sequence.frames.length - 1, index + Number(button.dataset.frameStep)));
      updateFrame();
    }
    if (button.dataset.action === 'play') {
      if (playing) {
        stopPlaying();
        updateFrame();
      } else {
        if (index === sequence.frames.length - 1) index = 0;
        playing = true;
        tick();
      }
    }
    if (button.dataset.action === 'run') {
      stopPlaying();
      await mutate('run', sourceBody({}), '告警规则运行完成。');
    }
    if (button.dataset.action === 'save') {
      await saveDraft();
      toast('实验草稿已保存。');
    }
    if (button.dataset.action === 'submit') await mutate('submit', {}, '任务7报告已提交，可在实验记录中下载。');
  } catch (error) {
    toast(error.message, true);
  }
});

document.addEventListener('input', event => {
  if (!state) return;
  const element = event.target;
  if (element.id === 'frame-slider') {
    stopPlaying();
    index = Number(element.value);
    updateFrame();
  }
  if (element.form?.id === 'zone-form') {
    const inputs = element.form.elements;
    const values = [0,1,2,3].map(i => inputs[`roi_${i}`].valueAsNumber);
    if (values.every(Number.isFinite)) {
      roiDraft = values;
      drawAll();
    }
    $('#zone-saved').textContent = '参数已调整，请保存后运行。';
  }
  if (!element.dataset.section) return;
  draft[element.dataset.section][element.dataset.field] = element.value;
  draftVersion += 1;
  updateSummary();
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => saveDraft().catch(error => toast(error.message, true)), 700);
});

function openClip(file) {
  if (!file || !state.source) return;
  if (file.type && !file.type.startsWith('video/')) throw new Error('请选择原始视频文件。');
  const sourceId = state.source.id;
  const ratio = state.source.width / state.source.height;
  const previous = clips.get(sourceId);
  if (previous) URL.revokeObjectURL(previous.url);
  const video = document.createElement('video');
  video.muted = true;
  video.preload = 'auto';
  const url = URL.createObjectURL(file);
  clips.set(sourceId, {video, url, name:file.name});
  video.addEventListener('loadeddata', () => { if (state.source?.id === sourceId) updateFrame(); });
  video.addEventListener('seeked', () => { if (state.source?.id === sourceId) drawAll(); });
  video.addEventListener('error', () => {
    if (clips.get(sourceId)?.video !== video) return;
    clips.delete(sourceId);
    URL.revokeObjectURL(url);
    if (state.source?.id === sourceId) {
      updateFrame();
      toast('当前浏览器无法解码该视频，继续显示检测框示意图。', true);
    }
  });
  video.addEventListener('loadedmetadata', () => {
    if (clips.get(sourceId)?.video !== video) return;
    if (Math.abs(video.videoWidth / video.videoHeight / ratio - 1) > .02) {
      clips.delete(sourceId);
      URL.revokeObjectURL(url);
      if (state.source?.id === sourceId) {
        updateFrame();
        toast('视频与检测画面宽高比不同，请选择对应原视频。', true);
      }
    }
  });
  video.src = url;
  updateFrame();
}

document.addEventListener('change', async event => {
  try {
    if (event.target.id === 'source-select') {
      await mutate('select', {source_id:event.target.value}, '已切换序列。');
    }
    if (event.target.id === 'clip-file') openClip(event.target.files[0]);
  } catch (error) {
    toast(error.message, true);
  }
});

function point(canvasEl, event) {
  const rect = canvasEl.getBoundingClientRect();
  return [Math.min(state.source.width, Math.max(0, Math.round((event.clientX-rect.left)/rect.width*state.source.width))),
          Math.min(state.source.height, Math.max(0, Math.round((event.clientY-rect.top)/rect.height*state.source.height)))];
}

document.addEventListener('pointerdown', event => {
  if (event.target.dataset.canvasType !== 'zone' || event.button !== 0) return;
  const canvasEl = event.target;
  drag = {pointer:event.pointerId, start:point(canvasEl,event), previous:roiDraft.slice()};
  canvasEl.setPointerCapture(event.pointerId);
});

document.addEventListener('pointermove', event => {
  if (event.target.dataset.canvasType !== 'zone' || event.pointerId !== drag?.pointer) return;
  const [x,y] = point(event.target,event);
  const [a,b] = drag.start;
  roiDraft = [Math.min(a,x), Math.min(b,y), Math.max(a,x), Math.max(b,y)];
  drawAll();
});

function finishDrag(event) {
  if (event.pointerId !== drag?.pointer) return;
  if (event.type === 'pointercancel' || roiDraft[0] >= roiDraft[2] || roiDraft[1] >= roiDraft[3]) roiDraft = drag.previous;
  drag = null;
  const form = $('#zone-form');
  if (!form) return;
  roiDraft.forEach((value,i) => { form.elements[`roi_${i}`].value = value; });
  $('#zone-saved').textContent = '区域已调整，请保存后运行。';
  drawAll();
}
document.addEventListener('pointerup', finishDrag);
document.addEventListener('pointercancel', finishDrag);

document.addEventListener('submit', async event => {
  const form = event.target;
  if (!['source-import','zone-form','truth-form','review-form'].includes(form.id)) return;
  event.preventDefault();
  if (sending) return;
  try {
    const fields = form.elements;
    if (form.id === 'source-import') {
      const file = fields.file.files[0];
      if (!file || file.size > 1_700_000) throw new Error('请选择 1.7 MB 内的检测 JSON。');
      let input;
      try { input = JSON.parse((await file.text()).replace(/^\uFEFF/, '')); }
      catch (_) { throw new Error('检测 JSON 无法解析。'); }
      await mutate('import', {sequence:input, name:file.name.slice(0,100), width:fields.width.valueAsNumber,
                              height:fields.height.valueAsNumber, fps:fields.fps.valueAsNumber}, '已载入检测序列。');
    } else if (form.id === 'zone-form') {
      const value = name => fields[name].valueAsNumber;
      await mutate('config', sourceBody({config:{roi:[0,1,2,3].map(i=>value(`roi_${i}`)), threshold:value('threshold'),
                   hold_frames:value('hold_frames'), clear_frames:value('clear_frames'),
                   max_gap_ms:value('max_gap_ms')}}), '警戒区及规则已保存。');
    } else if (form.id === 'truth-form') {
      const truth = fields.intervals.value.split(/\r?\n/).filter(line => line.trim()).map(line => {
        const match = /^\s*(\d+)\s*[,，]\s*(\d+)\s*$/.exec(line);
        if (!match) throw new Error('每行填写开始帧,结束帧，例如 2,6。');
        return {start_frame:Number(match[1]), end_frame:Number(match[2])};
      });
      await mutate('truth', sourceBody({truth}), '人工占用区间已保存，请重新运行规则。');
    } else {
      await mutate('review', sourceBody({run_id:state.run.id, event_id:form.dataset.eventId || null,
                   status:fields.status?.value, note:fields.note.value}), '复核记录已保存。');
    }
  } catch (error) {
    toast(error.message, true);
  }
});

document.addEventListener('keydown', event => {
  if (!event.target.dataset.tab || !['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
  event.preventDefault();
  const tabs = [...document.querySelectorAll('[data-tab]')];
  const offset = tabs.indexOf(event.target);
  const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1
    : (offset + (event.key === 'ArrowLeft' ? -1 : 1) + tabs.length) % tabs.length;
  tabs[next].click();
  tabs[next].focus();
});

$('#export-report').addEventListener('click', async event => {
  event.preventDefault();
  try {
    await saveDraft();
    window.location.href = API + 'export';
  } catch (error) {
    toast(error.message, true);
  }
});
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
  tab = STEPS[state.active_step].tab;
  await syncSequence();
  render();
}
init().catch(error => {
  $('#work-content').innerHTML = empty('无法连接实训服务，请确认本地服务正在运行。');
  toast(error.message, true);
});

