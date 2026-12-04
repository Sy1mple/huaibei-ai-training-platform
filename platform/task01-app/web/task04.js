const {$, escapeHtml: esc, icon, dateText, paintIcons, toast, request, post} = window.EdgeLab;
const API = '/api/task04/';
const ACTIONS = {probe: '设备检查', rgb: 'RGB图像处理', depth: '深度测距', audio: 'WAV音频处理', model: '模型准备', bundle: '应用打包', pipeline: '应用联调'};
const NOTES = {
  capture: ['设备与图像采集', '记录实际服务端主机、图像来源、格式，以及RGB与灰度/二值化的关系。'],
  depth: ['深度测距与误差', '说明SDK单位比例、ROI、无效值处理，比较三个距离的中位数和误差。'],
  audio: ['音频采集与回放', '记录音频来源、采样率、位宽、声道、时长，检查静音或削波及回放效果。'],
  deployment: ['应用联调与验证范围', '记录输入版本、文件校验、实际设备、并发计算结果与网络限制范围，说明实机验证情况。'],
};
const STEPS = [
  {title: '任务认知与设备', subtitle: '核对实际运行主机', tab: 'overview', instruction: '明确图像、深度与音频的数据流，检查当前服务端操作系统和输入设备。教学样本、上传文件与真实硬件采集分别记录来源。', criteria: '确认任务目标并完成一次服务端设备检查。'},
  {title: 'RGB 图像采集', subtitle: '查看色彩与预处理', tab: 'rgb', instruction: '生成或上传图像，或在Linux服务端采集RGB帧。核对图像尺寸、RGB通道顺序、灰度图和固定背景二值输入。', criteria: '保留一份可查看的RGB图像与预处理结果，数据来源明确。'},
  {title: '深度数据与测距', subtitle: '换算单位并统计ROI', tab: 'depth', instruction: '确认每个原始单位代表的毫米数，在ROI中排除无效点，再计算中位数。与三个实测参考距离比较并记录误差。', criteria: '保留三个不同参考距离的有效测量记录。教学样本可先练习统计过程。'},
  {title: '音频采集与回放', subtitle: '检查WAV格式和信号', tab: 'audio', instruction: '生成或上传PCM WAV，或在Linux服务端录音。查看时长、采样率、位宽、声道和波形，手动回放并检查信号。', criteria: '保留一份成功解析的PCM WAV和真实计算的信号统计。'},
  {title: '端侧应用联调', subtitle: '打包、校验与本地计算', tab: 'deploy', instruction: '准备本地模型，把三类输入、权重和源码打包。在当前服务端校验包内文件，执行分类与前景定位，并核对距离、音频和真实主机信息。', criteria: '当前输入及模型对应的应用包完成校验和本地联调。更换输入或模型后需要重新打包运行。'},
  {title: '实验报告与提交', subtitle: '整理输入、输出与证据', tab: 'report', instruction: '整理设备、数据来源、三组测距、音频和应用联调结果。如实说明教学样本与硬件验证范围，保存可复查的报告版本。', criteria: '前五步完成，填写姓名、学号和四项实验记录。'},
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
const settings = {camera: '/dev/video0', audio_device: 'plughw:1,0', scale: 1, reference: 1000, x: 16, y: 12, width: 32, height: 24};
let uploadAction;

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
  const count = Object.values(state.input_ids).filter(Boolean).length;
  $('#stat-checks').innerHTML = `${count} <small>/ 3 类</small>`;
  $('#stat-commands').textContent = current('pipeline') ? '已验证' : '待运行';
  const dirty = savedVersion !== draftVersion;
  $('#stat-save').textContent = dirty ? '正在保存' : state.progress.submitted ? '已提交' : state.revision ? '草稿已保存' : '待开始';
  $('#save-time').textContent = state.revision ? dateText(state.updated_at) : '开始实训后自动保存';
  $('#steps-count').textContent = `${done} / 6`;
  $('#record-count').textContent = state.submissions.length;
  $('#host-label').textContent = '基础应用实验';
  $('#sidebar-host').textContent = current('probe') ? `${current('probe').result.identity.system} · ${current('probe').result.identity.architecture}` : '等待设备检查';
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

function sourceLabel(source) {
  return {demo: '教学生成', upload: '上传文件', capture: '服务端实采'}[source] || '待准备';
}

function overview() {
  const probe = current('probe');
  const device = probe?.result.identity;
  return `<div class="content-heading"><h3>从传感数据到端侧应用</h3><span class="badge blue">基础输入与本地计算</span></div>
    <p class="intro-lead">处理一张 RGB 图像、一组深度数据和一段音频，再把输入与模型打包，在当前服务端执行应用。</p>
    <div class="sensor-flow"><span>RGB / 深度 / 音频</span><b>→</b><span>处理与文件校验</span><b>→</b><span>本地推理与结果</span></div>
    ${hint('教学样本可直接练习。上传文件保留“上传”来源，硬件采集保留“实采”来源。设备检查显示服务端真实主机，图像、深度与音频的采集时间不保证同步。')}
    <div class="toolbar"><button class="button primary" data-action="begin" ${disabled(running())}>${state.intro_confirmed ? '重新检查服务端设备' : '确认目标并检查设备'}</button>${probe ? '<button class="button" data-action="continue">开始 RGB 图像练习</button>' : ''}</div>
    ${probe ? `<div class="device-summary"><div><span>实际运行系统</span><strong>${esc(device.system)} · ${esc(device.architecture)}</strong></div><div><span>服务端主机</span><strong>${esc(device.hostname)}</strong></div><div><span>Python</span><strong>${esc(device.python)}</strong></div><div><span>Jetson 识别</span><strong>${device.jetson_release ? '检测到 L4T 标识' : '未检测到 L4T 标识'}</strong></div></div><div class="table-wrap"><table class="data-table"><thead><tr><th>输入设备</th><th>检测结果</th><th>下一步</th></tr></thead><tbody><tr><td>RGB 相机节点</td><td>${esc(probe.result.cameras.join('、') || '未发现 /dev/videoN 节点')}</td><td>可上传图像或使用教学样本</td></tr><tr><td>ALSA 录音设备</td><td>${esc(probe.result.audio_devices.join('、') || ({command_missing: '未安装 arecord', failed: '检查失败', available: '请查看设备日志'}[probe.result.audio_status]))}</td><td>可上传 WAV 或使用教学音频</td></tr><tr><td>深度传感器 SDK</td><td>需按实际型号在设备端配置</td><td>导出原始深度 JSON 并确认单位</td></tr></tbody></table></div><button class="text-button" data-log="${probe.id}">查看设备检查与执行日志</button>` : empty('点击上方按钮检查实际运行设备。没有传感器也能使用明确标记的教学样本。')}`;
}

function rgbView() {
  const job = current('rgb');
  const linux = current('probe')?.result.identity.system === 'Linux';
  return `<div class="content-heading"><h3>获取 RGB 图像并核对预处理</h3><span class="badge neutral">PNG / JPEG</span></div>
    <p class="algorithm-help">上传不超过 1 MB、400 万像素的图片，或在 Linux 服务端读取相机。用于后续分类时，请使用固定浅色背景、单个居中的圆形、方形或三角形。</p>
    <div class="toolbar"><button class="button primary" data-run="rgb" ${disabled(running())}>生成教学图像</button><button class="button" data-upload="rgb" ${disabled(running())}>${icon('folder')}上传图像</button></div>
    <details class="algorithm-details"><summary>从 Jetson / Linux 相机采集</summary><div class="algorithm-toolbar"><label>相机节点<input type="text" data-setting="camera" value="${esc(settings.camera)}" placeholder="/dev/video0" ${disabled(running())}></label><button class="button" data-capture="rgb" ${disabled(running() || !linux)}>采集一帧 RGB</button></div><p class="algorithm-help">需要在 Jetson / Linux 运行本服务，并在 Paddle 解释器环境配置 OpenCV。深度相机的 RGB 与深度节点请依据 SDK 区分。当前服务端 ${esc(current('probe')?.result.identity.system || '待检查')}。</p></details>
    ${job ? `<div class="metric-row">${metric('图像尺寸', `${job.result.width} × ${job.result.height}`)}${metric('通道顺序', 'RGB')}${metric('数据来源', sourceLabel(job.result.source))}</div><div class="sensor-media-grid">${[['rgb.png', 'RGB 原图'], ['gray.png', '灰度图'], ['rgb-mask.png', '分类输入 · 32×32 前景二值图']].map(([name, title]) => `<figure><img src="${asset(job, name)}" alt="${title}"><figcaption>${title}</figcaption></figure>`).join('')}</div><p class="image-caption">R / G / B 通道均值 ${job.result.channel_means.map(value => value.toFixed(1)).join(' / ')} · 前景比例 ${percent(job.result.foreground_ratio)} · 版本 ${job.id.slice(0, 8)}</p><a class="button" href="${asset(job, 'rgb.png')}" download="rgb.png">${icon('download')}保存 RGB 图像</a>` : empty('准备图像后，核对原图、灰度结果和送入分类模型的二值输入。')}`;
}

function numberField(label, key, min, max, step = '1') {
  return `<label>${label}<input type="number" data-setting="${key}" value="${settings[key]}" min="${min}" max="${max}" step="${step}" ${disabled(running())}></label>`;
}

function depthView() {
  const job = current('depth');
  const last = job?.result.measurements.at(-1);
  const rows = state.measurements.slice(-12);
  return `<div class="content-heading"><h3>用 ROI 有效像素测量距离</h3><span class="badge neutral">深度 JSON · 单位换算</span></div>
    ${hint('SDK 原始深度值需要乘以“毫米/原始单位”。0、负值和超过 10000 mm 的点不参与统计。测距使用 ROI 内有效值的中位数，白框表示当前 ROI。')}
    <div class="algorithm-toolbar">${numberField('毫米 / 原始单位', 'scale', .000001, 1000, 'any')}${numberField('实测参考 / mm', 'reference', 1, 10000)}${numberField('ROI 左上角 x', 'x', 0, 319)}${numberField('ROI 左上角 y', 'y', 0, 239)}${numberField('ROI 宽', 'width', 1, 320)}${numberField('ROI 高', 'height', 1, 240)}</div>
    <div class="toolbar"><button class="button primary" data-run="depth" ${disabled(running())}>生成三组测距教学数据</button><button class="button" data-upload="depth" ${disabled(running())}>${icon('folder')}上传深度 JSON</button></div>
    <p class="algorithm-help">教学图为 64×48，参考距离依次为 500、1000、1500 mm，并加入少量噪声与无效点。上传可用最大 320×240 的二维数组，例如 {"depth":[[1000,1001],[0,999]]}。请按实际图像调整 ROI 并手填实测距离，需保留至少三个不同距离的测量记录。</p>
    ${job ? `<div class="metric-row">${metric('最近一组中位数', last.median_mm.toFixed(1), 'mm')}${metric('ROI 有效比例', percent(last.valid_ratio))}${metric('与参考距离之差', `${last.error_mm >= 0 ? '+' : ''}${last.error_mm.toFixed(1)}`, 'mm')}</div><img class="depth-preview" src="${asset(job, 'depth.png')}" alt="深度伪彩图及白色ROI边框"><p class="image-caption">深度伪彩图，蓝近红远，深灰为无效点，色标范围 0–3000 mm。图像 ${job.result.width}×${job.result.height} · ${sourceLabel(job.result.source)} · 单位比例 ${job.result.mm_per_unit}。联调使用本版本最后一组深度数据。</p><div class="toolbar"><a class="button" href="${asset(job, 'depth.json')}">${icon('download')}下载深度原始数据</a></div>` : ''}
    ${rows.length ? `<h4 class="sensor-section-title">测量记录（最近 ${rows.length} 条）</h4><div class="table-wrap"><table class="data-table"><thead><tr><th>来源</th><th>参考 mm</th><th>中位数 mm</th><th>误差 mm</th><th>相对误差</th></tr></thead><tbody>${rows.map(row => `<tr><td>${sourceLabel(row.source)}</td><td>${row.reference_mm}</td><td>${row.median_mm.toFixed(1)}</td><td>${row.error_mm.toFixed(1)}</td><td>${percent(row.relative_error)}</td></tr>`).join('')}</tbody></table></div>` : empty('先生成三组教学数据，或分别上传三个实测距离的深度图。教学误差不代表相机实测精度。')}`;
}

function waveform(values) {
  const points = values.flatMap((pair, index) => {
    const x = 8 + index / Math.max(1, values.length - 1) * 464;
    return [`M${x.toFixed(2)} ${(52 - pair[0] * 44).toFixed(2)}V${(52 - pair[1] * 44).toFixed(2)}`];
  }).join('');
  return `<svg viewBox="0 0 480 108" role="img" aria-label="按实际WAV采样值计算的波形包络"><path d="M8 52H472" stroke="#dce4ee"/><path d="${points}" stroke="#6389e2" stroke-width="1.5"/><text x="8" y="103">0 秒</text><text x="414" y="103">音频结束</text></svg>`;
}

function audioView() {
  const job = current('audio');
  const linux = current('probe')?.result.identity.system === 'Linux';
  return `<div class="content-heading"><h3>录音格式、回放与信号检查</h3><span class="badge neutral">PCM WAV</span></div>
    <p class="algorithm-help">支持不超过 1 MB、15 秒的未压缩 WAV，8/16 位、单/双声道、8000–48000 Hz。教学样本为 2 秒、440 Hz 正弦波，用于核对采样与频率。</p>
    <div class="toolbar"><button class="button primary" data-run="audio" ${disabled(running())}>生成教学音频</button><button class="button" data-upload="audio" ${disabled(running())}>${icon('folder')}上传 WAV</button></div>
    <details class="algorithm-details"><summary>从 Jetson / Linux 麦克风录音</summary><div class="algorithm-toolbar"><label>ALSA 录音设备<input type="text" data-setting="audio_device" value="${esc(settings.audio_device)}" placeholder="plughw:1,0" ${disabled(running())}></label><button class="button" data-capture="audio" ${disabled(running() || !linux)}>录制 5 秒 WAV</button></div><p class="algorithm-help">使用设备检查中的真实卡号与设备号，需要 arecord 与录音权限。采集格式为 16000 Hz、16 位、单声道，录音不会自动播放。</p></details>
    ${job ? `<div class="metric-row">${metric('采样率', job.result.sample_rate, 'Hz')}${metric('时长', job.result.seconds.toFixed(2), '秒')}${metric('音量 RMS', job.result.rms.toFixed(4))}</div><div class="sensor-audio"><button class="button" data-board-audio="${asset(job, 'audio.wav')}">开发板播放</button><a class="text-button" href="${asset(job, 'audio.wav')}" download="audio.wav">下载 WAV</a></div><div class="chart sensor-wave">${waveform(job.result.waveform)}</div><div class="table-wrap"><table class="data-table"><thead><tr><th>来源与格式</th><th>峰值</th><th>RMS / dBFS</th><th>主频 / Hz</th><th>信号检查</th></tr></thead><tbody><tr><td>${sourceLabel(job.result.source)} · ${job.result.sample_width * 8} 位 · ${job.result.channels} 声道</td><td>${job.result.peak.toFixed(4)}</td><td>${job.result.dbfs.toFixed(1)}</td><td>${job.result.dominant_hz.toFixed(1)}</td><td>${job.result.silence ? '接近静音' : job.result.clipped_ratio > .001 ? '存在接近满幅采样' : '已检测到有效信号'}</td></tr></tbody></table></div><p class="image-caption">主频与 RMS 是信号统计，不包含语音识别。版本 ${job.id.slice(0, 8)}，实际运行主机 ${esc(job.result.identity.hostname)}。</p>` : empty('准备一段 WAV，查看格式、波形并手动播放，检查有无静音或削波。')}`;
}

function deployment() {
  const model = current('model');
  const pack = current('bundle');
  const application = current('pipeline');
  const prepared = Object.values(state.input_ids).every(Boolean) && model;
  const result = application?.result;
  return `<div class="content-heading"><h3>组装并运行本地应用</h3><span class="badge blue">校验 → 计算 → 回查</span></div>
    <p class="algorithm-help">应用包保存当前 RGB、深度、音频、模型和源码。分类与固定背景目标定位在两个工作线程执行，随后汇总距离及音频统计。每次更换输入或模型后，都需重新打包与联调。</p>
    <div class="sensor-stage"><span class="stage-number">1</span><div><h4>准备本地分类模型</h4><p>${model ? `已准备 · ${model.result.source === 'task03' ? '复用实验三权重' : '本实验实际训练的教学模型'} · 版本 ${model.id.slice(0, 8)}` : '可复用同一会话的实验三模型，或用教学数据实际训练 6 轮。'}</p><div class="toolbar"><button class="button" data-model="task03" ${disabled(running() || !state.task03_model)}>复用实验三模型</button><button class="button" data-model="demo" ${disabled(running())}>训练并准备教学模型</button></div></div></div>
    <div class="sensor-stage"><span class="stage-number">2</span><div><h4>打包输入、权重与源码</h4><p>RGB ${sourceLabel(current('rgb')?.result.source)} · 深度 ${sourceLabel(current('depth')?.result.source)} · 音频 ${sourceLabel(current('audio')?.result.source)}</p><div class="toolbar"><button class="button" data-run="bundle" ${disabled(running() || !prepared)}>生成离线应用包</button>${pack ? `<a class="button" href="${asset(pack, 'edge_app.zip')}">${icon('download')}下载应用包</a>` : ''}</div>${pack ? `<p class="image-caption">版本 ${pack.id.slice(0, 8)} · ${(pack.result.bytes / 1024).toFixed(1)} KB · 含文件 SHA-256 清单</p>` : ''}</div></div>
    <div class="sensor-stage"><span class="stage-number">3</span><div><h4>运行当前应用包并核对结果</h4><p>读取包内文件并逐一验证 SHA-256，加载本地权重。该 Python 进程拦截 socket 连接、UDP 发送与 DNS，并进行一次拦截自检。</p><button class="button primary" data-run="pipeline" ${disabled(running() || !pack)}>执行应用联调</button></div></div>
    ${result ? `<div class="metric-row">${metric('分类结果', esc(result.classification.label))}${metric('目标定位', result.detection.boxes.length, '个边框')}${metric('两任务并发总耗时', result.parallel_milliseconds.toFixed(2), 'ms')}</div><img class="application-preview" src="${asset(application, 'application.png')}" alt="当前RGB图像的目标定位结果"><div class="table-wrap"><table class="data-table"><thead><tr><th>核对项</th><th>本次结果</th></tr></thead><tbody><tr><td>文件完整性</td><td>${result.file_checksums_verified ? '清单中的全部文件校验通过' : '需核对'}</td></tr><tr><td>运行设备</td><td>${esc(result.identity.hostname)} · ${esc(result.identity.system)} · ${esc(result.device)} · Paddle ${esc(result.paddle_version)}</td></tr><tr><td>深度中位数</td><td>${result.depth.median_mm.toFixed(1)} mm，参考 ${result.depth.reference_mm} mm</td></tr><tr><td>音频</td><td>${result.audio.sample_rate} Hz · ${result.audio.seconds.toFixed(2)} 秒 · RMS ${result.audio.rms.toFixed(4)}</td></tr><tr><td>进程网络限制</td><td>${result.guard_self_test ? '拦截自检通过' : '需检查'} · 算法期间被拦截连接 ${result.algorithm_blocked_connections} 次</td></tr></tbody></table></div><div class="toolbar"><button class="button" data-log="${application.id}">查看端侧执行日志</button><a class="button" href="${asset(application, 'application.json')}">${icon('download')}下载联调结果</a></div>` : ''}
    ${hint('本次分类仅适用于固定浅色背景的三类几何图形；定位采用前景连通域方法。进程网络限制不代表系统已断网，耗时也不等于 Jetson 性能或硬件加速指标。')}
    <details class="algorithm-details"><summary>在 Jetson 上验证与复现</summary><p class="algorithm-help">将功能包复制到 Jetson，配置 Paddle 解释器及传感器依赖后，在设备端启动 python3 server.py。通过已有认证 SSH 会话转发端口，例如下方命令中的账号与地址需要替换为本组设备信息。浏览器访问 http://127.0.0.1:8767，页面设备信息应变为 Jetson 的 Linux 主机。</p><pre class="job-log">ssh -L 8767:127.0.0.1:8766 student@&lt;Jetson地址&gt;</pre><p class="algorithm-help">下载的应用包可在独立目录解压，依赖齐备后执行下面的命令。源码与权重均在包中，程序不会下载模型。该入口还需在 Jetson 实机验证。</p><pre class="job-log">python3 basics_runner.py pipeline --bundle /path/to/edge_app.zip</pre></details>`;
}

function report() {
  const labels = {name: '姓名 *', student_id: '学号 *', group: '小组'};
  return `<div class="content-heading"><h3>整理基础应用实训报告</h3><span id="draft-label" class="muted">草稿已保存</span></div>
    <div class="student-grid">${Object.entries(labels).map(([key, label]) => `<label for="profile-${key}">${label}<input id="profile-${key}" data-section="profile" data-field="${key}" value="${esc(draft.profile[key])}" maxlength="10000" ${key !== 'group' ? 'required' : ''}></label>`).join('')}</div>
    <div class="model-spec">RGB ${sourceLabel(current('rgb')?.result.source)} · 深度 ${sourceLabel(current('depth')?.result.source)} · 音频 ${sourceLabel(current('audio')?.result.source)}<br>测距记录 ${state.measurements.length} 条 · 当前应用包 ${state.bundle_id?.slice(0, 8) || '待生成'} · 联调 ${current('pipeline') ? '已执行' : '待执行'}</div>
    <div class="algorithm-notes">${Object.entries(NOTES).map(([key, [title, placeholder]]) => `<label for="note-${key}">${title} *<textarea id="note-${key}" data-section="notes" data-field="${key}" placeholder="${placeholder}" maxlength="10000" required>${esc(draft.notes[key])}</textarea></label>`).join('')}</div>
    ${hint('报告保留数据来源、测距记录、音频参数、文件清单、实际运行主机和日志。提交为本地独立快照；后续更换输入和修改报告不会改写原版本。')}
    <div class="toolbar"><button class="button" data-action="save">${icon('save')}保存草稿</button><button class="button primary" id="submit-report" data-action="submit" disabled>提交实验报告</button></div><p class="algorithm-help">完成前五步、三个参考距离记录及必填项后可提交。真实传感器、远程连接和 Jetson 性能的验证范围请如实填写。</p>`;
}

function history() {
  if (!state.jobs.length) return '';
  return `<details class="job-history"><summary>运行记录（${state.jobs.length} 次）</summary><div class="table-wrap"><table class="data-table"><thead><tr><th>操作</th><th>时间</th><th>状态</th><th>日志</th></tr></thead><tbody>${state.jobs.slice().reverse().map(job => `<tr><td>${ACTIONS[job.action]}<small class="muted"> · ${job.id.slice(0, 8)}</small></td><td>${dateText(job.started_at)}</td><td>${{running: '运行中', completed: '已完成', failed: '失败'}[job.status]}</td><td><button class="text-button" data-log="${job.id}">详情</button></td></tr>`).join('')}</tbody></table></div></details>`;
}

function renderWork() {
  const content = {overview, rgb: rgbView, depth: depthView, audio: audioView, deploy: deployment, report};
  $('#work-content').innerHTML = jobBanner() + content[tab]() + history();
  document.querySelectorAll('[data-tab]').forEach(button => {
    button.disabled = false;
    button.classList.toggle('active', button.dataset.tab === tab);
    button.setAttribute('aria-selected', String(button.dataset.tab === tab));
    button.tabIndex = button.dataset.tab === tab ? 0 : -1;
  });
  updateSummary();
}

function renderRecords() {
  $('#records-content').innerHTML = state.submissions.length ? state.submissions.slice().reverse().map((item, index) => `<div class="record-card"><div><strong>任务 4 · 基础应用报告 ${state.submissions.length - index}</strong><p>${dateText(item.time)} · 版本 ${item.revision} · 本地提交快照</p></div><a class="button" href="${API}submissions/${item.id}">${icon('download')}下载报告</a></div>`).join('') : empty('尚未提交报告。完成实训并填写报告后，本页显示保存的提交版本。');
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
  const params = ['rgb', 'depth', 'audio'].includes(action) ? {source: 'demo'} : {};
  if (action === 'depth') Object.assign(params, {mm_per_unit: Number(settings.scale), reference_mm: Number(settings.reference), roi: ['x','y','width','height'].map(key => Number(settings[key]))});
  sending = true;
  renderWork();
  try {
    state = await post(API + action, {...params, ...extra});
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
    if (button.dataset.run) return await run(button.dataset.run);
    if (button.dataset.model) return await run('model', {source: button.dataset.model});
    if (button.dataset.capture) return await run(button.dataset.capture, {source: 'capture', camera: settings.camera, audio_device: settings.audio_device});
    if (button.dataset.upload) {
      uploadAction = button.dataset.upload;
      $('#sensor-file').accept = {rgb: 'image/png,image/jpeg', depth: '.json,application/json', audio: '.wav,audio/wav'}[uploadAction];
      $('#sensor-file').value = '';
      $('#sensor-file').click();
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
      await run('probe');
    }
    if (button.dataset.action === 'continue') await switchStep(1);
    if (button.dataset.action === 'save') {
      await saveDraft();
      toast('实验草稿已保存。');
    }
    if (button.dataset.action === 'submit') {
      await saveDraft();
      state = await post(API + 'submit', {});
      render();
      toast('任务4报告已提交，可在实验记录中下载。');
    }
  } catch (error) {
    toast(error.message, true);
  }
});

document.addEventListener('input', event => {
  const element = event.target;
  if (element.dataset.setting) settings[element.dataset.setting] = element.value;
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

$('#sensor-file').addEventListener('change', async event => {
  const file = event.target.files[0];
  if (!file) return;
  try {
    if (file.size > 1_000_000) throw new Error('请选择不超过1MB的文件。');
    const content = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error('读取失败，请重新选择文件。'));
      reader.readAsDataURL(file);
    });
    await run(uploadAction, {source: 'upload', file: content});
  } catch (error) {
    toast(error.message, true);
  }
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
  draft = {profile: {...state.profile}, notes: {...state.notes}};
  tab = STEPS[state.active_step].tab;
  render();
}

init().catch(error => {
  $('#work-content').innerHTML = empty('基础应用实训服务暂时无法连接，请确认 server.py 正在运行，然后刷新页面。');
  toast(error.message, true);
});
