import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { parse } from 'vue/compiler-sfc'

test('regulation detail is centered with uniform gutters and an enlarged body', () => {
  const source = readFileSync(
    new URL('../../src/views/RegulationLibraryView.vue', import.meta.url),
    'utf8'
  )
  const { descriptor } = parse(source)
  const style = descriptor.styles.map(item => item.content).join('\n')

  assert.match(source, /wrap-class-name="regulation-detail-modal"/)
  assert.match(source, /[\s<]centered[\s>]/)
  assert.doesNotMatch(style, /:global\(\.regulation-detail-modal\) \{[^}]*display:\s*grid/)
  assert.match(style, /:global\(\.regulation-detail-modal \.ant-modal\) \{[^}]*top:\s*auto/)
  assert.match(style, /:global\(\.regulation-detail-modal \.ant-modal\) \{[^}]*width:\s*calc\(100vw - 48px\)/)
  assert.match(style, /:global\(\.regulation-detail-modal \.ant-modal-content\) \{[^}]*height:\s*calc\(100vh - 48px\)/)
  assert.match(style, /:global\(\.regulation-detail-modal \.ant-spin-nested-loading\)[\s\S]*?:global\(\.regulation-detail-modal \.ant-spin-container\) \{[^}]*height:\s*100%/)
  assert.match(style, /:global\(\.detail-main \.ant-tabs\) \{[^}]*flex:\s*1/)
  assert.match(style, /:global\(\.detail-main \.ant-tabs-content-holder\) \{[^}]*flex:\s*1/)
  assert.match(style, /:global\(\.detail-main \.ant-tabs-tabpane\) \{[^}]*height:\s*100%/)
  assert.match(style, /\.detail-scroll \{[^}]*height:\s*100%[\s\S]*?max-height:\s*none/)
  assert.match(style, /\.pdf-frame \{[^}]*height:\s*auto/)
  assert.match(style, /\.detail-metrics \{[^}]*grid-template-columns:\s*repeat\(6,\s*minmax\(0,\s*1fr\)\)/)
})
