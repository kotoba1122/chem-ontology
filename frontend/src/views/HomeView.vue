<template>
  <div class="home">
    <a-typography-title :level="2">化学本体平台 · 项目选择</a-typography-title>
    <a-row :gutter="[16, 16]">
      <a-col v-for="p in store.projects" :key="p.id" :xs="24" :sm="12" :md="8" :lg="6">
        <a-card hoverable @click="enter(p)">
          <template #title>{{ p.name }}</template>
          <p>ID：{{ p.id }}</p>
          <p>模板：{{ p.template || '-' }}</p>
          <p style="color: #94a3b8; font-size: 12px">创建于 {{ p.created_at || '-' }}</p>
        </a-card>
      </a-col>
      <a-col :xs="24" :sm="12" :md="8" :lg="6">
        <a-card hoverable class="new-card" @click="open = true">
          <div class="new-inner">＋ 新建项目</div>
        </a-card>
      </a-col>
    </a-row>

    <a-modal v-model:open="open" title="新建项目" @ok="submit" :confirm-loading="saving">
      <a-form layout="vertical">
        <a-form-item label="项目 ID" required>
          <a-input v-model:value="form.id" placeholder="字母开头，如 lab-a" />
        </a-form-item>
        <a-form-item label="项目名称"><a-input v-model:value="form.name" /></a-form-item>
        <a-form-item label="模板">
          <a-select v-model:value="form.template" :options="[{ value: 'chem-basic', label: 'chem-basic（化学基础）' }]" />
        </a-form-item>
      </a-form>
    </a-modal>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { message } from 'ant-design-vue'
import { useProjectStore } from '@/stores/project'
import { createProject } from '@/api/importer'

const store = useProjectStore()
const router = useRouter()
const open = ref(false)
const saving = ref(false)
const form = reactive({ id: '', name: '', template: 'chem-basic' })

onMounted(() => store.fetchProjects())

function enter(p: any) {
  store.switchTo(p.id, p.name)
  router.push(`/p/${p.id}/molecules`)
}

async function submit() {
  if (!form.id.trim()) { message.warning('请填写项目 ID'); return }
  saving.value = true
  try {
    const { data } = await createProject({ ...form })
    if (data.ok) {
      message.success('项目已创建')
      open.value = false
      await store.fetchProjects()
    } else {
      message.error(data.error)
    }
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.home { max-width: 1100px; margin: 40px auto; padding: 0 24px; }
.new-card { border: 1px dashed #cbd5e1; text-align: center; }
.new-inner { padding: 32px 0; color: #2563eb; font-size: 16px; }
</style>
