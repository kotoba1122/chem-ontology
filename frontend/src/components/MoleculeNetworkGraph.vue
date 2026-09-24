<template>
  <div class="mol-network-wrap">
    <!-- 悬浮工具条：适配 / 放大 / 缩小 / 重置 -->
    <div class="toolbar">
      <a-tooltip title="适配全部内容"><a-button size="small" @click="fit">⤢</a-button></a-tooltip>
      <a-tooltip title="放大"><a-button size="small" @click="zoomBy(1.25)">＋</a-button></a-tooltip>
      <a-tooltip title="缩小"><a-button size="small" @click="zoomBy(0.8)">－</a-button></a-tooltip>
      <a-tooltip title="重置视图"><a-button size="small" @click="resetView">1:1</a-button></a-tooltip>
    </div>
    <svg :width="'100%'" :height="height" :viewBox="`0 0 ${W} ${H}`"
         class="mol-network" ref="svgRef"
         @wheel.prevent="onWheel" @mousedown="onPanStart" @click.self="$emit('blankClick')">
      <g class="viewport" :transform="`translate(${tx},${ty}) scale(${scale})`">
        <!-- 边 -->
        <g class="edges">
          <g v-for="(e, i) in edges" :key="`e-${i}`">
            <line :x1="e.x1" :y1="e.y1" :x2="e.x2" :y2="e.y2"
                  :stroke="e.color" stroke-width="1.5" opacity="0.45" />
            <rect :x="e.labelX - e.labelW / 2" :y="e.labelY - 9"
                  :width="e.labelW" height="18" fill="white" rx="3" opacity="0.9" />
            <text :x="e.labelX" :y="e.labelY + 4" text-anchor="middle"
                  font-size="11" fill="#475569" font-weight="500">{{ e.label }}</text>
          </g>
        </g>

        <!-- 节点（可拖拽，点击跳转） -->
        <g class="nodes">
          <g v-for="n in nodes" :key="n.id" :transform="`translate(${n.x},${n.y})`"
             class="node" :class="{ dragging: dragId === n.id }"
             @mousedown.stop="onNodeDown($event, n)"
             @click.stop="onNodeClick(n)">
            <!-- 中心分子：大卡片 -->
            <template v-if="n.type === 'center'">
              <rect x="-100" y="-75" width="200" height="150" rx="12"
                    fill="#eff6ff" stroke="#2563eb" stroke-width="2.5" />
              <image :href="`/api/molecules/${n.molId}/depict.svg?project=${ps.current}`"
                     x="-90" y="-65" width="180" height="110"
                     preserveAspectRatio="xMidYMid meet" />
              <text x="0" y="68" text-anchor="middle" font-size="14"
                    font-weight="700" fill="#1e40af">{{ n.code }}</text>
            </template>

            <!-- 反应节点：圆 -->
            <template v-else-if="n.type === 'reaction'">
              <circle r="26" fill="#dc2626" stroke="white" stroke-width="2.5" />
              <text x="0" y="-2" text-anchor="middle" font-size="11"
                    fill="white" font-weight="700">RXN</text>
              <text x="0" y="12" text-anchor="middle" font-size="11"
                    fill="white" font-weight="600">#{{ n.reactionId }}</text>
              <text x="0" y="46" text-anchor="middle" font-size="12"
                    fill="#b91c1c" font-weight="600">{{ n.yieldText }}</text>
              <text x="0" y="62" text-anchor="middle" font-size="11"
                    fill="#94a3b8">{{ n.year }}</text>
            </template>

            <!-- 其他分子：卡片 -->
            <template v-else-if="n.type === 'molecule'">
              <rect x="-70" y="-52" width="140" height="104" rx="8"
                    fill="white" :stroke="n.stroke" stroke-width="1.5" />
              <image :href="`/api/molecules/${n.molId}/depict.svg?project=${ps.current}`"
                     x="-65" y="-47" width="130" height="82"
                     preserveAspectRatio="xMidYMid meet" />
              <text x="0" y="48" text-anchor="middle" font-size="12"
                    font-weight="600" :fill="n.textColor">{{ n.code }}</text>
            </template>

            <!-- 模板 / 来源：小矩形 -->
            <template v-else>
              <rect x="-60" y="-16" width="120" height="32" rx="6"
                    :fill="n.fill" opacity="0.18" />
              <rect x="-60" y="-16" width="120" height="32" rx="6"
                    fill="none" :stroke="n.stroke" stroke-width="1.2" />
              <text x="0" y="5" text-anchor="middle" font-size="11"
                    :fill="n.textColor" font-weight="600">{{ n.shortLabel }}</text>
            </template>
          </g>
        </g>
      </g>
    </svg>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch, nextTick } from 'vue'
