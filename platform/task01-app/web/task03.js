const {$, escapeHtml: esc, icon, dateText, paintIcons, toast, request, post} = window.EdgeLab;
const API = '/api/task03/';
const LABELS = ['圆形', '方形', '三角形'];
const ACTIONS = {dataset: '生成图像数据', train: '训练模型', evaluate: '测试模型', infer: '单图识别', compare: '检测与分割'};
const NOTES = {
  data: ['数据与预处理', '说明训练、验证、测试集的用途，以及固定背景二值化对输入的要求。'],
  training: ['训练过程', '记录轮数、学习率、实际设备，并结合损失和验证准确率解释训练现象。'],
  analysis: ['算法与结果分析', '说明测试准确率、混淆矩阵和单图结果，比较分类、目标定位、前景分割的输出。'],
  conclusion: ['实验结论与问题处理', '记录本次结论、遇到的问题及处理方法，说明真实场景应用还需验证哪些条件。'],
};
const STEPS = [
  {title: '任务认知', subtitle: '认识三种图像算法', tab: 'overview', instruction: '从一张图像得到类别、位置或像素区域。以几何图形为对象，完成真实训练、独立测试和单图识别，并对比固定背景下的目标定位与分割。', criteria: '阅读目标，确认教学数据与算法适用范围。'},
  {title: '准备图像数据', subtitle: '区分训练、验证与测试', tab: 'dataset', instruction: '生成三类独立采样的教学图像。训练集用于更新权重，验证集观察训练过程，测试集仅在训练完成后评估。改变随机种子可以创建新的实训数据版本。', criteria: '生成 180 张训练图、60 张验证图和 60 张测试图。重新生成数据后需重新训练与测试。'},
  {title: '训练分类模型', subtitle: '观察损失与准确率', tab: 'train', instruction: '调整轮数和学习率，使用 PaddlePaddle 训练小型卷积神经网络。输入为固定背景二值图，输出为三类得分。曲线显示每轮真实计算结果。', criteria: '完成至少一次训练，保存真实设备、训练参数、曲线和模型权重。'},
  {title: '测试与单图识别', subtitle: '评估当前模型', tab: 'evaluate', instruction: '在独立测试集评估当前模型，查看混淆矩阵与错分样例，再识别一张新生成或上传的图像。新训练的模型需要重新评估。', criteria: '当前模型完成一次测试和一次单图识别。准确率反映本次教学数据，不设置虚构的达标数值。'},
  {title: '比较算法输出', subtitle: '类别、位置与像素区域', tab: 'compare', instruction: '分类模型回答图像属于哪类；固定背景阈值分割给出前景像素；连通域方法定位相互分离的目标。运行示例，查看边框坐标和掩膜 IoU。', criteria: '完成一次检测与分割示例，认识固定背景、目标分离等适用条件。'},
  {title: '实验报告与提交', subtitle: '整理结果与适用范围', tab: 'report', instruction: '结合数据、训练曲线、测试指标和算法对比完成报告。提交后保存本次证据快照，继续修改会产生新的待提交版本。', criteria: '前五步完成，填写姓名、学号和四项实验记录。'},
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
const settings = {seed: 42, epochs: 10, learning_rate: 0.003, device: 'cpu'};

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
  const counts = current('dataset')?.result.counts;
  $('#stat-checks').innerHTML = `${counts ? Object.values(counts).reduce((a, b) => a + b, 0) : 0} <small>张</small>`;
  $('#stat-commands').textContent = percent(current('evaluate')?.result.accuracy);
  const dirty = savedVersion !== draftVersion;
  $('#stat-save').textContent = dirty ? '正在保存' : state.progress.submitted ? '已提交' : state.revision ? '草稿已保存' : '待开始';
  $('#save-time').textContent = state.revision ? dateText(state.updated_at) : '开始实训后自动保存';
  $('#steps-count').textContent = `${done} / 6`;
  $('#record-count').textContent = state.submissions.length;
  $('#host-label').textContent = '本机算法实验';
  $('#sidebar-host').textContent = current('train') ? `Paddle ${current('train').result.paddle_version} · ${current('train').result.device}` : 'PaddlePaddle 图像算法';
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
  return `<div class="content-heading"><h3>让模型识别一张图像</h3><span class="badge blue">PaddlePaddle · 图像算法</span></div>
    <p class="intro-lead">从三类几何图形开始，亲手准备数据、训练模型、测试效果，再比较不同图像算法的输出。</p>
    <div class="algorithm-grid"><div class="algorithm-card"><h4>图像分类</h4><strong>“它是什么？”</strong><p>训练卷积网络，输出圆形、方形、三角形的类别得分。</p></div><div class="algorithm-card"><h4>目标定位</h4><strong>“它在哪里？”</strong><p>用前景连通域找到分离目标，输出每个目标的矩形边框。</p></div><div class="algorithm-card"><h4>前景分割</h4><strong>“哪些像素属于目标？”</strong><p>比较像素与固定背景的差异，输出二值掩膜和 IoU。</p></div></div>
    ${hint('本次使用自动生成的几何图形教学数据。分类输入经过固定浅色背景二值化，检测与分割采用基础图像处理方法。模型在真实照片、复杂背景中的效果需要另行验证。')}
    <div class="course-facts"><div><span>样本划分</span><strong>180 训练 / 60 验证 / 60 测试</strong></div><div><span>保存内容</span><strong>模型权重、曲线、指标与报告</strong></div></div>
    <button class="button primary" data-action="begin">${icon('terminal')}${state.intro_confirmed ? '继续准备数据' : '确认目标，开始实训'}</button>`;
}

