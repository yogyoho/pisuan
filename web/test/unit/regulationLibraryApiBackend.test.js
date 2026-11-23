// 规范库加工 web ↔ 真实后端契约测试。
//
// 不走任何 mock 数据：直接对运行中的后端服务（默认 http://api:5050，compose 服务名；宿主机直跑可覆盖为 http://localhost:5050）
// 发起真实 HTTP 请求，断言前端消费的接口契约。需要专用测试账号（superadmin）：
//
//   测试账号：admin / 123（开发环境管理员，可用环境变量覆盖）
//   服务不可达或账号缺失时逐用例跳过（skip），不阻塞其他测试。

import test from "node:test"
import assert from "node:assert/strict"
import process from "node:process"

const API_BASE = process.env.REGULATION_TEST_API_BASE || "http://api:5050"
const TEST_USER = process.env.REGULATION_TEST_USER || 'admin'
const TEST_PASS = process.env.REGULATION_TEST_PASS || '123'

const DIRECT_STATUS_KEYS = [
  "not_extracted",
  "queued",
  "running",
  "success",
  "partial",
  "failed",
  "conflict",
  "canceled"
]

async function login() {
  const body = new URLSearchParams({ username: TEST_USER, password: TEST_PASS })
  let res
  try {
    res = await fetch(`${API_BASE}/api/auth/token`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body
    })
  } catch {
    return null // 服务不可达（如宿主机直跑无 compose DNS）时跳过而非报错
  }
  if (!res.ok) return null
  const data = await res.json()
  return data.access_token || null
}

async function apiGet(path, token) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { Authorization: `Bearer ${token}` }
  })
  if (res.status !== 200) {
    assert.equal(res.status, 200, `GET ${path} 应返回 200: ${await res.text()}`)
  }
  return res.json()
}

test("documents list exposes direct-pipeline contract on real backend", async (t) => {
  const token = await login()
  if (!token) return t.skip("测试账号不可用")
  const payload = await apiGet("/api/regulation-library/documents", token)

  assert.ok(Array.isArray(payload.items) && payload.items.length > 0, "应有文档列表")
  assert.ok(payload.summary, "应有 summary")
  assert.deepEqual(
    new Set(Object.keys(payload.summary.status_counts)),
    new Set(DIRECT_STATUS_KEYS)
  )
  for (const item of payload.items) {
    assert.ok(item.file_id && item.filename, "行应含文件标识")
    assert.ok(item.metrics, "行应含直连产物计数")
    assert.deepEqual(
      new Set(Object.keys(item.metrics)),
      new Set(["pages", "tables", "indicators", "clauses"])
    )
    assert.deepEqual(
      new Set(Object.keys(item.indicator_review)),
      new Set(["candidate", "published", "discarded"])
    )
    assert.ok(DIRECT_STATUS_KEYS.includes(item.run_status), `未知 run_status: ${item.run_status}`)
    assert.ok(Array.isArray(item.doc_codes), "doc_codes 应为数组")
    assert.equal("unit_count" in item, false, "旧口径 unit_count 应移除")
    assert.equal("process_status" in item, false, "旧口径 process_status 应移除")
  }
})

test("pdf-extract jobs list exposes task_id and product totals", async (t) => {
  const token = await login()
  if (!token) return t.skip("测试账号不可用")
  const jobs = await apiGet("/api/regulation-library/pdf-extract/jobs?limit=20", token)
  assert.ok(Array.isArray(jobs.items), "应有任务列表")
  if (!jobs.items.length) return t.skip("当前库无直连任务样本")

  for (const job of jobs.items.slice(0, 5)) {
    assert.ok(job.job_id, "应有 job_id")
    assert.ok("task_id" in job, "应有 task_id（复制 ID 功能的数据源）")
    assert.ok(
      "total_pages" in job && "total_tables" in job && "total_clauses" in job,
      "应有产物计数"
    )
    assert.ok(DIRECT_STATUS_KEYS.includes(job.status), `未知状态: ${job.status}`)
  }
})

test("pdf-extract job detail exposes tables with confidence and html", async (t) => {
  const token = await login()
  if (!token) return t.skip("测试账号不可用")
  const list = await apiGet("/api/regulation-library/pdf-extract/jobs?limit=10&status=success", token)
  const target = (list.items || [])[0]
  if (!target) return t.skip("当前库无成功任务样本")

  const detail = await apiGet(
    `/api/regulation-library/pdf-extract/jobs/${target.job_id}`,
    token
  )

  assert.ok(Array.isArray(detail.tables), "应有表格候选")
  assert.ok(Array.isArray(detail.clauses), "应有条款候选")
  assert.ok(Array.isArray(detail.indicators), "应有指标候选")
  for (const table of detail.tables) {
    assert.ok("confidence" in table, "表格应含 confidence（置信度展示数据源）")
    assert.ok("table_html" in table && table.table_html.includes("<"), "表格应含 html")
    assert.ok("table_role" in table, "表格应含角色")
  }
})

test("quality report exposes coverage KPIs and traceable issue groups", async (t) => {
  const token = await login()
  if (!token) return t.skip("测试账号不可用")
  const report = await apiGet("/api/regulation-library/quality/report", token)

  const summary = report.summary
  assert.ok(summary, "质量报告应有 summary")
  for (const key of [
    "documents",
    "extracted_documents",
    "document_coverage",
    "table_candidates",
    "limit_tables",
    "limit_table_coverage",
    "indicator_candidates",
    "verified_ratio",
    "stale_candidates",
    "doc_code_conflicts"
  ]) {
    assert.ok(key in summary, `质量报告 summary 缺少 ${key}`)
  }
  for (const group of [
    "not_extracted_docs",
    "failed_docs",
    "unclassified_tables",
    "stale_candidates",
    "doc_code_conflicts"
  ]) {
    assert.ok(Array.isArray(report.issues[group]), `问题清单缺少 ${group}`)
  }
})
