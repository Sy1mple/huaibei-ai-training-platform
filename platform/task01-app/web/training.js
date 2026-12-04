/* Training detail pages /training/01..09.
   Structure follows ui-notebook-map.json (backend course v2). Only existing /api/v2 endpoints are called;
   everything else is an explicit "在 Notebook 中完成" entry. */
(() => {
'use strict';
const API = '/api/v2';

/* ---------- task definitions (from ui-notebook-map.json) ---------- */
const NB = (points) => ({type: 'notebook', points});
const PREP = {intro: '导入公共模块，检查依赖，并为本次实验创建独立的结果目录。', items: [NB(['导入课程公共模块（engine / speech / depth）', '创建“实验结果/v2-时间/”目录，用于保存报告与证据文件'])]};
const TAIL = {items: [{type: 'report'}]};
const TASKS = {
 1: {title: '智能边缘设备操作系统实训', cat: '环境与设备',
  results: ['系统信息、Python 版本、NVMe 与设备列表', '命令结果、文件权限与运行报告'],
  limits: '系统命令、网络检查和文件权限实验在 Notebook 中执行，页面不提供远程命令执行。',
  tabs: [
   Object.assign({name: '0　准备环境与结果目录'}, PREP),
   {name: '1　检查运行环境', intro: '检查开发板的操作系统、Python 与存储，并核对实际连接的外设。',
    items: [{type: 'devices'}, NB(['操作系统与内核、CPU 架构', 'Python 版本与虚拟环境', 'NVMe 存储与文件权限', '网络接口与 USB 外设核对'])]},
   {name: '2　验证后端与在线 Python', intro: '确认课程后端服务可用，并在 Notebook 中用 Python 调用后端接口。',
    items: [{type: 'health'}, NB(['调用 /api/v2/health 与 /api/v2/devices', '编写并运行学生代码单元', '保存运行结果'])]},
   Object.assign({name: '实验拓展与校验'}, TAIL)]},
 2: {title: '智能边缘设备计算框架应用', cat: '框架与模型', saveDir: 'task02-v3-时间',
  results: ['参数、输入、误差与原始计时样本', '模型、导出资产与优化结论'],
  limits: '任务 2 的 GPU 训练、CUDA 编译与性能实验都在 Notebook 中完成；页面只读取大纲与本机教师样例，不会启动训练或执行代码。',
  tabs: [
   {name: '概览与验证', intro: '任务 2 共 17 个章节，每章一份独立 Notebook，统一使用 Paddle GPU 内核；GPU 不可用时 Notebook 会直接报错，不会切换到 CPU。第 13、15 章依赖第 05 章生成的训练检查点。',
    items: [{type: 'gpu-overview'}]},
   {name: 'GPU 编程基础', items: [{type: 'gpu-sections', ids: ['environment', 'tensors', 'memory', 'autograd']}]},
   {name: '训练与梯度优化', items: [{type: 'gpu-sections', ids: ['vectorization', 'training', 'accumulation', 'amp']}]},
   {name: '自定义算子与 CUDA', items: [{type: 'gpu-sections', ids: ['pylayer', 'cuda-op', 'fusion-benchmark']}]},
   {name: '精度、融合与性能分析', items: [{type: 'gpu-sections', ids: ['precision', 'conv-bn', 'profiling']}]},
   {name: '导出与部署调优', items: [{type: 'gpu-sections', ids: ['static-export', 'deployment']}]},
   {name: '独立挑战与实验报告', items: [{type: 'gpu-sections', ids: ['challenge-report']}]}]},
 3: {title: '智能边缘设备算法应用', cat: 'RGB-D视觉算法', saveDir: 'task03-小节号-学号-时间',
  results: ['真实RGB-D样本、分类与检测结果、逐物体距离', '人像掩码、人脸与姿态深度、距离叠加视频、评估报告'],
  limits: '主实验在上方14个独立Notebook中完成，使用深度摄像头RGB-D数据。距离为标定投影后的近似轴向Z；无效深度显示未知。以下保留已有模型辅助面板；分类输出Top5标签，人像分割不等于任意物体分割。',
  tabs: [
   Object.assign({name: '0　准备环境与结果目录'}, PREP),
   {name: '1　数据集清单与输入格式', intro: '了解本任务使用的模型与输入格式，数据集整理在 Notebook 中完成。',
    items: [{type: 'models'}, NB(['样本清单与输入格式', '图片与视频的读取方式'])]},
   {name: '2　分类、检测、分割、人脸与姿态', intro: '上传图片，选择算法运行：图像分类（MobileNetV2）、目标检测（YOLOX）、人像分割（PP-HumanSeg）、人脸检测（YuNet）、人体姿态（MediaPipe）。',
    items: [{type: 'infer', tasks: ['classification', 'detection', 'segmentation', 'face', 'pose'], media: 'image', title: '图像算法'}]},
   {name: '3　视频分类、检测与分割', intro: '上传短视频，逐帧做分类、检测或人像分割，输出逐帧结果图与 results.json。',
    items: [{type: 'infer', tasks: ['classification', 'detection', 'segmentation'], media: 'video'}]},
   Object.assign({name: '实验拓展与校验'}, TAIL)]},
 4: {title: '智能边缘设备基础应用', cat: 'USB语音应用', saveDir: 'task04-voice-小节号-学号-时间',
  results: ['原始、带噪、降噪与增强WAV，波形、频谱和指标', 'GPU识别文本、真实唤醒事件、远程任务、对话历史和实验报告'],
  limits: '上方14节独立Notebook围绕USB语音设备设计。默认公开音频，支持上传WAV和手动USB录音；远程唤醒指远程发起开发板限时监听，唤醒词为小微小微。对话使用离线知识库，尚未部署生成式大模型；现场唤醒与声源角度需真实事件验收。',
  tabs: [
   {name: '录音、降噪与增强', intro: '每节包含原理、可运行示例、参数对比、独立编程和结果报告。切换输入方式会清除入口旧输出。', items: [NB(['00 USB语音设备与SDK通道认识', '01 USB录音与PCM音频格式', '02 语音质量检查与活动分段', '03 语音降噪', '04 语音增强', '05 降噪增强的效果评估与失败分析'])]},
   {name: '唤醒、识别与远程监听', intro: '区分协议教学帧、真实硬件事件、远程请求完成和设备实际唤醒。', items: [NB(['06 语音唤醒协议与串口拆包', '07 语音唤醒', '08 语音识别', '09 语音远程唤醒'])]},
   {name: '语音对话与综合验收', intro: '支持公开文件、上传语音及手动现场录音。保留原始识别错误，未知问题转交教师。', items: [NB(['10 语音智能对话', '11 语音合成与USB音频播报', '12 语音输入到对话回答的完整实验', '13 语音功能综合验收与故障排查'])]}
  ]},
 5: {title: '产品智能分拣系统搭建', cat: '从零逐步搭建三维产线', saveDir: 'task05-build-小节编号-时间',
  results: ['每节实际构建的部件、场景JSON与预览', '最后一节的完整输送、检测、推料与收料联动记录'],
  limits: '参照DigitalTwinUnity源码逐步搭建。前面各节只增加并单独测试对应模块，完整联动放在最后一节。预览界面为中文；本节新增部件高亮，可与前节对比。不使用实训3模型，分拣采用学生编写的教学规则。',
  tabs: [{name:'分步搭建说明',items:[NB(['每节运行代码生成不同的场景，不是反复打开同一完整产线','修改Notebook中的部件坐标和尺寸会直接改变三维预览','前面逐节搭建与模块测试，最后才整线联动','原MIT源码与控制代码保存在lab_sources/stepbuild-source'])]}]},
 6: {title: "产品质量检测系统搭建", cat: "视觉质检与语音应用", saveDir: 'task06-小节号-时间', results: ['输入、参数、图像、事件、评估与实验报告'], limits: "公开缺陷数据、参考残差基线、缺陷掩码、OK/NG与独立测试。基线不是工业缺陷深度模型；现场产品需要重建参考与验证。", tabs: [{name: '分小节应用实训', intro: "默认公开文件，不自动采集；支持上传图片和修改版摄像头SDK。语音复用实训4、9，播放明确从开发板USB扬声器输出。", items: [NB(["00 产品质检需求与合格标准", "01 产品缺陷数据集与标注", "02 产品定位与检测区域提取", "03 产品外观异常检测", "04 缺陷区域分割与面积统计", "05 合格判定与验证集调参", "06 连续产品检测与结果统计", "07 质检误检漏检与分割评估", "08 质检语音查询与结果播报", "09 产品质量检测系统综合搭建"])]}]},
 7: {title: "生产安全监控系统搭建", cat: "RGB-D安全监控与语音应用", saveDir: 'task07-小节号-时间', results: ['输入、参数、图像、事件、评估与实验报告'], limits: "复用实训3 GPU人员与姿态模型。距离为相机轴向Z；姿态规则不是已验证的跌倒识别。提供区域告警、连续帧确认、事件视频及语音查询。", tabs: [{name: '分小节应用实训', intro: "默认公开文件，不自动采集；支持上传图片和修改版摄像头SDK。语音复用实训4、9，播放明确从开发板USB扬声器输出。", items: [NB(["00 生产场景与安全监控规则", "01 监控图片视频与RGB-D输入", "02 人员检测与区域人数统计", "03 危险区域划定与人员进入判断", "04 人员距离与接近风险判断", "05 人体姿态分析与异常动作规则", "06 连续帧确认与告警解除", "07 告警截图与事件留档", "08 安全监控语音查询与告警播报", "09 监控误报漏报与规则评估", "10 生产安全监控系统综合搭建"])]}]},
 8: {title: "产品票务管理系统搭建", cat: "摄像头SDK与票务应用", saveDir: 'task08-小节号-时间', results: ['输入、参数、操作记录及实验报告'], limits: "扫码采集走修改过的摄像头SDK；默认教学二维码，支持上传图片。核销使用SQLite事务；作废不涉及真实资金退款。", tabs: [{name: '分小节应用实训', intro: '每节独立Notebook，包含示例、参数对比、异常案例、独立编程与报告。', items: [NB(["00 票务业务流程与数据库设计", "01 票券创建与二维码生成", "02 图片扫码与摄像头SDK采集", "03 票券有效期与场次校验", "04 票券核销与重复核销拦截", "05 并发核销与事务处理", "06 票券作废与操作记录", "07 票务语音查询与结果播报", "08 票务统计与异常情况测试", "09 产品票务管理系统综合搭建"])]}]},
 9: {title: "智能客户服务系统搭建", cat: "麦克风SDK与语音客服", saveDir: 'task09-小节号-时间', results: ['输入、参数、操作记录及实验报告'], limits: "录音与硬件唤醒走USB设备适配通道，默认公开音频。识别复用Whisper CUDA，知识对话为离线FAQ检索，尚未部署生成式大模型。现场监听与扬声器播放需明确开启。", tabs: [{name: '分小节应用实训', intro: '每节独立Notebook，包含示例、参数对比、异常案例、独立编程与报告。', items: [NB(["00 客服场景与知识库整理", "01 文字提问与知识检索", "02 语音识别", "03 语音唤醒与限时监听", "04 语音降噪与语音增强", "05 语音智能对话", "06 客服回答与语音播报", "07 未知问题与转人工处理", "08 客服效果评估与对话记录", "09 智能客户服务系统综合搭建"])]}]}
};

const TASK_NAMES = {classification: '图像分类', detection: '目标检测', segmentation: '人像分割', face: '人脸检测', pose: '人体姿态'};
const COCO = ['人','自行车','汽车','摩托车','飞机','公交车','火车','卡车','船','交通灯','消防栓','停车标志','停车计时器','长椅','鸟','猫','狗','马','羊','牛','大象','熊','斑马','长颈鹿','背包','雨伞','手提包','领带','行李箱','飞盘','滑雪板','单板滑雪','运动球','风筝','棒球棒','棒球手套','滑板','冲浪板','网球拍','瓶子','红酒杯','杯子','叉子','刀','勺子','碗','香蕉','苹果','三明治','橙子','西兰花','胡萝卜','热狗','披萨','甜甜圈','蛋糕','椅子','沙发','盆栽','床','餐桌','马桶','电视','笔记本电脑','鼠标','遥控器','键盘','手机','微波炉','烤箱','烤面包机','水槽','冰箱','书','时钟','花瓶','剪刀','泰迪熊','吹风机','牙刷'];
const STATUS_TEXT = {queued: '等待运行', running: '正在处理', completed: '已完成', failed: '运行失败'};

/* ---------- helpers ---------- */
function h(tag, attrs, ...kids) {
 const el = document.createElement(tag);
 for (const [k, v] of Object.entries(attrs || {})) {
  if (v == null || v === false) continue;
  if (k === 'class') el.className = v;
  else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
  else el.setAttribute(k, v === true ? '' : v);
 }
 for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : String(kid));
 return el;
}
const pad = n => String(n).padStart(2, '0');
const art = (id, name) => `${API}/jobs/${id}/artifacts/${encodeURIComponent(name)}`;
const fmt = v => typeof v === 'number' ? (Number.isInteger(v) ? String(v) : v.toFixed(3)) : String(v);

async function getJSON(path) {
 const r = await fetch(API + path, {cache: 'no-store'});
 const d = await r.json().catch(() => ({}));
 if (!r.ok) throw new Error(d.error || ('HTTP ' + r.status));
 return d;
}
function setStatus(el, state, text) { el.className = 'status ' + (state || ''); el.textContent = text; }

/* POST, then poll the job until completed/failed. Never reports success before the backend does. */
async function runJob(endpoint, body, statusEl) {
 setStatus(statusEl, 'queued', '正在提交…');
 const r = await fetch(API + endpoint, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
 const d = await r.json().catch(() => ({}));
 if (r.status !== 202) throw new Error(d.error || ('提交失败（HTTP ' + r.status + '）'));
 const started = Date.now();
 for (;;) {
  const job = await fetch(d.status_url, {cache: 'no-store'}).then(x => x.json());
  const secs = Math.round((Date.now() - started) / 1000);
  if (job.status === 'completed') { setStatus(statusEl, 'completed', `已完成 · 用时 ${secs} 秒 · 任务 ${d.id.slice(0, 8)}`); return {id: d.id, result: job.result || {}}; }
  if (job.status === 'failed') throw new Error(job.error || '后端未返回错误信息');
  setStatus(statusEl, job.status, `${STATUS_TEXT[job.status] || job.status}… ${secs} 秒`);
  if (secs > 600) throw new Error('等待超过 10 分钟，已停止查询');
  await new Promise(res => setTimeout(res, 1000));
 }
}
function fail(statusEl, err) { setStatus(statusEl, 'failed', '运行失败：' + (err && err.message || err)); }

const fileToB64 = file => new Promise((res, rej) => {
 const fr = new FileReader();
 fr.onload = () => res(String(fr.result).split(',')[1] || '');
 fr.onerror = () => rej(new Error('文件读取失败'));
 fr.readAsDataURL(file);
});
async function urlToB64(url) { const b = await fetch(url).then(r => { if (!r.ok) throw new Error('无法读取结果文件'); return r.blob(); }); return fileToB64(b); }

/* Decode any audio file and re-encode as 16 kHz mono PCM16 WAV (what the ASR endpoint requires). */
async function toWav16k(file) { return BoardIO.normalize(file); }

function kv(obj, skip = []) {
 const dl = h('dl', {class: 'kv'});
 for (const [k, v] of Object.entries(obj)) {
  if (skip.includes(k) || v == null || typeof v === 'object') continue;
  dl.append(h('dt', {}, k), h('dd', {}, fmt(v)));
 }
 return dl;
}
function raw(obj) { return h('details', {class: 'raw'}, h('summary', {}, '查看原始返回 JSON'), h('pre', {}, JSON.stringify(obj, null, 2))); }
function figure(src, caption, link, kind = 'img') {
 return h('figure', {}, kind === 'img' ? h('img', {src, alt: caption, loading: 'lazy'}) : h('video', {src, controls: true}),
  h('figcaption', {}, h('span', {}, caption), link ? h('a', {href: link, target: '_blank', rel: 'noopener'}, '打开原图') : null));
}
function box(title, badge, sub, ...body) {
 return h('section', {class: 'box'}, h('h3', {}, title, badge ? h('span', {class: 'badge ' + (badge === 'Notebook' ? 'nb' : 'api')}, badge) : null), sub ? h('p', {class: 'sub'}, sub) : null, ...body);
}

/* ---------- result renderers ---------- */
function renderImageResult(task, result, opts = {}) {
 const wrap = h('div', {});
 const summary = {'任务': TASK_NAMES[task] || task, '图像尺寸': `${result.width} × ${result.height}`, '推理耗时 (ms)': result.elapsed_ms};
 if (task === 'classification') {
  wrap.append(h('h4', {}, 'Top5 类别（模型只返回标签，不返回置信度）'), h('ol', {class: 'list'}, (result.top5 || []).map(x => h('li', {}, Array.isArray(x) ? x.join(' ') : String(x)))));
 } else if (task === 'detection') {
  const rows = result.detections || [];
  summary['检测数量'] = rows.length;
  wrap.append(rows.length ? h('div', {class: 'table-wrap'}, h('table', {class: 'data'},
   h('thead', {}, h('tr', {}, h('th', {}, '#'), h('th', {}, '类别 ID'), h('th', {}, '类别（COCO）'), h('th', {}, '置信度'), h('th', {}, '框 x1, y1, x2, y2'))),
   h('tbody', {}, rows.map((d, i) => h('tr', {}, h('td', {}, i + 1), h('td', {}, d.class_id), h('td', {}, COCO[d.class_id] || '—'), h('td', {}, d.score.toFixed(3)), h('td', {}, d.box.map(v => Math.round(v)).join(', '))))))) : h('p', {class: 'empty'}, '未检测到物体。'));
 } else if (task === 'segmentation') {
  summary['人像前景占比'] = (result.foreground_ratio * 100).toFixed(1) + '%';
 } else if (task === 'face') {
  const rows = result.faces || [];
  summary['人脸数量'] = rows.length;
  wrap.append(rows.length ? h('div', {class: 'table-wrap'}, h('table', {class: 'data'},
   h('thead', {}, h('tr', {}, h('th', {}, '#'), h('th', {}, 'x'), h('th', {}, 'y'), h('th', {}, '宽'), h('th', {}, '高'), h('th', {}, '置信度'))),
   h('tbody', {}, rows.map((r, i) => h('tr', {}, h('td', {}, i + 1), r.slice(0, 4).map(v => h('td', {}, Math.round(v))), h('td', {}, Number(r[r.length - 1]).toFixed(3))))))) : h('p', {class: 'empty'}, '未检测到人脸。'));
 } else if (task === 'pose') {
  summary['定位到的人数'] = result.person_count;
  summary['输出姿态数'] = (result.poses || []).length;
  wrap.append(h('p', {class: 'sub'}, '结果图中的点为可见度较高的人体关键点；完整关键点结构见原始 JSON。'));
 }
 wrap.prepend(kv(summary));
 if (opts.raw !== false) wrap.append(raw(result));
 return wrap;
}

function renderVideoResult(task, id, result) {
 const frames = result.frames || [];
 const wrap = h('div', {}, kv({'任务': TASK_NAMES[task] || task, '视频帧率': result.fps, '处理帧数': result.processed}));
 if (task === 'classification') wrap.append(h('p', {class: 'note'}, '视频分类为逐帧物体分类，不是动作识别。'));
 const grid = h('div', {class: 'frames'});
 for (const f of frames.slice(0, 24)) {
  let label = `第 ${f.frame} 帧`;
  if (task === 'detection') label += ` · ${(f.detections || []).length} 个目标`;
  if (task === 'segmentation') label += ` · 前景 ${(f.foreground_ratio * 100).toFixed(1)}%`;
  if (task === 'classification' && f.top5 && f.top5.length) label += ` · ${String(Array.isArray(f.top5[0]) ? f.top5[0].join(' ') : f.top5[0])}`;
  if (task === 'pose') label += ` · ${f.person_count || 0} 人`;
  const name = `frame-${String(f.frame).padStart(6, '0')}.jpg`;
  grid.append(h('figure', {}, h('a', {href: art(id, name), target: '_blank', rel: 'noopener'}, h('img', {src: art(id, name), alt: label, loading: 'lazy'})), h('figcaption', {}, label)));
 }
 wrap.append(grid);
 if (frames.length > 24) wrap.append(h('p', {class: 'sub'}, `仅显示前 24 帧，共 ${frames.length} 帧。`));
 wrap.append(h('p', {}, h('a', {href: art(id, 'results.json'), target: '_blank', rel: 'noopener'}, '下载逐帧结果 results.json')));
 wrap.append(h('p', {class: 'sub'}, '结果为逐帧图像与 JSON，不是带标注的视频文件。'));
 return wrap;
}

/* ---------- widgets ---------- */
const W = {};

W.health = () => {
 const body = h('div', {}, h('p', {class: 'empty'}, '正在读取…'));
 getJSON('/health').then(d => body.replaceChildren(kv({'服务状态': d.status === 'ok' ? '正常' : d.status, '接口版本': d.version, '推理运行时': d.runtime})))
  .catch(e => body.replaceChildren(h('p', {class: 'status failed'}, '后端不可用：' + e.message)));
 return box('后端服务状态', 'GET /health', '页面每次打开时实时读取。', body);
};

W.devices = () => {
 const body = h('div', {}, h('p', {class: 'empty'}, '正在读取…'));
 getJSON('/devices').then(d => body.replaceChildren(h('dl', {class: 'kv'},
  h('dt', {}, '摄像头节点'), h('dd', {}, (d.cameras || []).length ? [...d.cameras].sort().join('、') : '未发现'),
  h('dt', {}, '串口设备'), h('dd', {}, (d.serial || []).length ? h('ul', {class: 'list'}, d.serial.map(s => h('li', {}, s.split('/').pop()))) : '未发现'))))
  .catch(e => body.replaceChildren(h('p', {class: 'status failed'}, '读取失败：' + e.message)));
 return box('开发板设备', 'GET /devices', '列出开发板上实际存在的摄像头与串口节点。', body);
};

W.models = () => {
 const body = h('div', {}, h('p', {class: 'empty'}, '正在读取…'));
 getJSON('/models').then(d => body.replaceChildren(h('div', {class: 'table-wrap'}, h('table', {class: 'data'},
  h('thead', {}, h('tr', {}, h('th', {}, '用途'), h('th', {}, '模型文件'), h('th', {}, '运行时'), h('th', {}, '大小'), h('th', {}, '状态'), h('th', {}, '来源'))),
  h('tbody', {}, (d.models || []).map(m => h('tr', {}, h('td', {}, TASK_NAMES[m.id] || (m.id === 'person' ? '人员定位' : m.id)), h('td', {}, m.filename), h('td', {}, m.runtime || '—'),
   h('td', {}, m.bytes ? (m.bytes / 1048576).toFixed(1) + ' MB' : '—'), h('td', {}, m.installed ? '已部署' : '缺失'),
   h('td', {}, m.source ? h('a', {href: m.source, target: '_blank', rel: 'noopener noreferrer'}, 'OpenCV Zoo') : '—'))))))))
  .catch(e => body.replaceChildren(h('p', {class: 'status failed'}, '读取失败：' + e.message)));
 return box('已部署的预训练模型', 'GET /models', '模型文件、来源与 SHA-256 校验由后端登记。', body);
};

W.infer = (cfg) => {
 let task = cfg.tasks[0];
 const media = cfg.media;
 const status = h('p', {class: 'status'}, '选择文件后点击运行');
 const out = h('div', {class: 'result'});
 const details = h('div', {});
 const file = h('input', {type: 'file', accept: media === 'video' ? 'video/*' : 'image/*'});
 const maxF = h('input', {type: 'number', min: 1, max: 300, value: 30});
 const stride = h('input', {type: 'number', min: 1, max: 60, value: 5});
 const seg = cfg.tasks.length > 1 ? h('div', {class: 'seg', role: 'group', 'aria-label': '算法'}, cfg.tasks.map((t, i) => h('button', {type: 'button', class: i ? '' : 'on', onclick: e => { task = t; [...e.target.parentNode.children].forEach(b => b.classList.toggle('on', b === e.target)); }}, TASK_NAMES[t]))) : null;
 const run = h('button', {class: 'btn', type: 'button'}, '运行');
 run.addEventListener('click', async () => {
  const f = file.files[0];
  if (!f) return fail(status, media === 'video' ? '请先选择视频文件' : '请先选择图片');
  if (f.size > 12e6) return fail(status, '文件超过 12 MB，请压缩或截短后再试');
  run.disabled = true; out.replaceChildren(); details.replaceChildren();
  const local = URL.createObjectURL(f);
  out.append(figure(local, '输入：' + f.name, null, media === 'video' ? 'video' : 'img'));
  try {
   const body = {task, media, data_base64: await fileToB64(f)};
   if (media === 'video') { body.max_frames = Math.min(300, Math.max(1, +maxF.value || 30)); body.stride = Math.min(60, Math.max(1, +stride.value || 1)); }
   const {id, result} = await runJob('/inference', body, status);
   if (media === 'image') {
    out.append(figure(art(id, 'output.jpg'), '结果图', art(id, 'output.jpg')));
    if (task === 'segmentation') out.append(figure(art(id, 'output.mask.png'), '人像掩码', art(id, 'output.mask.png')));
    details.append(renderImageResult(task, result));
   } else details.append(renderVideoResult(task, id, result));
  } catch (e) { fail(status, e); } finally { run.disabled = false; }
 });
 const controls = h('div', {class: 'controls'}, h('label', {class: 'field'}, media === 'video' ? '视频文件（≤ 12 MB）' : '图片（≤ 12 MB）', file),
  media === 'video' ? [h('label', {class: 'field'}, '最多处理帧数', maxF), h('label', {class: 'field'}, '抽帧间隔', stride)] : null, run);
 const title = cfg.title || (media === 'video' ? '视频逐帧推理' : (cfg.tasks.length > 1 ? '图像推理' : TASK_NAMES[task]));
 const uploadPane = h('div', {}, controls, status, out, details);
 if (media !== 'image') return box(title, 'POST /inference', '文件只用于本次推理；网页推理结果与 Notebook 实验结果分开保存，不计入实验成绩。', seg, uploadPane);

 /* ---- live camera mode: GET /api/v2/stream (hardware decode + GPU inference) ---- */
 const live = liveCamera(() => task);
 let mode = 'upload';
 const algoSeg = seg || null;
 if (algoSeg) [...algoSeg.children].forEach(b => b.addEventListener('click', () => { if (mode === 'live') live.restart(); }));
 const srcSeg = h('div', {class: 'seg', role: 'group', 'aria-label': '输入来源'},
  [['upload', '上传图片'], ['live', '摄像头实时']].map(([k, label], i) => h('button', {type: 'button', class: i ? '' : 'on', onclick: e => {
   mode = k; [...e.target.parentNode.children].forEach(b => b.classList.toggle('on', b === e.target));
   uploadPane.hidden = k !== 'upload'; live.pane.hidden = k !== 'live';
   if (k !== 'live') live.stop();
  }}, label)));
 live.pane.hidden = true;
 return box(title, 'POST /inference · GET /stream', '可上传图片，或直接用开发板摄像头实时推理。网页结果与 Notebook 实验结果分开保存，不计入实验成绩。',
  h('div', {class: 'controls'}, h('div', {class: 'field'}, '输入来源', srcSeg), algoSeg ? h('div', {class: 'field'}, '算法', algoSeg) : null), uploadPane, live.pane);
};

/* Live camera stream with inference overlay. Stops itself when its tab is left or the page is closed. */
const LIVE = new Set();
function liveCamera(getTask) {
 const status = h('p', {class: 'status'}, '选择摄像头后点击开始');
 const sel = h('select', {}, h('option', {value: '/dev/video0'}, '/dev/video0'));
 getJSON('/devices').then(d => { const cams = (d.cameras || []).sort(); if (cams.length) sel.replaceChildren(...cams.map(c => h('option', {value: c}, c + (c === '/dev/video0' ? '（彩色相机）' : '')))); }).catch(() => {});
 const btn = h('button', {class: 'btn', type: 'button'}, '开始实时推理');
 const img = h('img', {alt: '开发板摄像头实时画面'});
 const view = h('figure', {class: 'live-view', hidden: true}, img, h('figcaption', {}, h('span', {class: 'live-dot'}, '实时'), h('span', {id: ''}, '开发板摄像头')));
 const stats = h('div', {});
 const resultBox = h('div', {});
 let sid = null, timer = null, running = false;
 function stop(msg) {
  if (!running) return;
  running = false; LIVE.delete(stop);
  clearInterval(timer); img.removeAttribute('src'); view.hidden = true;
  btn.textContent = '开始实时推理'; btn.classList.remove('ghost');
  setStatus(status, '', msg || '已停止，摄像头已释放');
 }
 async function poll() {
  try {
   const s = await getJSON('/stream/status?sid=' + sid);
   if (!running) return;
   if (s.error) { stop(); return fail(status, s.error); }
   setStatus(status, 'running', `实时运行中 · ${TASK_NAMES[s.task] || '仅画面'} · 已处理 ${s.frames || 0} 帧`);
   stats.replaceChildren(kv({'画面尺寸': s.size || '—', '输出帧率 (fps)': s.stream_fps ?? '—', '摄像头帧率 (fps)': s.camera_fps ?? '—',
    '单帧推理 (ms)': s.infer_ms ?? '—', '推理': s.runtime ? `${s.runtime} · ${s.inference_device}` : '—', '视频解码': s.decoder || '—'}));
   if (s.result) resultBox.replaceChildren(renderImageResult(s.task, s.result, {raw: false}));
  } catch (e) { /* status not ready yet */ }
 }
 function start() {
  sid = Array.from(crypto.getRandomValues(new Uint8Array(8)), b => b.toString(16).padStart(2, '0')).join('');
  running = true; LIVE.add(stop);
  resultBox.replaceChildren(); stats.replaceChildren();
  setStatus(status, 'queued', '正在打开摄像头…');
  img.onerror = () => { if (running) { stop(); getJSON('/stream/status?sid=' + sid).then(s => fail(status, s.error || '实时画面中断')).catch(() => fail(status, '实时画面无法打开（摄像头可能被占用）')); } };
  img.src = `${API}/stream?task=${encodeURIComponent(getTask())}&device=${encodeURIComponent(sel.value)}&sid=${sid}`;
  view.hidden = false;
  btn.textContent = '停止'; btn.classList.add('ghost');
  timer = setInterval(poll, 1000);
 }
 btn.addEventListener('click', () => running ? stop() : start());
 sel.addEventListener('change', () => { if (running) { stop(); start(); } });
 const pane = h('div', {}, h('div', {class: 'controls'}, h('label', {class: 'field'}, '摄像头', sel), btn), status,
  h('div', {class: 'live-grid'}, view, h('div', {class: 'live-side'}, stats, resultBox)),
  h('p', {class: 'sub'}, '摄像头 MJPEG 由 Jetson 硬件解码并缩放，推理在 GPU 上运行；切换标签页或关闭页面会自动停止并释放摄像头。'));
 return {pane, stop, restart: () => { if (running) { stop(); start(); } }};
}
addEventListener('pagehide', () => LIVE.forEach(fn => fn()));

W['capture-rgb'] = (cfg) => {
 const status = h('p', {class: 'status'}, '点击拍照，通过修改版SDK从开发板摄像头采集');
 const out = h('div', {class: 'result'}); const details = h('div', {});
 const sel = h('select', {}, ...['640x480@30','1280x1024@7'].map(mode => h('option', {value:mode},mode)));
 const shot = h('button', {class: 'btn', type: 'button'}, '拍照');
 const det = h('button', {class: 'btn ghost', type: 'button', disabled: true}, '对这张照片做目标检测');
 let lastId = null;
 shot.addEventListener('click', async () => {
  shot.disabled = true; det.disabled = true; out.replaceChildren(); details.replaceChildren();
  try {
   const {id} = await runJob('/devices/capture', {task: 'rgb_capture', camera_sdk: true, depth_mode: sel.value}, status);
   lastId = id; out.append(figure(art(id, 'camera.jpg') + '?t=' + Date.now(), `开发板SDK照片（${sel.value}）`, art(id, 'camera.jpg')));
   det.disabled = false;
  } catch (e) { fail(status, e); } finally { shot.disabled = false; }
 });
 det.addEventListener('click', async () => {
  det.disabled = true;
  try {
   const b64 = await urlToB64(art(lastId, 'camera.jpg'));
   const {id, result} = await runJob('/inference', {task: 'detection', media: 'image', data_base64: b64}, status);
   out.append(figure(art(id, 'output.jpg'), '端侧检测结果', art(id, 'output.jpg')));
   details.replaceChildren(renderImageResult('detection', result));
  } catch (e) { fail(status, e); } finally { det.disabled = false; }
 });
 return box('开发板摄像头拍照', 'POST /devices/capture', '采集的是开发板上的摄像头，不是浏览器所在电脑的摄像头。',
  h('div', {class: 'controls'}, h('label', {class: 'field'}, '深度采集模式', sel), shot, cfg.detect ? det : null), status, out, details);
};

W['capture-depth'] = () => {
 const status = h('p', {class: 'status'}, '点击采集一帧深度数据');
 const body = h('div', {});
 const go = h('button', {class: 'btn', type: 'button'}, '采集深度');
 go.addEventListener('click', async () => {
  go.disabled = true; body.replaceChildren();
  try {
   const {id, result} = await runJob('/devices/capture', {task: 'depth_capture'}, status);
   body.append(kv({'分辨率': `${result.width} × ${result.height}`, '每单位毫米数': result.mm_per_unit, '有效像素占比': (result.valid_ratio * 100).toFixed(1) + '%', '数据来源': result.source}),
    h('p', {}, h('a', {href: art(id, 'depth.npy'), download: 'depth.npy'}, '下载深度数组 depth.npy'), '　', h('a', {href: art(id, 'depth.json'), target: '_blank', rel: 'noopener'}, '查看 depth.json')),
    h('p', {class: 'sub'}, '深度接口输出数组与 JSON，暂无伪彩图；可视化在 Notebook 中完成。'), raw(result));
  } catch (e) { fail(status, e); } finally { go.disabled = false; }
 });
 return box('深度相机采集', 'POST /devices/capture', '最长等待 10 秒的有效深度帧。', h('div', {class: 'controls'}, go), status, body);
};

W['capture-audio'] = (cfg) => {
 const status = h('p', {class: 'status'}, '设定时长后点击录音');
 const body = h('div', {});
 const secs = h('input', {type: 'number', min: 1, max: 30, value: 5});
 const go = h('button', {class: 'btn', type: 'button'}, '开始录音');
 go.addEventListener('click', async () => {
  go.disabled = true; body.replaceChildren();
  const s = Math.min(30, Math.max(1, Math.round(+secs.value || 5)));
  try {
   const {id, result} = await runJob('/devices/capture', {task: 'audio_capture', seconds: s}, status);
   body.append(BoardIO.button(art(id, 'capture.wav')), kv(result, ['file']), raw(result));
   if (cfg.asr) {
    const st2 = h('p', {class: 'status'}, '');
    const asr = h('button', {class: 'btn ghost', type: 'button'}, '识别这段录音');
    const text = h('div', {});
    asr.addEventListener('click', async () => {
     asr.disabled = true;
     try { const r = await runJob('/speech', {task: 'asr', data_base64: await urlToB64(art(id, 'capture.wav'))}, st2);
      text.replaceChildren(kv({'识别文本': r.result.text || '（未识别出文字）', '识别引擎': r.result.engine}));
     } catch (e) { fail(st2, e); } finally { asr.disabled = false; }
    });
    body.append(h('div', {class: 'controls'}, asr), st2, text);
   }
  } catch (e) { fail(status, e); } finally { go.disabled = false; }
 });
 return box('环形麦克风录音', 'POST /devices/capture', '由开发板麦克风录制 16 kHz 单声道音频。',
  h('div', {class: 'controls'}, h('label', {class: 'field'}, '录音时长（秒，1–30）', secs), go), status, body);
};

W.wake = () => {
 const status = h('p', {class: 'status'}, '点击开始后，对麦克风说“小微小微”');
 const body = h('div', {});
 const secs = h('input', {type: 'number', min: 1, max: 30, value: 15});
 const go = h('button', {class: 'btn', type: 'button'}, '开始监听');
 go.addEventListener('click', async () => {
  go.disabled = true; body.replaceChildren();
  const s = Math.min(30, Math.max(1, Math.round(+secs.value || 15)));
  try {
   const {result} = await runJob('/speech', {task: 'wake', seconds: s}, status);
   const frames = result.frames || [];
   const hit = frames.find(f => f.wake_angle != null);
   body.append(h('p', {class: 'status ' + (result.detected ? 'completed' : '')}, result.detected ? `检测到唤醒词“${result.wake_word || '小微小微'}”` : '本次监听未检测到唤醒'),
    kv({'监听时长（秒）': s, '收到串口事件数': frames.length, '声源角度（设备上报）': result.detected && hit ? hit.wake_angle + '°' : '—'}), raw(result));
  } catch (e) { fail(status, e); } finally { go.disabled = false; }
 });
 return box('远场唤醒（单次监听）', 'POST /speech', '每次监听 1–30 秒后结束，不是后台持续监听。',
  h('div', {class: 'controls'}, h('label', {class: 'field'}, '监听时长（秒）', secs), go), status, body);
};

W.asr = () => {
 const status = h('p', {class: 'status'}, '选择音频文件后点击识别');
 const body = h('div', {});
 const file = h('input', {type: 'file', accept: '.wav,audio/wav'});
 const go = h('button', {class: 'btn', type: 'button'}, '识别');
 go.addEventListener('click', async () => {
  const f = file.files[0];
  if (!f) return fail(status, '请先选择音频文件');
  go.disabled = true; body.replaceChildren();
  try {
   setStatus(status, 'running', '正在开发板上转换为16kHz单声道PCM16…');
   const {blob, seconds} = await toWav16k(f);
   if (blob.size > 12e6) throw new Error('音频过长，请截短后再试');
   body.append(BoardIO.button(blob));
   const {result} = await runJob('/speech', {task: 'asr', data_base64: await fileToB64(blob)}, status);
   body.append(kv({'识别文本': result.text || '（未识别出文字）', '音频时长（秒）': seconds.toFixed(1), '识别引擎': result.engine}));
  } catch (e) { fail(status, e); } finally { go.disabled = false; }
 });
 return box('中文语音识别', 'POST /speech', '在开发板本机离线转写，识别引擎见结果。',
  h('div', {class: 'controls'}, h('label', {class: 'field'}, '音频文件', file), go), status, body);
};

W.tts = () => {
 const status = h('p', {class: 'status'}, '输入文字后点击播报，声音从开发板扬声器播出');
 const body = h('div', {});
 const text = h('textarea', {maxlength: 300}, '您好，这里是智能客服，请问有什么可以帮您？');
 const go = h('button', {class: 'btn', type: 'button'}, '生成并在开发板播报');
 const again = h('button', {class: 'btn ghost', type: 'button', disabled: true}, '在开发板再播一次');
 const volume = h('input', {type:'range',min:0,max:100,value:100,'aria-label':'开发板音量'});
 const volumeValue = h('output', {}, '100%');volume.addEventListener('input',()=>volumeValue.textContent=volume.value+'%');
 let lastId = null;
 async function playOnBoard() {
  setStatus(status, 'running', '正在开发板扬声器播放…');
  const r = await fetch(API + '/playback', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id: lastId,volume:Number(volume.value)})});
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || ('HTTP ' + r.status));
  setStatus(status, 'completed', `已在开发板扬声器播放 · 时长 ${d.seconds} 秒`);
 }
 go.addEventListener('click', async () => {
  const t = text.value.trim();
  if (!t) return fail(status, '请输入要播报的文字');
  go.disabled = true; again.disabled = true; body.replaceChildren();
  try {
   const {id} = await runJob('/speech', {task: 'tts', text: t.slice(0, 300)}, status);
   lastId = id;
   body.append(h('p', {class: 'sub'}, h('a', {href: art(id, 'reply.wav'), download: 'reply.wav'}, '下载播报音频 reply.wav'), ''));
   setStatus(status, 'running', '语音已生成，正在开发板播放…');
   await playOnBoard();
   again.disabled = false;
  } catch (e) { fail(status, e); } finally { go.disabled = false; }
 });
 again.addEventListener('click', async () => {
  again.disabled = true;
  try { await playOnBoard(); } catch (e) { fail(status, e); } finally { again.disabled = false; }
 });
 return box('语音播报', 'POST /speech', '在开发板上合成中文语音（最多 300 字），并通过开发板 USB 声卡的扬声器播放。',
  h('div', {class: 'controls'}, h('label', {class: 'field'}, '播报文字', text), h('label', {}, '开发板音量',volume,volumeValue),go, again), status, body);
};

