/**
 * 轻量化学式 / 化学方程式排版（非完整化学解析器，只覆盖常见书写习惯）。
 *
 * 支持：
 *  - 数字下标            H2O → H₂O
 *  - 化学计量系数         2H2 + O2（开头的系数保持正常字号）
 *  - 括号与括号下标       Ca(OH)2、Al2(SO4)3
 *  - 水合物              CuSO4·5H2O（· 后数字为系数）
 *  - 电荷                NH4+ → NH₄⁺、Fe3+ → Fe³⁺、SO4^2- 写法也兼容
 *  - 反应箭头            -> / → / ⇒ / ⇌ / ↔
 *  - 气体 / 沉淀          ↑ ↓
 *
 * 输出 token 数组，由 ChemFormula.vue 渲染成 <sub> / <sup>。
 */

export type ChemTokenKind = 'normal' | 'sub' | 'sup' | 'coef' | 'arrow' | 'plus'

export interface ChemToken {
  text: string
  kind: ChemTokenKind
}

const ARROWS: Record<string, string> = {
  '->': '→', '=>': '⇒', '<->': '⇌', '<=>': '⇌',
  '→': '→', '⇒': '⇒', '⇌': '⇌', '↔': '⇌', '⟶': '→', '⟷': '⇌', '=': '→',
}

/** 单个化学式（不含箭头/加号）→ tokens */
export function parseFormula(input: string): ChemToken[] {
  const tokens: ChemToken[] = []
  let s = (input || '').trim()
  if (!s) return tokens

  // 1. 开头的化学计量系数（小数允许）：2H2、0.5O2
  const coef = s.match(/^(\d+(?:\.\d+)?)\s*(?=[A-Z(])/)
  if (coef) {
    tokens.push({ text: coef[1], kind: 'coef' })
    s = s.slice(coef[0].length)
  }

  // 2. 结尾电荷：先摘掉，最后补 sup token
  //    Fe3+ / Na+ → 数字+符号整体上标；NH4+ → 4 是 H 的下标，仅 + 上标；
  //    SO4^2- 写法同样兼容。启发规则：^ 强制整体上标；
  //    无 ^ 时，式中只有一个元素符号则数字属于电荷（Fe3+），否则属于下标（NH4+）。
  let charge = ''
  const m = s.match(/\^?(\d*)([+-])$/)
  if (m && !/[)\]]$/.test(s)) {
    const digitPart = m[1]
    const body = s.slice(0, s.length - m[0].length)
    const caret = m[0].startsWith('^')
    const elementCount = caret ? 0 : (body.match(/[A-Z][a-z]?/g) || []).length
    if (caret || (digitPart && elementCount <= 1)) {
      charge = digitPart + m[2]
      s = body
    } else {
      charge = m[2]
      s = body + digitPart
    }
  }

  // 3. 主扫描：元素 / 括号 / 下标数字 / 水合点
  let i = 0
  while (i < s.length) {
    const ch = s[i]
    if (ch === '(' || ch === '[' || ch === ')' || ch === ']') {
      tokens.push({ text: ch, kind: 'normal' })
      i++
      // 括号后数字 = 下标
      if (ch === ')' || ch === ']') {
        const d = s.slice(i).match(/^\d+/)
        if (d) { tokens.push({ text: d[0], kind: 'sub' }); i += d[0].length }
      }
      continue
    }
    if (ch === '·' || ch === '•' || ch === '*') {
      tokens.push({ text: '·', kind: 'normal' })
      i++
      // 水合点后的数字是系数不是下标：CuSO4·5H2O
      const d = s.slice(i).match(/^\d+/)
      if (d) { tokens.push({ text: d[0], kind: 'coef' }); i += d[0].length }
      continue
    }
    if (/\d/.test(ch)) {
      const d = s.slice(i).match(/^\d+(?:\.\d+)?/)![0]
      tokens.push({ text: d, kind: 'sub' })
      i += d.length
      continue
    }
    if (ch === '↑' || ch === '↓') {
      tokens.push({ text: ch, kind: 'normal' })
      i++
      continue
    }
    // 普通字符（元素符号等），聚合连续非特殊字符
    const t = s.slice(i).match(/^[^()\[\]\d·•*↑↓]+/)![0]
    tokens.push({ text: t, kind: 'normal' })
    i += t.length
  }

  if (charge) tokens.push({ text: charge, kind: 'sup' })
  return tokens
}

/** 完整方程式（含箭头与加号）→ tokens */
export function parseChem(src: string): ChemToken[] {
  const out: ChemToken[] = []
  let rest = (src || '').trim()
  if (!rest) return out

  // 统一 ASCII 箭头
  rest = rest.replace(/<->|<=>/g, '⇌').replace(/->/g, '→').replace(/=>/g, '⇒')

  // 按箭头 / 加号切段（加号必须两侧有空格，避免吃掉 Fe3+ 这类电荷）
  const parts = rest.split(/(⇌|⇒|→|↔|⟶|⟷|\s\+\s)/)
  for (const part of parts) {
    if (!part) continue
    if (part.trim() in ARROWS && !part.includes(' ')) {
      out.push({ text: ARROWS[part.trim()], kind: 'arrow' })
      continue
    }
    if (part === ' + ') {
      out.push({ text: '+', kind: 'plus' })
      continue
    }
    out.push(...parseFormula(part))
  }
  return out
}
