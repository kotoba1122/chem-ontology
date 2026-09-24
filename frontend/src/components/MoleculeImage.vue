<template>
  <div class="mol-img" :style="{ width: width + 'px', height: height + 'px' }">
    <img v-if="!failed" :src="src" @error="failed = true" loading="lazy" />
    <code v-else class="fallback">{{ short }}</code>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useProjectStore } from '@/stores/project'

const ps = useProjectStore()
const props = defineProps<{
  molId: number
  smiles?: string
  width?: number
  height?: number
}>()
const failed = ref(false)

// 关键：必须带 project 参数，否则 Flask 回落到 default 项目，跨项目分子返回 404
const src = computed(() =>
  `/api/molecules/${props.molId}/depict.svg?project=${ps.current}`)

const short = computed(() => {
  const s = props.smiles || ''
  return s.length > 20 ? s.slice(0, 20) + '…' : s
})
watch(() => props.molId, () => { failed.value = false })
</script>

<style scoped>
.mol-img {
  display: inline-flex; align-items: center; justify-content: center;
  background: #fafafa; border-radius: 6px; overflow: hidden;
  flex-shrink: 0;
}
.mol-img img { width: 100%; height: 100%; object-fit: contain; }
.fallback { font-size: 11px; color: #94a3b8; padding: 4px; text-align: center; }
</style>