W.notebook = (cfg) => h('section', {class: 'box nb-card'},
 h('div', {}, h('h3', {}, '本节在 Notebook 中完成', h('span', {class: 'badge nb'}, 'Notebook')),
  cfg.points && cfg.points.length ? h('ul', {}, cfg.points.map(p => h('li', {}, p))) : null,
  h('p', {class: 'sub nb-hint'}, '通过页面顶部的「做实验」打开本任务的 Notebook，在对应章节中完成。')));

W.report = (cfg, task) => h('div', {},
 box('结果与校验要求', null, '完成 Notebook 后，报告中应包含以下结果：', h('ol', {class: 'list'}, task.results.map(r => h('li', {}, r)))),
 box('实验报告', 'Notebook', null, h('dl', {class: 'kv'},
  h('dt', {}, '成果输出'), h('dd', {id: 'report-deliverable'}, task.deliverable || '—'),
  h('dt', {}, '保存位置'), h('dd', {}, `实验${pad(task.id)} 目录下的“实验结果/v2-时间/”，包含 report.json 与证据文件`),
  h('dt', {}, '网页结果'), h('dd', {}, '本页面的推理与采集结果单独保存在后端，不会写入 Notebook，也不计入成绩'))),
 h('section', {class: 'box'}, h('h3', {}, '当前实现范围'), h('p', {class: 'note'}, task.limits)),
 W.notebook({points: ['运行全部单元与公开测试', '导出实验报告']}));

