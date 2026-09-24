/**
 * 前端统一显示名：优先使用后端注入的 display_name；
 * 未注入时本地按同一优先级兜底：name_zh → name → name_en → formula → code。
 * 内部 code（MOL-0001 等）只作最后兜底，不作为主要显示名。
 */
export interface Displayable {
  display_name?: string
  name_zh?: string
  name?: string
  name_en?: string
  formula?: string
  code?: string
}

const ID_LIKE = /^[A-Z]{2,6}-\d+$/

export function displayName(obj: Displayable | null | undefined): string {
  if (!obj) return ''
  if (obj.display_name) return obj.display_name
  for (const k of ['name_zh', 'name', 'name_en', 'formula'] as const) {
    const v = (obj[k] || '').trim()
    if (v && !(k === 'name' && ID_LIKE.test(v))) return v
  }
  return (obj.code || '').trim()
}

/** 次级标签：显示名不是 code 时，把 code 作为小字副标；否则空 */
export function secondaryCode(obj: Displayable | null | undefined): string {
  if (!obj?.code) return ''
  return displayName(obj) === obj.code ? '' : obj.code
}