function dataset() {
  const job = current('dataset');
  return `<div class="content-heading"><h3>生成并检查图像数据</h3><span class="badge neutral">32 × 32 · 三类别</span></div>
    <p class="algorithm-help">颜色、大小和位置随机变化，颜色与类别无对应关系。三个数据子集分别采样；标签按图形生成规则产生。每类训练 60 张，验证和测试各 20 张。</p>
    <div class="algorithm-toolbar"><label>数据随机种子<input type="number" min="0" max="2147483647" step="1" data-setting="seed" value="${settings.seed}" ${disabled(running())}></label><button class="button primary" data-run="dataset" ${disabled(running())}>${job ? '重新生成数据' : '生成教学数据'}</button></div>
    ${job ? hint('重新生成后会切换到新的数据版本，需要重新训练、测试和识别。历史结果仍在运行记录中。') : ''}
    ${job ? `<div class="metric-row">${metric('训练集', job.result.counts.train, '张')}${metric('验证集', job.result.counts.validation, '张')}${metric('测试集', job.result.counts.test, '张')}</div><img class="dataset-picture" src="${asset(job, 'dataset.png')}" alt="教学训练样本，三行依次为圆形、方形、三角形，每行四个样本"><p class="image-caption">训练样本预览。三行依次为圆形、方形、三角形。种子 ${job.result.seed} · 版本 ${job.id.slice(0, 8)}</p><details class="algorithm-details"><summary>查看数据校验信息</summary><div class="model-spec">SHA-256 ${esc(job.result.sha256)}<br>各子集独立采样，划分后保持固定，训练代码仅读取训练和验证子集。</div></details>` : empty('点击“生成教学数据”，查看本次实训图像及数据划分。')}`;
}

