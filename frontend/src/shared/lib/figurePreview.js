import { normalizeDomainFactoryImageUrl } from '../apis/image_urls.js'

/** 从图片段落中提取可预览的图片 URL（模板 URL、Markdown、HTML 去重）。 */
export function extractFigureImageUrls(para) {
  if (!para || para.classify_type !== 'figure') return []
  const urls = []
  const add = (url) => {
    if (typeof url !== 'string' || !url) return
    const normalized = normalizeDomainFactoryImageUrl(url)
    if (!urls.includes(normalized)) urls.push(normalized)
  }

  add(para.template?.figure?.url)
  const text = `${para.content || ''}\n${para.template?.generalized || ''}`
  for (const match of text.matchAll(/!\[[^\]]*\]\(([^)]+)\)/g)) add(match[1])
  for (const match of text.matchAll(/<img[^>]+src=["']([^"']+)["']/gi)) add(match[1])
  return urls
}
