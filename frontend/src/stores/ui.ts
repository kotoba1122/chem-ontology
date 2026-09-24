import { defineStore } from 'pinia'

// UI 全局状态：Agent 抽屉开关、图谱选中节点等
export const useUiStore = defineStore('ui', {
  state: () => ({
    agentOpen: false,
  }),
})
