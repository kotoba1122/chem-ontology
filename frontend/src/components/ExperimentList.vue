<template>
  <div>
    <div style="margin-bottom: 8px; display: flex; justify-content: space-between">
      <a-select v-model:value="statusFilter" allow-clear placeholder="状态筛选" style="width: 140px"
                :options="['计划', '进行中', '完成', '失败'].map((v) => ({ value: v, label: v }))" />
      <a-button type="primary" size="small" @click="emit('add')">登记实验</a-button>
    </div>
    <a-collapse v-model:activeKey="openKeys">
      <a-collapse-panel v-for="e in filtered" :key="e.id">
        <template #header>
          <a-space>
            <a-tag :color="statusColor(e.status)">{{ e.status }}</a-tag>
            <b>{{ e.title }}</b>
            <span style="color: #94a3b8">{{ e.exp_code }} · {{ e.operator || '未填写' }}</span>
            <span v-if="e.yield_value != null" style="color: #059669">产率 {{ e.yield_value }}%</span>
          </a-space>
        </template>
        <a-descriptions size="small" :column="2" bordered>
          <a-descriptions-item label="类型">{{ e.exp_type }}</a-descriptions-item>
          <a-descriptions-item label="实验室">{{ e.lab || '-' }}</a-descriptions-item>
          <a-descriptions-item label="目的" :span="2">{{ e.goal || '-' }}</a-descriptions-item>
          <a-descriptions-item label="步骤" :span="2">{{ e.procedure || '-' }}</a-descriptions-item>
          <a-descriptions-item label="条件" :span="2">{{ e.conditions || '-' }}</a-descriptions-item>
          <a-descriptions-item label="结果" :span="2">{{ e.result || '-' }}</a-descriptions-item>
          <a-descriptions-item label="结论" :span="2">{{ e.conclusion || '-' }}</a-descriptions-item>
        </a-descriptions>
        <div style="margin-top: 8px">
          <a-space>
            <a @click="emit('edit', e)">编辑</a>
            <a @click="emit('copy', e)">复制</a>
            <a-popconfirm title="确认删除该实验记录？" @confirm="emit('remove', e)">
              <a style="color: #ef4444">删除</a>
            </a-popconfirm>
          </a-space>
        </div>
      </a-collapse-panel>
    </a-collapse>
    <a-empty v-if="!filtered.length" description="暂无实验记录" />
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'

const props = defineProps<{ experiments: any[] }>()
const emit = defineEmits(['add', 'edit', 'copy', 'remove'])

const statusFilter = ref<string>()
const openKeys = ref<number[]>([])

const filtered = computed(() =>
  statusFilter.value ? props.experiments.filter((e) => e.status === statusFilter.value) : props.experiments)

function statusColor(s: string) {
  return { 完成: 'green', 进行中: 'blue', 失败: 'red', 计划: 'default' }[s] || 'default'
}
</script>
