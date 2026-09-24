<template>
  <a-row :gutter="[16, 16]">
    <!-- 左：对象类型层级树 -->
    <a-col :xs="24" :lg="8">
      <a-card title="对象类型层级" size="small">
        <a-tree :tree-data="treeData" :selected-keys="selectedKeys" default-expand-all
                @select="onSelect" />
      </a-card>
      <a-card title="属性类型字典（property_types）" size="small" style="margin-top: 16px">
        <a-table :columns="propCols" :data-source="descriptor?.property_types || []"
                 :pagination="{ pageSize: 8, size: 'small' }" size="small" row-key="prop_key" />
      </a-card>
    </a-col>

    <!-- 右：选中类型详情 + 关联链接类型 -->
    <a-col :xs="24" :lg="16">
      <a-card v-if="current" :title="`${current.label}（${current.id}）`" size="small">
        <a-descriptions bordered size="small" :column="2">
          <a-descriptions-item label="ID">{{ current.id }}</a-descriptions-item>
          <a-descriptions-item label="名称">{{ current.label }}</a-descriptions-item>
          <a-descriptions-item label="根对象">{{ current.root ? '是' : '否' }}</a-descriptions-item>
          <a-descriptions-item label="父类型">{{ current.parent || '-' }}</a-descriptions-item>
          <a-descriptions-item label="数据表">{{ current.table || '-' }}</a-descriptions-item>
          <a-descriptions-item label="说明" :span="2">{{ current.description || '-' }}</a-descriptions-item>
        </a-descriptions>
        <a-divider orientation="left" plain>关联链接类型</a-divider>
        <a-table :columns="linkCols" :data-source="relatedLinks" :pagination="false"
                 size="small" row-key="id">
          <template #bodyCell="{ column, record }">
            <template v-if="column.key === 'dir'">
              <a-tag v-if="record.from === current.id" color="blue"> outgoing → {{ record.to }}</a-tag>
              <a-tag v-else color="green">incoming ← {{ record.from }}</a-tag>
            </template>
          </template>
        </a-table>
      </a-card>
      <a-empty v-else description="点击左侧树节点查看类型详情" style="margin-top: 60px" />

      <a-card title="Action Types（动作类型）" size="small" style="margin-top: 16px">
        <a-table :columns="actionCols" :data-source="descriptor?.action_types || []"
                 :pagination="false" size="small" row-key="id"
                 :expandable="{ expandedRowRender }" />
      </a-card>
      <a-card title="Functions（函数）" size="small" style="margin-top: 16px">
        <a-table :columns="funcCols" :data-source="descriptor?.functions || []"
                 :pagination="false" size="small" row-key="id" />
      </a-card>
    </a-col>
  </a-row>
</template>

<script setup lang="ts">
import { onMounted, computed, h, ref, watch } from 'vue'
import { useOntologyStore } from '@/stores/ontology'
import { useProjectStore } from '@/stores/project'

const store = useOntologyStore()
const ps = useProjectStore()
const descriptor = computed(() => store.descriptor)

const selectedKeys = ref<string[]>([])
const currentId = ref('')
const current = computed(() =>
  (descriptor.value?.object_types || []).find((o: any) => o.id === currentId.value))

// 按 parent 字段构建层级树（无 parent 的为顶层）
const treeData = computed(() => {
  const items: any[] = descriptor.value?.object_types || []
  const byParent: Record<string, any[]> = {}
  for (const o of items) {
    const p = o.parent || '__root__'
    ;(byParent[p] = byParent[p] || []).push(o)
  }
  const build = (parent: string): any[] =>
    (byParent[parent] || []).map((o) => ({
      key: o.id,
      title: `${o.label}（${o.id}）${o.root ? ' · 根' : ''}`,
      children: build(o.id),
    }))
  return build('__root__')
})

function onSelect(keys: any[]) {
  selectedKeys.value = keys
  currentId.value = keys[0] || ''
}

// 与当前类型相关的链接（作为 from 或 to）
const relatedLinks = computed(() =>
  (descriptor.value?.link_types || []).filter(
    (l: any) => l.from === currentId.value || l.to === currentId.value))

const linkCols = [
  { title: 'ID', dataIndex: 'id' },
  { title: '名称', dataIndex: 'label' },
  { title: '方向', key: 'dir' },
]
const actionCols = [
  { title: 'ID', dataIndex: 'id' }, { title: '名称', dataIndex: 'label' },
  { title: '目标', dataIndex: 'target' }, { title: '说明', dataIndex: 'description' },
]
const propCols = [
  { title: '属性名', dataIndex: 'prop_key' }, { title: '分组', dataIndex: 'group_name' },
  { title: '类型', dataIndex: 'data_type' }, { title: '单位', dataIndex: 'unit' },
  { title: '内置', dataIndex: 'built_in', customRender: ({ text }: any) => (text ? '是' : '否') },
]
const funcCols = [
  { title: 'ID', dataIndex: 'id' }, { title: '名称', dataIndex: 'label' },
  { title: '需要 RDKit', dataIndex: 'needs_rdkit', customRender: ({ text }: any) => (text ? '是' : '否') },
  { title: '说明', dataIndex: 'description' },
]

// 动作行展开显示参数表
function expandedRowRender({ record }: any) {
  return h('pre', { style: 'margin:0;font-size:12px' },
    JSON.stringify(record.params || [], null, 2))
}

watch(() => ps.current, () => store.fetch(true))
onMounted(() => store.fetch(true))
</script>
