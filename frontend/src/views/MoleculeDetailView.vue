<template>
  <div v-if="mol">
    <!-- 顶部详情栏 -->
    <a-card size="small" style="margin-bottom: 12px">
      <div style="display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 8px">
        <div style="display: flex; gap: 16px; align-items: flex-start">
          <MoleculeImage :mol-id="mol.id" :smiles="mol.smiles" :width="180" :height="130" />
          <div>
            <a-typography-title :level="4" style="margin: 0">
              {{ displayName(mol) }}
              <a-tag :color="mol.status === 'active' ? 'green' : 'default'">{{ mol.status }}</a-tag>
              <a-tag v-for="t in mol.tags" :key="t" color="blue">{{ t }}</a-tag>
            </a-typography-title>
            <div style="color: #64748b; margin-top: 4px">
              <span v-if="secondaryCode(mol)">{{ mol.code }} · </span>
              <span v-if="mol.name_zh && mol.name_en">{{ mol.name_en }} · </span>
              {{ mol.category }} · {{ mol.formula || '-' }}
              <span v-if="mol.cas"> · CAS {{ mol.cas }}</span>
            </div>
            <div v-if="mol.aliases && mol.aliases.length" style="color: #64748b; margin-top: 2px; font-size: 12px">
              别名：{{ mol.aliases.join('、') }}
            </div>
            <div style="color: #94a3b8; font-size: 12px; margin-top: 4px; max-width: 480px; word-break: break-all">
              SMILES: <code>{{ mol.smiles }}</code>
            </div>
          </div>
        </div>
        <a-space>
          <a-button size="small" @click="openMolEdit">编辑</a-button>
          <a-button size="small" @click="duplicate">复制</a-button>
          <a-button size="small" @click="showActions = true">执行动作</a-button>
          <a-popconfirm title="确认删除该分子？其属性/实验将级联删除" @confirm="removeMol">
            <a-button size="small" danger>删除</a-button>
          </a-popconfirm>
        </a-space>
      </div>
    </a-card>

    <a-tabs v-model:activeKey="tab">
      <!-- 1. 概览 -->
      <a-tab-pane key="overview" tab="概览">
        <a-row :gutter="16">
          <a-col :md="12">
            <a-descriptions bordered size="small" :column="1">
              <a-descriptions-item label="编号">{{ mol.code }}</a-descriptions-item>
              <a-descriptions-item label="名称">{{ displayName(mol) }}</a-descriptions-item>
              <a-descriptions-item label="中文名">{{ mol.name_zh || '-' }}</a-descriptions-item>
              <a-descriptions-item label="英文名">{{ mol.name_en || '-' }}</a-descriptions-item>
              <a-descriptions-item label="别名">{{ (mol.aliases || []).join('、') || '-' }}</a-descriptions-item>
              <a-descriptions-item label="IUPAC">{{ mol.iupac_name || '-' }}</a-descriptions-item>
              <a-descriptions-item label="分子式">
                <ChemFormula v-if="mol.formula" :src="mol.formula" /><span v-else>-</span>
              </a-descriptions-item>
              <a-descriptions-item label="分子量">{{ mol.mol_weight ?? '-' }}</a-descriptions-item>
              <a-descriptions-item label="InChI">{{ mol.inchi || '-' }}</a-descriptions-item>
              <a-descriptions-item label="负责人">{{ mol.owner || '-' }}</a-descriptions-item>
              <a-descriptions-item label="备注">{{ mol.description || '-' }}</a-descriptions-item>
            </a-descriptions>
          </a-col>
          <a-col :md="12">
            <a-card size="small" title="二维结构">
              <MoleculeImage :mol-id="mol.id" :smiles="mol.smiles" :width="360" :height="260" />
            </a-card>
            <a-card size="small" title="关联反应" style="margin-top: 8px">
              {{ molReactions.length }} 个反应
            </a-card>
            <a-card size="small" title="最近实验" style="margin-top: 8px">
              <div v-for="e in mol.experiments.slice(0, 3)" :key="e.id">
                <a-tag :color="e.status === '完成' ? 'green' : 'blue'">{{ e.status }}</a-tag>
                {{ e.title }}
                <span v-if="e.yield_value != null" style="color: #059669">（{{ e.yield_value }}%）</span>
              </div>
              <a-empty v-if="!mol.experiments.length" description="暂无实验" />
            </a-card>
          </a-col>
        </a-row>
      </a-tab-pane>

      <!-- 2. 图谱（固定径向布局，不做物理模拟） -->
      <a-tab-pane key="graph" tab="图谱">
        <a-space style="margin-bottom: 8px">
          <a-button size="small" @click="exportNetwork">导出 SVG</a-button>
        </a-space>
        <MoleculeNetworkGraph
          :data="graphData"
          :center-mol-id="molId()"
          :width="1100"
          :height="720"
          @node-click="onGraphNodeClick"
        />
      </a-tab-pane>

      <!-- 3. 相关反应（方案 B） -->
      <a-tab-pane key="reactions" tab="相关反应">
        <a-table
          :columns="reactionCols"
          :data-source="molReactions"
          size="small"
          :pagination="{ pageSize: 20 }"
          row-key="id"
        >
          <template #bodyCell="{ column, record }">
            <template v-if="column.key === 'role'">
              <a-tag :color="roleColor(record.role)">{{ roleLabel(record.role) }}</a-tag>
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
        <a-empty v-if="!molReactions.length" description="该分子暂无关联反应" />
      </a-tab-pane>
    </a-tabs>

    <!-- 分子编辑 -->
    <a-modal v-model:open="molEditOpen" title="编辑分子" @ok="saveMol" :confirm-loading="saving">
      <a-form layout="vertical">
        <a-form-item label="名称" required><a-input v-model:value="molForm.name" /></a-form-item>
        <a-row :gutter="12">
          <a-col :span="12"><a-form-item label="中文名"><a-input v-model:value="molForm.name_zh" placeholder="如：乙醇" /></a-form-item></a-col>
          <a-col :span="12"><a-form-item label="英文名"><a-input v-model:value="molForm.name_en" placeholder="如：Ethanol" /></a-form-item></a-col>
        </a-row>
        <a-form-item label="别名">
          <a-select v-model:value="molForm.aliases" mode="tags" placeholder="回车添加，如：酒精" :options="[]" />
        </a-form-item>
        <a-row :gutter="12">
          <a-col :span="12"><a-form-item label="分子式"><a-input v-model:value="molForm.formula" /></a-form-item></a-col>
          <a-col :span="12"><a-form-item label="CAS"><a-input v-model:value="molForm.cas" /></a-form-item></a-col>
        </a-row>
        <a-form-item label="SMILES"><a-input v-model:value="molForm.smiles" /></a-form-item>
        <a-row :gutter="12">
          <a-col :span="12">
            <a-form-item label="分类">
              <a-select v-model:value="molForm.category"
                        :options="['未分类', '小分子', '催化剂', '配体', '溶剂', '中间体', '原料', '产物', '标准品', '聚合物'].map((v) => ({ value: v, label: v }))" />
            </a-form-item>
          </a-col>
          <a-col :span="12"><a-form-item label="负责人"><a-input v-model:value="molForm.owner" /></a-form-item></a-col>
        </a-row>
        <a-form-item label="标签">
          <a-select v-model:value="molForm.tags" mode="tags" />
        </a-form-item>
        <a-form-item label="备注"><a-textarea v-model:value="molForm.description" :rows="2" /></a-form-item>
      </a-form>
    </a-modal>

    <!-- 属性编辑 -->
    <a-modal v-model:open="propEditOpen" :title="propForm.id ? '编辑属性' : '新增属性'"
             @ok="saveProp" :confirm-loading="saving">
      <PropertyEditor v-model="propForm" />
    </a-modal>

    <!-- 批量粘贴 -->
    <a-modal v-model:open="bulkOpen" title="批量粘贴属性" @ok="saveBulk" :confirm-loading="saving">
      <p style="color: #64748b">每行一条：键=值、键:值 或 Tab 分隔</p>
      <a-textarea v-model:value="bulkText" :rows="8" placeholder="熔点=42.5&#10;密度:0.879" />
      <a-input v-model:value="bulkGroup" placeholder="分组（默认 通用属性）" style="margin-top: 8px" />
    </a-modal>

    <!-- 从字典添加 -->
    <a-modal v-model:open="dictOpen" title="从属性字典添加" @ok="saveDict" :confirm-loading="saving">
      <a-checkbox-group v-model:value="dictChecked" style="width: 100%">
        <a-row>
          <a-col :span="12" v-for="d in propDefs" :key="d.prop_key">
            <a-checkbox :value="d.prop_key">
              {{ d.prop_key }} <span style="color: #94a3b8">{{ d.group_name }} · {{ d.data_type }}</span>
            </a-checkbox>
          </a-col>
        </a-row>
      </a-checkbox-group>
    </a-modal>

    <!-- 属性历史 -->
    <a-modal v-model:open="historyOpen" title="属性历史（旧版本留档）" :footer="null">
      <a-timeline>
        <a-timeline-item v-for="h in history" :key="h.id" :color="h.change_type === 'delete' ? 'red' : 'blue'">
          {{ h.superseded_at }} · {{ h.change_type === 'delete' ? '删除前' : '旧值' }}：
          {{ h.prop_value }} <span v-if="h.unit">{{ h.unit }}</span>
          <span style="color: #94a3b8">（{{ h.source || '未标来源' }}）</span>
        </a-timeline-item>
      </a-timeline>
      <a-empty v-if="!history.length" description="暂无历史" />
    </a-modal>

    <!-- 实验编辑 -->
    <a-modal v-model:open="expEditOpen" :title="expForm.id ? '编辑实验' : '登记实验'"
             width="720px" @ok="saveExp" :confirm-loading="saving">
      <ExperimentEditor v-model="expForm" />
    </a-modal>

    <!-- 动作执行器 -->
    <a-drawer v-model:open="showActions" title="执行本体动作" width="420">
      <ActionRunner :actions="actions" @done="load" />
    </a-drawer>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { message } from 'ant-design-vue'