import { useProjectStore } from '@/stores/project'

const ps = useProjectStore()
const props = defineProps<{
  data: { nodes: any[]; edges: any[] }
  centerMolId: number
  width?: number
  height?: number
}>()
const emit = defineEmits<{ nodeClick: [node: any]; blankClick: [] }>()

const W = computed(() => props.width || 1100)
const H = computed(() => props.height || 700)
const svgRef = ref<SVGSVGElement>()

// ============ 视图变换（平移 + 缩放） ============
const scale = ref(1)
const tx = ref(0)
const ty = ref(0)
const MIN_SCALE = 0.15
const MAX_SCALE = 4

/** 以 SVG 视口坐标 (px, py) 为锚点缩放 */
function zoomAt(f: number, px: number, py: number) {
  const ns = Math.min(MAX_SCALE, Math.max(MIN_SCALE, scale.value * f))
  const k = ns / scale.value
  tx.value = px - (px - tx.value) * k
  ty.value = py - (py - ty.value) * k
  scale.value = ns
}

function zoomBy(f: number) {
  zoomAt(f, W.value / 2, H.value / 2)
}

function onWheel(e: WheelEvent) {
  const rect = svgRef.value?.getBoundingClientRect()
  const px = rect ? (e.clientX - rect.left) * (W.value / rect.width) : W.value / 2
  const py = rect ? (e.clientY - rect.top) * (H.value / rect.height) : H.value / 2
  zoomAt(e.deltaY < 0 ? 1.12 : 1 / 1.12, px, py)
}

// 背景拖拽平移
let panning = false
let panStart = { x: 0, y: 0, tx: 0, ty: 0 }
function onPanStart(e: MouseEvent) {
  // 只在空白处（svg/边/底层 g）按下才进入平移，节点点击不触发
  const tag = (e.target as Element).tagName
  if (tag === 'image' || tag === 'text' || tag === 'circle' ||
      (tag === 'rect' && (e.target as Element).closest('.nodes'))) return
  panning = true
  panStart = { x: e.clientX, y: e.clientY, tx: tx.value, ty: ty.value }
  window.addEventListener('mousemove', onPanMove)
  window.addEventListener('mouseup', onPanEnd, { once: true })
}
function onPanMove(e: MouseEvent) {
  if (!panning) return
  const rect = svgRef.value?.getBoundingClientRect()
  const kx = rect ? W.value / rect.width : 1
  const ky = rect ? H.value / rect.height : 1
  tx.value = panStart.tx + (e.clientX - panStart.x) * kx
  ty.value = panStart.ty + (e.clientY - panStart.y) * ky
}
function onPanEnd() {
  panning = false
  window.removeEventListener('mousemove', onPanMove)
}

