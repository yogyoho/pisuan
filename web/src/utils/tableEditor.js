/**
 * 候选表格结构编辑器(P2):合并/拆分/增删行列/撤销。
 *
 * 模型:rows[行][格] = { html, rowspan, colspan };被 rowspan 覆盖的槽位不进
 * rows,列位置一律从覆盖矩阵(buildGrid)推导——行首被上方跨行格覆盖时,
 * 前缀和会错位,必须用网格。所有结构操作先压撤销栈再变更。
 * 解析走容错正则(管线产物与自身序列化都是扁平 table/tr/td 结构),
 * 不依赖 DOMParser,浏览器与 node 单测均可运行。
 */

const MAX_UNDO = 50

export function parseTableHtml(html) {
  const rows = []
  const rowRe = /<tr[^>]*>([\s\S]*?)<\/tr>/gi
  let rowMatch
  while ((rowMatch = rowRe.exec(html || ''))) {
    const cells = []
    const cellRe = /<(td|th)[^>]*>([\s\S]*?)<\/\1>/gi
    let cellMatch
    while ((cellMatch = cellRe.exec(rowMatch[1]))) {
      const attrs = cellMatch[0].slice(0, cellMatch[0].indexOf('>'))
      const rowspan = Math.max(1, +(attrs.match(/rowspan\s*=\s*"?(\d+)/i)?.[1] || 1))
      const colspan = Math.max(1, +(attrs.match(/colspan\s*=\s*"?(\d+)/i)?.[1] || 1))
      cells.push({ html: cellMatch[2], rowspan, colspan })
    }
    rows.push(cells)
  }
  if (!rows.length) rows.push([{ html: '', rowspan: 1, colspan: 1 }])
  return rows
}

export function toTableHtml(rows) {
  return (
    '<table>' +
    rows
      .map((cells) => {
        if (!cells.length) return '<tr></tr>'
        return (
          '<tr>' +
          cells
            .map((c) => {
              const span =
                (c.rowspan > 1 ? ` rowspan="${c.rowspan}"` : '') +
                (c.colspan > 1 ? ` colspan="${c.colspan}"` : '')
              return `<td${span}>${c.html || ''}</td>`
            })
            .join('') +
          '</tr>'
        )
      })
      .join('') +
    '</table>'
  )
}

/** 覆盖矩阵:grid[行][列] = 锚定格(被覆盖槽位引用锚定);返回网格与总列宽。 */
export function buildGrid(rows) {
  const grid = []
  let width = 0
  rows.forEach((cells, r) => {
    grid[r] = grid[r] || []
    let c = 0
    cells.forEach((cell) => {
      while (grid[r] && grid[r][c]) c++
      for (let dr = 0; dr < cell.rowspan; dr++) {
        for (let dc = 0; dc < cell.colspan; dc++) {
          grid[r + dr] = grid[r + dr] || []
          grid[r + dr][c + dc] = cell
        }
      }
      width = Math.max(width, c + cell.colspan)
      c += cell.colspan
    })
  })
  for (let r = 0; r < grid.length; r++) {
    for (let c = 0; c < width; c++) if (!grid[r][c]) grid[r][c] = null
  }
  return { grid, width }
}

/**
 * 第 r 行自有格的真实列信息:[{ cell, start, end, index }](按出现顺序)。
 * start/end 从覆盖矩阵读取;仅含锚定在本行的格——上方跨行格的覆盖槽
 * 不属于本行,操作时不可当作本行成员增删。
 */
export function rowInfo(rows, r) {
  const { grid } = buildGrid(rows)
  const info = []
  const seen = new Set()
  const cells = rows[r] || []
  const row = grid[r] || []
  row.forEach((cell, c) => {
    if (!cell || seen.has(cell) || !cells.includes(cell)) return
    seen.add(cell)
    let end = c
    while (row[end] === cell) end++
    info.push({ cell, start: c, end, index: info.length })
  })
  return info
}

const joinHtml = (a, b) => (a && b ? `${a}<br>${b}` : a || b || '')
const emptyCell = () => ({ html: '', rowspan: 1, colspan: 1 })

export function createTableEditor(html) {
  let rows = parseTableHtml(html)
  let sel = { r: 0, ci: 0 }
  const undoStack = []

  const pushUndo = () => {
    undoStack.push(JSON.stringify(rows))
    if (undoStack.length > MAX_UNDO) undoStack.shift()
  }

  const editor = {
    get rows() {
      return rows
    },
    get selection() {
      return { ...sel }
    },
    select(r, ci) {
      sel = { r: Math.max(0, Math.min(r, rows.length - 1)), ci: Math.max(0, Math.min(ci, (rows[r]?.length || 1) - 1)) }
      return sel
    },
    get canUndo() {
      return undoStack.length > 0
    },
    undo() {
      if (!undoStack.length) return false
      rows = JSON.parse(undoStack.pop())
      sel = { r: 0, ci: 0 }
      return true
    },

    /** 编辑前由视图同步 DOM 内最新单元格 html 到模型(保持文字与结构一致)。 */
    syncTexts(domRows) {
      rows.forEach((cells, r) => {
        const dom = domRows[r]
        if (!dom) return
        cells.forEach((cell, ci) => {
          if (dom[ci] != null) cell.html = dom[ci]
        })
      })
    },

    /** 向右合并:两格行距必须一致,否则网格出现空洞。 */
    mergeRight(r, ci) {
      const row = rows[r]
      const cell = row[ci]
      const next = row[ci + 1]
      if (!cell || !next) return false
      if (cell.rowspan !== next.rowspan) return false
      pushUndo()
      cell.colspan += next.colspan
      cell.html = joinHtml(cell.html, next.html)
      row.splice(ci + 1, 1)
      sel = { r, ci }
      return true
    },

    /** 向下合并:下行走真实列起点一致且 colspan 一致。 */
    mergeDown(r, ci) {
      const cell = rows[r]?.[ci]
      const below = rows[r + 1]
      if (!cell || !below) return false
      const start = rowInfo(rows, r).find((v) => v.index === ci)?.start
      if (start == null) return false
      const target = rowInfo(rows, r + 1).find((v) => v.start === start)
      if (!target || target.cell.colspan !== cell.colspan) return false
      pushUndo()
      cell.rowspan += target.cell.rowspan
      cell.html = joinHtml(cell.html, target.cell.html)
      below.splice(target.index, 1)
      if (!below.length) rows.splice(r + 1, 1)
      sel = { r, ci }
      return true
    },

    /** 拆分:跨列在行内补空格;跨行在下排同列位各补一格(保持列宽)。 */
    split(r, ci) {
      const row = rows[r]
      const cell = row[ci]
      if (!cell || (cell.rowspan === 1 && cell.colspan === 1)) return false
      pushUndo()
      const { colspan, rowspan } = cell
      const start = rowInfo(rows, r).find((v) => v.index === ci)?.start ?? 0
      cell.rowspan = 1
      cell.colspan = 1
      for (let i = 1; i < colspan; i++) row.splice(ci + i, 0, emptyCell())
      for (let dr = 1; dr < rowspan; dr++) {
        const below = rows[r + dr]
        if (!below) break
        const at = rowInfo(rows, r + dr).findIndex((v) => v.start >= start)
        if (at < 0) below.push({ html: '', rowspan: 1, colspan })
        else below.splice(at, 0, { html: '', rowspan: 1, colspan })
      }
      sel = { r, ci }
      return true
    },

    /** 下方插入行:被上方 rowspan 跨住的新行槽位由该格 rowspan+1 覆盖,空闲列各补一格。 */
    insertRowBelow(r) {
      pushUndo()
      const { grid, width } = buildGrid(rows)
      const newRow = []
      const spanning = new Set()
      for (let c = 0; c < width; c++) {
        const above = grid[r]?.[c]
        const below = grid[r + 1]?.[c]
        if (above && below && above === below) spanning.add(above)
        else newRow.push(emptyCell())
      }
      spanning.forEach((cell) => {
        cell.rowspan++
      })
      rows.splice(r + 1, 0, newRow)
      sel = { r: r + 1, ci: 0 }
      return true
    },

    /** 右侧插入列:跨住 c0/c0+1 边界的自有格扩列;其余按位补空格或扩上方覆盖格。 */
    insertColumnAfter(c0) {
      pushUndo()
      const { grid } = buildGrid(rows)
      const bumped = new Set()
      rows.forEach((cells, r) => {
        const info = rowInfo(rows, r)
        const covering = info.find((v) => v.start <= c0 && c0 < v.end)
        if (covering) {
          if (covering.end > c0 + 1) {
            covering.cell.colspan++
            // 同格可能在下排覆盖行再次命中 a===b 路径,登记防双次自增
            bumped.add(covering.cell)
          } else {
            cells.splice(covering.index + 1, 0, emptyCell())
          }
          return
        }
        // 本行该位置无自有格:整段由上方跨行格覆盖
        const a = grid[r][c0]
        const b = grid[r][c0 + 1]
        if (a && b && a === b) {
          // 同一跨行格横跨插入边界:扩列一次(防双次),新列由该格覆盖,本行不补格
          if (!bumped.has(a)) {
            a.colspan++
            bumped.add(a)
          }
        } else {
          // 边界两侧由不同格覆盖(或越界):新列本行未覆盖,补空格
          const at = info.findIndex((v) => v.start >= c0 + 1)
          if (at < 0) cells.push(emptyCell())
          else cells.splice(info[at].index, 0, emptyCell())
        }
      })
      sel.ci = c0 + 1
      return true
    },

    /** 删除当前行:上方跨越格 rowspan-1;本行跨行格内容下移并入下一行同列位。 */
    deleteRow(r) {
      if (rows.length <= 1) return false
      pushUndo()
      const { grid, width } = buildGrid(rows)
      const shrunkAbove = new Set()
      for (let c = 0; c < width; c++) {
        const cell = grid[r][c]
        if (!cell || shrunkAbove.has(cell)) continue
        if (rows.findIndex((cells) => cells.includes(cell)) < r) shrunkAbove.add(cell)
      }
      shrunkAbove.forEach((cell) => {
        cell.rowspan--
      })
      const starts = rowInfo(rows, r)
      const carry = []
      starts.forEach((v) => {
        if (v.cell.rowspan > 1) carry.push({ cell: { ...v.cell, rowspan: v.cell.rowspan - 1 }, c0: v.start })
      })
      rows.splice(r, 1)
      if (carry.length && rows[r]) {
        carry
          .sort((a, b) => a.c0 - b.c0)
          .forEach(({ cell, c0 }) => {
            const info = rowInfo(rows, r)
            const at = info.findIndex((v) => v.start >= c0)
            if (at < 0) rows[r].push(cell)
            else rows[r].splice(info[at].index, 0, cell)
          })
      }
      sel = { r: Math.min(r, rows.length - 1), ci: 0 }
      return true
    },

    /** 当前选中格(网格列位)右侧插入列。 */
    insertColumnAfterSelected() {
      const info = rowInfo(rows, sel.r)
      const v = info.find((v) => v.index === sel.ci)
      return this.insertColumnAfter(v ? v.start : 0)
    },

    /** 删除当前选中格所在网格列。 */
    deleteColumnAtSelected() {
      const info = rowInfo(rows, sel.r)
      const v = info.find((v) => v.index === sel.ci)
      return this.deleteColumn(v ? v.start : 0)
    },

    /** 删除当前列:跨越该列的格 colspan-1(缩到 0 即移除);未覆盖该列的行不动。 */
    deleteColumn(c0) {
      const { width } = buildGrid(rows)
      if (width <= 1) return false
      pushUndo()
      rows.forEach((cells, r) => {
        const covering = rowInfo(rows, r).find((v) => v.start <= c0 && c0 < v.end)
        if (!covering) return
        if (covering.cell.colspan === 1) cells.splice(covering.index, 1)
        else covering.cell.colspan--
      })
      sel.ci = Math.max(0, Math.min(c0, width - 2))
      return true
    }
  }
  return editor
}
