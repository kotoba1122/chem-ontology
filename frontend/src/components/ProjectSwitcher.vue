<template>
  <a-select :value="current" style="min-width: 160px" @change="onChange">
    <a-select-option v-for="p in store.projects" :key="p.id" :value="p.id">
      {{ p.name }}（{{ p.id }}）
    </a-select-option>
  </a-select>
</template>

<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useProjectStore } from '@/stores/project'

const store = useProjectStore()
const router = useRouter()
const route = useRoute()
const current = computed(() => store.current)

onMounted(() => store.fetchProjects())

function onChange(id: string) {
  const p = store.projects.find((x: any) => x.id === id)
  store.switchTo(id, p?.name)
  // 切项目后回到该项目分子列表
  router.push(`/p/${id}/molecules`)
}
</script>