function chart(history, accuracyChart) {
  const width = 360, height = 155;
  const max = accuracyChart ? 1 : Math.max(0.1, ...history.map(row => row.loss)) * 1.1;
  const point = (row, index, key) => `${36 + index / Math.max(1, history.length - 1) * 310},${125 - row[key] / max * 102}`;
  const lines = accuracyChart ? ['train_accuracy', 'validation_accuracy'] : ['loss'];
  return `<div class="chart"><h4>${accuracyChart ? '准确率' : '训练损失'}</h4><svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${accuracyChart ? '训练与验证准确率随轮数变化' : '训练损失随轮数变化'}"><path d="M36 20V125H348" fill="none" stroke="#dce3ee"/>${[0, .5, 1].map(t => `<path d="M36 ${125 - t * 102}H348" stroke="#edf1f7"/><text x="2" y="${129 - t * 102}">${accuracyChart ? (t * 100).toFixed(0) + '%' : (t * max).toFixed(2)}</text>`).join('')}${lines.map((key, index) => `<polyline points="${history.map((row, i) => point(row, i, key)).join(' ')}" fill="none" stroke="${index ? '#249b86' : '#2860df'}" stroke-width="2"/>${history.map((row, i) => { const [cx, cy] = point(row, i, key).split(','); return `<circle cx="${cx}" cy="${cy}" r="2" fill="${index ? '#249b86' : '#2860df'}"><title>第 ${row.epoch} 轮，${key} = ${row[key].toFixed(4)}</title></circle>`; }).join('')}`).join('')}<text x="34" y="146">第 1 轮</text><text x="300" y="146">第 ${history.length} 轮</text></svg><div class="chart-legend"><span>训练${accuracyChart ? '准确率' : '损失'}</span>${accuracyChart ? '<span class="validation">验证准确率</span>' : ''}</div></div>`;
}

function training() {
  const job = current('train');
  const pending = state.jobs.find(item => item.status === 'running' && item.action === 'train');
  const history = pending?.progress?.history || job?.result.history;
  const last = history?.at(-1);
  return `<div class="content-heading"><h3>训练一个小型卷积网络</h3><span class="badge blue">真实权重更新</span></div>
    <div class="model-spec">RGB 图像 → 固定背景前景二值化 → 1 × 32 × 32 输入<br>Conv 1→8 → ReLU → Pool → Conv 8→16 → ReLU → Pool → 全连接 1024→32→3<br>优化器 Adam · 交叉熵损失 · 批量 30 · 初始化种子 42</div>
    <div class="algorithm-toolbar"><label>训练轮数<input type="number" min="1" max="30" step="1" data-setting="epochs" value="${settings.epochs}" ${disabled(running())}></label><label>学习率<input type="number" min="0.0001" max="0.03" step="0.0001" data-setting="learning_rate" value="${settings.learning_rate}" ${disabled(running())}></label><label>训练设备<select data-setting="device" ${disabled(running())}><option value="cpu" ${settings.device === 'cpu' ? 'selected' : ''}>CPU</option><option value="gpu" ${settings.device === 'gpu' ? 'selected' : ''}>GPU（需可用环境）</option></select></label><button class="button primary" data-run="train" ${disabled(running() || !current('dataset'))}>${job ? '重新训练模型' : '开始训练'}</button></div>
    ${!current('dataset') ? hint('先到“图像数据”生成本次数据集。') : hint('参数用于下一次训练。GPU 不可用时会记录失败原因；可切回 CPU。验证集只用于观察，测试集在训练完成后单独评估。')}
    ${last ? `<div class="metric-row">${metric('训练损失', last.loss.toFixed(4))}${metric('训练准确率', percent(last.train_accuracy))}${metric('验证准确率', percent(last.validation_accuracy))}</div><div class="chart-grid">${chart(history, false)}${chart(history, true)}</div><details class="algorithm-details"><summary>查看逐轮数值</summary><div class="table-wrap"><table class="data-table"><thead><tr><th>轮数</th><th>损失</th><th>训练准确率</th><th>验证准确率</th></tr></thead><tbody>${history.map(row => `<tr><td>${row.epoch}</td><td>${row.loss.toFixed(4)}</td><td>${percent(row.train_accuracy)}</td><td>${percent(row.validation_accuracy)}</td></tr>`).join('')}</tbody></table></div></details>` : empty('开始训练后，这里显示每轮损失和准确率。')}
    ${job ? `<p class="image-caption">当前模型 ${job.id.slice(0, 8)} · ${job.result.epochs} 轮 · 学习率 ${job.result.learning_rate} · 实际设备 ${esc(job.result.device)} · 训练耗时 ${job.result.seconds.toFixed(2)} 秒</p><div class="toolbar"><a class="button" href="${asset(job, 'model.pdparams')}">${icon('download')}下载模型权重</a><button class="button" data-log="${job.id}">查看训练日志</button></div>` : ''}
    <p class="algorithm-help">下载的 algorithm_runner.py 包含网络结构、数据处理和训练源码。训练耗时包括迭代与权重保存；图像推理在 CPU 上评估。</p>`;
}

