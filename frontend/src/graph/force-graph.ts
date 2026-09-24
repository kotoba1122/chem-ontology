/* ==========================================================
 * 轻量力导向图（原生 SVG，无任何第三方依赖）
 * Fruchterman-Reingold 布局 + 拖拽 / 缩放 / 平移 / 过滤
 * —— 从旧 static/js/graph.js 1:1 移植为 TypeScript 类，算法不变
 * ========================================================== */
const SVGNS = 'http://www.w3.org/2000/svg'
const sv = (tag: string, attrs?: Record<string, any>): SVGElement => {
  const n = document.createElementNS(SVGNS, tag)
  for (const k in attrs || {}) n.setAttribute(k, String(attrs![k]))
  return n
}

export interface GraphNode {
  id: string; type: string; label: string
  x: number; y: number; vx: number; vy: number
  fixed: boolean; degree: number; style: any; el?: SVGGElement
  [key: string]: any
}

export interface GraphEdge {
  source: string; target: string; label?: string
  s: GraphNode; t: GraphNode; el?: SVGLineElement; labelEl?: SVGTextElement
  [key: string]: any
}

export interface ForceGraphOpts {
  onNodeClick?: (n: GraphNode) => void
  onHover?: (n: GraphNode | null, ev?: MouseEvent) => void
}

const NODE_STYLE: Record<string, any> = {
  molecule: { fill: '#2563eb', stroke: '#1d4ed8', r: 60, text: '#ffffff', inside: true, weight: 3.0, image: true },
  group: { fill: '#ddd6fe', stroke: '#a78bfa', r: 14, text: '#5b21b6', weight: 1.8 },
  property: { fill: '#f59e0b', stroke: '#d97706', r: 7, text: '#475569', weight: 1.0 },
  experiment: { fill: '#059669', stroke: '#047857', r: 12, text: '#134e4a', weight: 1.4, square: true },
  tag: { fill: '#94a3b8', stroke: '#64748b', r: 8, text: '#334155', weight: 0.8, diamond: true },
  // 方案 B：反应级节点
  reaction: { fill: '#dc2626', stroke: '#b91c1c', r: 20, text: '#ffffff', inside: true, weight: 2.2 },
  template: { fill: '#7c3aed', stroke: '#6d28d9', r: 12, text: '#4c1d95', weight: 1.2, diamond: true },
  source: { fill: '#0d9488', stroke: '#0f766e', r: 12, text: '#134e4a', weight: 1.2, square: true },
}

function clearSvg(node: Element) { while (node.firstChild) node.removeChild(node.firstChild) }

export class ForceGraph {
  svg: SVGSVGElement
  opts: ForceGraphOpts
  nodes: GraphNode[] = []
  edges: GraphEdge[] = []
  rawNodes: any[] = []
  rawEdges: any[] = []
  byId: Record<string, GraphNode> = {}
  elMap: Record<string, any> = {}
  tx = 0; ty = 0; scale = 1
  W = 900; H = 600
  iteration = 0
  maxIter = 420
  running = false
  stopped = false
  dragging: any = null
  viewport!: SVGGElement
  gEdge!: SVGGElement
  gEdgeLabel!: SVGGElement
  gNode!: SVGGElement
  _hl: Set<string> | null = null

  constructor(svg: SVGSVGElement, opts: ForceGraphOpts = {}) {
    this.svg = svg
    this.opts = opts
    this._buildLayers()
    this._bindEvents()
  }

  _buildLayers() {
    clearSvg(this.svg)
    this.viewport = sv('g', {}) as SVGGElement
    this.gEdge = sv('g', {}) as SVGGElement
    this.gEdgeLabel = sv('g', {}) as SVGGElement
    this.gNode = sv('g', {}) as SVGGElement
    this.viewport.appendChild(this.gEdge)
    this.viewport.appendChild(this.gEdgeLabel)
    this.viewport.appendChild(this.gNode)
    this.svg.appendChild(this.viewport)
  }

