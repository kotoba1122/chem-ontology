<template>
  <a-layout style="height: 100vh">
    <a-layout-header class="header">
      <div class="logo" @click="router.push('/projects')">⚗ 化学本体平台</div>
      <a-input-search v-model:value="kw" placeholder="全局搜索：名称/编号/属性…" style="width: 320px"
                      @search="onSearch" />
      <a-menu v-model:selectedKeys="menuKey" mode="horizontal" theme="dark" class="menu">
        <a-menu-item key="research" @click="go('research')">条件工作台</a-menu-item>
        <a-menu-item key="molecules" @click="go('molecules')">分子</a-menu-item>
        <a-menu-item key="reactions" @click="go('reactions')">反应</a-menu-item>
        <a-menu-item key="ontology" @click="go('ontology')">本体 Schema</a-menu-item>
        <a-menu-item key="ontology-admin" @click="go('ontology-admin')">本体管理</a-menu-item>
        <a-menu-item key="import" @click="go('import')">数据导入</a-menu-item>
        <a-menu-item key="agent" @click="go('agent')">智能助手</a-menu-item>
      </a-menu>
      <ProjectSwitcher />
    </a-layout-header>
    <a-layout>
      <a-layout-sider width="300" theme="light" class="sider">
        <a-collapse v-model:activeKey="panels" ghost>
          <a-collapse-panel key="all" header="全部分子">
            <a-input-search v-model:value="ms.q" placeholder="搜索分子" size="small" style="margin-bottom: 8px"
                            @search="ms.page = 1; ms.fetch()" />
            <a-space style="margin-bottom: 8px" wrap>
              <a-select v-model:value="ms.category" size="small" allow-clear placeholder="分类" style="width: 100px"
                        :options="categories.map((c: any) => ({ value: c.name, label: c.name }))"
                        @change="ms.page = 1; ms.fetch()" />
              <a-select v-model:value="ms.status" size="small" allow-clear placeholder="状态" style="width: 90px"
                        :options="[{ value: 'active', label: 'active' }, { value: 'archived', label: 'archived' }]"
                        @change="ms.page = 1; ms.fetch()" />
              <a-select v-model:value="ms.sort" size="small" style="width: 110px"
                        :options="[{ value: 'updated_at', label: '按更新' }, { value: 'created_at', label: '按创建' },
                                  { value: 'name', label: '按名称' }, { value: 'code', label: '按编号' }]"
                        @change="ms.fetch()" />
            </a-space>
            <div v-for="m in ms.items" :key="m.id" class="mol-card"
                 :class="{ active: String(m.id) === route.params.id }" @click="openMol(m)">
              <MoleculeImage :mol-id="m.id" :smiles="m.smiles" :width="76" :height="58" />
              <div class="mol-body">
                <div class="mol-name">
                  {{ displayName(m) }}
                  <a-tag v-if="m.category" :bordered="false" color="blue">{{ m.category }}</a-tag>
                </div>
                <div class="mol-meta">{{ m.formula || '无分子式' }}<span v-if="secondaryCode(m)" class="mol-code"> · {{ m.code }}</span></div>
              </div>
            </div>
            <a-pagination size="small" :current="ms.page" :page-size="ms.size" :total="ms.total"
                          style="margin-top: 8px" @change="(p: number) => { ms.page = p; ms.fetch() }" />
          </a-collapse-panel>
          <a-collapse-panel key="catalysts" header="催化剂专区">
            <a-space style="margin-bottom: 8px" wrap>
              <a-radio-group v-model:value="catFilter" size="small" @change="fetchCatalysts">
                <a-radio-button value="all">全部</a-radio-button>
                <a-radio-button value="high-reuse">高套用</a-radio-button>
                <a-radio-button value="high-tof">高 TOF</a-radio-button>
              </a-radio-group>
              <a-select v-model:value="catSort" size="small" style="width: 110px" @change="fetchCatalysts"
                        :options="[{ value: 'used_count', label: '套用次数' }, { value: 'tof', label: 'TOF' },
                                  { value: 'ton', label: 'TON' }, { value: 'updated_at', label: '更新时间' }]" />
            </a-space>
            <div v-for="cat in catalysts" :key="cat.id" class="mol-card" @click="openCatalyst(cat)">
              <div class="mol-name">{{ displayName(cat) }} <span class="mol-code">{{ secondaryCode(cat) }}</span></div>
              <div class="mol-meta">套用 {{ cat.used_count ?? '-' }} 次 · 关联反应 {{ cat.reaction_count }}</div>
              <div class="mol-meta">
                <a-tag v-for="t in cat.reaction_types" :key="t" color="blue" :bordered="false">{{ t }}</a-tag>
              </div>
            </div>
            <a-empty v-if="!catalysts.length" description="暂无催化剂" :image-style="{ height: '40px' }" />
          </a-collapse-panel>
        </a-collapse>
      </a-layout-sider>
      <a-layout-content class="content">
        <router-view />
      </a-layout-content>
    </a-layout>
  </a-layout>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ProjectSwitcher from '@/components/ProjectSwitcher.vue'
