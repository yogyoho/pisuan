const DOMAIN_FACTORY_IMAGE_PREFIX = '/api/domain-factory/images/'
const LEGACY_UNKNOWN_IMAGE_PREFIX = '/api/knowledge/databases/unknown/images/'

/** 旧 ETL 图片 URL 指向不存在的 unknown 知识库，统一改走领域工厂图片路由。 */
export function normalizeDomainFactoryImageUrl(url) {
  if (typeof url !== 'string' || !url) return ''
  return url.replace(
    LEGACY_UNKNOWN_IMAGE_PREFIX,
    `${DOMAIN_FACTORY_IMAGE_PREFIX}unknown/`
  )
}