function evaluation() {
  const test = current('evaluate');
  const inference = current('infer');
  return `<div class="content-heading"><h3>使用独立测试集核对效果</h3><button class="button primary" data-run="evaluate" ${disabled(running() || !current('train'))}>运行模型测试</button></div>
    ${!current('train') ? hint('请先完成模型训练。新模型生成后，测试和单图识别需要重新运行。') : `<p class="algorithm-help">当前模型 ${state.model_id.slice(0, 8)}，测试集 60 张。矩阵行为真实类别，列为预测类别；对角线是预测正确的数量。</p>`}
    ${test ? `<div class="metric-row">${metric('测试准确率', percent(test.result.accuracy))}${metric('测试样本', test.result.count, '张')}${metric('评估设备', esc(test.result.device))}</div><div class="table-wrap"><table class="data-table confusion"><caption class="image-caption">混淆矩阵（真实类别 ↓ / 预测类别 →）</caption><thead><tr><th>真实 / 预测</th>${LABELS.map(label => `<th>${label}</th>`).join('')}</tr></thead><tbody>${test.result.confusion_matrix.map((row, i) => `<tr><th>${LABELS[i]}</th>${row.map((n, j) => `<td class="${i === j ? 'correct' : ''}">${n}</td>`).join('')}</tr>`).join('')}</tbody></table></div><div class="table-wrap"><table class="data-table"><thead><tr><th>类别</th><th>精确率</th><th>召回率</th><th>样本数</th></tr></thead><tbody>${test.result.per_class.map(row => `<tr><td>${row.label}</td><td>${percent(row.precision)}</td><td>${percent(row.recall)}</td><td>${row.support}</td></tr>`).join('')}</tbody></table></div><details class="algorithm-details"><summary>查看测试样例（错分优先）</summary><img class="algorithm-picture" src="${asset(test, 'test.png')}" alt="按表格顺序排列的十二张测试样例"><div class="table-wrap"><table class="data-table"><thead><tr><th>样例编号</th><th>真实</th><th>预测</th><th>最高得分</th></tr></thead><tbody>${test.result.examples.map(row => `<tr><td>${row.index}</td><td>${row.actual}</td><td>${row.predicted}</td><td>${percent(row.score)}</td></tr>`).join('')}</tbody></table></div></details>` : empty('运行测试后显示真实评估结果和混淆矩阵。')}
    <div class="section-divider"></div><div class="content-heading"><h3>识别一张新图像</h3><span class="badge neutral">CPU 推理</span></div><p class="algorithm-help">可生成一个新样本，或上传浅色背景、单个居中的圆形、方形或三角形 PNG/JPEG（文件 ≤ 1 MB，≤ 400 万像素）。预处理会把图像缩放到 32 × 32 并提取前景。类别得分为 softmax 输出。</p>
    <div class="toolbar"><button class="button primary" data-run="infer" ${disabled(running() || !current('train'))}>识别新生成样本</button><button class="button" data-action="upload" ${disabled(running() || !current('train'))}>${icon('folder')}上传图片识别</button></div>
    ${inference ? `<div class="inference-grid"><div><div class="inference-images"><img src="${asset(inference, 'input.png')}" alt="识别原图"><img src="${asset(inference, 'input-mask.png')}" alt="送入模型的前景二值图"></div><p class="image-caption">原图 / 二值输入</p></div><div><strong>预测类别：${inference.result.predicted}</strong><p class="image-caption">${inference.result.actual ? `生成标签 ${inference.result.actual}` : '用户上传，真实标签由学生核对'} · 前向计算 ${inference.result.milliseconds.toFixed(2)} ms · 前景占比 ${percent(inference.result.foreground_ratio)}</p>${LABELS.map((label, i) => `<div class="score-row"><span>${label}</span><span class="score-track"><i style="width:${inference.result.scores[i] * 100}%"></i></span><span>${percent(inference.result.scores[i])}</span></div>`).join('')}${inference.result.foreground_ratio < 0.03 || inference.result.foreground_ratio > 0.85 ? '<p class="image-caption">前景比例异常，请检查背景或目标大小。模型仍会从三类中输出一个类别。</p>' : ''}</div></div>` : ''}`;
}