/* ---------- task 2 v3: GPU programming chapters (read-only outline + teacher reference) ---------- */
const once = {};
const cached = path => once[path] || (once[path] = getJSON(path));
const ms = v => v == null ? '—' : (v < 1 ? v.toFixed(3) : v.toFixed(2)) + ' ms';
const sci = v => v == null ? '—' : (v === 0 ? '0' : Math.abs(v) < 1e-3 ? v.toExponential(2) : v.toFixed(4));
const bytes = v => v == null ? '—' : v >= 1048576 ? (v / 1048576).toFixed(2) + ' MB' : v >= 1024 ? (v / 1024).toFixed(1) + ' KB' : v + ' B';
const pct = v => v == null ? '—' : (v * 100).toFixed(2) + '%';
function ratio(r) {
 if (r == null) return '—';
 return `${r.toFixed(2)}（基线 ÷ 优化后，实测）` + (r < 1 ? ' · 本次优化实现更慢' : '');
}
function timing(label, t) {
 if (!t) return null;
 return h('div', {class: 'timing'}, h('div', {class: 'timing-head'}, h('span', {}, label), h('b', {}, '中位 ' + ms(t.median_ms))),
  h('details', {class: 'raw'}, h('summary', {}, `展开原始样本（${(t.samples_ms || []).length} 次，预热 ${t.warmup ?? '—'}，每次内循环 ${t.inner ?? '—'}）`),
   h('dl', {class: 'kv'}, h('dt', {}, '最小 / 最大'), h('dd', {}, `${ms(t.min_ms)} / ${ms(t.max_ms)}`),
    h('dt', {}, '已同步'), h('dd', {}, t.synchronized ? '是' : '否'), h('dt', {}, '设备'), h('dd', {}, t.device || '—'),
    h('dt', {}, 'samples_ms'), h('dd', {}, (t.samples_ms || []).map(x => x.toFixed(4)).join('，')))));
}
function dl(pairs) { return h('dl', {class: 'kv'}, pairs.filter(Boolean).flatMap(([k, v]) => [h('dt', {}, k), h('dd', {}, v)])); }
function spark(values, w = 260, hgt = 56) {
 if (!values || values.length < 2) return null;
 const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
 const pts = values.map((v, i) => `${(i / (values.length - 1) * (w - 8) + 4).toFixed(1)},${(hgt - 4 - (v - lo) / span * (hgt - 8)).toFixed(1)}`).join(' ');
 const NS = 'http://www.w3.org/2000/svg', svg = document.createElementNS(NS, 'svg');
 svg.setAttribute('viewBox', `0 0 ${w} ${hgt}`); svg.setAttribute('class', 'spark'); svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', '训练损失曲线');
 const pl = document.createElementNS(NS, 'polyline'); pl.setAttribute('points', pts); svg.append(pl);
 return svg;
}