// ============ 固定径向布局（不做物理模拟） ============
const layout = computed(() => {
  const cx = 0
  const cy = 0
  const R1 = 240   // 第一圈（反应）
  const R2 = 460   // 第二圈（其他分子/模板/来源）

  const nodesOut: any[] = []
  const edgesOut: any[] = []

  // 1. 找中心分子节点
  const centerId = `mol:${props.centerMolId}`
  const centerNode = props.data.nodes.find(n => n.id === centerId)
  if (!centerNode) return { nodes: [], edges: [] }

  nodesOut.push({
    id: centerId, type: 'center',
    molId: props.centerMolId, code: centerNode.label || centerNode.code || '',
    x: cx, y: cy,
  })

  // 2. 找与中心分子相关的反应
  const relatedReactionIds: string[] = []
  for (const e of props.data.edges) {
    if (e.source === centerId && String(e.target).startsWith('rxn:')) {
      relatedReactionIds.push(e.target)
    } else if (e.target === centerId && String(e.source).startsWith('rxn:')) {
      relatedReactionIds.push(e.source)
    }
  }

  // 3. 找每个反应关联的其他节点（非中心分子）
  const otherNodesByReaction: Record<string, any[]> = {}
  for (const rid of relatedReactionIds) {
    otherNodesByReaction[rid] = []
    for (const e of props.data.edges) {
      let otherId: string | null = null
      const edgeLabel = e.label || ''
      if (e.source === rid && e.target !== centerId) otherId = e.target
      else if (e.target === rid && e.source !== centerId) otherId = e.source
      if (otherId) {
        const node = props.data.nodes.find(n => n.id === otherId)
        if (node) otherNodesByReaction[rid].push({ node, edgeLabel })
      }
    }
  }

  // 4. 反应按角度均匀分布
  const N = relatedReactionIds.length
  const reactionPos: Record<string, { x: number; y: number; angle: number }> = {}
  relatedReactionIds.forEach((rid, i) => {
    const sectorWidth = (Math.PI * 2) / Math.max(N, 1)
    const angle = i * sectorWidth + sectorWidth / 2 - Math.PI / 2
    const x = cx + Math.cos(angle) * R1
    const y = cy + Math.sin(angle) * R1
    reactionPos[rid] = { x, y, angle }

    const rxn = props.data.nodes.find(n => n.id === rid)
    const yv = rxn?.yield_value
    nodesOut.push({
      id: rid, type: 'reaction',
      reactionId: rxn?.reaction_id || 0,
      yieldText: yv != null ? `${Number(yv).toFixed(1)}%` : '—',
      year: rxn?.year || '',
      x, y,
    })

    // 中心 → 反应 的边（端点 id，渲染时按当前位置解析）
    edgesOut.push({ from: centerId, to: rid, label: '参与', color: '#dc2626' })
  })

  // 5. 第二圈节点
  const usedPos: { x: number; y: number }[] = []
  relatedReactionIds.forEach((rid) => {
    const sector = reactionPos[rid]
    const others = otherNodesByReaction[rid]
    const K = others.length
    if (K === 0) return
    const sectorWidth = (Math.PI * 2) / Math.max(N, 1)
    const subWidth = sectorWidth / Math.max(K, 1)
    others.forEach((entry, j) => {
      const angle = sector.angle + (j - (K - 1) / 2) * subWidth
      let x = cx + Math.cos(angle) * R2
      let y = cy + Math.sin(angle) * R2
      // 简单避让：同一位置附近推一下
      for (const p of usedPos) {
        const dx = x - p.x, dy = y - p.y
        if (Math.abs(dx) < 80 && Math.abs(dy) < 60) {
          x += dx > 0 ? 20 : -20
          y += dy > 0 ? 15 : -15
        }
      }
      usedPos.push({ x, y })

      const node = entry.node
      const t = node.type
      if (t === 'molecule') {
        const strokeMap: Record<string, string> = {
          '反应物': '#2563eb', '生成物': '#16a34a',
          '催化': '#ea580c', '试剂': '#9333ea', '溶剂': '#0891b2',
        }
        const stroke = strokeMap[entry.edgeLabel] || '#94a3b8'
        nodesOut.push({
          id: node.id, type: 'molecule',
          molId: node.mol_id || 0,
          code: node.label || node.code || '',
          stroke, textColor: stroke,
          x, y,
        })
      } else if (t === 'template') {
        nodesOut.push({
          id: node.id, type: 'template',
          shortLabel: `模板 ${(node.label || '').slice(-8)}`,
          fill: '#7c3aed', stroke: '#6d28d9', textColor: '#4c1d95',
          x, y,
        })
      } else if (t === 'source') {
        nodesOut.push({
          id: node.id, type: 'source',
          shortLabel: (node.label || '').slice(0, 18),
          fill: '#0d9488', stroke: '#0f766e', textColor: '#134e4a',
          x, y,
        })
      }

      // 反应 → 其他节点 的边
      edgesOut.push({ from: rid, to: node.id, label: entry.edgeLabel, color: '#cbd5e1' })
    })
  })

  return { nodes: nodesOut, edges: edgesOut }
})

// ============ 节点位置（可拖拽的动态状态） ============
// positions 是唯一位置来源；layout 只提供初始坐标
const positions = ref<Record<string, { x: number; y: number }>>({})

watch(() => layout.value, (l) => {
  const next: Record<string, { x: number; y: number }> = {}
  for (const n of l.nodes) next[n.id] = { x: n.x, y: n.y }
  positions.value = next
}, { immediate: true })

const nodes = computed(() =>
  layout.value.nodes.map(n => ({ ...n, ...(positions.value[n.id] || { x: n.x, y: n.y }) }))
)

const nodePos = computed(() => {
  const m: Record<string, { x: number; y: number }> = {}
  for (const n of nodes.value) m[n.id] = { x: n.x, y: n.y }
  return m
})

// 边按节点当前位置实时解析，拖拽时边自动跟随
const edges = computed(() =>
  layout.value.edges.map(e => {
    const a = nodePos.value[e.from]
    const b = nodePos.value[e.to]
    if (!a || !b) return null
    return {
      x1: a.x, y1: a.y, x2: b.x, y2: b.y,
      label: e.label,
      labelW: 20 + (e.label?.length || 0) * 11,
      labelX: (a.x + b.x) / 2, labelY: (a.y + b.y) / 2,
      color: e.color,
    }
  }).filter(Boolean) as any[]
)

