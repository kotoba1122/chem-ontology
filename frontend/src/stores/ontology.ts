import { defineStore } from 'pinia'
import { getOntology } from '@/api/ontology'

// 本体 descriptor 缓存
export const useOntologyStore = defineStore('ontology', {
  state: () => ({ descriptor: null as any }),
  actions: {
    async fetch(force = false) {
      if (this.descriptor && !force) return
      const { data } = await getOntology()
      this.descriptor = data.data
    },
  },
})
