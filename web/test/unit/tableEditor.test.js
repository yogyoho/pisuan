import assert from 'node:assert/strict'
import test from 'node:test'

import {
  buildGrid,
  createTableEditor,
  parseTableHtml,
  toTableHtml
} from '../../src/utils/tableEditor.js'

const gridText = (rows) => {
  const { grid, width } = buildGrid(rows)
  return grid
    .map((row) =>
      row
        .slice(0, width)
        .map((cell) => (cell ? (cell.html || '·') : '∅'))
        .join('|')
    )
    .join('\n')
}

test('parse 与序列化往返保持 rowspan/colspan', () => {
  const html =
    '<table><tr><td rowspan="2">序号</td><td colspan="2">筛选值</td></tr>' +
    '<tr><td>第一类<br>用地</td><td>第二类</td></tr></table>'
  const rows = parseTableHtml(html)
  assert.equal(rows.length, 2)
  assert.equal(rows[0][0].rowspan, 2)
  assert.equal(rows[0][1].colspan, 2)
  assert.equal(rows[1][0].html, '第一类<br>用地')
  const out = toTableHtml(rows)
  assert.match(out, /rowspan="2"/)
  assert.match(out, /colspan="2"/)
  assert.match(out, /第一类<br>用地/)
})

test('mergeRight 扩 colspan 并拼接内容', () => {
  const ed = createTableEditor('<table><tr><td>A</td><td>B</td><td>C</td></tr></table>')
  assert.equal(ed.mergeRight(0, 0), true)
  assert.deepEqual(ed.rows[0], [
    { html: 'A<br>B', rowspan: 1, colspan: 2 },
    { html: 'C', rowspan: 1, colspan: 1 }
  ])
  assert.equal(ed.undo(), true)
  assert.equal(ed.rows[0].length, 3)
})

test('mergeRight 拒绝 rowspan 不一致(避免网格空洞)', () => {
  const ed = createTableEditor(
    '<table><tr><td rowspan="2">A</td><td>B</td></tr><tr><td>C</td></tr></table>'
  )
  assert.equal(ed.mergeRight(0, 0), false)
})

test('mergeDown 同列起点同 colspan 才合并', () => {
  const ed = createTableEditor('<table><tr><td>A</td><td>B</td></tr><tr><td>C</td><td>D</td></tr></table>')
  assert.equal(ed.mergeDown(0, 0), true)
  assert.deepEqual(ed.rows[0][0], { html: 'A<br>C', rowspan: 2, colspan: 1 })
  assert.deepEqual(ed.rows[1], [{ html: 'D', rowspan: 1, colspan: 1 }])
  // B 列起点(1) != D 列起点(0)?此例 B/D 同为第 1 列,再验证错误场景:colspan 不一致
  const ed2 = createTableEditor(
    '<table><tr><td colspan="2">A</td><td>B</td></tr><tr><td colspan="1">C</td><td>D</td><td>E</td></tr></table>'
  )
  assert.equal(ed2.mergeDown(0, 0), false)
})

test('split 还原跨行跨列并补位', () => {
  const ed = createTableEditor(
    '<table><tr><td rowspan="2" colspan="2">大格</td><td>X</td></tr><tr><td>Y</td></tr></table>'
  )
  assert.equal(ed.split(0, 0), true)
  const t = gridText(ed.rows)
  // 拆分后:0 行 3 格(大格+2 空),1 行 3 格(空+Y 在原列位)
  assert.equal(ed.rows[0].length, 3)
  assert.ok(t.includes('Y'))
  const html = toTableHtml(ed.rows)
  assert.ok(html.includes('<td>大格</td>'))
  // 撤销恢复
  assert.equal(ed.undo(), true)
  assert.equal(gridText(ed.rows).split('\n')[0], '大格|大格|X')
})

test('insertRowBelow 处理上方 rowspan 覆盖', () => {
  const ed = createTableEditor(
    '<table><tr><td rowspan="2">A</td><td>B</td><td>C</td></tr><tr><td>B2</td><td>C2</td></tr></table>'
  )
  ed.select(0, 0)
  assert.equal(ed.insertRowBelow(0), true)
  // 新行:A 列被 rowspan 覆盖(自动 rowspan+1),B/C 列补空格
  assert.equal(ed.rows[0][0].rowspan, 3)
  assert.equal(ed.rows[1].length, 2)
  assert.equal(ed.rows[1][0].html, '')
  assert.equal(ed.rows[2][0].html, 'B2')
})

test('deleteRow 单行格删除、跨行格收缩下移', () => {
  const ed = createTableEditor(
    '<table><tr><td rowspan="2">A</td><td>B</td></tr><tr><td>B2</td></tr><tr><td>Z</td><td>Z2</td></tr></table>'
  )
  assert.equal(ed.deleteRow(0), true)
  // A 跨 2 行删首行:rowspan-1=1 且内容下移到原第 2 行首列
  assert.equal(ed.rows.length, 2)
  assert.equal(ed.rows[0][0].html, 'A')
  assert.equal(ed.rows[0][1].html, 'B2')
  assert.equal(ed.rows[1][0].html, 'Z')
})

test('deleteColumn 跨界格收缩、单列格移除', () => {
  const ed = createTableEditor('<table><tr><td colspan="2">A</td><td>B</td></tr><tr><td>C</td><td>D</td><td>E</td></tr></table>')
  assert.equal(ed.deleteColumn(1), true)
  // 0 行 A 跨 0/1 列:colspan-1;1 行 D 单列第 1 列:移除
  assert.equal(ed.rows[0][0].colspan, 1)
  assert.equal(ed.rows[1].length, 2)
  assert.equal(ed.rows[1][0].html, 'C')
  assert.equal(ed.rows[1][1].html, 'E')
})

test('insertColumnAfter 边界补空格与覆盖区扩列', () => {
  const ed = createTableEditor('<table><tr><td rowspan="2">A</td><td>B</td></tr><tr><td>B2</td></tr></table>')
  assert.equal(ed.insertColumnAfter(0), true)
  // 0 行:A 只覆盖第 0 列 → A 后补空格;1 行:行首被 A 覆盖、B2 不跨边界 → B2 前补空格
  assert.equal(ed.rows[0].length, 3)
  assert.equal(ed.rows[0][0].colspan, 1)
  assert.equal(ed.rows[0][1].html, '')
  assert.equal(ed.rows[1].length, 2)
  assert.equal(ed.rows[1][0].html, '')
  assert.equal(ed.rows[1][1].html, 'B2')
})

test('跨行跨列格加列只扩一次(防双次自增)', () => {
  const ed = createTableEditor(
    '<table><tr><td rowspan="2" colspan="2">A</td><td>X</td></tr><tr><td>Y</td></tr></table>'
  )
  ed.select(0, 0)
  assert.equal(ed.insertColumnAfterSelected(), true)
  // A(2×2) 跨住插入边界:colspan 2→3,总列宽 4,不得双次自增到 4 列
  assert.equal(ed.rows[0][0].colspan, 3)
  const { width } = buildGrid(ed.rows)
  assert.equal(width, 4)
})

test('撤销栈回退多次结构操作', () => {
  const ed = createTableEditor('<table><tr><td>A</td><td>B</td><td>C</td></tr></table>')
  ed.mergeRight(0, 0)
  ed.split(0, 0)
  ed.insertColumnAfter(2)
  assert.equal(ed.undo(), true)
  assert.equal(ed.undo(), true)
  assert.equal(ed.undo(), true)
  assert.deepEqual(ed.rows[0].map((c) => c.html), ['A', 'B', 'C'])
  assert.equal(ed.undo(), false)
})
