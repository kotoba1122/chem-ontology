<template>
  <div class="search-view">
    <a-card :bordered="false" class="panel">
      <div class="filter-bar">
        <a-input-search v-model:value="q" placeholder="名称 / 别名 / 分子式 / SMILES / CAS / 编号"
                        style="width: 300px" @search="applyFilters" allow-clear />
        <a-select v-model:value="category" placeholder="分类" allow-clear style="width: 150px"
                  :options="categories.map(c => ({ value: c, label: c }))"
                  @change="applyFilters" />
        <a-select v-model:value="propKey" placeholder="数值属性" allow-clear style="width: 160px"
                  :options="propKeyOptions" @change="applyFilters" />
        <a-input-number v-model:value="propMin" placeholder="≥" :min="-1e9" style="width: 100px"
                        :disabled="!propKey" @press-enter="applyFilters" />
        <span class="range-sep">~</span>
        <a-input-number v-model:value="propMax" placeholder="≤" :min="-1e9" style="width: 100px"
                        :disabled="!propKey" @press-enter="applyFilters" />
        <a-select v-model:value="sort" style="width: 140px" @change="applyFilters"
                  :options="sortOptions" />
        <a-button @click="resetFilters">重置</a-button>
      </div>

      <a-table :data-source="items" :columns="columns" :loading="loading" row-key="id"
               :pagination="pagination" size="middle" @change="onTableChange">
        <template #bodyCell="{ column, record }">
          <template v-if="column.key === 'name'">
            <a class="mol-link" @click="openMol(record)">{{ record.display_name || record.name || record.code }}</a>
            <div class="alias" v-if="aliasText(record)">{{ aliasText(record) }}</div>
          </template>
          <template v-else-if="column.key === 'formula'">
            <ChemFormula v-if="record.formula" :src="record.formula" />
          </template>
          <template v-else-if="column.key === 'mol_weight'">
            {{ record.mol_weight != null ? Number(record.mol_weight).toFixed(2) : '—' }}
          </template>
          <template v-else-if="column.key === 'category'">
            <a-tag v-if="record.category" color="blue">{{ record.category }}</a-tag>
            <span v-else>—</span>
          </template>
        </template>
        <template #emptyText>
          <a-empty description="没有匹配的分子，试试放宽筛选条件" />
        </template>
      </a-table>
    </a-card>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { searchChemicals } from '@/api/importer'
import ChemFormula from '@/components/ChemFormula.vue'

const route = useRoute()
const router = useRouter()
const pid = route.params.projectId as string

const q = ref((route.query.q as string) || '')
const category = ref<string>()
const propKey = ref<string>()
const propMin = ref<number>()
const propMax = ref<number>()
const sort = ref('relevance')
const categories = ref<string[]>([])
const items = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)

const sortOptions = [
  { value: 'relevance', label: '按相关度' },
  { value: 'mol_weight_asc', label: '分子量 ↑' },
  { value: 'mol_weight_desc', label: '分子量 ↓' },
  { value: 'newest', label: '最新导入' },
]
const propKeyOptions = [
  { value: 'mol_weight', label: '分子量' },
  { value: 'melting_point', label: '熔点' },
  { value: 'boiling_point', label: '沸点' },
  { value: 'density', label: '密度' },
]

const columns = [
  { key: 'name', title: '名称', dataIndex: 'display_name' },
  { key: 'formula', title: '分子式', dataIndex: 'formula', width: 160 },
  { key: 'mol_weight', title: '分子量', dataIndex: 'mol_weight', width: 110 },
  { key: 'category', title: '分类', dataIndex: 'category', width: 120 },
  { key: 'cas', title: 'CAS', dataIndex: 'cas', width: 120 },
]

const pagination = computed(() => ({
  current: page.value, pageSize: pageSize.value, total: total.value,
  showSizeChanger: true, showTotal: (t: number) => `共 ${t} 条`,
}))

function aliasText(r: any) {
  const a = Array.isArray(r.aliases) ? r.aliases : []
  return a.length ? a.slice(0, 3).join(' / ') : ''
}

async function fetchData() {
  loading.value = true
  try {
    const params: any = { q: q.value, page: page.value, page_size: pageSize.value }
    if (category.value) params.category = category.value
    if (propKey.value && (propMin.value != null || propMax.value != null)) {
      params.prop_key = propKey.value
      if (propMin.value != null) params.prop_min = propMin.value
      if (propMax.value != null) params.prop_max = propMax.value
    }
    if (sort.value && sort.value !== 'relevance') params.sort = sort.value
    const { data } = await searchChemicals(params)
    items.value = data.data?.items || []
    total.value = data.data?.total || 0
    categories.value = data.data?.categories || categories.value
  } finally {
    loading.value = false
  }
}

function applyFilters() { page.value = 1; fetchData() }
function resetFilters() {
  q.value = ''; category.value = undefined; propKey.value = undefined
  propMin.value = undefined; propMax.value = undefined; sort.value = 'relevance'
  applyFilters()
}
function onTableChange(pag: any) { page.value = pag.current; pageSize.value = pag.pageSize; fetchData() }
function openMol(m: any) { router.push(`/p/${pid}/molecules/${m.id}`) }

onMounted(fetchData)
</script>

<style scoped>
.search-view { padding: 16px; }
.filter-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; }
.range-sep { color: #94a3b8; }
.mol-link { font-weight: 500; }
.alias { font-size: 12px; color: #94a3b8; margin-top: 2px; }
</style>
