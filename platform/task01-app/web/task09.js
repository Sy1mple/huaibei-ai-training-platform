const {$, escapeHtml: esc, icon, dateText, paintIcons, toast, request, post} = window.EdgeLab;
const API = '/api/task09/';
const NOTES = {
  knowledge: ['知识库和阈值', '记录 FAQ 版本、原句与改写句得分、转人工结果。'],
  wake: ['唤醒、转写和播报', '记录正负样本、唤醒结果、转写及播报反馈。'],
  comparison: ['降噪效果', '比较同一问句原始与降噪后的字符错误率、耗时和声音。'],
  deployment: ['端侧部署与离线测试', '记录实际服务主机、模型、设备和连接方式，以及已验证的运行条件。'],
};
const STEPS = [
  {title:'维护产品知识库', subtitle:'查看字段、添加 FAQ', tab:'knowledge', instruction:'检查标准问句、同义问句和答复。新增或编辑一条 FAQ，保存后对照版本号。', criteria:'知识库有一条可追溯的修改记录。'},
  {title:'验证文本问答', subtitle:'比较匹配分数与转人工', tab:'query', instruction:'运行原问句、改写句及无关问题，再调整阈值运行对照。低于阈值时提示转人工。', criteria:'当前版本已测试标准问句、改写和无关问题。'},
  {title:'准备语音样本', subtitle:'保留原始 WAV 与标注', tab:'capture', instruction:'载入教学录音，或分别录制唤醒词和业务问句。准备一段不含唤醒词的语音或噪声作为负样本。', criteria:'已保存唤醒录音和业务问句录音。'},
  {title:'验证唤醒与答复', subtitle:'执行离线转写、检索和播报', tab:'voice', instruction:'先验证无关语音是否误触发，再使用正样本唤醒并识别业务问句。播放合成答复，核对转写、匹配和服务端日志。', criteria:'已用一个负样本测试，并成功运行一次唤醒、转写和检索。'},
  {title:'比较降噪前后', subtitle:'用同一音频核对字符错误率', tab:'compare', instruction:'选带噪业务问句，填写人工文本，比较同一段音频两次转写的字符错误率和耗时。回放两段音频检查失真。', criteria:'同一录音已有原始、处理后和人工文本的对照记录。'},
  {title:'整理实验报告', subtitle:'提交本组实训证据', tab:'report', instruction:'整理知识库版本、唤醒与转写、降噪对照、服务主机与离线实验条件。', criteria:'完成前五步、播放一次客服答复并填完报告。'},
];
let state, draft;
let tab = 'knowledge';
let view = 'lab';
let draftVersion = 0;
let savedVersion = 0;
let saveTimer;
let saveFlight;
let sending = false;
const disabled = condition => condition ? 'disabled' : '';
function updateSummary() {
  const done = state.progress.steps.filter(Boolean).length;
  $('#stat-progress').innerHTML = `${done} <small>/ 6 步</small>`;
  $('#mini-progress').style.width = `${done / 6 * 100}%`;
  $('#stat-checks').innerHTML = `${state.knowledge.length} <small>条</small>`;
  $('#stat-commands').textContent = state.counts.voices + ' 次';
  const dirty = savedVersion !== draftVersion;
  $('#stat-save').textContent = dirty ? '正在保存' : state.progress.submitted ? '已提交' : state.revision ? '草稿已保存' : '待开始';
  $('#save-time').textContent = state.revision ? dateText(state.updated_at) : '开始实训后自动保存';
  $('#steps-count').textContent = `${done} / 6`;
  $('#record-count').textContent = state.submissions.length;
  $('#host-label').textContent = '本地智能客服';
  $('#sidebar-host').textContent = state.engine.asr_configured ? '本地中文识别' : '文本问答可用';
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

const kindName = {exact:'原问句', paraphrase:'改写句', unrelated:'无关问题', manual:'自定义'};
const audioSource = {demo:'教学音频', upload:'导入 WAV', browser:'历史浏览器录音（仅旧记录）', edge:'端侧麦克风'};
const changeName = {add:'新增', edit:'编辑', import:'导入'};
const settings = {threshold:'.30', question:'如何查询产品保修期限'};
let faqId = '';
let wakeId = '';
let questionId = '';
let compareId = '';
let compareReference = '';
let currentVoiceId = '';
let recordingDraft = {role:'wake', expected:'', reference:''};
let mic;
let requestingMic = false;

const brief = hash => esc(hash.slice(0,12));
const percent = value => value == null ? '—' : (value * 100).toFixed(1) + '%';
const cerText = result => result ? `${percent(result.rate)}（${result.edits}/${result.characters}）` : '待人工文本';
const linkAudio = id => API + 'audio/' + id;
const tag = (text, good) => `<span class="badge ${good ? 'success' : 'neutral'}">${text}</span>`;
const currentVoice = () => state.voices.find(row => row.id === currentVoiceId) || state.voices.at(-1);
const replyLabel = value => value ? '自动答复' : '转人工提示';

function knowledgeView() {
  const selected = state.knowledge.find(row => row.id === faqId);
  const last = state.changes.at(-1);
  return `<div class="content-heading"><h3>产品 FAQ</h3><a href="${API}knowledge" class="button">${icon('download')}下载知识库 JSON</a></div>
    <div class="service-subheading"><span>版本 <code>${brief(state.knowledge_version)}</code></span><span>${state.knowledge.length} 条 FAQ</span></div>
    <div class="table-wrap"><table class="data-table service-table"><thead><tr><th>编号</th><th>标准问句 / 同义问句</th><th>答复</th><th></th></tr></thead>
    <tbody>${state.knowledge.map(row => `<tr><td><code>${esc(row.id)}</code></td><td><strong>${esc(row.question)}</strong>
    ${row.aliases.length ? `<small>${row.aliases.map(esc).join('、')}</small>` : ''}</td><td>${esc(row.answer)}</td>
    <td><button type="button" class="text-button" data-edit="${esc(row.id)}" aria-label="编辑 ${esc(row.id)}">编辑</button></td></tr>`).join('')}</tbody></table></div>
    ${last ? `<p class="muted">最近修改 · ${changeName[last.operation]} ${esc(last.faq_id || '知识库') } · ${dateText(last.time)} · <a href="${API}knowledge/${last.from}">下载上一版本</a></p>` : ''}
    <form id="faq-form" class="service-form">
      <div class="content-heading"><h4>${selected ? '编辑 ' + esc(selected.id) : '新增一条 FAQ'}</h4>
        ${selected ? '<button type="button" class="text-button" data-action="clear-faq">返回新增</button>' : '<button type="button" class="text-button" data-action="fill-faq">填入练习问答</button>'}</div>
      <div class="service-grid"><label>FAQ 编号<input name="id" value="${esc(selected?.id || '')}" maxlength="24" required ${selected ? 'readonly' : ''} placeholder="FAQ-07"></label>
      <label class="wide">标准问句<input name="question" value="${esc(selected?.question || '')}" maxlength="150" required></label></div>
      <label>同义问句（每行一个）<textarea name="aliases" rows="2">${esc(selected?.aliases.join('\n') || '')}</textarea></label>
      <label>答复<textarea name="answer" rows="3" maxlength="500" required>${esc(selected?.answer || '')}</textarea></label>
      <div class="toolbar"><button class="button primary">${selected ? '保存修改' : '新增 FAQ'}</button>
        <label class="button service-file">导入并替换知识库<input type="file" id="faq-file" accept=".json,application/json"></label></div>
    </form>`;
}

function matchSummary(result) {
  return `<div class="service-receipt">${tag(replyLabel(result.faq_id), !!result.faq_id)}
      <strong>匹配分数 ${result.score.toFixed(4)}</strong><span class="muted">阈值 ${result.threshold.toFixed(2)} · ${result.elapsed_ms} ms</span>
      <p>${esc(result.answer)}</p></div>
    <div class="service-candidates">${result.candidates.map(row => `<div><code>${esc(row.id)}</code><span>${esc(row.question)}</span><strong>${row.score.toFixed(4)}</strong></div>`).join('')}</div>`;
}

function queryView() {
  const recent = state.tests.filter(row => row.knowledge_version === state.knowledge_version);
  const latest = recent.filter(row => row.kind === 'manual').at(-1);
  const batch = recent.filter(row => row.kind !== 'manual').slice(-10);
  return `<div class="content-heading"><h3>FAQ 匹配与转人工</h3></div>
    <form id="query-form" class="service-form">
      <div class="service-grid"><label class="wide">输入产品问题<input name="question" value="${esc(settings.question)}" maxlength="240" required></label>
      <label>匹配阈值<input name="threshold" type="number" min=".05" max="1" step=".01" value="${esc(settings.threshold)}" required></label></div>
      <div class="toolbar"><button class="button primary">发送问题</button><button class="button" value="batch" formnovalidate>运行 10 条对照问句</button></div>
    </form>
    ${latest ? matchSummary(latest) : empty('发送一个问题，查看答复与前三名候选的分数。')}
    ${batch.length ? `<div class="content-heading service-section"><h4>最近一次对照 · 阈值 ${batch[0].threshold.toFixed(2)}</h4><span>${batch.filter(row => row.correct).length}/${batch.length} 条符合预期</span></div>
      <div class="table-wrap"><table class="data-table service-table"><thead><tr><th>问句</th><th>分数</th><th>预期</th><th>实际</th></tr></thead>
      <tbody>${batch.map(row => `<tr><td>${esc(row.question)}<small>${kindName[row.kind]}</small></td><td>${row.score.toFixed(4)}</td>
      <td>${row.expected || '转人工'}</td><td>${tag((row.faq_id || '转人工') + (row.correct ? '' : ' · 偏差'), row.correct)}</td></tr>`).join('')}</tbody></table></div>` : ''}
    ${hint('将相邻字符的二元组转换成 TF-IDF 向量，用余弦相似度比较标准问句与同义问句。每条 FAQ 取最高分。')}`;
}

function audioCard(asset, title) {
  return `<div class="service-audio-card"><div class="service-audio-title"><strong>${esc(title || asset.label)}</strong>
      <small>${asset.duration} 秒 · ${asset.sample_rate.toLocaleString()} Hz · ${asset.channels === 1 ? '单声道' : '双声道'}</small></div>
    <canvas role="img" aria-label="${esc(title || asset.label)}波形" data-envelope="${esc(JSON.stringify(asset.envelope))}"></canvas>
    <button class="button" data-board-audio="${linkAudio(asset.id)}">开发板播放</button>
    <a href="${linkAudio(asset.id)}" download="${asset.id}.wav" class="text-button">下载 WAV</a></div>`;
}

function captureView() {
  const role = recordingDraft.role;
  const items = state.assets.slice(-4).reverse();
  return `<div class="content-heading"><h3>准备唤醒词与产品问句</h3><span class="badge neutral">软件唤醒样本（非硬件唤醒验收）</span></div>
    <div class="toolbar">
      <button class="button primary" data-demo="quiet">载入安静语音组</button>
      <button class="button" data-demo="noisy">载入带噪语音组</button>
      <button class="button" data-demo="other">载入无关语音</button>
      <button class="button" data-demo="noise">载入纯噪声</button>
    </div>
    <div class="service-form">
      <div class="service-grid">
        <label>录音用途<select data-record="role"><option value="wake" ${role === 'wake' ? 'selected' : ''}>唤醒词或负样本</option><option value="question" ${role === 'question' ? 'selected' : ''}>业务问句</option></select></label>
        <label class="wide">人工文本（可选）<input data-record="reference" value="${esc(recordingDraft.reference)}" maxlength="240" placeholder="按听到的内容填写"></label>
        ${role === 'wake' ? `<label>唤醒标注<select data-record="expected">
           <option value="">未标注</option><option value="yes" ${recordingDraft.expected === 'yes' ? 'selected' : ''}>含唤醒词</option>
           <option value="no" ${recordingDraft.expected === 'no' ? 'selected' : ''}>无唤醒词</option></select></label>` : ''}
      </div>
      <div class="toolbar">
        <label class="button service-file">选择 PCM WAV<input type="file" id="wav-file" accept=".wav,audio/wav"></label>
        <button class="button" id="mic-start" data-action="mic-start">开发板USB录音5秒</button>
        <button class="button primary" id="mic-stop" data-action="mic-stop" hidden>停止并保存</button>
        <button class="button" data-action="edge-record" ${disabled(!state.engine.capture)}>端侧录音 5 秒</button>
      </div><span class="muted" id="recording-status" role="status">PCM WAV 每段最长 10 秒。录音使用开发板USB麦克风，不请求浏览器麦克风权限。</span>
    </div>
    <div class="content-heading service-section"><h4>最近的录音</h4><span>${state.assets.length} 段</span></div>
    ${items.length ? `<div class="service-audio-grid">${items.map(row => audioCard(row, `${row.label} · ${audioSource[row.source]}`)).join('')}</div>`
      : empty('可先载入安静语音组，再加入一段无关语音。')}`;
}

function audioChoices(role, selected, emptyLabel) {
  return `<option value="" ${selected ? '' : 'selected'}>${emptyLabel}</option>` + state.assets.filter(row=>row.role === role).slice().reverse().map((row) =>
    `<option value="${row.id}" ${row.id === selected ? 'selected' : ''}>${esc(row.label)} · ${audioSource[row.source]} · ${dateText(row.time)}</option>`).join('');
}

function voiceView() {
  const run = currentVoice();
  const counts = state.wake_metrics;
  const engine = state.engine;
  return `<div class="content-heading"><h3>本地唤醒、识别与播报</h3>${tag(engine.asr_configured ? '识别资源已配置' : '待配置中文模型', engine.asr_configured)}</div>
    <p class="muted">服务主机 ${esc(engine.node)} · ${esc(engine.system)} ${esc(engine.machine)} · ${esc(engine.asr_engine)} · ${esc(engine.model)} · ${esc(engine.tts || '播报引擎待配置')}</p>
    ${engine.phrases.length ? hint('当前使用离线短语识别。业务语音请从以下短语中选择：' + engine.phrases.map(esc).join('、') + '。教师可接入 Vosk 识别开放问句。') : ''}
    <form id="voice-form" class="service-form">
      <div class="service-grid">
       <label class="wide">唤醒或负样本<select name="wake_id" required>${audioChoices('wake', wakeId, '选择唤醒录音')}</select></label>
       <label class="wide">业务问句<select name="question_id">${audioChoices('question', questionId, '仅测试唤醒')}</select></label>
       <label>匹配阈值<input name="threshold" type="number" min=".05" max="1" step=".01" value="${esc(settings.threshold)}" required></label>
      </div><div class="toolbar"><button class="button primary" ${disabled(!engine.asr_configured || !state.assets.some(row => row.role === 'wake'))}>运行语音客服</button></div>
    </form>
    <div class="metric-row">${metric('漏唤醒', counts.positives ? `${counts.misses}/${counts.positives}` : '—')}
      ${metric('误唤醒', counts.negatives ? `${counts.false_alarms}/${counts.negatives}` : '—')}${metric('语音验证',state.counts.voices,'次')}</div>
    ${run ? voiceReceipt(run) : empty('执行后查看唤醒、转写、检索、播报的每一步记录。')}
    ${state.voices.length > 1 ? `<label class="service-select">查看历史会话<select id="voice-history">${state.voices.slice().reverse().map(row =>
      `<option value="${row.id}" ${row.id === run?.id ? 'selected' : ''}>${dateText(row.time)} · ${row.wake.detected ? '已唤醒' : '未唤醒'} · ${esc(row.wake.label)}</option>`).join('')}</select></label>` : ''}`;
}

function voiceReceipt(run) {
  const wake = run.wake;
  const asr = run.asr;
  const tts = run.tts;
  return `<div class="service-receipt" aria-live="polite">
    ${tag(wake.detected ? '已唤醒' : '未唤醒', wake.detected)}
    <strong>${esc(wake.label)}</strong><span class="muted">${wake.elapsed_ms} ms · ${esc(wake.metric)} ${wake.confidence.toFixed(3)} / ${wake.min_confidence.toFixed(2)} · ${dateText(wake.time)}</span>
    <p>识读片段 · ${esc(wake.text || '空')}</p>
    ${asr ? `<p><strong>业务转写</strong> ${esc(asr.text || '未识别到文字')}<small> · ${asr.elapsed_ms} ms · CER ${cerText(asr.cer)}</small></p>` : '<p>等待有效唤醒及业务问句。</p>'}
    </div>
    ${run.match ? matchSummary(run.match) : ''}
    ${tts?.audio_id ? `<div class="service-audio-card service-reply"><div class="service-audio-title"><strong>客服答复音频</strong>
      <small>${esc(tts.engine)} · ${tts.elapsed_ms} ms</small></div>
      <div class="toolbar"><button class="button" data-action="reply-play" data-audio="${linkAudio(tts.audio_id)}" data-reply="${run.id}">开发板播放答复</button>
      <a class="text-button" href="${linkAudio(tts.audio_id)}" download="task09-reply.wav">下载答复 WAV</a></div>
      <span class="muted" id="playback-status">${run.playback_at ? '已记录播报完成' : '完整播放后自动保存播放记录'}</span>
      </div>`
      : tts?.error ? hint(esc(tts.error)) : ''}`;
}

function compareView() {
  const asset = state.assets.find(row => row.id === compareId);
  const run = state.comparisons.at(-1);
  const reference = compareReference || asset?.reference || '';
  return `<div class="content-heading"><h3>同一录音降噪前后对照</h3></div>
    <form id="compare-form" class="service-form">
      <div class="service-grid"><label class="wide">业务问句录音<select name="question_id" required>${audioChoices('question',compareId,'选择一段 WAV')}</select></label>
      <label class="wide">人工参考文本<input name="reference" maxlength="240" value="${esc(reference)}" required></label></div>
      <div class="toolbar"><button class="button primary" ${disabled(!state.engine.asr_configured || !state.assets.some(row => row.role === 'question'))}>运行降噪对照</button></div>
    </form>
    ${run ? compareResult(run) : empty('载入带噪语音组后，选择带背景噪声的问句并核对人工文本。')}
    ${hint('高通滤波与软噪声门用于教学对照。CER 为编辑次数除以人工文本字符数，计算时略去空格和标点。')}`;
}

function compareResult(run) {
  const original = state.assets.find(row => row.id === run.asset_id);
  const delta = (run.enhanced.cer.rate - run.raw.cer.rate) * 100;
  return `<div class="content-heading service-section"><h4>${esc(run.label)}</h4><span>${dateText(run.time)}</span></div>
    <p>人工文本 · ${esc(run.reference)}</p>
    <div class="metric-row">${metric('原始 CER',percent(run.raw.cer.rate))}
    ${metric('降噪后 CER',percent(run.enhanced.cer.rate))}${metric('变化',`${delta > 0 ? '+' : ''}${delta.toFixed(1)}`,'百分点')}</div>
    <div class="service-audio-grid">
      <div>${audioCard(original,'原始录音')}<p>${esc(run.raw.text || '未识别到文字')}<br><small>转写 ${run.raw.elapsed_ms} ms · CER ${cerText(run.raw.cer)}</small></p></div>
      <div>${audioCard({...run.enhanced_audio, id:run.enhanced_id},'处理后录音')}<p>${esc(run.enhanced.text || '未识别到文字')}<br><small>转写 ${run.enhanced.elapsed_ms} ms · CER ${cerText(run.enhanced.cer)}</small></p></div></div>
    <p class="muted">处理耗时 ${run.preprocess_ms} ms · RMS ${run.input_rms} → ${run.output_rms} · 原始音频 <code>${brief(run.original_sha256)}</code></p>`;
}

function reportView() {
  const labels = {name:'姓名 *', student_id:'学号 *', group:'小组'};
  return `<div class="content-heading"><h3>整理智能客服实训报告</h3><span id="draft-label" class="muted">草稿已保存</span></div>
    <div class="student-grid">${Object.entries(labels).map(([key,label]) => `<label for="profile-${key}">${label}
      <input id="profile-${key}" data-section="profile" data-field="${key}" value="${esc(draft.profile[key])}" maxlength="100"></label>`).join('')}</div>
    <div class="metric-row">${metric('文本记录',state.counts.tests,'条')}${metric('语音验证',state.counts.voices,'次')}${metric('降噪对照',state.counts.comparisons,'组')}</div>
    <div class="algorithm-notes">${Object.entries(NOTES).map(([key,[title,placeholder]]) =>
      `<label for="note-${key}">${title} *<textarea id="note-${key}" data-section="notes" data-field="${key}" placeholder="${placeholder}" maxlength="4000">${esc(draft.notes[key])}</textarea></label>`).join('')}</div>
    <div class="toolbar"><button class="button" data-action="save">保存草稿</button><button class="button primary" id="submit-report" data-action="submit" disabled>提交实验报告</button></div>`;
}

function renderWork() {
  const views = {knowledge: knowledgeView, query: queryView, capture: captureView, voice: voiceView, compare: compareView, report: reportView};
  $('#work-content').innerHTML = views[tab]();
  document.querySelectorAll('[data-tab]').forEach(button => {
    const active = button.dataset.tab === tab;
    button.disabled = false;
    button.classList.toggle('active', active);
    button.setAttribute('aria-selected', String(active));
    button.tabIndex = active ? 0 : -1;
  });
  drawWaveforms();
  updateSummary();
}

function renderRecords() {
  $('#records-content').innerHTML = state.submissions.length ? state.submissions.slice().reverse().map((item, index) => `<div class="record-card"><div><strong>任务 9 · 智能客户服务报告 ${state.submissions.length - index}</strong><p>${dateText(item.time)} · 版本 ${item.revision} · 本地提交快照</p></div><a class="button" href="${API}submissions/${item.id}">${icon('download')}下载报告</a></div>`).join('') : empty('尚未提交报告。完成实训并填写报告后，本页显示保存的提交版本。');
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
  if (mic) await finishMic();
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

async function saveDraft() {
  clearTimeout(saveTimer);
  if (saveFlight) await saveFlight;
  if (savedVersion === draftVersion) return;
  const version = draftVersion;
  saveFlight = (async () => {
    try {
      state = await post(API + 'state', {profile:{...draft.profile}, notes:{...draft.notes}});
      savedVersion = version;
      updateSummary();
    } catch (error) {
      if ($('#draft-label')) $('#draft-label').textContent = '保存失败，请重试';
      throw error;
    }
  })();
  try {
    await saveFlight;
  } finally {
    saveFlight = null;
  }
}

function drawWaveforms() {
  document.querySelectorAll('[data-envelope]').forEach(canvas => {
    const values = JSON.parse(canvas.dataset.envelope);
    canvas.width = Math.max(240, canvas.clientWidth * 2);
    canvas.height = 92;
    const {width, height} = canvas;
    const context = canvas.getContext('2d');
    context.fillStyle = '#f0f6ff';
    context.fillRect(0, 0, width, height);
    context.fillStyle = '#cfdbed';
    context.fillRect(0, height / 2, width, 1);
    const step = width / values.length;
    context.fillStyle = '#3976ce';
    values.forEach(([lo, hi], index) => {
      const top = (1 - hi) * height / 2;
      const amplitude = (hi - lo) * height / 2;
      context.fillRect(index * step, top, Math.max(1, step * .75), Math.max(1, amplitude));
    });
  });
}

async function update(action, values, message) {
  const result = await transact(action, values);
  render();
  if (message) toast(message);
  return result;
}

function chooseSamples(rows) {
  for (const asset of rows) {
    if (asset.role === 'wake') {
      wakeId = asset.id;
      if (asset.expected === false) questionId = '';
    } else {
      questionId = compareId = asset.id;
      compareReference = asset.reference;
    }
  }
}

function localRecordingFields() {
  const expected = recordingDraft.role === 'wake' && recordingDraft.expected;
  return {role:recordingDraft.role, expected:expected ? expected === 'yes' : null, reference:recordingDraft.reference};
}

function fileData(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',', 2)[1]);
    reader.onerror = () => reject(new Error('无法读取录音文件。'));
    reader.readAsDataURL(blob);
  });
}

