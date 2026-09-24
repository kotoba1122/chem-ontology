<template>
  <div style="max-width: 900px">
    <a-card title="数据导入（csv / xlsx / sdf / smiles / 反应 CSV）" size="small">
      <a-space style="margin-bottom: 12px">
        <a-radio-group v-model:value="format">
          <a-radio-button value="csv">CSV</a-radio-button>
          <a-radio-button value="xlsx">XLSX</a-radio-button>
          <a-radio-button value="sdf">SDF</a-radio-button>
          <a-radio-button value="smiles">SMILES 列表</a-radio-button>
          <a-radio-button value="reaction">反应 CSV（val.csv）</a-radio-button>
        </a-radio-group>
      </a-space>

      <a-upload-dragger :show-upload-list="false" :custom-request="onUpload" accept=".csv,.tsv,.txt,.xlsx,.sdf">
        <p style="font-size: 24px">📥</p>
        <p>点击或拖拽文件到此处（xlsx/sdf 自动 base64 编码）</p>
      </a-upload-dragger>
      <a-textarea v-model:value="textContent" :rows="5" style="margin-top: 12px"
                    placeholder="或直接粘贴文本内容（csv / smiles / sdf / 反应 csv）" />
      <a-button type="primary" style="margin-top: 8px" :loading="loading" @click="preview">
        解析预览
      </a-button>
    </a-card>

    <!-- 方案 B：反应 CSV 预览（列固定，无需 mapping；展示干跑统计） -->
    <a-card v-if="format === 'reaction' && rxnPreview" title="反应导入预览" size="small" style="margin-top: 16px">
      <a-table :columns="rxnPreviewCols" :data-source="rxnSampleRows" :pagination="false" size="small"
               :scroll="{ x: true }" row-key="__i" />
      <a-descriptions size="small" style="margin-top: 12px" :column="3">
        <a-descriptions-item label="数据行">{{ rxnPreview.total_rows }}</a-descriptions-item>
        <a-descriptions-item label="将新增反应">{{ rxnPreview.stats.reactions_new }}</a-descriptions-item>
        <a-descriptions-item label="去重命中反应">{{ rxnPreview.stats.reactions_dup }}</a-descriptions-item>
        <a-descriptions-item label="将新增分子">{{ rxnPreview.stats.molecules_new }}</a-descriptions-item>
        <a-descriptions-item label="将新增模板">{{ rxnPreview.stats.templates_new }}</a-descriptions-item>
        <a-descriptions-item label="将新增来源">{{ rxnPreview.stats.sources_new }}</a-descriptions-item>
      </a-descriptions>
      <a-space style="margin-top: 12px">
        <span>RDKit 规范化：</span>
        <a-radio-group v-model:value="rdkitMode" size="small">
          <a-radio value="auto">auto</a-radio>
          <a-radio value="on">on</a-radio>
          <a-radio value="off">off</a-radio>
        </a-radio-group>
        <a-button type="primary" :loading="loading" @click="commit">提交导入</a-button>
      </a-space>
    </a-card>

    <a-card v-if="format !== 'reaction' && columns.length" title="字段映射" size="small" style="margin-top: 16px">
      <a-table :columns="previewCols" :data-source="sampleRows" :pagination="false" size="small"
               :scroll="{ x: true }" row-key="__i" />
      <a-divider />
      <a-table :columns="mappingCols" :data-source="mappingRows" :pagination="false" size="small" row-key="col">
        <template #bodyCell="{ column, record }">
          <template v-if="column.key === 'target'">
            <a-select v-model:value="record.target" style="width: 100%"
                      :options="targetOptions(record.col)" />
          </template>
        </template>
      </a-table>
      <a-space style="margin-top: 12px" wrap>
        <span>去重键：</span>
        <a-select v-model:value="dedupKey" style="width: 180px"
                  :options="[{ value: 'none', label: '不去重' }, { value: 'cas', label: 'CAS' },
                            { value: 'inchi', label: 'InChI' },
                            { value: 'canonical_smiles', label: '规范化 SMILES（需 RDKit）' }]" />
        <span>模式：</span>
        <a-radio-group v-model:value="mode">
          <a-radio value="merge">merge（命中更新）</a-radio>
          <a-radio value="append">append（全部新增）</a-radio>
        </a-radio-group>
        <a-button type="primary" :loading="loading" @click="commit">提交导入</a-button>
      </a-space>
    </a-card>

    <!-- 任务进度：大批量反应导入（真实任务状态轮询） -->
    <a-card v-if="task" size="small" style="margin-top: 16px" title="导入任务">
      <a-progress :percent="task.progress"
                  :status="task.status === 'failed' ? 'exception' : task.status === 'success' ? 'success' : 'active'" />
      <div style="color: #64748b; margin-top: 4px">
        <a-tag :color="taskTagColor">{{ taskStatusText }}</a-tag>
        {{ task.stage }}<span v-if="task.message"> · {{ task.message }}</span>
      </div>
      <div v-if="task.error" style="color: #dc2626; margin-top: 6px">{{ task.error }}</div>
      <a-popconfirm v-if="task.status === 'queued' || task.status === 'running'"
                    title="确认取消该导入任务？" @confirm="onCancelTask">
        <a-button size="small" danger style="margin-top: 8px">取消任务</a-button>
      </a-popconfirm>
    </a-card>

    <!-- 方案 B：反应导入结果 -->
    <a-result v-if="rxnResult" style="margin-top: 16px"
              :status="rxnResult.errors.length ? 'warning' : 'success'"
              :title="`新增反应 ${rxnResult.reactions_new}（复用 ${rxnResult.reactions_dup}）· 新增分子 ${rxnResult.molecules_new} · 模板 +${rxnResult.templates_new} · 来源 +${rxnResult.sources_new} · 关系 +${rxnResult.links_new}`"
              :sub-title="rxnResult.errors.length ? `${rxnResult.errors.length} 行出错` : '全部成功'">
      <template v-if="rxnResult.errors.length" #extra>
        <a-table :columns="[{ title: '行号', dataIndex: 'row' }, { title: '原因', dataIndex: 'reason' }]"
                 :data-source="rxnResult.errors" :pagination="false" size="small" row-key="row" />
      </template>
    </a-result>

    <a-result v-if="result" style="margin-top: 16px"
              :status="result.errors.length ? 'warning' : 'success'"
              :title="`新增 ${result.created} · 更新 ${result.updated} · 跳过 ${result.skipped}`"
              :sub-title="result.errors.length ? `${result.errors.length} 行出错` : '全部成功'">
      <template v-if="result.errors.length" #extra>
        <a-table :columns="[{ title: '行号', dataIndex: 'row' }, { title: '原因', dataIndex: 'reason' }]"
                 :data-source="result.errors" :pagination="false" size="small" row-key="row" />
      </template>
    </a-result>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onUnmounted } from 'vue'
