import assert from 'node:assert/strict'
import test from 'node:test'

import { extractFigureImageUrls } from '../../src/utils/figurePreview.js'

test('图片段落按模板 URL、Markdown、HTML 顺序去重提取', () => {
  const urls = extractFigureImageUrls({
    classify_type: 'figure',
    template: {
      figure: { url: '/api/knowledge/databases/kb/images/kb-images/a.png' },
      generalized: '![b](/api/knowledge/databases/kb/images/kb-images/b.png)'
    },
    content:
      '![a](/api/knowledge/databases/kb/images/kb-images/a.png)\n' +
      '<img src="/api/knowledge/databases/kb/images/kb-images/c.png">'
  })

  assert.deepEqual(urls, [
    '/api/knowledge/databases/kb/images/kb-images/a.png',
    '/api/knowledge/databases/kb/images/kb-images/b.png',
    '/api/knowledge/databases/kb/images/kb-images/c.png'
  ])
})

test('非图片段落不产生预览 URL', () => {
  assert.deepEqual(extractFigureImageUrls({ classify_type: 'prose', content: '文本' }), [])
  assert.deepEqual(extractFigureImageUrls(null), [])
})

test('旧 unknown 知识库图片 URL 改走领域工厂图片路由', () => {
  const urls = extractFigureImageUrls({
    classify_type: 'figure',
    content:
      '![a](/api/knowledge/databases/unknown/images/kb-images/a.png)'
  })
  assert.deepEqual(urls, ['/api/domain-factory/images/unknown/kb-images/a.png'])
})