  /* ---------- 数据 ---------- */
  load(data: { nodes?: any[]; edges?: any[] }) {
    this.rawNodes = data.nodes || []
    this.rawEdges = data.edges || []
    this.setData(this.rawNodes, this.rawEdges)
  }

  setFilter(types: string[]) {
    const set = new Set(types)
    const ids = new Set<string>()
    this.rawNodes.forEach((n) => {
      if (n.type === 'molecule' || set.has(n.type)) ids.add(n.id)
    })
    const nodes = this.rawNodes.filter((n) => ids.has(n.id))
    const edges = this.rawEdges.filter((e) => ids.has(e.source) && ids.has(e.target))
    this.setData(nodes, edges)
  }

  setData(rawNodes: any[], rawEdges: any[]) {
    const oldPos: Record<string, [number, number]> = {}
    this.nodes.forEach((n) => { oldPos[n.id] = [n.x, n.y] })

    const W = this.svg.clientWidth || 900
    const H = this.svg.clientHeight || 600
    this.W = W; this.H = H
    const n = rawNodes.length || 1

    this.nodes = rawNodes.map((d, i) => {
      const st = NODE_STYLE[d.type] || NODE_STYLE.property
      let x: number, y: number
      if (oldPos[d.id]) {
        [x, y] = oldPos[d.id]
      } else {
        const radius = d.type === 'molecule' ? 0 : Math.min(W, H) * (0.22 + 0.5 * Math.random())
        const ang = (i / n) * Math.PI * 2 + Math.random()
        x = W / 2 + Math.cos(ang) * radius
        y = H / 2 + Math.sin(ang) * radius
      }
      return Object.assign({}, d, { style: st, x, y, vx: 0, vy: 0, fixed: false, degree: 0 })
    })
    this.byId = {}
    this.nodes.forEach((nd) => { this.byId[nd.id] = nd })

    this.edges = rawEdges
      .filter((e) => this.byId[e.source] && this.byId[e.target])
      .map((e) => Object.assign({}, e, { s: this.byId[e.source], t: this.byId[e.target] }))
    this.edges.forEach((e) => { e.s.degree++; e.t.degree++ })

    this.iteration = 0
    this._render()
    // 不自动 fit：保持 1:1 缩放与原点平移，避免节点被压得过小
    this.scale = 1.0
    this.tx = 0
    this.ty = 0
    this._syncPositions()
    this.run(false)
  }

  /* ---------- 布局 ---------- */
  get area() { return (this.W || 900) * (this.H || 600) }

  step(temp: number) {
    const nodes = this.nodes
    const N = nodes.length
    if (!N) return
    const k = Math.sqrt(this.area / N) * 0.75
    const k2 = k * k

    // 斥力（O(n^2)，节点数在千级以内可接受）
    for (let i = 0; i < N; i++) {
      const a = nodes[i]
      for (let j = i + 1; j < N; j++) {
        const b = nodes[j]
        let dx = b.x - a.x, dy = b.y - a.y
        let d2 = dx * dx + dy * dy
        if (d2 < 0.01) { dx = Math.random() - 0.5; dy = Math.random() - 0.5; d2 = 0.01 }
        const d = Math.sqrt(d2)
        const minD = a.style.r + b.style.r + 14
        let f = k2 / d
        if (d < minD) f += (minD - d) * 2.2 // 硬性防重叠
        a.vx -= (dx / d) * f; a.vy -= (dy / d) * f
        b.vx += (dx / d) * f; b.vy += (dy / d) * f
      }
    }
    // 引力
    for (const e of this.edges) {
      const dx = e.s.x - e.t.x, dy = e.s.y - e.t.y
      const d = Math.max(0.01, Math.hypot(dx, dy))
      const f = (d * d) / k * 0.06
      const fx = (dx / d) * f, fy = (dy / d) * f
      e.s.vx -= fx; e.s.vy -= fy
      e.t.vx += fx; e.t.vy += fy
    }
    // 向心力 + 位移限制
    const cx = this.W / 2, cy = this.H / 2
    for (const a of nodes) {
      if (a.fixed) { a.vx = a.vy = 0; continue }
      a.vx += (cx - a.x) * 0.012
      a.vy += (cy - a.y) * 0.012
      const disp = Math.hypot(a.vx, a.vy)
      if (disp > 0.005) {
        const limited = Math.min(disp, temp) / disp
        a.x += a.vx * limited
        a.y += a.vy * limited
      }
      a.vx *= 0.72; a.vy *= 0.72
    }
  }

