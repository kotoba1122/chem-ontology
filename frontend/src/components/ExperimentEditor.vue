<template>
  <a-form :model="form" layout="vertical">
    <a-form-item label="实验标题" name="title" :rules="[{ required: true, message: '请输入标题' }]">
      <a-input v-model:value="form.title" />
    </a-form-item>
    <a-row :gutter="12">
      <a-col :span="8">
        <a-form-item label="类型">
          <a-select v-model:value="form.exp_type"
                    :options="['合成', '表征', '纯化', '测试', '计算', '其它'].map((v) => ({ value: v, label: v }))" />
        </a-form-item>
      </a-col>
      <a-col :span="8">
        <a-form-item label="状态">
          <a-select v-model:value="form.status"
                    :options="['计划', '进行中', '完成', '失败'].map((v) => ({ value: v, label: v }))" />
        </a-form-item>
      </a-col>
      <a-col :span="8">
        <a-form-item label="产率 %" name="yield_value" :rules="[{ validator: checkYield }]">
          <a-input-number v-model:value="form.yield_value" :min="0" :max="100" style="width: 100%" />
        </a-form-item>
      </a-col>
    </a-row>
    <a-row :gutter="12">
      <a-col :span="12"><a-form-item label="操作人"><a-input v-model:value="form.operator" /></a-form-item></a-col>
      <a-col :span="12"><a-form-item label="实验室"><a-input v-model:value="form.lab" /></a-form-item></a-col>
    </a-row>
    <a-form-item label="实验目的"><a-textarea v-model:value="form.goal" :rows="2" /></a-form-item>
    <a-form-item label="物料与用量"><a-textarea v-model:value="form.materials" :rows="2" /></a-form-item>
    <a-form-item label="实验步骤"><a-textarea v-model:value="form.procedure" :rows="3" /></a-form-item>
    <a-form-item label="关键条件"><a-textarea v-model:value="form.conditions" :rows="2" /></a-form-item>
    <a-form-item label="实验结果"><a-textarea v-model:value="form.result" :rows="2" /></a-form-item>
    <a-form-item label="结论"><a-textarea v-model:value="form.conclusion" :rows="2" /></a-form-item>
    <a-form-item label="附件"><a-input v-model:value="form.attachment" placeholder="路径 / 外链" /></a-form-item>
  </a-form>
</template>

<script setup lang="ts">
import { reactive, watch } from 'vue'

const props = defineProps<{ modelValue: any }>()
const emit = defineEmits(['update:modelValue'])

const form = reactive<any>({ exp_type: '合成', status: '计划', ...props.modelValue })
watch(form, () => emit('update:modelValue', { ...form }), { deep: true })
watch(() => props.modelValue, (v) => Object.assign(form, v))

// 产率 0-100 校验（与后端动作规则一致）
function checkYield(_rule: any, value: any) {
  if (value == null || value === '') return Promise.resolve()
  if (value < 0 || value > 100) return Promise.reject('产率应在 0-100 之间')
  return Promise.resolve()
}
</script>
