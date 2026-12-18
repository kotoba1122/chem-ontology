<template>
  <a-tabs v-model:activeKey="tab" tab-position="left">
    <a-tab-pane v-for="res in resources" :key="res.key" :tab="res.label">
      <div style="margin-bottom: 8px">
        <a-button type="primary" size="small" @click="openEdit()">新建{{ res.label }}</a-button>
      </div>
      <a-list :data-source="rows[res.key] || []" size="small" bordered>
        <template #renderItem="{ item }">
          <a-list-item>
            <a-list-item-meta>
              <template #title>
                <code>{{ item.id }}</code>
                <span style="margin-left: 8px">{{ item.label }}</span>
                <a-tag v-if="res.key === 'link-types'" style="margin-left: 8px" :bordered="false">
                  {{ item.from_type }} → {{ item.to_type }}
                </a-tag>
                <a-tag v-if="res.key === 'object-types' && item.is_root" color="gold"
                       style="margin-left: 8px" :bordered="false">根对象</a-tag>
                <a-tag v-if="res.key === 'action-types'" style="margin-left: 8px" :bordered="false">
                  {{ item.target_type }}
                </a-tag>
                <a-tag v-if="res.key === 'action-types' || res.key === 'functions'"
                       style="margin-left: 8px" :bordered="false" color="purple">
                  {{ item.handler?.type || 'builtin' }}
                </a-tag>
              </template>
              <template #description>
                <span style="font-size: 12px">{{ item.description || '-' }}</span>
              </template>
            </a-list-item-meta>
            <template #actions>
              <a @click="openEdit(item)">编辑</a>
              <a-popconfirm title="确认删除？内置元模型不可删" @confirm="remove(res.key, item)">
                <a style="color: #ef4444">删除</a>
              </a-popconfirm>
            </template>
          </a-list-item>
        </template>
      </a-list>
    </a-tab-pane>
  </a-tabs>

  <!-- 编辑抽屉 -->
  <a-drawer v-model:open="drawerOpen" :title="form.id ? `编辑 ${form.id}` : '新建定义'" width="560">
    <a-form layout="vertical">
      <a-form-item label="ID" required>
        <a-input v-model:value="form.id" :disabled="!!editingId" placeholder="^[a-z][a-z0-9_-]{1,39}$" />
      </a-form-item>
      <a-form-item label="名称"><a-input v-model:value="form.label" /></a-form-item>

      <!-- 对象类型 -->
      <template v-if="tab === 'object-types'">
        <a-form-item label="父类型"><a-input v-model:value="form.parent_id" placeholder="如 molecule" /></a-form-item>
        <a-form-item label="是否根对象"><a-switch v-model:checked="form.is_root" /></a-form-item>
        <a-form-item label="字段 schema（JSON 数组）">
          <a-textarea v-model:value="propsText" :rows="5"
                      placeholder='[{"name":"TOF","label":"TOF","data_type":"number","required":false}]' />
        </a-form-item>
      </template>

      <!-- 链接类型 -->
      <template v-if="tab === 'link-types'">
        <a-form-item label="From 类型" required><a-input v-model:value="form.from_type" placeholder="molecule" /></a-form-item>
        <a-form-item label="To 类型" required><a-input v-model:value="form.to_type" placeholder="molecule" /></a-form-item>
      </template>

      <!-- 动作类型 / 函数共用 -->
      <template v-if="tab === 'action-types' || tab === 'functions'">
        <a-form-item v-if="tab === 'action-types'" label="目标类型">
          <a-input v-model:value="form.target_type" placeholder="molecule" />
        </a-form-item>
        <a-form-item label="参数（JSON 数组）">
          <a-textarea v-model:value="paramsText" :rows="4"
                      placeholder='[{"name":"molecule_id","label":"分子","type":"object:molecule","required":true}]' />
        </a-form-item>
        <a-form-item label="Handler 类型">
          <a-radio-group v-model:value="handlerType">
            <a-radio-button value="builtin">builtin</a-radio-button>
            <a-radio-button value="sql">sql</a-radio-button>
            <a-radio-button value="http">http</a-radio-button>
          </a-radio-group>
        </a-form-item>
        <a-form-item v-if="handlerType === 'builtin'" label="builtin 执行体">
          <a-select v-model:value="builtinName" :options="builtinOptions" />
        </a-form-item>
        <a-form-item v-if="handlerType === 'sql'" label="SQL 模板（仅 INSERT/UPDATE/SELECT，? 占位）">
          <a-textarea v-model:value="sqlTemplate" :rows="3"
                      placeholder="UPDATE molecules SET updated_at=? WHERE id=?" />
        </a-form-item>
        <a-form-item v-if="handlerType === 'sql'" label="参数顺序（逗号分隔，'now' 为当前时间）">
          <a-input v-model:value="sqlParams" placeholder="now,molecule_id" />
        </a-form-item>
        <a-form-item v-if="handlerType === 'http'" label="URL">
          <a-input v-model:value="httpUrl" placeholder="https://..." />
        </a-form-item>
        <a-form-item v-if="handlerType === 'http'" label="Body（JSON，支持 ${var} / ${ENV:X}）">
          <a-textarea v-model:value="httpBody" :rows="3" placeholder='{"smiles":"${smiles}"}' />
        </a-form-item>
        <a-form-item v-if="tab === 'action-types'">
          <a-button size="small" @click="preview">预览 tools schema</a-button>
          <pre v-if="previewJson" class="preview">{{ previewJson }}</pre>
        </a-form-item>
      </template>

      <a-form-item label="说明"><a-textarea v-model:value="form.description" :rows="2" /></a-form-item>
      <a-form-item label="语义契约（定义、别名、边界、输入/输出 Schema、前置条件、结果映射）">
        <a-textarea v-model:value="semanticText" :rows="10" placeholder='{"definition":"是什么，边界是什么","aliases":[],"output_schema":{"type":"object"}}' />
      </a-form-item>
    </a-form>
    <template #footer>
      <a-space>
        <a-button @click="drawerOpen = false">取消</a-button>
        <a-button type="primary" :loading="saving" @click="save">保存</a-button>
      </a-space>
    </template>
  </a-drawer>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref, computed, watch } from 'vue'
