import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const source = fs.readFileSync(path.join(root, 'src/views/PromptConfigView.vue'), 'utf8')
const start = source.indexOf('template_prompt: `')
const end = source.indexOf('schema_generation_prompt:', start)

test('Prompt 配置页默认模板使用 generalized + 对象 slots 协议', () => {
  assert.notEqual(start, -1)
  assert.notEqual(end, -1)
  const block = source.slice(start, end)
  assert.match(block, /"generalized"/)
  assert.match(block, /"slots": \[/)
  assert.doesNotMatch(block, /"template": "泛化后的模板文本"/)
  assert.doesNotMatch(block, /\{extracted_data\}/)
})