/* section_id -> renderer for reference-results.records */
const REF = {
 environment: (r, all) => dl([['Paddle 版本', all.environment?.version || '—'], ['设备', all.environment?.device || '—'], ['GPU', all.environment?.gpu || '—']]),
 tensors: r => r && dl([['输出形状', (r.shape || []).join(' × ')], ['dtype', r.dtype], ['所在设备', r.place], ['与显式计算最大误差', sci(r.max_error)]]),
 memory: r => r && h('div', {}, dl([['分配前 allocated', bytes(r.before_bytes)], ['分配中 allocated', bytes(r.during_bytes)], ['释放后 allocated', bytes(r.after_bytes)], ['reserved（分配器缓存）', bytes(r.reserved_bytes)]]),
  h('p', {class: 'sub'}, 'reserved 是框架分配器保留的缓存，不等于显存泄漏。')),
 autograd: r => r && dl([['与解析梯度 2x+3 最大误差', sci(r.gradient_max_error)], ['设备', r.device]]),
 vectorization: r => r && h('div', {}, dl([['两种实现最大误差', sci(r.max_error)], ['实测比', ratio(r.measured_ratio)]]), timing('逐行循环', r.row_loop), timing('批量矩阵乘', r.batched)),
 training: r => r && h('div', {}, dl([['数据', '固定种子的教学合成数据（非线性分类）'], ['训练 / 验证 / 测试', (r.split || []).join(' / ')], ['训练轮数', r.epochs],
   ['损失（首轮 → 末轮）', r.loss ? `${r.loss[0].toFixed(4)} → ${r.loss.at(-1).toFixed(4)}` : '—'], ['验证准确率', pct(r.validation_accuracy)], ['测试准确率', pct(r.test_accuracy)]]),
  spark(r.loss), h('p', {class: 'sub'}, '准确率只对应这个教学合成任务，不能当作真实分类、分拣或客服场景的识别率。')),
 pylayer: r => r && dl([['前向最大误差（对比 SiLU）', sci(r.forward_max_error)], ['梯度最大误差', sci(r.gradient_max_error)]]),
 accumulation: (r, all) => (r = all.records.gradient_accumulation) && dl([['微批次 × 累积次数', `${r.micro_batch} × ${r.accumulation}`], ['有效批大小', r.effective_batch], ['与整批更新的参数最大误差', sci(r.max_parameter_error)]]),
 amp: (r, all) => {
  r = all.records.amp_training; if (!r) return null;
  const n = Math.min(r.fp32_loss?.length || 0, r.amp_loss?.length || 0);
  const diff = n ? Math.max(...Array.from({length: n}, (_, i) => Math.abs(r.fp32_loss[i] - r.amp_loss[i]))) : null;
  return dl([['AMP 级别', r.level], ['设备', r.device], ['FP32 末轮损失', r.fp32_loss ? r.fp32_loss.at(-1).toFixed(5) : '—'], ['AMP 末轮损失', r.amp_loss ? r.amp_loss.at(-1).toFixed(5) : '—'], ['逐轮损失最大差', sci(diff)]]);
 },
 precision: r => r && h('div', {}, dl([['矩阵形状', (r.shape || []).join(' × ')], ['相对 L2 误差', sci(r.relative_l2_error)], ['输入字节 FP32 / FP16', `${bytes(r.fp32_input_bytes)} / ${bytes(r.fp16_input_bytes)}`], ['实测比', ratio(r.measured_ratio)]]),
  timing('FP32', r.fp32), timing('FP16', r.fp16)),
 'cuda-op': (r, all) => (r = all.records.cuda_operator) && dl([['前向最大误差', sci(r.forward_max_error)], ['梯度最大误差', sci(r.gradient_max_error)], ['设备', r.device]]),
 'fusion-benchmark': (r, all) => {
  const rows = all.records.fusion; if (!rows) return null;
  return h('div', {}, h('div', {class: 'table-wrap'}, h('table', {class: 'data'},
   h('thead', {}, h('tr', {}, h('th', {}, '元素数'), h('th', {}, '前向最大误差'), h('th', {}, '内置组合中位'), h('th', {}, '融合核中位'), h('th', {}, '实测比'))),
   h('tbody', {}, rows.map(x => h('tr', {}, h('td', {}, x.elements.toLocaleString()), h('td', {}, sci(x.max_error)), h('td', {}, ms(x.composed?.median_ms)), h('td', {}, ms(x.fused?.median_ms)), h('td', {}, ratio(x.measured_ratio))))))),
   rows.map(x => h('details', {class: 'raw'}, h('summary', {}, `${x.elements.toLocaleString()} 元素的原始样本`), timing('内置组合', x.composed), timing('融合核', x.fused))));
 },
 'conv-bn': (r, all) => (r = all.records.conv_bn) && h('div', {}, dl([['eval 模式最大误差', sci(r.eval_max_error)], ['实测比', ratio(r.measured_ratio)]]), timing('原始 Conv + BN', r.original), timing('融合后', r.fused)),
 'static-export': (r, all) => (r = all.records.static_export) && dl([['重载输出最大误差', sci(r.output_max_error)], ['运行设备', r.device], ['导出文件', (r.files || []).join('、')]]),
 profiling: (r, all) => (r = all.records.cuda_events) && h('div', {}, dl([['CUDA Event 设备时间', ms(r.device_event_ms)], ['同步后墙钟时间', ms(r.synchronized_wall_ms)], ['迭代次数', r.iterations]]),
  h('p', {class: 'sub'}, 'CUPTI 详细时间线对普通用户受限，属于可选实验；这里的计时来自 CUDA Event，已实测可用。')),
 deployment: (r, all) => {
  const b = all.records.batch_tuning, d = all.records.deployment;
  return h('div', {}, b ? h('div', {class: 'table-wrap'}, h('table', {class: 'data'},
   h('thead', {}, h('tr', {}, h('th', {}, '批大小'), h('th', {}, '每批时延'), h('th', {}, '每样本时延'), h('th', {}, '吞吐（样本/秒）'))),
   h('tbody', {}, b.map(x => h('tr', {}, h('td', {}, x.batch), h('td', {}, ms(x.batch_ms)), h('td', {}, ms(x.per_sample_ms)), h('td', {}, Math.round(x.samples_per_second).toLocaleString())))))) : null,
   d ? dl([['检测示例运行时', d.runtime], ['真实运行设备', d.device], ['检测框数量', (d.detections || []).length]]) : null);
 },
 'challenge-report': () => h('p', {class: 'sub'}, '本章没有教师样例：由学生提交自己的参数、输入、误差、原始计时样本、模型和结论。默认核心验证不能当作学生自定义实现通过的证明。')
};
const REC_KEY = {environment: 'environment', tensors: 'tensors', memory: 'memory', autograd: 'autograd', vectorization: 'vectorization', training: 'training', pylayer: 'pylayer', precision: 'precision'};

