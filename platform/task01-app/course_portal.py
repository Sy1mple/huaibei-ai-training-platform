"""Render the course catalogue with links to the configured JupyterLab."""
from html import escape
import os
from pathlib import Path
from string import Template
from urllib.parse import quote, urlsplit

from course_access import TEACHER_URL

DEFAULT_LAB_URL = 'http://127.0.0.1:8891'
DEFAULT_NOTEBOOK_DIR = '学生编程版'
TASKS = (
    ('智能边缘设备操作系统实训', '解析 USB 设备列表，核对系统与外设档案。', '环境与设备'),
    ('智能边缘设备计算框架应用', '用 PaddlePaddle 编写批量线性推理函数。', '框架与计算'),
    ('智能边缘设备算法应用', '实现图像前景预处理，验证 CNN 测试结果。', '模型与算法'),
    ('智能边缘设备基础应用', '独立进行语音识别、唤醒、降噪、增强与语音对话实验。', 'USB语音应用'),
    ('产品智能分拣系统搭建', '编写料箱分配规则，阻止同一产品重复分拣。', '智能分拣'),
    ('产品质量检测系统搭建', '实现图像差分、缺陷标记与 OK／NG 判定。', '质量检测'),
    ('生产安全监控系统搭建', '编写连续确认、告警解除和断帧重置逻辑。', '安全监控'),
    ('产品票务管理系统搭建', '编写 SQLite 核销事务并验证并发防重。', '票务管理'),
    ('智能客户服务系统搭建', '实现 FAQ 检索与转人工，用语音转写结果验证。', '智能客服'),
)


def notebook_root(base, directory):
    base = base.strip()
    parsed = urlsplit(base)
    if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username is not None
            or parsed.password is not None or any(char in base for char in ('?', '#', '\\'))
            or not base.isascii() or any(ord(char) < 33 for char in base)):
        raise ValueError('JupyterLab 地址应为 HTTP 或 HTTPS 服务地址，可包含部署前缀。')
    try:
        parsed.port
    except ValueError as error:
        raise ValueError('JupyterLab 地址端口无效。') from error
    parts = directory.strip('/').split('/') if directory.strip('/') else []
    if any(part in ('', '.', '..') or '\\' in part or any(ord(char) < 32 for char in part) for part in parts):
        raise ValueError('Notebook 目录应为相对目录。')
    prefix = quote('/'.join(parts), safe='/')
    return base.rstrip('/') + '/lab/tree/' + (prefix + '/' if prefix else '')


def configured_root():
    return notebook_root(os.environ.get('EDGE_LAB_JUPYTER_URL', DEFAULT_LAB_URL),
                         os.environ.get('EDGE_LAB_NOTEBOOK_DIR', DEFAULT_NOTEBOOK_DIR))


def notebook_url(root, number):
    title = TASKS[number - 1][0]
    return root + quote(f'{number:02}_{title}.ipynb')


def render(template_file, teacher=False, controls='', signed_in=False):
    cards, shortcuts = [], []
    for number, (name, description, section) in enumerate(TASKS, 1):
        label = f'{number:02}'
        location = f'/experiments/{label}'
        action = (
            f'<a class="button primary catalog-launch" href="{location}" target="_blank" rel="noopener"'
            f' aria-label="做实验：{escape(name)}（新标签）">做实验</a>')
        cards.append(f'''<article class="catalog-card" id="experiment-{label}" aria-labelledby="title-{label}">
          <div class="catalog-card-meta"><span class="catalog-code">{label}</span><span>{escape(section)}</span></div>
          <h2 id="title-{label}">{escape(name)}</h2>
          <p>{escape(description)}</p>
          <div class="catalog-card-actions">{action}</div>
        </article>''')
        shortcuts.append(f'<a href="#experiment-{label}"><span>{label}</span>{escape(section)}</a>')
    template = Template(Path(template_file).read_text(encoding='utf-8'))
    return template.substitute(
        cards='\n'.join(cards), shortcuts='\n'.join(shortcuts), controls=controls,
        home='/courses', avatar='AI', role='课程实训',
        intro='选择一项实训，在 JupyterLab 中编写代码、运行测试并导出结果。',
        hint='「做实验」将在新标签打开对应的 Notebook。',
        logout=('<form method="post" action="/courses/logout">'
                '<button class="button btn-logout" type="submit">退出</button></form>') if signed_in else '',

    )


def access_page(title, content):
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} · 人工智能边缘设备应用</title>
<link rel="stylesheet" href="/styles.css"><link rel="stylesheet" href="/courses.css"></head>
<body class="access-page"><main class="access-main">{content}</main></body></html>'''


def answer_page(number, code):
    name = TASKS[number - 1][0]
    return access_page(name, f'''
        <a class="answer-back" href="{TEACHER_URL}">← 返回教师端</a>
        <section class="access-card teacher-answer"><p>实验 {number:02} · 参考答案</p>
          <h1>{escape(name)}</h1>
          <p>将下面的参考实现放入对应 Notebook 的「学生代码」单元，再运行公开测试。</p>
          <pre><code>{escape(code)}</code></pre>
        </section>''')