import MoleculeImage from '@/components/MoleculeImage.vue'
import { useProjectStore } from '@/stores/project'
import { useMoleculeStore } from '@/stores/molecule'
import { listCategories } from '@/api/molecules'
import { listCatalysts } from '@/api/importer'
import { displayName, secondaryCode } from '@/utils/display'

const route = useRoute()
const router = useRouter()
const ps = useProjectStore()
const ms = useMoleculeStore()

const kw = ref('')
const menuKey = ref<string[]>(['molecules'])
const panels = ref(['all'])
const categories = ref<any[]>([])

// 催化剂专区状态（Task 12）
const catalysts = ref<any[]>([])
const catFilter = ref('all')
const catSort = ref('used_count')

function go(name: string) {
  router.push(`/p/${ps.current}/${name}`)
}

function openMol(m: any) {
  router.push(`/p/${ps.current}/molecules/${m.id}`)
}

// 点击催化剂 → 详情默认打开「分子关系」Tab
function openCatalyst(cat: any) {
  router.push(`/p/${ps.current}/molecules/${cat.id}?tab=relations`)
}

async function onSearch() {
  if (!kw.value.trim()) return
  router.push(`/p/${ps.current}/search?q=${encodeURIComponent(kw.value.trim())}`)
}

async function fetchCatalysts() {
  const { data } = await listCatalysts({ sort: catSort.value, filter: catFilter.value, limit: 100 })
  catalysts.value = data.data || []
}

// 项目切换后重取数据
watch(() => ps.current, () => {
  ms.page = 1
  ms.fetch()
  fetchCatalysts()
})

onMounted(async () => {
  // 路由里的 projectId 与 store 同步
  const pid = route.params.projectId as string
  if (pid && pid !== ps.current) {
    const p = ps.projects.find((x: any) => x.id === pid)
    ps.switchTo(pid, p?.name)
  }
  listCategories().then(({ data }) => { categories.value = data.data || [] })
  ms.fetch()
  fetchCatalysts()
})
</script>

<style scoped>
.header {
  display: flex; align-items: center; gap: 16px; padding: 0 16px;
  background: linear-gradient(90deg, #0f172a 0%, #1e293b 60%, #1e3a5f 100%);
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.25);
  z-index: 10;
}
.logo {
  color: #fff; font-weight: 600; font-size: 16px; white-space: nowrap; cursor: pointer;
  letter-spacing: 0.5px; transition: opacity 0.2s ease;
}
.logo:hover { opacity: 0.85; }
.menu { flex: 1; background: transparent; min-width: 0; }
.menu :deep(.ant-menu-item) { border-radius: 6px; margin: 0 2px; }
.menu :deep(.ant-menu-item-selected) { background: rgba(59, 130, 246, 0.35); }
.sider {
  border-right: 1px solid var(--c-border); overflow-y: auto;
  background: linear-gradient(180deg, #ffffff 0%, #f8fafc 100%) !important;
}
.sider :deep(.ant-collapse-header) { font-weight: 600; color: #1e293b; }
.content { overflow-y: auto; padding: 20px; }
.mol-card {
  display: flex; gap: 10px; padding: 8px; margin-bottom: 6px;
  border: 1px solid var(--c-border); border-radius: 8px; cursor: pointer; background: #fff;
  transition: border-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s ease;
}
.mol-card:hover {
  border-color: var(--c-primary);
  box-shadow: 0 2px 8px rgba(37, 99, 235, 0.15);
  transform: translateY(-1px);
}
.mol-card.active { border-color: var(--c-primary); background: #eff6ff; }
.mol-body { flex: 1; min-width: 0; }
.mol-name { font-weight: 600; font-size: 13px; }
.mol-code { color: #94a3b8; font-size: 12px; font-weight: 400; }
.mol-meta { color: #64748b; font-size: 12px; margin-top: 2px; }
</style>
