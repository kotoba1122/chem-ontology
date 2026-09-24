<template>
  <div>
    <a-space style="margin-bottom: 12px">
      <a-input-number v-model:value="yearFrom" placeholder="年份起" style="width: 100px" />
      <a-input-number v-model:value="yearTo" placeholder="年份止" style="width: 100px" />
      <a-input-number v-model:value="yieldMin" placeholder="最低产率" style="width: 100px" />
      <a-button type="primary" @click="reload">筛选</a-button>
    </a-space>

    <a-table
      :columns="columns"
      :data-source="items"
      :pagination="{ current: page, pageSize: size, total, onChange: onPageChange }"
      size="small"
      row-key="id"
    >
      <template #bodyCell="{ column, record }">
        <template v-if="column.key === 'id'">
          <router-link :to="`/p/${ps.current}/reactions/${record.id}`">
            #{{ record.id }}
          </router-link>
        </template>
        <template v-else-if="column.key === 'yield_value'">
          <span v-if="record.yield_value != null" style="color: #059669">
            {{ record.yield_value.toFixed(1) }}%
          </span>
          <span v-else style="color: #cbd5e1">-</span>
        </template>
        <template v-else-if="column.key === 'hash'">
          <code style="font-size: 11px">{{ (record.reaction_hash || '').slice(0, 16) }}…</code>
        </template>
      </template>
    </a-table>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import http from '@/api/http'
import { useProjectStore } from '@/stores/project'

const ps = useProjectStore()
const items = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const size = ref(20)
const yearFrom = ref<number>()
const yearTo = ref<number>()
const yieldMin = ref<number>()

const columns = [
  { title: 'ID', key: 'id', width: 90 },
  { title: '反应哈希', key: 'hash', width: 180 },
  { title: '产率', key: 'yield_value', width: 90 },
  { title: '年份', dataIndex: 'year', width: 80 },
  { title: '置信度', dataIndex: 'confidence', width: 90 },
]

async function reload() {
  page.value = 1
  await load()
}

async function load() {
  const { data } = await http.get('/api/reactions', {
    params: {
      project: ps.current, page: page.value, size: size.value,
      year_from: yearFrom.value, year_to: yearTo.value, yield_min: yieldMin.value,
    }
  })
  if (data.ok) {
    items.value = data.data.items
    total.value = data.data.total
  }
}

function onPageChange(p: number) {
  page.value = p
  load()
}

watch(() => ps.current, reload)
onMounted(load)
</script>
