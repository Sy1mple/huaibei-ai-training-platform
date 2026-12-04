/* Frontend-only chapter navigation. Never constructs disk paths or notebook URLs. */
(() => {
  'use strict';
  const matched = location.pathname.match(/^\/training\/(0[1-9])\/?$/);
  if (!matched) return;
  const course = matched[1];
  const host = document.getElementById('chapter-course');
  if (!host) return;
  const planned = [
    ['认识开发板与 Linux 终端', '认识 Shell、命令参数、帮助文档与命令返回值。'],
    ['目录、文件与路径操作', '练习文件组织、相对路径、复制移动和安全删除。'],
    ['文本检索、管道与重定向', '组合 cat、grep、find 和管道，整理命令输出。'],
    ['用户、用户组与文件权限', '理解读写执行权限，验证权限对实际操作的影响。'],
    ['进程、服务与系统日志', '查进程、看资源、检查服务状态并定位异常。'],
    ['软件包与 Python 虚拟环境', '检查依赖，区分系统解释器与课程虚拟环境。'],
    ['网络接口与连通性检查', '检查 IP、网关、端口和服务访问路径。'],
    ['SSH 连接与文件传输', '远程登录开发板，在设备与电脑间传输实验文件。'],
    ['NVMe、挂载与文件系统', '核对系统分区、可用空间和文件系统挂载关系。'],
    ['USB、摄像头与麦克风枚举', '把设备编号、驱动、视频节点和音频节点对应起来。'],
    ['用 Python 编写系统检查工具', '采集命令输出，解析结构化数据并保存检查记录。'],
    ['综合排障与环境报告', '根据异常现象形成诊断步骤，验证修复并整理证据。']
  ];
  const state = {rows: [], query: '', status: 'all', request: 0, timer: null};
  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs)) {
      if (key === 'class') node.className = value;
      else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value);
    }
    children.flat().forEach(child => {
      if (child != null) node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    });
    return node;
  }
  function safeLaunch(value) {
    if (typeof value !== 'string' || !value.startsWith('/') || value.startsWith('//')) return null;
    try {
      const url = new URL(value, location.origin);
      return url.origin === location.origin && /^\/api\/v2\/courses\/0[1-9]\/chapters\/[A-Za-z0-9_-]+\/launch\/?$/.test(url.pathname)
        ? url.pathname + url.search : null;
    } catch { return null; }
  }
  host.replaceChildren();
  host.classList.add('chapter-workspace');
  const title = el('h2', {id: 'chapter-heading'}, '选择小节，开始动手实验');
  const status = el('span', {class: 'chapter-count', 'aria-live': 'polite'}, '正在读取小节…');
  const lead = el('p', {class: 'chapter-lead'}, course === '03' ? '使用深度摄像头完成图像与视频算法实验，在结果图中结合深度显示距离。每个小节独立打开 Notebook。' : '按小节学习和练习，每个小节分别打开自己的 Notebook。');
  const reload = el('button', {type: 'button', class: 'chapter-reload', onclick: () => load()}, '刷新目录');
  const search = el('input', {type: 'search', placeholder: '搜索小节或学习内容', 'aria-label': '搜索本任务小节'});
  search.addEventListener('input', () => {state.query = search.value.trim().toLowerCase(); render();});
  const filter = el('select', {'aria-label': '按小节状态筛选'},
    el('option', {value: 'all'}, '全部小节'), el('option', {value: 'ready'}, '可进入实验'), el('option', {value: 'pending'}, '准备中'));
  filter.addEventListener('change', () => {state.status = filter.value; render();});
  const notice = el('div', {class: 'chapter-notice', role: 'status', hidden: ''});
  const list = el('ol', {class: 'chapter-list', 'aria-label': '小节实验目录'});
  const empty = el('p', {class: 'chapter-empty', hidden: ''}, '没有匹配的小节，请更换关键词或筛选条件。');
  host.append(el('div', {class: 'chapter-heading-row'}, el('div', {}, el('span', {class: 'chapter-eyebrow'}, '本任务 · 小节实验'), title, lead), status),
    el('div', {class: 'chapter-toolbar'}, el('label', {class: 'chapter-search'}, el('span', {'aria-hidden': 'true'}, '⌕'), search), filter, reload), notice, list, empty);

  function render() {
    const visible = state.rows.filter(row => (!state.query || `${row.title} ${row.goal}`.toLowerCase().includes(state.query))
      && (state.status === 'all' || (state.status === 'ready') === Boolean(row.url)));
    const ready = state.rows.filter(row => row.url).length;
    status.textContent = state.rows.length ? `${state.rows.length} 个小节 · ${ready} 个可进入` : '小节目录暂未就绪';
    list.replaceChildren(...visible.map(row => {
      const action = row.url
        ? el('a', {class: 'chapter-launch', href: row.url, target: '_blank', rel: 'noopener',
          'aria-label': `做实验：${row.title}（在新标签打开 Notebook）`}, '做实验')
        : el('button', {type: 'button', class: 'chapter-launch', disabled: '',
          'aria-label': `${row.title}：Notebook 准备中`}, '准备中');
      const prerequisites = (row.prerequisites || []).map(x => String(x).padStart(2, '0'));
      return el('li', {class: 'chapter-row' + (row.url ? '' : ' is-pending')},
        el('span', {class: 'chapter-index', 'aria-label': `小节 ${row.index}`}, String(row.index).padStart(2, '0')),
        el('div', {class: 'chapter-copy'}, el('div', {class: 'chapter-title-row'}, el('h3', {}, row.title),
          el('span', {class: 'chapter-type'}, row.url ? '独立 Notebook' : '课程内容准备中')),
          el('p', {}, row.goal || '打开本小节，按说明运行示例、修改代码并验证结果。'),
          prerequisites.length ? el('p', {class: 'chapter-prerequisites'}, `先完成小节 ${prerequisites.join('、')}，并使用同一学习者标识。`) : null),
        action);
    }));
    empty.hidden = visible.length !== 0 || !state.rows.length;
  }
  function useManifest(data) {
    if (!Array.isArray(data.chapters) || !data.chapters.length) throw new Error('章节清单为空');
    const unique = new Set();
    state.rows = data.chapters.map((chapter, index) => {
      const key = chapter.id ?? chapter.index ?? index;
      if (unique.has(String(key))) throw new Error('章节清单出现重复标识');
      unique.add(String(key));
      const url = safeLaunch(chapter.launch_url);
      // Refuse another course's launch endpoint or arbitrary external addresses.
      const courseUrl = url && url.startsWith(`/api/v2/courses/${course}/chapters/`) ? url : null;
      return {index: chapter.index ?? index, title: String(chapter.title || `小节 ${index}`),
        goal: String(chapter.goal || chapter.description || ''), url: courseUrl,
        prerequisites: Array.isArray(chapter.prerequisites) ? chapter.prerequisites : []};
    });
    notice.hidden = true;
    host.hidden = false;
    host.setAttribute('aria-busy', 'false');
    document.body.classList.add('has-chapter-catalog');
    render();
  }
  function pending(message) {
    if (!['01', '02', '03', '04', '05', '08', '09', '06', '07'].includes(course) && !state.rows.length) {host.hidden = true; return;}
    if (!state.rows.length && course === '01') state.rows = planned.map(([title, goal], index) => ({index, title, goal, url: null}));
    host.hidden = false;
    document.body.classList.add('has-chapter-catalog');
    host.setAttribute('aria-busy', 'false');
    notice.hidden = false;
    notice.textContent = message;
    render();
    clearTimeout(state.timer);
    state.timer = setTimeout(() => {if (!document.hidden) load();}, 20000);
  }
  async function load() {
    const request = ++state.request;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    reload.disabled = true;
    host.setAttribute('aria-busy', 'true');
    try {
      const response = await fetch(`/api/v2/courses/${course}/chapters`, {credentials: 'same-origin', cache: 'no-store', signal: controller.signal});
      if (!response.ok) throw new Error(response.status === 404 ? 'not-ready' : `status-${response.status}`);
      const data = await response.json();
      if (request !== state.request) return;
      useManifest(data);
    } catch (error) {
      if (request !== state.request) return;
      pending(state.rows.some(row => row.url) ? '目录刷新失败，当前仍显示上次成功读取的小节。请稍后重试。'
        : course === '03' ? '小节目录暂时无法读取，请稍后点击“刷新目录”重试。' : '本任务正在按小节更新。下列是学习内容预览，Notebook 接入后即可分别进入实验。');
    } finally {
      clearTimeout(timeout);
      if (request === state.request) {reload.disabled = false; host.setAttribute('aria-busy', 'false');}
    }
  }
  if (['01', '02', '03', '04', '05', '08', '09', '06', '07'].includes(course)) {
    host.hidden = false;
    const primary = document.getElementById('task-go');
    primary.textContent = '选择小节'; primary.href = '#chapter-course';
    primary.removeAttribute('target'); primary.removeAttribute('rel');
    primary.setAttribute('aria-label', '查看小节列表，选择对应的实验');
    const hint = document.querySelector('.task-head-side small');
    if (hint) hint.textContent = '每个小节独立进入 Notebook';
  }
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && notice.hidden === false) load();
  });
  const demos = document.getElementById('practice-demos');
  if (demos && !['01', '02', '03', '04', '05', '08', '09', '06', '07'].includes(course)) demos.open = true;
  load();
})();
