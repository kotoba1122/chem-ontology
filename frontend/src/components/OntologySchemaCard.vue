<template>
  <a-card :title="title" size="small">
    <a-table :columns="columns" :data-source="items" :pagination="false" size="small" row-key="id" />
  </a-card>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ title: string; items: any[]; kind: string }>()

// 四类定义共用卡片，列随类型变化
const columns = computed(() => {
  if (props.kind === 'object') {
    return [
      { title: 'ID', dataIndex: 'id' }, { title: '名称', dataIndex: 'label' },
      { title: '根对象', dataIndex: 'root', customRender: ({ text }: any) => (text ? '是' : '否') },
      { title: '父类型', dataIndex: 'parent' }, { title: '说明', dataIndex: 'description' },
    ]
  }
  if (props.kind === 'link') {
    return [
      { title: 'ID', dataIndex: 'id' }, { title: '名称', dataIndex: 'label' },
      { title: 'From', dataIndex: 'from' }, { title: 'To', dataIndex: 'to' },
    ]
  }
  if (props.kind === 'action') {
    return [
      { title: 'ID', dataIndex: 'id' }, { title: '名称', dataIndex: 'label' },
      { title: '目标', dataIndex: 'target' }, { title: '说明', dataIndex: 'description' },
    ]
  }
  return [
    { title: 'ID', dataIndex: 'id' }, { title: '名称', dataIndex: 'label' },
    { title: '需要 RDKit', dataIndex: 'needs_rdkit', customRender: ({ text }: any) => (text ? '是' : '否') },
    { title: '说明', dataIndex: 'description' },
  ]
})
</script>
