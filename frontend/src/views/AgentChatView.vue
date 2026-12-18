<template>
  <div class="chat-page">
    <a-alert v-if="configured === false" type="warning" show-icon style="margin-bottom: 12px"
             message="未配置模型服务，请在 .env 中配置 LLM_API_KEY 或 DEEPSEEK_API_KEY 并重启后端" />

    <div class="messages" ref="msgBox">
      <div v-for="(m, i) in messages" :key="i" :class="['msg', m.role]">
        <template v-if="m.role === 'tool'">
          <a-collapse ghost>
            <a-collapse-panel :key="i" :header="`🔧 ${m.tool}（${m.ok ? '成功' : '失败'}）`">
              <pre>{{ JSON.stringify({ args: m.args, result: m.result }, null, 2) }}</pre>
            </a-collapse-panel>
          </a-collapse>
        </template>
        <template v-else>
          <div class="bubble">{{ m.content }}</div>
        </template>
      </div>
      <div v-if="running" class="msg assistant"><div class="bubble">思考中…</div></div>
    </div>

    <div class="input-bar">
      <a-textarea v-model:value="input" :rows="2" placeholder="例如：查找 C–N 偶联案例并比较条件，请说明证据与限制"
                  @keydown.enter.exact.prevent="send" />
      <a-button type="primary" :loading="running" :disabled="!input.trim()" @click="send">发送</a-button>
    </div>

    <!-- 危险动作二次确认 -->
    <a-modal :open="!!pendingConfirm" title="危险动作确认" @ok="confirmDanger" @cancel="pendingConfirm = null">
      <p>助手请求执行危险动作：</p>
      <pre>{{ JSON.stringify({ action: pendingConfirm?.action, args: pendingConfirm?.args }, null, 2) }}</pre>
      <p style="color: #ef4444">确认后将直接执行，是否继续？</p>
    </a-modal>

    <a-divider>历史运行</a-divider>
    <a-collapse>
      <a-collapse-panel v-for="run in runs" :key="run.run_id" :header="`${run.run_id} · ${run.ts} · ${run.steps.length} 步`">
        <a-timeline>
          <a-timeline-item v-for="(s, i) in run.steps" :key="i">
            <b>{{ s.tool_name }}</b>
            <pre style="font-size: 11px">{{ s.result_json }}</pre>
          </a-timeline-item>
        </a-timeline>
      </a-collapse-panel>
    </a-collapse>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import { llmConfig, agentStream, agentRuns } from '@/api/llm'

const configured = ref<boolean | null>(null)
const input = ref('')
const messages = ref<any[]>([])
const runs = ref<any[]>([])
const running = ref(false)
const pendingConfirm = ref<any>(null)
const msgBox = ref<HTMLElement>()

async function scrollBottom() {
  await nextTick()
  msgBox.value?.scrollTo({ top: msgBox.value.scrollHeight })
}

async function send() {
  const text = input.value.trim()
  if (!text) return
  messages.value.push({ role: 'user', content: text })
  input.value = ''
  running.value = true
  try {
    await agentStream({ message: text }, (event, payload) => {
      if (event === 'step') {
        messages.value.push({
          role: 'tool', tool: payload.tool, args: payload.args,
          ok: payload.result?.ok, result: payload.result,
        })
      } else if (event === 'requires_confirm') {
        pendingConfirm.value = payload
      } else if (event === 'done') {
        messages.value.push({ role: 'assistant', content: payload.answer })
      } else if (event === 'error') {
        messages.value.push({ role: 'assistant', content: '出错：' + payload.error })
      }
      scrollBottom()
    })
  } finally {
    running.value = false
    fetchRuns()
    scrollBottom()
  }
}

async function confirmDanger() {
  const c = pendingConfirm.value
  pendingConfirm.value = null
  running.value = true
  try {
    await agentStream({ message: '', confirm: c }, (event, payload) => {
      if (event === 'step') {
        messages.value.push({ role: 'tool', tool: payload.tool, args: payload.args, ok: payload.result?.ok, result: payload.result })
      } else if (event === 'done') {
        messages.value.push({ role: 'assistant', content: payload.answer })
      }
      scrollBottom()
    })
  } finally {
    running.value = false
    fetchRuns()
  }
}

async function fetchRuns() {
  const { data } = await agentRuns(10)
  runs.value = data.data || []
}

onMounted(async () => {
  const { data } = await llmConfig()
  configured.value = data.data?.configured
  fetchRuns()
})
</script>

<style scoped>
.chat-page { display: flex; flex-direction: column; height: calc(100vh - 96px); }
.messages { flex: 1; overflow-y: auto; padding: 8px; background: #fff; border: 1px solid var(--c-border); border-radius: 8px; }
.msg { margin-bottom: 8px; }
.msg.user { text-align: right; }
.bubble {
  display: inline-block; max-width: 70%; padding: 8px 12px; border-radius: 12px;
  background: #f1f5f9; text-align: left; white-space: pre-wrap;
}
.msg.user .bubble { background: #2563eb; color: #fff; }
.input-bar { display: flex; gap: 8px; margin-top: 8px; }
pre { background: #f8fafc; padding: 8px; border-radius: 6px; font-size: 12px; overflow: auto; }
</style>