  run(prewarm: boolean) {
    this.stopped = false
    if (prewarm) {
      for (let i = 0; i < 70; i++) this.step(18)
      this._syncPositions()
    }
    if (this.running) return
    this.running = true
    const loop = () => {
      if (this.stopped) { this.running = false; return }
      const progress = this.iteration / this.maxIter
      const temp = Math.max(1.2, 16 * (1 - progress))
      this.step(temp)
      this.iteration++
      this._syncPositions()
      if (this.iteration < this.maxIter) {
        requestAnimationFrame(loop)
      } else {
        this.running = false
      }
    }
    requestAnimationFrame(loop)
  }
  stop() { this.stopped = true }

  reLayout() {
    for (const nd of this.nodes) nd.fixed = false
    this.nodes.forEach((nd, i) => {
      const ang = (i / this.nodes.length) * Math.PI * 2
      const rr = Math.min(this.W, this.H) * (0.2 + 0.4 * Math.random())
      nd.x = this.W / 2 + Math.cos(ang) * rr
      nd.y = this.H / 2 + Math.sin(ang) * rr
      nd.vx = nd.vy = 0
    })
    this.iteration = 0
    this.run(true)
  }

  /* ---------- 渲染 ---------- */
  _render() {
    clearSvg(this.gEdge); clearSvg(this.gEdgeLabel); clearSvg(this.gNode)
    this.elMap = {}

    for (const e of this.edges) {
      const line = sv('line', { class: 'edge', 'stroke-width': e.s.type === 'molecule' && e.t.type === 'molecule' ? 2 : 1.1 })
      this.gEdge.appendChild(line)
      e.el = line as SVGLineElement
      if (e.label) {
        // 边标签：白底圆角衬底 + 12px 字号，包一层 <g> 统一平移
        const labelText = e.label || ''
        const labelW = labelText.length * 12 + 12
        const bg = sv('rect', {
          x: -labelW / 2, y: -9, width: labelW, height: 18,
          fill: 'white', rx: 3, opacity: 0.85,
        } as any)
        const t = sv('text', {
          class: 'edge-label', 'text-anchor': 'middle',
          'font-size': '12', fill: '#475569', 'font-weight': '500',
        } as any)
        t.textContent = labelText
        const wrap = sv('g', {})
        wrap.appendChild(bg)
        wrap.appendChild(t)
        this.gEdgeLabel.appendChild(wrap)
        e.labelEl = wrap as any
      }
    }

    for (const nd of this.nodes) {
      const g = sv('g', { class: 'gnode', style: 'cursor:pointer' }) as SVGGElement
      const st = nd.style
      let shape: SVGElement
      if (st.image && (nd as any).image) {
        // molecule 节点：渲染二维结构图（SVG image），外框描边代替填充
        const w = st.r * 2.2, h = st.r * 1.6
        const img = sv('image', {
          href: (nd as any).image, x: -w / 2, y: -h / 2, width: w, height: h,
          preserveAspectRatio: 'xMidYMid meet',
        } as any)
        g.appendChild(img)
        shape = sv('rect', {
          x: -w / 2, y: -h / 2, width: w, height: h, rx: 8,
          fill: '#ffffff', stroke: st.stroke, 'stroke-width': '1.5',
        } as any)
        g.appendChild(shape)
      } else {
        if (st.square) shape = sv('rect', { x: -st.r, y: -st.r, width: st.r * 2, height: st.r * 2, rx: 4 })
        else if (st.diamond) shape = sv('polygon', { points: `0,${-st.r} ${st.r},0 0,${st.r} ${-st.r},0` })
        else shape = sv('circle', { r: st.r })
        shape.setAttribute('fill', st.fill)
        shape.setAttribute('stroke', st.stroke)
        shape.setAttribute('stroke-width', '1.5')
        g.appendChild(shape)
      }

      // 图片节点不再贴文字（结构图即标识）
      let tx: SVGElement | null = null
      if (!(st.image && (nd as any).image)) {
        const label = nd.label || ''
        const short = label.length > 14 ? label.slice(0, 14) + '…' : label
        tx = sv('text', {
          class: 'node-label',
          'text-anchor': st.inside ? 'middle' : 'start',
          fill: st.inside ? '#ffffff' : '#334155',
          x: st.inside ? 0 : st.r + 6,
          y: 4,
          'font-weight': st.inside ? 600 : 400,
        })
        tx.textContent = short
        g.appendChild(tx)
      }

      this.gNode.appendChild(g)
      this.elMap[nd.id] = { g, shape, label: tx }
      nd.el = g

      g.addEventListener('mousedown', (ev) => this._startDrag(ev, nd))
      g.addEventListener('mouseenter', (ev) => {
        shape.setAttribute('stroke-width', '3.5')
        if (this.opts.onHover) this.opts.onHover(nd, ev)
      })
      g.addEventListener('mouseleave', () => {
        shape.setAttribute('stroke-width', '1.5')
        if (this.opts.onHover) this.opts.onHover(null)
      })
    }
    this._applyHighlight()
  }