import PropertyTable from '@/components/PropertyTable.vue'
import PropertyEditor from '@/components/PropertyEditor.vue'
import ExperimentList from '@/components/ExperimentList.vue'
import ExperimentEditor from '@/components/ExperimentEditor.vue'
import RelationEditor from '@/components/RelationEditor.vue'
import ActionRunner from '@/components/ActionRunner.vue'
import MoleculeImage from '@/components/MoleculeImage.vue'
import MoleculeNetworkGraph from '@/components/MoleculeNetworkGraph.vue'
import ChemFormula from '@/components/ChemFormula.vue'
import { displayName, secondaryCode } from '@/utils/display'
import {
  getMolecule, updateMolecule, deleteMolecule, duplicateMolecule, getGraph, getActivity,
} from '@/api/molecules'
import {
  createProperty, updateProperty, deleteProperty, bulkCreateProperties,
  getPropertyHistory, listPropertyDefs,
} from '@/api/properties'
import { createExperiment, updateExperiment, deleteExperiment } from '@/api/experiments'
import { createRelation, deleteRelation } from '@/api/relations'
import { listActions } from '@/api/ontology'
import { useProjectStore } from '@/stores/project'
import http from '@/api/http'

const route = useRoute()
const router = useRouter()
const ps = useProjectStore()

