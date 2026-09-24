<template>
  <div>
    <a-row :gutter="16">
      <a-col v-for="card in cards" :key="card.label" :xs="12" :md="4">
        <a-card size="small">
          <a-statistic :title="card.label" :value="card.value" />
        </a-card>
      </a-col>
    </a-row>

    <a-card title="最近更新的分子" style="margin-top: 16px" size="small">
      <a-list :data-source="recentMolecules" size="small">
        <template #renderItem="{ item }">
          <a-list-item>
            <a-list-item-meta>
              <template #avatar>
                <MoleculeImage :mol-id="item.id" :smiles="item.smiles" :width="60" :height="46" />
              </template>
              <template #title>
                <router-link :to="`/p/${ps.current}/molecules/${item.id}`">
                  {{ displayName(item) }}
                </router-link>
                <a-tag :bordered="false">{{ item.category }}</a-tag>
                <span v-if="secondaryCode(item)" style="color: #94a3b8; font-size: 12px">{{ item.code }}</span>
              </template>
              <template #description>
                {{ item.formula || '-' }}
              </template>
            </a-list-item-meta>
            <template #actions>
              <a @click="viewNetwork(item)">查看网络</a>
            </template>
          </a-list-item>
        </template>
      </a-list>
      <a-empty v-if="!recentMolecules.length" description="暂无分子" />
    </a-card>

    <!-- 全库图谱：手动加载（数据量大），支持「只显示分子」开关 -->
    <a-card title="全库图谱" style="margin-top: 16px" size="small">
      <template #extra>
        <a-space v-if="graphLoaded">
          <a-button size="small" @click="graphRef?.reLayout()">重排</a-button>
          <a-button size="small" @click="graphRef?.fit()">适配</a-button>
        </a-space>
      </template>
      <div v-if="!graphLoaded" style="text-align: center; padding: 60px 0">
        <a-space direction="vertical" :size="12">
          <a-checkbox v-model:checked="onlyMolecules">只显示分子</a-checkbox>
          <a-button type="primary" size="large" :loading="graphLoading" @click="loadGraph">
            加载全库图谱
          </a-button>
          <div style="color: #94a3b8">数据量较大，约需 3-10 秒</div>
        </a-space>
      </div>
      <ForceGraph v-else ref="graphRef" :data="graphData" :height="560" :on-node-click="onNodeClick" />
    </a-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import MoleculeImage from '@/components/MoleculeImage.vue'
import ForceGraph from '@/components/ForceGraph.vue'
import { getStats, listMolecules, getGraph } from '@/api/molecules'
import { useProjectStore } from '@/stores/project'
import { displayName, secondaryCode } from '@/utils/display'

const router = useRouter()
const ps = useProjectStore()
const cards = ref<any[]>([])
const recentMolecules = ref<any[]>([])
// 全库图谱：手动加载
const graphData = ref({ nodes: [], edges: [] })
const graphRef = ref<InstanceType<typeof ForceGraph>>()
const graphLoaded = ref(false)
const graphLoading = ref(false)
const onlyMolecules = ref(false)

async function loadStats() {
  const { data } = await getStats()
  const s = data.data
  cards.value = [
    { label: '分子', value: s.molecules },
    { label: '反应', value: s.reactions },
    { label: '模板', value: s.templates },
    { label: '来源', value: s.sources },
    { label: '链接', value: s.links },
    { label: '属性', value: s.properties },
  ]
}

async function loadRecent() {
  const { data } = await listMolecules({ size: 20, sort: 'updated_at', order: 'desc' })
  recentMolecules.value = data.data.items || []
}

function viewNetwork(m: any) {
  router.push(`/p/${ps.current}/molecules/${m.id}?tab=graph`)
}

async function loadGraph() {
  graphLoading.value = true
  try {
    const types = onlyMolecules.value ? 'reaction' : 'reaction,template,source'
    const g = await getGraph({ scope: 'all', types, limit: 15 })
    graphData.value = g.data.data
    graphLoaded.value = true
  } finally {
    graphLoading.value = false
  }
}

function onNodeClick(n: any) {
  if (n.type === 'molecule') router.push(`/p/${ps.current}/molecules/${n.mol_id}`)
  else if (n.type === 'reaction' && n.reaction_id)
    router.push(`/p/${ps.current}/reactions/${n.reaction_id}`)
}

watch(() => ps.current, () => {
  graphLoaded.value = false
  graphData.value = { nodes: [], edges: [] }
  loadStats()
  loadRecent()
})
onMounted(() => {
  loadStats()
  loadRecent()
})
</script>
