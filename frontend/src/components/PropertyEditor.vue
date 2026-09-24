<template>
  <a-form :model="form" layout="vertical">
    <a-form-item label="属性名" name="prop_key" :rules="[{ required: true, message: '请输入属性名' }]">
      <a-input v-model:value="form.prop_key" :disabled="!!form.id" placeholder="如 熔点 / LogP" />
    </a-form-item>
    <a-form-item label="属性值" name="prop_value" :rules="[{ required: true, message: '请输入属性值' }]">
      <a-input v-model:value="form.prop_value" />
    </a-form-item>
    <a-row :gutter="12">
      <a-col :span="12">
        <a-form-item label="分组">
          <a-input v-model:value="form.group_name" placeholder="通用属性" />
        </a-form-item>
      </a-col>
      <a-col :span="12">
        <a-form-item label="数据类型">
          <a-select v-model:value="form.data_type" :options="dataTypeOptions" />
        </a-form-item>
      </a-col>
    </a-row>
    <a-row :gutter="12">
      <a-col :span="12">
        <a-form-item label="单位"><a-input v-model:value="form.unit" /></a-form-item>
      </a-col>
      <a-col :span="12">
        <a-form-item label="来源">
          <a-select v-model:value="form.source" :options="sourceOptions" allow-clear />
        </a-form-item>
      </a-col>
    </a-row>
    <a-form-item label="备注"><a-textarea v-model:value="form.remark" :rows="2" /></a-form-item>
  </a-form>
</template>

<script setup lang="ts">
import { reactive, watch } from 'vue'

const props = defineProps<{ modelValue: any }>()
const emit = defineEmits(['update:modelValue'])

const form = reactive<any>({ data_type: 'text', group_name: '通用属性', ...props.modelValue })

watch(form, () => emit('update:modelValue', { ...form }), { deep: true })
watch(() => props.modelValue, (v) => Object.assign(form, v))

const dataTypeOptions = ['text', 'number', 'range', 'bool', 'date', 'json', 'url']
  .map((v) => ({ value: v, label: v }))
const sourceOptions = ['实测', '文献', '计算', '供应商'].map((v) => ({ value: v, label: v }))
</script>