const mol = ref<any>(null)
const graphData = ref({ nodes: [], edges: [] })
const activities = ref<any[]>([])
const actions = ref<any[]>([])
const propDefs = ref<any[]>([])
const tab = ref('overview')
const saving = ref(false)
// 方案 B：该分子参与的反应列表（「相关反应」tab）
const molReactions = ref<any[]>([])

const reactionCols = [
  { title: '角色', key: 'role', width: 90 },
  { title: '反应哈希', key: 'hash', width: 180 },
  { title: '产率', key: 'yield_value', width: 90 },
  { title: '年份', dataIndex: 'year', width: 80 },
  { title: '置信度', dataIndex: 'confidence', width: 90 },
]

const ROLE_MAP: Record<string, string> = {
  has_reactant: '反应物',
  has_product: '生成物',
  has_catalyst: '催化剂',
  has_reagent: '试剂',
  has_solvent: '溶剂',
}
const ROLE_COLOR: Record<string, string> = {
  has_reactant: 'blue',
  has_product: 'green',
  has_catalyst: 'orange',
  has_reagent: 'purple',
  has_solvent: 'cyan',
}
function roleLabel(r: string) { return ROLE_MAP[r] || r }
function roleColor(r: string) { return ROLE_COLOR[r] || 'default' }

const molEditOpen = ref(false)
const molForm = reactive<any>({})
const propEditOpen = ref(false)
const propForm = ref<any>({})
const bulkOpen = ref(false)
const bulkText = ref('')
const bulkGroup = ref('')
const dictOpen = ref(false)
const dictChecked = ref<string[]>([])
const historyOpen = ref(false)
const history = ref<any[]>([])
const expEditOpen = ref(false)
const expForm = ref<any>({})
const showActions = ref(false)

const molId = () => Number(route.params.id)

async function load() {
  const { data } = await getMolecule(molId())
  if (!data.ok) { message.error(data.error || '分子不存在'); return }
  mol.value = data.data
  const g = await getGraph({
    scope: 'molecule_full',
    molecule_id: molId(),
    types: 'reaction,template,source',
  })
  graphData.value = g.data.data
  // 相关反应（方案 B）
  const rr = await http.get(`/api/molecules/${molId()}/reactions`, {
    params: { project: ps.current }
  })
  molReactions.value = rr.data.data || []
  const act = await getActivity(200)
  // 变更日志按当前分子 id 过滤
  activities.value = (act.data.data || []).filter((a: any) =>
    a.target_id === molId() || (a.summary || '').includes(`#${molId()}`))
}

function openMolEdit() {
  Object.assign(molForm, {
    name: mol.value.name, name_zh: mol.value.name_zh, name_en: mol.value.name_en,
    aliases: [...(mol.value.aliases || [])],
    formula: mol.value.formula, cas: mol.value.cas,
    smiles: mol.value.smiles, category: mol.value.category, owner: mol.value.owner,
    description: mol.value.description, tags: [...mol.value.tags],
  })
  molEditOpen.value = true
}

