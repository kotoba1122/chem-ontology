<template>
  <a-card size="small" :title="`${title}（${items.length}）`" style="margin-top: 8px">
    <div v-for="m in items" :key="m.id" style="display: flex; gap: 8px; align-items: center;
         padding: 6px 0; border-bottom: 1px solid #f0f0f0">
      <MoleculeImage :mol-id="m.id" :smiles="m.smiles" :width="60" :height="46" />
      <div>
        <router-link :to="`/p/${ps.current}/molecules/${m.id}`">
          {{ displayName(m) }}
        </router-link>
        <span v-if="m.coefficient && m.coefficient !== 1"
              style="color: #1d4ed8; font-size: 12px; margin-left: 6px">×{{ m.coefficient }}</span>
        <div style="color: #64748b; font-size: 12px">
          <ChemFormula v-if="m.formula" :src="m.formula" /><template v-else>-</template>
          <span v-if="secondaryCode(m)" style="color: #94a3b8"> · {{ m.code }}</span>
        </div>
      </div>
    </div>
    <a-empty v-if="!items.length" :image-style="{ height: '30px' }" description="" />
  </a-card>
</template>

<script setup lang="ts">
import MoleculeImage from '@/components/MoleculeImage.vue'
import ChemFormula from '@/components/ChemFormula.vue'
import { displayName, secondaryCode } from '@/utils/display'
import { useProjectStore } from '@/stores/project'
const ps = useProjectStore()
defineProps<{ title: string; items: any[] }>()
</script>
