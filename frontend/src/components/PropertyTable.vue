<template>
  <div>
    <div style="margin-bottom: 8px">
      <a-space>
        <a-button type="primary" size="small" @click="emit('add')">新增属性</a-button>
        <a-button size="small" @click="emit('bulk')">批量粘贴</a-button>
        <a-button size="small" @click="emit('fromDict')">从字典添加</a-button>
      </a-space>
    </div>
    <div v-for="group in grouped" :key="group.name">
      <a-typography-title :level="5">{{ group.name }}</a-typography-title>
      <a-table :columns="columns" :data-source="group.items" :pagination="false" size="small" row-key="id">
        <template #bodyCell="{ column, record }">
          <template v-if="column.key === 'value'">
            <span>{{ record.prop_value }}</span>
            <span v-if="record.unit" style="color: #94a3b8; margin-left: 4px">{{ record.unit }}</span>
          </template>
          <template v-else-if="column.key === 'actions'">
            <a-space>
              <a @click="emit('edit', record)">编辑</a>
              <a @click="emit('history', record)">历史</a>
              <a-popconfirm title="确认删除该属性？旧值会留档" @confirm="emit('remove', record)">
                <a style="color: #ef4444">删除</a>
              </a-popconfirm>
            </a-space>
          </template>
        </template>
      </a-table>
    </div>
    <a-empty v-if="!grouped.length" description="暂无属性" />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ properties: any[] }>()
const emit = defineEmits(['add', 'bulk', 'fromDict', 'edit', 'history', 'remove'])

const columns = [
  { title: '属性名', dataIndex: 'prop_key', key: 'key' },
  { title: '值', dataIndex: 'prop_value', key: 'value' },
  { title: '类型', dataIndex: 'data_type', key: 'type', width: 90 },
  { title: '来源', dataIndex: 'source', key: 'source', width: 110 },
  { title: '备注', dataIndex: 'remark', key: 'remark' },
  { title: '操作', key: 'actions', width: 170 },
]

// 按 group_name 分组展示
const grouped = computed(() => {
  const map = new Map<string, any[]>()
  for (const p of props.properties) {
    const g = p.group_name || '通用属性'
    if (!map.has(g)) map.set(g, [])
    map.get(g)!.push(p)
  }
  return [...map.entries()].map(([name, items]) => ({ name, items }))
})
</script>