import { message } from 'ant-design-vue'
import { adminList, adminCreate, adminUpdate, adminDelete, actionPreview } from '@/api/admin'
import { useProjectStore } from '@/stores/project'

const ps = useProjectStore()
const tab = ref('object-types')
const rows = reactive<Record<string, any[]>>({})
const drawerOpen = ref(false)
const saving = ref(false)
const editingId = ref('')
const form = reactive<any>({})
const propsText = ref('[]')
const paramsText = ref('[]')
const handlerType = ref('builtin')
const builtinName = ref('create-molecule')
const sqlTemplate = ref('')
const sqlParams = ref('')
const httpUrl = ref('')
const httpBody = ref('{}')
const previewJson = ref('')
const semanticText=ref('{}')
const editingBuiltin=ref(false)

const resources = [
  { key: 'object-types', label: '对象类型' },
  { key: 'link-types', label: '链接类型' },
  { key: 'action-types', label: '动作类型' },
  { key: 'functions', label: '函数' },
]

const BUILTINS = ['create-molecule', 'archive-molecule', 'mount-property', 'update-property',
  'log-experiment', 'link-molecules', 'compute-and-mount-descriptors']
const FUNCTION_BUILTINS = ['validate-smiles', 'compute-descriptors', 'depict']
const builtinOptions = computed(() =>
  (tab.value === 'functions' ? FUNCTION_BUILTINS : BUILTINS).map((v) => ({ value: v, label: v })))

async function fetchAll() {
  for (const res of resources) {
    const { data } = await adminList(res.key)
    rows[res.key] = data.data || []
  }
}

function openEdit(record?: any) {
  editingBuiltin.value=!!record?.is_builtin
  editingId.value = record?.id || ''
  previewJson.value = ''
  Object.keys(form).forEach((k) => delete form[k])
  if (record) {
    semanticText.value=JSON.stringify(record.semantic||{},null,2)
    Object.assign(form, record)
    propsText.value = JSON.stringify(record.props || [], null, 2)
    paramsText.value = JSON.stringify(record.params || [], null, 2)
    handlerType.value = record.handler?.type || 'builtin'
    builtinName.value = record.handler?.name || 'create-molecule'
    sqlTemplate.value = record.handler?.template || ''
    sqlParams.value = (record.handler?.params || []).join(',')
    httpUrl.value = record.handler?.url || ''
    httpBody.value = JSON.stringify(record.handler?.body || {}, null, 2)
  } else {
    semanticText.value='{}'
    handlerType.value = 'builtin'
    propsText.value = '[]'
    paramsText.value = '[]'
    httpBody.value = '{}'
  }
  drawerOpen.value = true
}

function buildHandler() {
  if (tab.value === 'object-types' || tab.value === 'link-types') return undefined
  if (handlerType.value === 'builtin') return { type: 'builtin', name: builtinName.value }
  if (handlerType.value === 'sql') {
    return {
      type: 'sql', template: sqlTemplate.value,
      params: sqlParams.value.split(',').map((s) => s.trim()).filter(Boolean),
    }
  }
  let body: any = {}
  try { body = JSON.parse(httpBody.value || '{}') } catch { /* 保留空 */ }
  return { type: 'http', method: 'POST', url: httpUrl.value, body, timeout: 10 }
}

async function save() {
  let payload: any = { ...form }
  try {
    payload.semantic=JSON.parse(semanticText.value||'{}')
    if (tab.value === 'object-types') payload.props = JSON.parse(propsText.value || '[]')
    if (tab.value === 'action-types' || tab.value === 'functions') {
      payload.params = JSON.parse(paramsText.value || '[]')
      payload.handler = buildHandler()
    }
  } catch {
    message.error('JSON 格式错误，请检查 props/params')
    return
  }
  if (editingId.value && editingBuiltin.value) {
    payload={label:payload.label,description:payload.description,semantic:payload.semantic}
  }
  saving.value = true
  try {
    const resp = editingId.value
      ? await adminUpdate(tab.value, editingId.value, payload)
      : await adminCreate(tab.value, payload)
    if (resp.data.ok) {
      message.success('已保存')
      drawerOpen.value = false
      fetchAll()
    }
  } finally { saving.value = false }
}

async function remove(resource: string, record: any) {
  const { data } = await adminDelete(resource, record.id)
  if (data.ok) { message.success('已删除'); fetchAll() }
}

async function preview() {
  try {
    const { data } = await actionPreview({
      id: form.id, label: form.label, description: form.description,
      params: JSON.parse(paramsText.value || '[]'),
      handler_json: buildHandler(),
    })
    previewJson.value = JSON.stringify(data.data, null, 2)
  } catch { /* 拦截器已提示 */ }
}

watch(() => ps.current, fetchAll)
onMounted(fetchAll)
</script>

<style scoped>
.preview {
  margin-top: 8px; padding: 8px; background: #f8fafc;
  border: 1px solid #e2e8f0; border-radius: 6px; max-height: 200px; overflow: auto;
}
</style>