function comparison() {
  const job = current('compare');
  return `<div class="content-heading"><h3>从类别到位置，再到像素</h3><button class="button primary" data-run="compare" ${disabled(running() || !current('dataset'))}>运行检测与分割</button></div>
    ${hint('分类来自上一页训练的 CNN。这里的定位与分割采用固定背景阈值和四连通域方法，适用于浅色背景、目标分离的教学图像。复杂背景、重叠目标需要更合适的数据与算法。')}
    <div class="algorithm-grid"><div class="algorithm-card"><h4>分类输出</h4><strong>${current('infer') ? `预测 ${current('infer').result.predicted}` : '先完成单图识别'}</strong><p>对单张输入给出一个类别及三类得分。无需输出边框或掩膜。</p></div><div class="algorithm-card"><h4>目标定位输出</h4><strong>${job ? `${job.result.object_count} 个目标边框` : '等待运行'}</strong><p>根据前景的四连通域给出边框。此步骤只定位，不为每个目标预测类别。</p></div><div class="algorithm-card"><h4>前景分割输出</h4><strong>${job ? `掩膜 IoU ${percent(job.result.mask_iou)}` : '等待运行'}</strong><p>白色为前景，黑色为背景。IoU 为预测掩膜与已知几何真值的交并比。</p></div></div>
    ${job ? `<div class="algorithm-grid">${[['scene.png', '原始多目标教学图'], ['detection.png', '连通域目标定位'], ['mask.png', '二值前景掩膜']].map(([name, title]) => `<div class="algorithm-card"><h4>${title}</h4><img class="algorithm-picture" src="${asset(job, name)}" alt="${title}"></div>`).join('')}</div><p class="image-caption">已知目标 ${job.result.expected_count} 个 · 实测定位 ${job.result.object_count} 个 · 前景 ${job.result.foreground_pixels} 像素</p><div class="table-wrap"><table class="data-table"><thead><tr><th>目标编号</th><th>左上角 (x1, y1)</th><th>右下角 (x2, y2)</th></tr></thead><tbody>${job.result.boxes.map((box, index) => `<tr><td>${index + 1}</td><td>(${box[0]}, ${box[1]})</td><td>(${box[2]}, ${box[3]})</td></tr>`).join('')}</tbody></table></div><p class="image-caption">原图 192 × 64 像素，坐标原点在左上角，右下角采用不包含边界的坐标。</p>` : empty('运行后查看同一幅教学场景的边框与像素掩膜。')}`;
}

