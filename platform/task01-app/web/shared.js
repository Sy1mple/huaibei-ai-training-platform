/* Shared interface helpers for the local course tasks. */
window.EdgeLab = (() => {
  const ICONS = {
    book: '<path d="M4 4h6a3 3 0 0 1 3 3v14a4 4 0 0 0-4-3H4z"/><path d="M20 4h-4a3 3 0 0 0-3 3v14a4 4 0 0 1 4-3h3z"/>',
    history: '<path d="M4 11a8 8 0 1 1 2 7M4 5v6h6"/><path d="M12 7v5l3 2"/>',
    server: '<rect x="4" y="3" width="16" height="7" rx="2"/><rect x="4" y="14" width="16" height="7" rx="2"/><path d="M7 6.5h.1M7 17.5h.1M12 6.5h5M12 17.5h5"/>',
    download: '<path d="M12 3v12m-4-4 4 4 4-4M4 16v5h16v-5"/>',
    export: '<path d="M14 3h6v6m-9 3 9-9M10 4H4v16h16v-6"/>',
    checklist: '<path d="m3 6 2 2 3-4m-5 9 2 2 3-4m-5 9 2 2 3-4M12 6h8M12 13h8M12 20h8"/>',
    monitor: '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8m-4-4v4"/>',
    terminal: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="m7 9 3 3-3 3m6 0h4"/>',
    save: '<path d="M4 3h13l3 3v15H4zM8 3v6h8V3M8 21v-7h8v7"/>',
    check: '<path d="m5 12 4 4L19 6"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10h.01"/>',
    'chevron-left': '<path d="m14 5-7 7 7 7"/>',
    'chevron-right': '<path d="m9 5 7 7-7 7"/>',
    folder: '<path d="M3 6h7l2 3h9v12H3z"/>',
    chip: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4m6-4v4M9 18v4m6-4v4M2 9h4m-4 6h4M18 9h4m-4 6h4"/>',
  };

  let toastTimer;
  let queue = Promise.resolve();

  const $ = selector => document.querySelector(selector);
  const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, character => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[character]);
  const icon = name => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ICONS.info}</svg>`;
  const dateText = value => value ? new Date(value).toLocaleString('zh-CN', {hour12: false}) : '尚未保存';

  function paintIcons(root = document) {
    root.querySelectorAll('[data-icon]').forEach(element => {
      element.innerHTML = icon(element.dataset.icon);
    });
  }

  function toast(message, error = false) {
    clearTimeout(toastTimer);
    const element = $('#toast');
    element.textContent = message;
    element.className = `toast${error ? ' error' : ''}`;
    element.hidden = false;
    toastTimer = setTimeout(() => { element.hidden = true; }, error ? 7000 : 3500);
  }

  async function request(path, body) {
    const response = await fetch(path, body === undefined ? {cache: 'no-store'} : {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || '操作失败，请重试。');
    return result;
  }

  function post(path, body) {
    const operation = queue.then(() => request(path, body));
    queue = operation.catch(() => {});
    return operation;
  }

  return {$, escapeHtml, icon, dateText, paintIcons, toast, request, post};
})();
