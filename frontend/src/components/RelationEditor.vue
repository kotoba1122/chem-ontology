<template>
  <div>
    <div style="margin-bottom: 8px">
      <a-button type="primary" size="small" @click="open = true">新增关系</a-button>
    </div>
    <a-table :columns="columns" :data-source="relations" :pagination="false" size="small" row-key="id">
      <template #bodyCell="{ column, record }">
        <template v-if="column.key === 'rel_type'">
          <a-tag color="purple">{{ record.rel_type }}</a-tag>
        </template>
        <template v-else-if="column.key === 'other'">
          <a @click="emit('open', record.other_id)">{{ record.other_display || record.other_name || record.other_code }}</a>
        </template>
        <template v-else-if="column.key === 'props'">
          <a-tooltip v-if="Object.keys(record.props || {}).length" :title="JSON.stringify(record.props)">
            <a-tag>{{ Object.keys(record.props).length }} 项属性</a-tag>
          </a-tooltip>
          <span v-else style="color: #cbd5e1">-</span>
        </template>
        <template v-else-if="column.key === 'actions'">
          <a-popconfirm title="确认删除该关系？" @confirm="emit('remove', record)">
            <a style="color: #ef4444">删除</a>
          </a-popconfirm>
        </template>
      </template>
    </a-table>

    <a-modal v-model:open="open" title="新增分子关系" @ok="submit" :confirm-loading="saving">
      <a-form layout="vertical">
        <a-form-item label="关系类型" required>
          <a-select v-model:value="form.rel_type"
                    :options="relTypes.map((v) => ({ value: v, label: v }))" />
        </a-form-item>
        <a-form-item label="目标分子" required>
          <a-select v-model:value="form.to_id" show-search option-filter-prop="label"
                    :options="moleculeOptions" placeholder="搜索分子" />
        </a-form-item>
        <a-form-item label="说明"><a-input v-model:value="form.remark" /></a-form-item>
        <a-form-item label="关系属性（JSON，可选）">
          <a-textarea v-model:value="propsText" :rows="3" placeholder='{"转化率":"92"}' />
        </a-form-item>
      </a-form>
    </a-modal>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref, computed } from 'vue'
import { message } from 'ant-design-vue'
import { listMolecules } from '@/api/molecules'
import { displayName, secondaryCode } from '@/utils/display'

const props = defineProps<{ relations: any[]; fromId: number }>()
const emit = defineEmits(['remove', 'create', 'open'])

const columns = [
  { title: '关系', dataIndex: 'rel_type', key: 'rel_type', width: 100 },
  { title: '对方', key: 'other' },
  { title: '属性', key: 'props', width: 100 },
  { title: '说明', dataIndex: 'remark', key: 'remark' },
  { title: '操作', key: 'actions', width: 80 },
]

const relTypes = ['前体', '产物', '副产物', '类似物', '衍生物', '同系物', '催化剂', '相关']
const open = ref(false)
const saving = ref(false)
const propsText = ref('')
const form = reactive<any>({ rel_type: '相关', to_id: undefined, remark: '' })
const molecules = ref<any[]>([])

const moleculeOptions = computed(() =>
  molecules.value.filter((m) => m.id !== props.fromId)
    .map((m) => ({ value: m.id, label: displayName(m) + (secondaryCode(m) ? ` (${m.code})` : '') })))

async function loadMolecules() {
  const { data } = await listMolecules({ size: 500 })
  molecules.value = data.data.items
}

async function submit() {
  if (!form.to_id) { message.warning('请选择目标分子'); return }
  let propsObj: any = undefined
  if (propsText.value.trim()) {
    try { propsObj = JSON.parse(propsText.value) } catch { message.error('属性 JSON 格式错误'); return }
  }
  saving.value = true
  try {
    emit('create', { ...form, props: propsObj })
    open.value = false
  } finally {
    saving.value = false
  }
}

loadMolecules()
</script>