function chapterBar(ch, cv) {
 if (!ch) return h('p', {class: 'status failed'}, '章节清单暂时无法读取，请用页面顶部的「做实验」打开章节目录。');
 const nn = pad(ch.index);
 const pre = (ch.prerequisites || []).length
  ? h('p', {class: 'note'}, `先修：请先运行第 ${ch.prerequisites.map(pad).join('、')} 章（生成训练检查点），并在本章设置与之相同的 LEARNER。`) : null;
 return h('div', {class: 'ch-launch'},
  h('div', {class: 'ch-launch-row'},
   h('a', {class: 'go', href: ch.launch_url, target: '_blank', rel: 'noopener', 'aria-label': `打开第 ${nn} 章 Notebook：${ch.title}（新标签）`}, `打开第 ${nn} 章 Notebook `, h('span', {'aria-hidden': 'true'}, '↗')),
   h('span', {class: 'ch-meta'}, `${ch.cells} 个单元 · ${ch.code_cells} 个代码单元 · paddle-gpu 内核`),
   cv ? h('span', {class: 'pill ' + (cv.status === 'passed' ? 'ok' : 'bad')}, cv.status === 'passed' ? `示例代码本机执行通过 · ${cv.seconds} 秒` : '示例执行状态：' + cv.status) : null),
  pre,
  h('p', {class: 'sub ch-cell'}, ch.notebook));
}