async function saveMol() {
  saving.value = true
  try {
    await updateMolecule(molId(), { ...molForm })
    message.success('已保存')
    molEditOpen.value = false
    load()
  } finally { saving.value = false }
}

async function duplicate() {
  const { data } = await duplicateMolecule(molId())
  if (data.ok) {
    message.success('已创建副本')
    router.push(`/p/${ps.current}/molecules/${data.data.id}`)
  }
}

async function removeMol() {
  await deleteMolecule(molId())
  message.success('已删除')
  router.push(`/p/${ps.current}/molecules`)
}

/* ---------- 属性 ---------- */
function openPropEdit(record?: any) {
  propForm.value = record ? { ...record } : { data_type: 'text', group_name: '通用属性' }
  propEditOpen.value = true
}

async function saveProp() {
  saving.value = true
  try {
    if (propForm.value.id) await updateProperty(propForm.value.id, propForm.value)
    else await createProperty(molId(), propForm.value)
    message.success('已保存')
    propEditOpen.value = false
    load()
  } finally { saving.value = false }
}

async function removeProperty(record: any) {
  await deleteProperty(record.id)
  message.success('已删除（旧值已留档）')
  load()
}

async function saveBulk() {
  saving.value = true
  try {
    const lines = bulkText.value.split('\n').filter((l) => l.trim())
    const { data } = await bulkCreateProperties(molId(), { lines, group_name: bulkGroup.value || undefined })
    message.success(`已写入 ${data.data.inserted} 条`)
    bulkOpen.value = false
    bulkText.value = ''
    load()
  } finally { saving.value = false }
}

async function saveDict() {
  saving.value = true
  try {
    for (const key of dictChecked.value) {
      const def = propDefs.value.find((d) => d.prop_key === key)
      await createProperty(molId(), {
        prop_key: key, prop_value: '', group_name: def?.group_name,
        data_type: def?.data_type, unit: def?.unit,
      })
    }
    message.success(`已添加 ${dictChecked.value.length} 项`)
    dictOpen.value = false
    dictChecked.value = []
    load()
  } finally { saving.value = false }
}

async function openHistory(record: any) {
  const { data } = await getPropertyHistory(record.id)
  history.value = data.data || []
  historyOpen.value = true
}

/* ---------- 实验 ---------- */
function openExpEdit(record?: any) {
  expForm.value = record ? { ...record } : { exp_type: '合成', status: '计划' }
  expEditOpen.value = true
}

function copyExp(record: any) {
  const { id, exp_code, ...rest } = record
  expForm.value = { ...rest, title: rest.title + '（副本）' }
  expEditOpen.value = true
}

async function saveExp() {
  saving.value = true
  try {
    if (expForm.value.id) await updateExperiment(expForm.value.id, expForm.value)
    else await createExperiment(molId(), expForm.value)
    message.success('已保存')
    expEditOpen.value = false
    load()
  } finally { saving.value = false }
}

async function removeExp(record: any) {
  await deleteExperiment(record.id)
  message.success('已删除')
  load()
}

/* ---------- 关系 ---------- */
async function createRel(form: any) {
  const { data } = await createRelation({
    from_id: molId(), to_id: form.to_id, rel_type: form.rel_type,
    remark: form.remark, props: form.props,
  })
  if (data.ok) { message.success('关系已建立'); load() }
}

async function removeRel(record: any) {
  await deleteRelation(record.id)
  message.success('已删除')
  load()
}

function openOther(id: number) {
  router.push(`/p/${ps.current}/molecules/${id}`)
}

function onGraphNodeClick(n: any) {
  if (n.type === 'center') return
  if (n.type === 'reaction') {
    router.push(`/p/${ps.current}/reactions/${n.reactionId}`)
    return
  }
  if (n.type === 'molecule' && n.molId !== molId()) {
    openOther(n.molId)
  }
  // template / source 暂不跳转
}

// 导出当前径向图为 SVG 文件
function exportNetwork() {
  const svg = document.querySelector('.mol-network') as SVGSVGElement | null
  if (!svg) return
  const blob = new Blob([svg.outerHTML], { type: 'image/svg+xml' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `molecule-${molId()}-network.svg`
  a.click()
  URL.revokeObjectURL(a.href)
}

watch(() => route.params.id, () => { load() })
watch(() => route.query.tab, (t) => { if (t) tab.value = String(t) })

onMounted(async () => {
  if (route.query.tab) tab.value = String(route.query.tab)
  load()
  listActions().then(({ data }) => { actions.value = data.data || [] })
  listPropertyDefs().then(({ data }) => { propDefs.value = data.data || [] })
})
</script>