import { message } from 'ant-design-vue'
import { importPreview, importCommit, importReactionsPreview, importReactionsCommitAsync,
         getTask, cancelTask } from '@/api/importer'

const format = ref('csv')
const textContent = ref('')
const fileB64 = ref('')
const fileName = ref('')
const loading = ref(false)
const columns = ref<string[]>([])
const sampleRows = ref<any[]>([])
const mappingRows = ref<any[]>([])
const dedupKey = ref('none')
const mode = ref('merge')
const result = ref<any>(null)
// 方案 B：反应导入状态
const rxnPreview = ref<any>(null)
const rxnPreviewCols = ref<any[]>([])
const rxnSampleRows = ref<any[]>([])
const rxnResult = ref<any>(null)
const rdkitMode = ref('auto')

const previewCols = ref<any[]>([])
const mappingCols = [
  { title: '源列名', dataIndex: 'col', key: 'col' },
  { title: '映射到', key: 'target' },
]

const FIELD_OPTIONS = [
  { value: 'name', label: '名称' }, { value: 'formula', label: '分子式' },
  { value: 'smiles', label: 'SMILES' }, { value: 'cas', label: 'CAS' },
  { value: 'inchi', label: 'InChI' }, { value: 'category', label: '分类' },
  { value: 'ignore', label: '忽略' },
]

function targetOptions(col: string) {
  return [...FIELD_OPTIONS, { value: `prop:${col}`, label: `属性：${col}` }, { value: `tag:${col}`, label: `标签：${col}` }]
}