function gpuSection(s, all, ch, cv) {
 const card = h('section', {class: 'box chapter', id: 'sec-' + s.id},
  h('h3', {}, h('span', {class: 'ch-no'}, pad(s.index)), s.title, h('span', {class: 'badge nb'}, 'Notebook')),
  h('dl', {class: 'kv ch-kv'}, h('dt', {}, '目标'), h('dd', {}, s.goal), h('dt', {}, '步骤'), h('dd', {}, s.steps),
   h('dt', {}, '验收'), h('dd', {}, s.criteria), h('dt', {}, '思考题'), h('dd', {}, s.question)),
  chapterBar(ch, cv));
 if ((s.optional_actions || []).length) card.append(h('p', {class: 'note'}, '可选实验：' + s.optional_actions.join('、') + '。不属于默认验证，' +
  (s.id === 'profiling' ? 'CUPTI 时间线当前不可用，请勿为此修改系统权限。' : '学生修改后需要重新验证正确性和性能。')));
 if (all) {
  let body = null;
  try { body = REF[s.id] ? REF[s.id](all.records[REC_KEY[s.id]], all) : null; } catch (e) { body = h('p', {class: 'status failed'}, '参考结果格式无法解析：' + e.message); }
  if (body) card.append(h('div', {class: 'ref'}, h('div', {class: 'ref-head'}, h('span', {class: 'badge'}, '参考验证 · 本机样例'), h('small', {}, '教师在本机执行的样例结果，不是学生完成情况或个人成绩')), body));
 }
 return card;
}