function report() {
  const labels = {name: '姓名 *', student_id: '学号 *', group: '小组'};
  return `<div class="content-heading"><h3>整理算法实训报告</h3><span id="draft-label" class="muted">草稿已保存</span></div>
    <div class="student-grid">${Object.entries(labels).map(([key, label]) => `<label for="profile-${key}">${label}<input id="profile-${key}" data-section="profile" data-field="${key}" value="${esc(draft.profile[key])}" maxlength="10000" ${key !== 'group' ? 'required' : ''}></label>`).join('')}</div>
    <div class="model-spec">数据版本 ${state.dataset_id?.slice(0, 8) || '待生成'} · 模型版本 ${state.model_id?.slice(0, 8) || '待训练'}<br>测试准确率 ${percent(current('evaluate')?.result.accuracy)} · 单图识别 ${current('infer')?.result.predicted || '待运行'} · 定位/分割 ${current('compare') ? '已运行' : '待运行'}</div>
    <div class="algorithm-notes">${Object.entries(NOTES).map(([key, [title, placeholder]]) => `<label for="note-${key}">${title} *<textarea id="note-${key}" data-section="notes" data-field="${key}" placeholder="${placeholder}" maxlength="10000" required>${esc(draft.notes[key])}</textarea></label>`).join('')}</div>
    ${hint('报告保留数据版本、逐轮曲线、测试矩阵、单图识别结果、算法对比、源码校验与运行日志。提交保存为本机服务中的独立版本，可在实验记录中下载。')}
    <div class="toolbar"><button class="button" data-action="save">${icon('save')}保存草稿</button><button class="button primary" id="submit-report" data-action="submit" disabled>提交实验报告</button></div><p class="algorithm-help">前五步及必填项完成后可提交。当前指标适用于教学数据，真实场景泛化和 Jetson 性能需在现场验证。</p>`;
}

function history() {
  if (!state.jobs.length) return '';
  return `<details class="job-history"><summary>运行记录（${state.jobs.length} 次）</summary><div class="table-wrap"><table class="data-table"><thead><tr><th>操作</th><th>时间</th><th>状态</th><th>日志</th></tr></thead><tbody>${state.jobs.slice().reverse().map(job => `<tr><td>${ACTIONS[job.action]}<small class="muted"> · ${job.id.slice(0, 8)}</small></td><td>${dateText(job.started_at)}</td><td>${{running: '运行中', completed: '已完成', failed: '失败'}[job.status]}</td><td><button class="text-button" data-log="${job.id}">详情</button></td></tr>`).join('')}</tbody></table></div></details>`;
}

function renderWork() {
  const content = {overview, dataset, train: training, evaluate: evaluation, compare: comparison, report};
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
  $('#records-content').innerHTML = state.submissions.length ? state.submissions.slice().reverse().map((item, index) => `<div class="record-card"><div><strong>任务 3 · 算法应用报告 ${state.submissions.length - index}</strong><p>${dateText(item.time)} · 版本 ${item.revision} · 本地提交快照</p></div><a class="button" href="${API}submissions/${item.id}">${icon('download')}下载报告</a></div>`).join('') : empty('尚未提交报告。完成实训并填写报告后，本页显示保存的提交版本。');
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
  const params = action === 'dataset' ? {seed: Number(settings.seed)} : action === 'train' ? {
    epochs: Number(settings.epochs), learning_rate: Number(settings.learning_rate), device: settings.device, seed: 42,
  } : {seed: Math.floor(Math.random() * 2147483647)};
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
      await switchStep(1);
    }
    if (button.dataset.action === 'upload') {
      $('#image-file').value = '';
      $('#image-file').click();
    }
    if (button.dataset.action === 'save') {
      await saveDraft();
      toast('实验草稿已保存。');
    }
    if (button.dataset.action === 'submit') {
      await saveDraft();
      state = await post(API + 'submit', {});
      render();
      toast('任务3报告已提交，可在实验记录中下载。');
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

$('#image-file').addEventListener('change', async event => {
  const file = event.target.files[0];
  if (!file) return;
  try {
    if (file.size > 1_000_000 || !['image/png', 'image/jpeg'].includes(file.type)) throw new Error('请选择不超过 1 MB 的 PNG 或 JPEG 图像。');
    const image = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error('图片读取失败，请重新选择。'));
      reader.readAsDataURL(file);
    });
    await run('infer', {image});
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
  $('#work-content').innerHTML = empty('算法实训服务暂时无法连接，请确认 server.py 正在运行，然后刷新页面。');
  toast(error.message, true);
});
