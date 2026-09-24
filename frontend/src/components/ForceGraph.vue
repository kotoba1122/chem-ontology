<template>
  <svg ref="svgRef" class="force-graph" :style="{ width: '100%', height: (height || 520) + 'px' }" />
</template>

<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { ForceGraph } from '@/graph/force-graph'

const props = defineProps<{
  data: { nodes: any[]; edges: any[] }
  height?: number
  onNodeClick?: (n: any) => void
  onHover?: (n: any) => void
}>()

const svgRef = ref<SVGSVGElement>()
let graph: ForceGraph | null = null

onMounted(() => {
  graph = new ForceGraph(svgRef.value!, {
    onNodeClick: (n) => props.onNodeClick?.(n),
    onHover: (n) => props.onHover?.(n),
  })
  graph.load(props.data)
})

watch(() => props.data, (d) => { graph?.load(d) }, { deep: true })

onBeforeUnmount(() => { graph?.stop() })

// 暴露给父组件：重排 / 适配 / 聚焦
defineExpose({
  reLayout: () => graph?.reLayout(),
  fit: () => graph?.fit(),
  focusNode: (id: string) => graph?.focusNode(id),
  zoomBy: (f: number) => graph?.zoomBy(f),
})
</script>