W['gpu-sections'] = (cfg) => {
 const wrap = h('div', {}, h('p', {class: 'empty'}, '正在读取章节…'));
 Promise.all([cached('/courses/02/outline'), cached('/courses/02/reference-results').catch(() => null), cached('/courses/02/chapters').catch(() => null)]).then(([o, ref, chs]) => {
  const byId = Object.fromEntries((o.sections || []).map(s => [s.id, s]));
  const chById = Object.fromEntries(((chs && chs.chapters) || []).map(c => [c.id, c]));
  const cvByIdx = Object.fromEntries(((chs && chs.validation && chs.validation.chapters) || []).map(c => [c.index, c]));
  wrap.replaceChildren(...cfg.ids.map(i => {
   if (!byId[i]) return h('p', {class: 'status failed'}, `大纲中没有章节 ${i}`);
   const ch = chById[i];
   return gpuSection(byId[i], ref, ch, ch ? cvByIdx[ch.index] : null);
  }));
  if (!ref) wrap.append(h('p', {class: 'status failed'}, '参考结果暂时无法读取，章节说明不受影响。'));
 }).catch(e => wrap.replaceChildren(h('p', {class: 'status failed'}, '章节大纲读取失败：' + e.message)));
 return wrap;
};

W['gpu-overview'] = () => {
 const val = h('div', {}, h('p', {class: 'empty'}, '正在读取…'));
 cached('/courses/02/validation').then(v => val.replaceChildren(
  h('p', {class: 'status ' + (v.status === 'passed' ? 'completed' : 'failed')}, v.status === 'passed' ? '核心流程已在本机执行通过' : '核心流程状态：' + v.status),
  dl([['Notebook 内核', v.kernel], ['已执行单元', v.cells], ['含结果记录的章节', v.record_sections], ['验证报告', v.report]])))
  .catch(e => val.replaceChildren(h('p', {class: 'status failed'}, '验证状态读取失败：' + e.message)));
 const env = h('div', {}, h('p', {class: 'empty'}, '正在读取…'));
 cached('/courses/02/reference-results').then(r => env.replaceChildren(dl([['Paddle 版本', r.environment?.version], ['设备', r.environment?.device], ['GPU', r.environment?.gpu], ['样例数据', '固定种子的教学合成数据与官方示例图片']])))
  .catch(e => env.replaceChildren(h('p', {class: 'status failed'}, '读取失败：' + e.message)));
 const scope = h('div', {}), refs = h('div', {});
 cached('/courses/02/outline').then(o => {
  const S = o.validation_scope || {};
  scope.replaceChildren(dl([['核心验证', S.core], ['CUDA 算子', S.cuda_operator], ['Profiler', S.profiler], ['学生修改算子', S.student_modified_operator]].filter(x => x[1])));
  refs.replaceChildren(h('ul', {class: 'list'}, (o.references || []).map(x => h('li', {}, h('a', {href: x.url, target: '_blank', rel: 'noopener noreferrer'}, x.title)))));
 }).catch(() => {});
 const tocBody = h('div', {}, h('p', {class: 'empty'}, '正在读取…'));
 cached('/courses/02/chapters').then(d => {
  const V = d.validation || {};
  const cv = Object.fromEntries((V.chapters || []).map(c => [c.index, c]));
  tocBody.replaceChildren(
   h('p', {class: 'status ' + (V.status === 'passed' ? 'completed' : 'failed')}, V.status === 'passed' ? `分章节示例已在本机执行通过（${V.chapters_executed}/${d.chapter_count} 章，${V.kernel} 内核）` : '分章节示例状态：' + (V.status || '未知')),
   V.scope ? h('p', {class: 'sub'}, V.scope + '。默认示例通过不代表学生独立题已完成，pending / incomplete 是有意保留的学习状态。') : null,
   h('div', {class: 'table-wrap'}, h('table', {class: 'data toc-table'},
    h('thead', {}, h('tr', {}, h('th', {}, '章'), h('th', {}, '章节'), h('th', {}, '先修'), h('th', {}, '本机示例'), h('th', {}, 'Notebook'))),
    h('tbody', {}, (d.chapters || []).map(c => h('tr', {},
     h('td', {}, pad(c.index)), h('td', {}, c.title),
     h('td', {}, (c.prerequisites || []).length ? '第 ' + c.prerequisites.map(pad).join('、') + ' 章' : '—'),
     h('td', {}, cv[c.index] ? (cv[c.index].status === 'passed' ? `通过 · ${cv[c.index].seconds} 秒` : cv[c.index].status) : '—'),
     h('td', {}, h('a', {href: c.launch_url, target: '_blank', rel: 'noopener', 'aria-label': `打开第 ${pad(c.index)} 章 Notebook（新标签）`}, '打开 ↗'))))))));
 }).catch(e => tocBody.replaceChildren(h('p', {class: 'status failed'}, '章节清单读取失败：' + e.message)));
 const tocBox = box('17 个章节 Notebook', 'GET /courses/02/chapters', '每章是一份独立 Notebook，在新标签打开；页面顶部的「做实验」打开章节目录。', tocBody);
 return h('div', {},
  box('本机核心验证', 'GET /courses/02/validation', '教师在本机执行整份 Notebook 的结果，页面只读，不会运行代码。', val),
  box('运行环境（本机样例）', 'GET /courses/02/reference-results', null, env),
  box('验证范围', null, null, scope),
  tocBox,
  box('学生结果与导出', 'Notebook', null, dl([['保存位置', '实验02 目录下的“实验结果/task02-v3-时间/”'],
   ['导出内容', 'report.json、batch-tuning.csv、教学数据集、MLP 权重、Conv-BN 融合权重、Paddle 静态模型、检测结果、学生源码副本'],
   ['网页与 Notebook', '本页只读取教师样例，不同步学生 Notebook 的运行状态']])),
  box('参考文档', null, null, refs));
};