  _syncPositions() {
    this._updateTransform()
    for (const e of this.edges) {
      e.el!.setAttribute('x1', String(e.s.x)); e.el!.setAttribute('y1', String(e.s.y))
      e.el!.setAttribute('x2', String(e.t.x)); e.el!.setAttribute('y2', String(e.t.y))
      if (e.labelEl) {
        // labelEl 现在是 <g> 包裹（白底 + 文本），用 transform 平移
        e.labelEl.setAttribute('transform',
          `translate(${(e.s.x + e.t.x) / 2},${(e.s.y + e.t.y) / 2 - 4})`)
      }
    }
    for (const nd of this.nodes) {
      if (nd.el) nd.el.setAttribute('transform', `translate(${nd.x},${nd.y})`)
    }
  }

  _updateTransform() {
    this.viewport.setAttribute('transform', `translate(${this.tx},${this.ty}) scale(${this.scale})`)
  }

  /* ---------- 视图控制 ---------- */
  _fit(animate = true) {
    void animate
    if (!this.nodes.length) return
    const pad = 60
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity
    for (const n of this.nodes) {
      // image 节点（分子结构图）按实际宽高留 padding，避免缩略图被裁切
      const w = n.style.image ? n.style.r * 1.15 : n.style.r
      const h = n.style.image ? n.style.r * 0.85 : n.style.r
      minX = Math.min(minX, n.x - w); maxX = Math.max(maxX, n.x + w)
      minY = Math.min(minY, n.y - h); maxY = Math.max(maxY, n.y + h)
      if (!n.style.inside) { // 文字宽度粗估
        maxX = Math.max(maxX, n.x + n.style.r + 8 + (n.label.length * 6))
      }
    }
    const W = this.W, H = this.H
    const s = Math.min((W - pad) / Math.max(1, maxX - minX), (H - pad) / Math.max(1, maxY - minY), 2)
    this.scale = Math.max(0.8, Math.min(2.5, s))
    this.tx = W / 2 - ((minX + maxX) / 2) * this.scale
    this.ty = H / 2 - ((minY + maxY) / 2) * this.scale
    this._syncPositions()
  }
  fit() { this._fit(true) }
  zoomBy(f: number) {
    const cx = this.W / 2, cy = this.H / 2
    const wx = (cx - this.tx) / this.scale, wy = (cy - this.ty) / this.scale
    this.scale = Math.min(4, Math.max(0.12, this.scale * f))
    this.tx = cx - wx * this.scale; this.ty = cy - wy * this.scale
    this._syncPositions()
  }

