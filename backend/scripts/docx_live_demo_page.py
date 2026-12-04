"""docx_live 独立演示页：验证「agent 写入 → 浏览器实时看到」链路。

不依赖主前端工程（无 Vue 构建、无新依赖），用原生 JS 复刻 DocxLiveEditor.vue
的核心行为：iframe srcdoc 承载渲染结果 + SSE 增量高亮。

启动：python scripts/docx_live_e2e.py 后，浏览器打开
      http://127.0.0.1:5099/demo?session=<session_id>
"""

DEMO_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>docx live 演示</title>
<style>
  :root { color-scheme: light; }
  * { box-sizing: border-box; }
  body { margin: 0; font: 13px/1.6 -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif; background: #f5f5f5; color: #1f1f1f; }
  header { display: flex; align-items: center; gap: 12px; padding: 10px 16px; background: #fff; border-bottom: 1px solid #e8e8e8; }
  header h1 { margin: 0; font-size: 14px; font-weight: 600; }
  .pill { padding: 1px 9px; border-radius: 999px; border: 1px solid #d9d9d9; font-size: 12px; }
  .pill.live { color: #389e0d; border-color: #b7eb8f; background: #f6ffed; }
  .pill.idle { color: #8c8c8c; }
  .pill.err  { color: #cf1322; border-color: #ffa39e; background: #fff1f0; }
  .meta { color: #8c8c8c; font-size: 12px; margin-left: auto; display: flex; gap: 14px; align-items: center; }
  main { padding: 16px; }
  iframe { width: 100%; height: calc(100vh - 120px); border: 1px solid #e8e8e8; border-radius: 6px; background: #fff; }
  .log { margin-top: 12px; padding: 10px 12px; background: #fff; border: 1px solid #e8e8e8; border-radius: 6px; font: 12px/1.7 ui-monospace, Consolas, monospace; color: #555; max-height: 150px; overflow: auto; }
  .log b { color: #1677ff; font-weight: 500; }
</style>
</head>
<body>
<header>
  <h1 id="title">文档</h1>
  <span id="status" class="pill idle">未连接</span>
  <div class="meta">
    <span id="count">0 段</span>
    <span id="seq">seq 0</span>
  </div>
</header>
<main>
  <iframe id="frame" sandbox="allow-same-origin"></iframe>
  <div class="log" id="log"></div>
</main>
<script>
const params = new URLSearchParams(location.search);
const sid = params.get('session');
const frame = document.getElementById('frame');
const statusEl = document.getElementById('status');
const countEl = document.getElementById('count');
const seqEl = document.getElementById('seq');
const logEl = document.getElementById('log');
const titleEl = document.getElementById('title');
let lastSeq = 0;

const log = (msg) => {
  const line = document.createElement('div');
  line.innerHTML = msg;
  logEl.appendChild(line);
  logEl.scrollTop = logEl.scrollHeight;
};

const setStatus = (text, cls) => {
  statusEl.textContent = text;
  statusEl.className = 'pill ' + cls;
};

const loadHtml = async () => {
  const res = await fetch(`/api/docx-live/${sid}/html`);
  if (!res.ok) throw new Error('html ' + res.status);
  frame.srcdoc = await res.text();
};

const loadState = async () => {
  const res = await fetch(`/api/docx-live/${sid}/state`);
  const s = await res.json();
  countEl.textContent = (s.paragraphs || 0) + ' 段';
  titleEl.textContent = s.title || '文档';
  return s;
};

const highlight = (touched) => {
  const doc = frame.contentDocument;
  if (!doc) return;
  touched.forEach((i) => {
    const el = doc.querySelector(`[data-p="${i}"]`);
    if (!el) return;
    el.classList.remove('eia-flash');
    void el.offsetWidth;
    el.classList.add('eia-flash');
  });
};

const applyPatch = async (payload) => {
  const touched = payload.touched || [];
  if (typeof payload.paragraphs === 'number') {
    countEl.textContent = payload.paragraphs + ' 段';
  }
  const doc = frame.contentDocument;
  const needRebuild = touched.some((i) => !doc?.querySelector(`[data-p="${i}"]`));
  if (needRebuild) {
    await loadHtml();
    setTimeout(() => highlight(touched), 60);
  } else {
    Object.entries(payload.contents || {}).forEach(([k, text]) => {
      const el = doc.querySelector(`[data-p="${k}"]`);
      if (el) el.textContent = text;
    });
    highlight(touched);
  }
  if (touched.length) {
    const first = frame.contentDocument?.querySelector(`[data-p="${touched[0]}"]`);
    first?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }
};

const connect = async () => {
  setStatus('连接中', 'idle');
  let res;
  try {
    res = await fetch(`/api/docx-live/${sid}/events?after=${lastSeq}`, {
      headers: { Accept: 'text/event-stream' }
    });
  } catch (e) {
    setStatus('已断开', 'err');
    setTimeout(connect, 2000);
    return;
  }
  if (!res.ok || !res.body) {
    setStatus('已断开', 'err');
    setTimeout(connect, 2000);
    return;
  }
  setStatus('实时同步', 'live');
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = '';
  let evt = 'message';
  let data = [];

  const flush = async () => {
    if (!data.length) return;
    const raw = data.join('\\n');
    data = [];
    let payload;
    try { payload = JSON.parse(raw); } catch { return; }
    if (evt === 'patch' && payload.type === 'apply') {
      lastSeq = payload.seq;
      seqEl.textContent = 'seq ' + payload.seq;
      await applyPatch(payload.payload);
      log(`<b>seq ${payload.seq}</b> ${payload.payload.op} → 段落 ${JSON.stringify(payload.payload.touched)}`);
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    const lines = buf.split('\\n');
    buf = lines.pop() || '';
    for (const raw of lines) {
      const line = raw.replace(/\\r$/, '');
      if (!line) { await flush(); evt = 'message'; continue; }
      if (line.startsWith(':')) continue;
      if (line.startsWith('event:')) evt = line.slice(6).trim() || 'message';
      else if (line.startsWith('data:')) data.push(line.slice(5).trimStart());
    }
  }
  setStatus('已断开', 'err');
  setTimeout(connect, 2000);
};

(async () => {
  if (!sid) { setStatus('缺少 session', 'err'); return; }
  await loadState();
  await loadHtml();
  log('已加载 <b>' + sid.slice(0, 8) + '</b>');
  connect();
})();
</script>
</body>
</html>
"""


def register(app) -> None:
    """把一个 /demo 端点挂到给定 FastAPI 应用上。"""
    from fastapi.responses import HTMLResponse

    @app.get("/demo", response_class=HTMLResponse)
    async def demo_page():  # noqa: ANN202
        return DEMO_HTML
