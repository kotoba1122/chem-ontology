import { defineStore } from 'pinia'
import { listMolecules } from '@/api/molecules'

// 分子列表（侧栏）：搜索 / 过滤 / 分页状态
export const useMoleculeStore = defineStore('molecule', {
  state: () => ({
    items: [] as any[],
    total: 0,
    page: 1,
    size: 30,
    q: '',
    category: '',
    status: '',
    sort: 'updated_at',
    loading: false,
  }),
  actions: {
    async fetch() {
      this.loading = true
      try {
        const { data } = await listMolecules({
          q: this.q || undefined, category: this.category || undefined,
          status: this.status || undefined, page: this.page, size: this.size, sort: this.sort,
        })
        this.items = data.data.items
        this.total = data.data.total
      } finally {
        this.loading = false
      }
    },
  },
})