  focusNode(id: string) {
    const n = this.byId[id]
    if (!n) return
    this.scale = 1.25
    this.tx = this.W / 2 - n.x * this.scale
    this.ty = this.H / 2 - n.y * this.scale
    this._syncPositions()
    this.highlight([id])
  }

  highlight(ids: string[]) {
    this._hl = new Set(ids || [])
    this._applyHighlight()
  }
  _applyHighlight() {
    if (!this.elMap) return
    const hl = this._hl
    for (const n of this.nodes) {
      const m = this.elMap[n.id]
      if (!m) continue
      const dim = hl && hl.size && !hl.has(n.id)
      m.g.setAttribute('opacity', dim ? '0.18' : '1')
    }
    for (const e of this.edges) {
      const dim = hl && hl.size && !(hl.has(e.s.id) && hl.has(e.t.id))
      e.el!.setAttribute('opacity', dim ? '0.12' : '1')
    }
  }

  /* ---------- 交互 ---------- */
  _toWorld(ev: MouseEvent) {
    const rect = this.svg.getBoundingClientRect()
    const x = ev.clientX - rect.left, y = ev.clientY - rect.top
    return { x: (x - this.tx) / this.scale, y: (y - this.ty) / this.scale, rx: x, ry: y }
  }

  _startDrag(ev: MouseEvent, nd: GraphNode) {
    ev.stopPropagation()
    ev.preventDefault()
    const p = this._toWorld(ev)
    this.dragging = { nd, dx: nd.x - p.x, dy: nd.y - p.y, moved: false }
    nd.fixed = true
    this.svg.classList.add('panning')
  }

  _bindEvents() {
    const svg = this.svg
    let pan: any = null

    svg.addEventListener('mousemove', (ev) => {
      if (this.dragging) {
        const p = this._toWorld(ev)
        const d = this.dragging
        d.nd.x = p.x + d.dx; d.nd.y = p.y + d.dy
        d.moved = true
        this.iteration = Math.min(this.iteration, this.maxIter - 90)
        this._syncPositions()
        if (!this.running) this.run(false)
      } else if (pan) {
        const rect = svg.getBoundingClientRect()
        this.tx = pan.tx0 + (ev.clientX - rect.left - pan.x0)
        this.ty = pan.ty0 + (ev.clientY - rect.top - pan.y0)
        this._syncPositions()
      }
    })

    window.addEventListener('mouseup', () => {
      if (this.dragging) {
        this.dragging.nd.fixed = false
        const nd = this.dragging.nd
        const moved = this.dragging.moved
        this.dragging = null
        svg.classList.remove('panning')
        if (!moved && this.opts.onNodeClick) this.opts.onNodeClick(nd)
      }
      if (pan) { pan = null; svg.classList.remove('panning') }
    })

    svg.addEventListener('mousedown', (ev) => {
      if (this.dragging) return
      const rect = svg.getBoundingClientRect()
      pan = { x0: ev.clientX - rect.left, y0: ev.clientY - rect.top, tx0: this.tx, ty0: this.ty }
      svg.classList.add('panning')
    })

    svg.addEventListener('wheel', (ev) => {
      ev.preventDefault()
      const rect = svg.getBoundingClientRect()
      const mx = ev.clientX - rect.left, my = ev.clientY - rect.top
      const wx = (mx - this.tx) / this.scale, wy = (my - this.ty) / this.scale
      const f = ev.deltaY < 0 ? 1.12 : 1 / 1.12
      this.scale = Math.min(4, Math.max(0.12, this.scale * f))
      this.tx = mx - wx * this.scale; this.ty = my - wy * this.scale
      this._syncPositions()
    }, { passive: false })

    window.addEventListener('resize', () => {
      this.W = svg.clientWidth; this.H = svg.clientHeight
      this._syncPositions()
    })
  }
}
