<template>
  <div>
    <a-form layout="vertical">
      <a-form-item label="动作类型">
        <a-select v-model:value="actionId" :options="actionOptions" placeholder="选择动作" />
      </a-form-item>
      <template v-if="spec">
        <a-form-item v-for="p in spec.params" :key="p.name"
                     :label="p.label || p.name" :required="p.required">
          <a-select v-if="p.type==='object:molecule'" v-model:value="args[p.name]" show-search :filter-option="false" :options="molecules" @search="findMolecules" placeholder="按名称查找分子" />
          <a-select v-else-if="p.enum" v-model:value="args[p.name]"
                    :options="p.enum.map((v: string) => ({ value: v, label: v }))" allow-clear />
          <a-input-number v-else-if="p.type === 'number'" v-model:value="args[p.name]" style="width: 100%" />
          <a-input-number v-else-if="p.type === 'integer'" v-model:value="args[p.name]" :precision="0" style="width:100%" />
          <a-textarea v-else-if="p.type==='json' || p.items_type==='integer'" v-model:value="jsonArgs[p.name]" placeholder="JSON" />
          <a-select v-else-if="p.type === 'list'" v-model:value="args[p.name]" mode="tags" />
          <a-input-number v-else-if="p.type && p.type.startsWith('object:')"
                          v-model:value="args[p.name]" style="width: 100%" placeholder="对象 id（整数）" />
          <a-input v-else v-model:value="args[p.name]" :placeholder="p.hint || ''" />
        </a-form-item>
      </template>
    </a-form>
    <a-button type="primary" :disabled="!actionId" :loading="running" @click="run">执行</a-button>
    <pre v-if="result" class="action-result">{{ JSON.stringify(result, null, 2) }}</pre>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import { executeAction } from '@/api/ontology'
import {searchChemicals} from '@/api/importer'
import {watch} from 'vue'

const props = defineProps<{ actions: any[] }>()
const emit = defineEmits(['done'])

const actionId = ref<string>()
const args = reactive<Record<string, any>>({})
const running = ref(false)
const result = ref<any>(null)
const molecules=ref<any[]>([])
const jsonArgs=reactive<Record<string,string>>({})
async function findMolecules(q:string){const {data}=await searchChemicals({q});molecules.value=(data.data.items||[]).map((m:any)=>({value:m.id,label:m.display_name}))}
watch(actionId,()=>{Object.keys(args).forEach(k=>delete args[k]);Object.keys(jsonArgs).forEach(k=>delete jsonArgs[k]);result.value=null})

const actionOptions = computed(() =>
  props.actions.map((a) => ({ value: a.id, label: `${a.label}（${a.id}）` })))
const spec = computed(() => props.actions.find((a) => a.id === actionId.value))

async function run() {
  running.value = true
  result.value = null
  try {
    for(const [key,value] of Object.entries(jsonArgs)) args[key]=JSON.parse(value)
    const { data } = await executeAction(actionId.value!, args)
    result.value = data
    if (data.ok) {
      message.success('动作执行成功')
      emit('done', data.data)
    } else {
      message.error(data.error)
    }
  } catch (error) {
    if(error instanceof SyntaxError) message.error('参数 JSON 格式不正确')
  } finally {
    running.value = false
  }
}
</script>

<style scoped>
.action-result {
  margin-top: 12px; padding: 8px; background: #f8fafc;
  border: 1px solid #e2e8f0; border-radius: 6px; max-height: 240px; overflow: auto;
}
</style>
