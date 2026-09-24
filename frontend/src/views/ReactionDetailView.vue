<template>
  <div v-if="rxn">
    <a-card size="small" style="margin-bottom: 12px">
      <a-typography-title :level="4" style="margin: 0">
        反应 #{{ rxn.id }}
        <a-tag v-if="rxn.year">{{ rxn.year }}</a-tag>
        <a-tag v-if="rxn.yield_value != null" color="green">产率 {{ rxn.yield_value.toFixed(1) }}%</a-tag>
        <a-tag v-if="rxn.confidence != null" color="blue">置信度 {{ rxn.confidence.toFixed(2) }}</a-tag>
      </a-typography-title>

      <!-- 结构化化学方程式（下标/系数/箭头排版；参与物事实来源是 links） -->
      <div class="equation-box">
        <template v-if="hasEquation">
          <span v-for="(p, i) in eq.reactants" :key="'r' + i">
            <span v-if="i" class="eq-plus">+</span>
            <span class="eq-term">
              <span v-if="p.coefficient !== 1" class="eq-coef">{{ p.coefficient }}</span><ChemFormula :src="p.formula || p.name" />
            </span>
          </span>
          <span class="eq-arrow">
            →
            <span v-if="eq.catalysts.length || eq.conditions" class="eq-above">
              <template v-if="eq.conditions">{{ eq.conditions }}</template>
              <template v-else>{{ eq.catalysts.map((c: any) => c.name).join(', ') }}</template>
            </span>
          </span>
          <span v-for="(p, i) in eq.products" :key="'p' + i">
            <span v-if="i" class="eq-plus">+</span>
            <span class="eq-term">
              <span v-if="p.coefficient !== 1" class="eq-coef">{{ p.coefficient }}</span><ChemFormula :src="p.formula || p.name" />
            </span>
          </span>
          <span v-if="rxn.yield_value != null" class="eq-yield">（产率 {{ rxn.yield_value.toFixed(1) }}%）</span>
        </template>
        <template v-else>
          <span style="color: #94a3b8">暂无结构化方程式（参与物未关联分子式）</span>
        </template>
      </div>

      <!-- 原始反应串保留展示，不再作为主要显示 -->
      <a-collapse ghost>
        <a-collapse-panel key="raw" header="原始反应串（SMILES）">
          <code style="word-break: break-all; font-size: 12px">{{ rxn.original_equation || rxn.original_rxn }}</code>
        </a-collapse-panel>
      </a-collapse>
    </a-card>

    <a-row :gutter="16">
      <a-col :span="12">
        <ReactionMolGroup title="反应物" :items="rxn.molecules.has_reactant || []" />
        <ReactionMolGroup title="试剂" :items="rxn.molecules.has_reagent || []" />
        <ReactionMolGroup title="催化剂" :items="rxn.molecules.has_catalyst || []" />
      </a-col>
      <a-col :span="12">
        <ReactionMolGroup title="产物" :items="rxn.molecules.has_product || []" />
        <ReactionMolGroup title="溶剂" :items="rxn.molecules.has_solvent || []" />
        <a-card size="small" title="模板" style="margin-top: 8px">
          <div v-if="rxn.template">
            <code>{{ rxn.template.template_hash }}</code>
          </div>
          <a-empty v-else description="无模板" />
        </a-card>
        <a-card size="small" title="来源" style="margin-top: 8px">
          <div v-if="rxn.source">
            <a-tag>{{ rxn.source.source }}</a-tag>
            <a-tag>{{ rxn.source.patent_id }}</a-tag>
            <a-tag v-if="rxn.source.year">{{ rxn.source.year }}</a-tag>
          </div>
          <a-empty v-else description="无来源" />
        </a-card>
      </a-col>
    </a-row>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import http from '@/api/http'
import { useProjectStore } from '@/stores/project'
import ReactionMolGroup from '@/components/ReactionMolGroup.vue'
import ChemFormula from '@/components/ChemFormula.vue'

const route = useRoute()
const ps = useProjectStore()
const rxn = ref<any>(null)

const eq = computed(() => rxn.value?.equation_struct
  || { reactants: [], products: [], catalysts: [], reagents: [], conditions: '', equation: '' })
const hasEquation = computed(() => eq.value.reactants.length || eq.value.products.length)

async function load() {
  const { data } = await http.get(`/api/reactions/${route.params.id}`, {
    params: { project: ps.current }
  })
  if (data.ok) rxn.value = data.data
}
watch(() => route.params.id, load)
onMounted(load)
</script>

<style scoped>
.equation-box {
  margin-top: 10px; padding: 14px 16px;
  background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px;
  font-size: 17px; display: flex; align-items: center; flex-wrap: wrap; gap: 6px;
}
.eq-term { white-space: nowrap; }
.eq-coef { color: #1d4ed8; font-weight: 700; margin-right: 2px; }
.eq-plus { color: #94a3b8; margin: 0 6px; }
.eq-arrow {
  color: #475569; font-weight: 700; margin: 0 10px;
  position: relative; display: inline-flex; flex-direction: column; align-items: center;
  line-height: 1.1;
}
.eq-above { font-size: 11px; color: #b45309; font-weight: 500; }
.eq-yield { color: #16a34a; font-size: 13px; margin-left: 8px; }
</style>