/* ---------- page ---------- */
const m = location.pathname.match(/^\/training\/(0[1-9])\/?$/);
const id = m ? +m[1] : 1;
const task = Object.assign({id}, TASKS[id]);
const tabs = document.getElementById('tabs'), panels = document.getElementById('panels');

const fullName = `实训任务${id}：${task.title}`;
document.title = `${fullName} · 人工智能边缘设备应用`;
document.getElementById('task-cat').textContent = task.cat;
document.getElementById('task-title').textContent = fullName;
document.getElementById('crumb-title').textContent = fullName;
for (const a of ['task-go']) { const el = document.getElementById(a); el.href = `/experiments/${pad(id)}`; el.setAttribute('aria-label', `做实验：${fullName}（新标签）`); }
if (id === 2) { const sm = document.querySelector('.task-head-side small'); if (sm) sm.textContent = '在新标签打开 17 章 Notebook 目录'; }
if (task.saveDir) { const p = [...document.querySelectorAll('.task-info h2')].find(x => x.textContent === '结果保存位置'); if (p && p.nextElementSibling) p.nextElementSibling.textContent = `Notebook 运行结果保存在本实验目录的“实验结果/${task.saveDir}/”。`; }
document.querySelectorAll('.sidenav a[href^="/training/"]').forEach(a => a.classList.toggle('active', a.getAttribute('href') === `/training/${pad(id)}`));

getJSON('/courses').then(d => {
 const c = (d.courses || []).find(x => x.id === id);
 if (!c) return;
 document.getElementById('task-goal').textContent = c.objectives || '';
 document.getElementById('task-skills').replaceChildren(...(c.skills || []).map(s => h('span', {}, s)));
 document.getElementById('task-chapters').replaceChildren(...(c.chapters || []).map(s => h('li', {}, s)));
 document.getElementById('task-deliverable').textContent = c.deliverable || '—';
 task.deliverable = c.deliverable;
 const rd = document.getElementById('report-deliverable'); if (rd) rd.textContent = c.deliverable || '—';
}).catch(() => { document.getElementById('task-goal').textContent = '课程目录暂时无法读取（后端未连接）。'; });

getJSON('/health').then(() => { document.getElementById('api-state').textContent = '后端已连接'; })
 .catch(() => { document.getElementById('api-dot').classList.add('down'); document.getElementById('api-state').textContent = '后端未连接'; });

const built = {};
function show(i) {
 LIVE.forEach(fn => fn());
 [...tabs.children].forEach((b, j) => { b.setAttribute('aria-selected', String(i === j)); b.tabIndex = i === j ? 0 : -1; });
 [...panels.children].forEach((p, j) => { p.hidden = i !== j; });
 if (!built[i]) {
  built[i] = true;
  const t = task.tabs[i], p = panels.children[i];
  if (t.intro) p.append(h('p', {class: 'panel-intro'}, t.intro));
  for (const it of t.items) p.append(W[it.type](it, task));
 }
 history.replaceState(null, '', '#' + encodeURIComponent(task.tabs[i].name));
}
task.tabs.forEach((t, i) => {
 tabs.append(h('button', {type: 'button', role: 'tab', id: 'tab-' + i, 'aria-controls': 'panel-' + i, onclick: () => show(i)}, t.name));
 panels.append(h('section', {class: 'panel', role: 'tabpanel', id: 'panel-' + i, 'aria-labelledby': 'tab-' + i, hidden: true}));
});
tabs.addEventListener('keydown', e => {
 const i = [...tabs.children].indexOf(document.activeElement);
 if (i < 0 || !['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
 const n = (i + (e.key === 'ArrowRight' ? 1 : -1) + tabs.children.length) % tabs.children.length;
 show(n); tabs.children[n].focus();
});
const start = task.tabs.findIndex(t => '#' + encodeURIComponent(t.name) === location.hash);
show(start >= 0 ? start : 0);
})();