function onUpload({ file }: any) {
  fileName.value = file.name
  const ext = file.name.split('.').pop()?.toLowerCase()
  if (ext === 'xlsx') format.value = 'xlsx'
  else if (ext === 'sdf') format.value = 'sdf'
  else if (ext === 'csv' || ext === 'tsv') format.value = 'csv'
  const reader = new FileReader()
  reader.onload = () => {
    if (format.value === 'xlsx') {
      // xlsx 转 base64
      const b64 = (reader.result as string).split(',')[1]
      fileB64.value = b64
    } else {
      textContent.value = reader.result as string
    }
    message.success(`已读取 ${file.name}，点击「解析预览」`)
  }
  if (format.value === 'xlsx') reader.readAsDataURL(file)
  else reader.readAsText(file)
}

function payload() {
  return {
    format: format.value === 'reaction' ? 'csv' : format.value,
    content: format.value === 'xlsx' ? fileB64.value : textContent.value,
    filename: fileName.value,
  }
}

async function preview() {
  loading.value = true
  result.value = null
  rxnResult.value = null
  rxnPreview.value = null
  try {
    if (format.value === 'reaction') {
      // 方案 B：反应 CSV，列固定，预览即干跑统计
      const { data } = await importReactionsPreview({ content: textContent.value, limit: 200 })
      if (!data.ok) return
      rxnPreview.value = data.data
      rxnPreviewCols.value = data.data.columns.map((c: string) => ({ title: c, dataIndex: c, key: c, ellipsis: true }))
      rxnSampleRows.value = data.data.sample_rows.map((r: any, i: number) => ({ ...r, __i: i }))
      columns.value = []
      return
    }
    const { data } = await importPreview(payload())
    if (!data.ok) return
    columns.value = data.data.columns
    sampleRows.value = data.data.sample_rows.map((r: any, i: number) => ({ ...r, __i: i }))
    previewCols.value = data.data.columns.map((c: string) => ({ title: c, dataIndex: c, key: c, ellipsis: true }))
    mappingRows.value = data.data.columns.map((c: string) => ({
      col: c, target: data.data.suggested_mapping[c] || 'ignore',
    }))
  } finally { loading.value = false }
}

// 任务化导入状态
const task = ref<any>(null)
const TASK_COLORS: Record<string, string> = {
  queued: 'default', running: 'processing', success: 'success', failed: 'error', cancelled: 'warning',
}
const TASK_TEXTS: Record<string, string> = {
  queued: '排队中', running: '执行中', success: '完成', failed: '失败', cancelled: '已取消',
}
const taskTagColor = computed(() => TASK_COLORS[task.value?.status] || 'default')
const taskStatusText = computed(() => TASK_TEXTS[task.value?.status] || task.value?.status || '')
let pollTimer: ReturnType<typeof setTimeout> | null = null

async function pollTask(id: string) {
  const { data } = await getTask(id)
  if (!data.ok) { loading.value = false; return }
  task.value = data.data
  const st = data.data.status
  if (st === 'success') {
    rxnResult.value = data.data.result
    rxnPreview.value = null
    task.value = null
    loading.value = false
  } else if (st === 'failed' || st === 'cancelled') {
    loading.value = false  // task 卡片保留展示错误/取消状态
  } else {
    pollTimer = setTimeout(() => pollTask(id), 800)
  }
}

async function onCancelTask() {
  if (!task.value) return
  await cancelTask(task.value.id)
}

onUnmounted(() => { if (pollTimer) clearTimeout(pollTimer) })

async function commit() {
  loading.value = true
  try {
    if (format.value === 'reaction') {
      // 大批量导入走任务机制：立即返回 task_id，轮询真实进度
      const { data } = await importReactionsCommitAsync({ content: textContent.value, rdkit: rdkitMode.value })
      if (data.ok) {
        task.value = { status: 'queued', progress: 0, stage: '排队中', message: '', id: data.data.task_id }
        pollTask(data.data.task_id)
      } else {
        loading.value = false
      }
      return
    }
    const mapping: Record<string, string> = {}
    for (const r of mappingRows.value) mapping[r.col] = r.target
    const { data } = await importCommit({ ...payload(), mapping, dedup_key: dedupKey.value, mode: mode.value })
    if (data.ok) result.value = data.data
  } finally { loading.value = false }
}
</script>
