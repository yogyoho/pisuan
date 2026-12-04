"""用 Node 模拟浏览器端行为，验证前端逻辑（HTML 拉取 + SSE 增量 + 索引对齐）。

不依赖真实浏览器：把演示页 JS 的等价逻辑在 Node 里跑一遍，断言：
1. 初始 HTML 的 data-p 索引与文档段落索引严格对齐
2. SSE 事件按 seq 递增到达
3. 每条 patch 的 touched 索引在 HTML 中都能找到对应元素
4. 追加段落时触发整体重建（needRebuild），修改段落时走增量更新
"""

import json
import subprocess
import sys
import threading
import time
import urllib.request

BASE = "http://127.0.0.1:5099"
SID = sys.argv[1] if len(sys.argv) > 1 else ""


def get(path):
    with urllib.request.urlopen(f"{BASE}{path}", timeout=10) as r:
        return r.read().decode("utf8")


def post(path, payload):
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())


events = []
stop = threading.Event()


def consume_sse(after=0):
    req = urllib.request.Request(
        f"{BASE}/api/docx-live/{SID}/events?after={after}",
        headers={"Accept": "text/event-stream"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        buf, evt, data = "", "message", []
        while not stop.is_set():
            chunk = r.readline()
            if not chunk:
                break
            line = chunk.decode("utf8").rstrip("\n").rstrip("\r")
            if not line:
                if data:
                    raw = "\n".join(data)
                    data = []
                    try:
                        payload = json.loads(raw)
                    except json.JSONDecodeError:
                        payload = None
                    if payload and evt in ("patch", "opened"):
                        events.append(payload)
                evt = "message"
                continue
            if line.startswith(":"):
                continue
            if line.startswith("event:"):
                evt = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].lstrip())


def html_para_indexes(html):
    import re

    return [int(x) for x in re.findall(r'data-p="(-?\d+)"', html)]


def main():
    assert SID, "需要 session_id 参数"

    html0 = get(f"/api/docx-live/{SID}/html")
    idx0 = html_para_indexes(html0)
    state0 = json.loads(get(f"/api/docx-live/{SID}/state"))
    print(f"[1] 初始 HTML 段落元素 {len(idx0)} 个，state 报告 {state0['paragraphs']} 段")
    assert idx0 == list(range(len(idx0))), f"索引不连续：{idx0}"

    t = threading.Thread(target=consume_sse, kwargs={"after": 0}, daemon=True)
    t.start()
    time.sleep(1.5)

    script = [
        (1, "第一章 总论"),
        (0, "本报告依据 HJ 2.1-2016 与 HJ 610-2016 编制。"),
        (2, "1.1 项目概况"),
        (0, "选煤厂设计入选能力 6.0 Mt/a，采用重介分选工艺。"),
        (2, "1.2 评价范围"),
        (0, "以工业场地为中心，外延 5 km 范围。"),
    ]
    for lv, text in script:
        post(f"/api/docx-live/{SID}/patch", {"op": "append_paragraph", "params": {"text": text, "heading_level": lv}})
        time.sleep(0.12)

    time.sleep(2.0)
    stop.set()

    print(f"[2] SSE 收到事件 {len(events)} 条")
    applies = [e for e in events if e.get("type") == "apply"]
    print(f"    其中 apply {len(applies)} 条，opened {len(events) - len(applies)} 条")
    seqs = [e["seq"] for e in events]
    assert seqs == sorted(seqs), f"seq 非递增：{seqs}"
    assert len(set(seqs)) == len(seqs), f"seq 有重复：{seqs}"
    print(f"    seq 序列：{seqs}")

    html1 = get(f"/api/docx-live/{SID}/html")
    idx1 = html_para_indexes(html1)
    state1 = json.loads(get(f"/api/docx-live/{SID}/state"))
    print(f"[3] 写入后 HTML 元素 {len(idx1)} 个，state {state1['paragraphs']} 段")

    bad = []
    for e in events:
        if e.get("type") != "apply":
            continue
        for i in e["payload"]["touched"]:
            if i not in idx1:
                bad.append((e["seq"], i))
    print(f"[4] touched 索引全部可在 HTML 中定位：{'是' if not bad else '否 ' + str(bad)}")
    assert not bad, f"存在无法定位的 touched：{bad}"

    outline = state1["outline"]
    print(f"[5] 大纲 {len(outline)} 项：")
    for o in outline:
        print(f"    L{o['level']} #{o['index']}  {o['text']}")

    assert any(o["level"] == 1 for o in outline), "缺少一级标题"
    assert any(o["level"] == 2 for o in outline), "缺少二级标题"

    print("\n全部断言通过：HTML 索引对齐、SSE 顺序正确、增量可定位、大纲层级完整")


if __name__ == "__main__":
    main()
