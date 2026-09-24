<template>
  <span class="chem-formula">
    <template v-for="(t, i) in tokens" :key="i">
      <sub v-if="t.kind === 'sub'">{{ t.text }}</sub>
      <sup v-else-if="t.kind === 'sup'">{{ t.text }}</sup>
      <span v-else-if="t.kind === 'coef'" class="chem-coef">{{ t.text }}</span>
      <span v-else-if="t.kind === 'arrow'" class="chem-arrow">{{ t.text }}</span>
      <span v-else-if="t.kind === 'plus'" class="chem-plus">+</span>
      <span v-else>{{ t.text }}</span>
    </template>
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { parseChem } from '@/utils/chemFormula'

const props = defineProps<{ src: string }>()
const tokens = computed(() => parseChem(props.src))
</script>

<style scoped>
.chem-formula { font-family: "Times New Roman", "STSong", serif; font-size: 1.05em; }
.chem-coef { color: #1d4ed8; font-weight: 600; margin-right: 1px; }
.chem-arrow { color: #475569; font-weight: 600; padding: 0 6px; }
.chem-plus { color: #94a3b8; padding: 0 4px; }
sub { font-size: 0.72em; }
sup { font-size: 0.72em; color: #b45309; }
</style>