// ============ 节点拖拽（与点击区分：移动超过 4px 视为拖拽） ============
const dragId = ref<string | null>(null)
let dragMoved = false
let dragStart = { px: 0, py: 0, nx: 0, ny: 0 }

/** 屏幕坐标 → SVG 世界坐标（考虑缩放和平移） */
function toWorld(e: MouseEvent) {
  const rect = svgRef.value?.getBoundingClientRect()
  const kx = rect ? W.value / rect.width : 1
  const ky = rect ? H.value / rect.height : 1
  return {
    x: ((e.clientX - (rect?.left || 0)) * kx - tx.value) / scale.value,
    y: ((e.clientY - (rect?.top || 0)) * ky - ty.value) / scale.value,
  }
}

function onNodeDown(e: MouseEvent, n: any) {
  dragId.value = n.id
  dragMoved = false
  const w = toWorld(e)
  dragStart = { px: w.x, py: w.y, nx: n.x, ny: n.y }
  window.addEventListener('mousemove', onNodeMove)
  window.addEventListener('mouseup', onNodeUp, { once: true })
}

function onNodeMove(e: MouseEvent) {
  if (!dragId.value) return
  const w = toWorld(e)
  const dx = w.x - dragStart.px
  const dy = w.y - dragStart.py
  if (!dragMoved && Math.abs(dx * scale.value) + Math.abs(dy * scale.value) < 4) return
  dragMoved = true
  positions.value[dragId.value] = { x: dragStart.nx + dx, y: dragStart.ny + dy }
}

function onNodeUp() {
  window.removeEventListener('mousemove', onNodeMove)
  // dragMoved 留给 click 事件判断，click 之后在下一个 tick 复位
  setTimeout(() => { dragId.value = null; dragMoved = false }, 0)
}

function onNodeClick(n: any) {
  if (dragMoved) return  // 拖拽结束的 click 不跳转
  emit('nodeClick', n)
}

/** 复位所有节点到径向布局初始位置 */
function resetPositions() {
  const next: Record<string, { x: number; y: number }> = {}
  for (const n of layout.value.nodes) next[n.id] = { x: n.x, y: n.y }
  positions.value = next
}

// ============ 自动适配：按内容包围盒缩放平移，保证全部可见 ============
function fit() {
  if (!nodes.value.length) return
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity
  for (const n of nodes.value) {
    // 不同节点类型的实际半宽半高
    const hw = n.type === 'center' ? 100 : n.type === 'molecule' ? 70 : n.type === 'reaction' ? 30 : 60
    const hh = n.type === 'center' ? 75 : n.type === 'molecule' ? 52 : n.type === 'reaction' ? 66 : 16
    minX = Math.min(minX, n.x - hw); maxX = Math.max(maxX, n.x + hw)
    minY = Math.min(minY, n.y - hh); maxY = Math.max(maxY, n.y + hh)
  }
  const pad = 30
  const bw = maxX - minX + pad * 2
  const bh = maxY - minY + pad * 2
  const s = Math.min(W.value / bw, H.value / bh, 1.6)
  scale.value = Math.max(MIN_SCALE, s)
  // 内容中心对齐视口中心
  tx.value = W.value / 2 - ((minX + maxX) / 2) * scale.value
  ty.value = H.value / 2 - ((minY + maxY) / 2) * scale.value
}

function resetView() {
  resetPositions()
  nextTick(fit)
}

// 数据或画布尺寸变化后自动适配（不监听 nodes，避免拖拽时触发 refit）
watch([() => layout.value, W, H], () => nextTick(fit), { immediate: true })
</script>

<style scoped>
.mol-network-wrap {
  position: relative;
}
.toolbar {
  position: absolute; right: 10px; top: 10px; z-index: 5;
  display: flex; gap: 4px;
  background: rgba(255, 255, 255, 0.9);
  border: 1px solid #e2e8f0; border-radius: 8px; padding: 4px;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.08);
}
.mol-network {
  display: block;
  background: #fafafa;
  border-radius: 8px;
  user-select: none;
  cursor: grab;
}
.mol-network:active { cursor: grabbing; }
.node { cursor: grab; }
.node:hover { filter: brightness(1.05) drop-shadow(0 0 4px rgba(37, 99, 235, 0.4)); }
.node.dragging {
  cursor: grabbing;
  filter: drop-shadow(0 3px 8px rgba(37, 99, 235, 0.55));
}
</style>