async function storeRecording(blob, source, label, fields) {
  if (blob.size > 1450000) throw new Error('WAV 超过 1.45 MB，请选择较短片段。');
  const data = await fileData(blob);
  const result = await transact('audio', {...fields, data, source, label:label.slice(0,100)});
  if (result) {
    chooseSamples(result);
    render();
    toast('原始 WAV 已保存。');
  }
}

function buildWav(chunks, rate) {
  const count = Math.min(rate * 10, chunks.reduce((total, chunk) => total + chunk.length, 0));
  const buffer = new ArrayBuffer(44 + count * 2);
  const view = new DataView(buffer);
  const label = (offset, text) => {
    for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
  };
  label(0, 'RIFF');
  view.setUint32(4, 36 + count * 2, true);
  label(8, 'WAVE');
  label(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  label(36, 'data');
  view.setUint32(40, count * 2, true);
  let index = 0;
  for (const chunk of chunks) {
    for (const sample of chunk) {
      if (index === count) return new Blob([buffer], {type:'audio/wav'});
      const amplitude = Math.max(-1, Math.min(1, sample));
      view.setInt16(44 + 2 * index++, Math.round(amplitude * (amplitude < 0 ? 32768 : 32767)), true);
    }
  }
  return new Blob([buffer], {type:'audio/wav'});
}

async function startMic() {
  if (requestingMic) return;
  requestingMic=true;
  const button=$('#mic-start');button.disabled=true;
  $('#recording-status').textContent='开发板USB麦克风录音中，约5秒…';
  try {
    const rows=await transact('capture',localRecordingFields());
    if(rows){chooseSamples(rows);render();toast('已保存开发板USB麦克风录音。');}
  } finally {
    requestingMic=false;
    if($('#mic-start'))$('#mic-start').disabled=false;
    if($('#recording-status'))$('#recording-status').textContent='开发板录音结束，不调用电脑麦克风。';
  }
}
async function finishMic() { /* Board recording has a fixed duration and releases automatically. */ }

function refreshVoice(run) {
  if (run) currentVoiceId = run.id;
  render();
}

document.addEventListener('click', async event => {
  const button = event.target.closest('button');
  if (!state || !button || button.disabled || sending) return;
  if (mic && button.dataset.action !== 'mic-stop') {
    event.preventDefault();
    toast('请先停止并保存当前录音。');
    return;
  }
  try {
    if (button.dataset.step !== undefined) return await switchStep(Number(button.dataset.step));
    if (button.id === 'previous-step') return await switchStep(state.active_step - 1);
    if (button.id === 'next-step') return await switchStep(state.active_step + 1);
    if (button.dataset.tab) return await switchStep(STEPS.findIndex(step => step.tab === button.dataset.tab));
    if (button.dataset.view) {
      await saveDraft();
      view = button.dataset.view;
      render();
    }
    if (button.dataset.edit) {
      faqId = button.dataset.edit;
      renderWork();
      $('#faq-form input[name="question"]').focus();
    }
    if (button.dataset.demo) {
      const rows = await transact('demo', {sample:button.dataset.demo});
      chooseSamples(rows);
      render();
      toast('教学录音已保存。');
    }
    switch (button.dataset.action) {
      case 'clear-faq':
        faqId = '';
        renderWork();
        break;
      case 'fill-faq': {
        const fields = $('#faq-form').elements;
        let number = 7;
        while (state.knowledge.some(row => row.id === 'FAQ-' + String(number).padStart(2,'0'))) number++;
        fields.id.value = 'FAQ-' + String(number).padStart(2,'0');
        fields.question.value = '如何预约产品演示';
        fields.aliases.value = '产品展示怎么预约';
        fields.answer.value = '请向实训服务台提交产品型号及可参加的时段，由工作人员确认演示安排。';
        fields.question.focus();
        break;
      }
      case 'mic-start':
        await startMic();
        break;
      case 'mic-stop':
        await finishMic();
        break;
      case 'reply-play':
        await BoardIO.playUrl(button.dataset.audio,Number(button.dataset.volume??100));
        await transact('playback',{run_id:button.dataset.reply});
        break;
      case 'edge-record': {
        button.disabled = true;
        $('#recording-status').textContent = '端侧正在录音，约 5 秒…';
        try {
          const rows = await transact('capture',localRecordingFields());
          chooseSamples(rows);
          render();
          toast('已保存边缘设备的原始录音。');
        } finally {
          button.disabled = false;
          if ($('#recording-status')) $('#recording-status').textContent = '端侧录音结束。';
        }
        break;
      }
      case 'save':
        await saveDraft();
        toast('草稿已保存。');
        break;
      case 'submit':
        await update('submit', {}, '任务9报告已提交，可在实验记录中下载。');
        break;
    }
  } catch (error) {
    toast(error.message,true);
  }
});

document.addEventListener('submit', async event => {
  const form = event.target;
  const formId = form.getAttribute('id');
  if (!['faq-form','query-form','voice-form','compare-form'].includes(formId)) return;
  event.preventDefault();
  if (sending) return;
  const values = Object.fromEntries(new FormData(form));
  const control = event.submitter;
  if (control) control.disabled = true;
  try {
    switch (formId) {
      case 'faq-form':
        await transact('knowledge',{operation:faqId ? 'edit' : 'add', entry:{...values, aliases:values.aliases.split(/\r?\n/).map(s=>s.trim()).filter(Boolean)}});
        faqId = '';
        render();
        toast('知识库已保存。');
        break;
      case 'query-form':
        Object.assign(settings,values);
        await update(control?.value === 'batch' ? 'test' : 'ask', {...values, threshold:Number(values.threshold)});
        break;
      case 'voice-form':
        wakeId = values.wake_id;
        questionId = values.question_id;
        settings.threshold = values.threshold;
        refreshVoice((await transact('voice',{...values, threshold:Number(values.threshold)}))?.[0]);
        break;
      case 'compare-form':
        compareId = values.question_id;
        compareReference = values.reference;
        await update('compare',values,'两段转写和降噪对照已保存。');
        break;
    }
  } catch (error) {
    toast(error.message,true);
  } finally {
    if (control?.isConnected) control.disabled = false;
  }
});

document.addEventListener('change', async event => {
  const field = event.target;
  if (!state || sending || mic) return;
  try {
    if (field.dataset.record === 'role') {
      recordingDraft.role = field.value;
      renderWork();
    }
    if (field.id === 'voice-history') refreshVoice(state.voices.find(row=>row.id === field.value));
    if (field.form?.id === 'voice-form') {
      if (field.name === 'wake_id') wakeId = field.value;
      if (field.name === 'question_id') questionId = field.value;
    }
    if (field.form?.id === 'compare-form' && field.name === 'question_id') {
      compareId = field.value;
      compareReference = state.assets.find(row=>row.id === compareId)?.reference || '';
      field.form.elements.reference.value = compareReference;
    }
    if (field.id === 'wav-file' && field.files.length) {
      const [file] = field.files;
      await storeRecording(file,'upload',file.name,localRecordingFields());
      field.value = '';
    }
    if (field.id === 'faq-file' && field.files.length) {
      const [file] = field.files;
      if (file.size > 180000) throw new Error('FAQ JSON 超过 180 KB。');
      const entries = JSON.parse((await file.text()).replace(/^\uFEFF/,''));
      await transact('knowledge',{operation:'import',entries});
      faqId = '';
      render();
      toast('知识库已导入，原版本可下载。');
    }
  } catch (error) {
    if (field.type === 'file') field.value = '';
    toast(error instanceof SyntaxError ? '文件不是有效的知识库 JSON。' : error.message,true);
  }
});

document.addEventListener('input', event => {
  const field = event.target;
  if (!state) return;
  if (field.dataset.record && field.dataset.record !== 'role') recordingDraft[field.dataset.record] = field.value;
  const {section, field:key} = field.dataset;
  if (!section || !key) return;
  draft[section][key] = field.value;
  draftVersion++;
  updateSummary();
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => saveDraft().catch(error=>toast(error.message,true)),500);
});

window.addEventListener('pagehide', () => mic?.stream.getTracks().forEach(track=>track.stop()));
window.addEventListener('beforeunload',event => {
  if (savedVersion !== draftVersion || mic) {
    event.preventDefault();
    event.returnValue = '';
  }
});

async function init() {
  paintIcons();
  state = await request(API + 'state');
  draft = {profile:{...state.profile}, notes:{...state.notes}};
  chooseSamples(state.assets);
  tab = STEPS[state.active_step].tab;
  render();
}
init().catch(error => {
  $('#work-content').innerHTML = empty('无法连接本组实训服务。');
  toast(error.message,true);
});
