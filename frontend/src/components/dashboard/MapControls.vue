<template>
  <form class="tn-stack" @submit.prevent="connect">
    <div class="tn-line">
      <h3>模型连接</h3>
      <span class="tn-status" v-if="session">已有会话</span>
    </div>
    <p class="tn-muted">连接时只检查文本请求。首批判读返回后，可在证据面板核对图像能力。</p>
    <label>服务商
      <select v-model="provider" @change="changeProvider">
        <option value="dashscope">阿里云百炼</option><option value="deepseek">DeepSeek</option>
        <option value="moonshot">Moonshot</option><option value="custom">OpenAI 兼容服务</option>
      </select>
    </label>
    <label>接口地址<input type="url" v-model.trim="url" required /></label>
    <label>模型
      <select v-model="model">
        <option v-for="name in available" :key="name">{{ name }}</option>
        <option value="custom-model">自定义模型</option>
      </select>
    </label>
    <label v-if="model === 'custom-model'">模型名称<input required v-model.trim="other" /></label>
    <label>API 密钥<input type="password" autocomplete="off" required v-model.trim="key" /></label>
    <label>并发数<input type="number" min="1" max="16" v-model.number="workers" required /></label>
    <button class="tn-outline" :disabled="connecting || !key">{{ connecting ? '连接中…' : '连接并使用此模型' }}</button>
    <span role="alert" v-if="error" class="tn-amber">{{ error }}</span>
    <span v-else-if="message" role="status">{{ message }}</span>
  </form>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import axios from 'axios'
import { service, failure, accountHeaders } from '@/shared/http/client'

const PROVIDER_PRESETS: Record<string, { baseUrl: string; models: string[] }> = {
  dashscope: { baseUrl: 'https://dashscope.aliyuncs.com/compatible-mode/v1', models: ['qwen3.6-plus', 'qwen-vl-max', 'qwen-vl-plus'] },
  deepseek: { baseUrl: 'https://api.deepseek.com', models: ['deepseek-v4-pro', 'deepseek-v4-flash'] },
  moonshot:  { baseUrl: 'https://api.moonshot.cn/v1',  models: ['kimi-k3', 'kimi-k2.7-code', 'kimi-k2.7-code-highspeed', 'kimi-k2.6'] },
  custom:   { baseUrl: '', models: ['gpt-4o', 'gpt-4o-mini', 'claude-3-5-sonnet-20241022'] },
}
const controller = new AbortController()
onBeforeUnmount(() => controller.abort())
const session = defineModel<string>({ required: true })
const provider = ref('dashscope')
const available = computed(() => PROVIDER_PRESETS[provider.value]!.models)
const url = ref(PROVIDER_PRESETS[provider.value]!.baseUrl)
const model = ref(available.value[0]!), other = ref(''), workers = ref(4)
const key = ref(''), message = ref(''), error = ref(''), connecting = ref(false)
function changeProvider() {
  url.value = PROVIDER_PRESETS[provider.value]!.baseUrl
  model.value = available.value[0]!
}
// A credential typed for one endpoint should not follow a change of endpoint.
watch(url, () => { key.value = '' })
watch([url, model, other, key, workers], () => {
  message.value = ''
  session.value = ''
  localStorage.removeItem('terrainav_session_token')
})
async function connect() {
  if (!key.value || connecting.value) return
  const payload = { api_key: key.value, base_url: url.value,
    model: model.value === 'custom-model' ? other.value : model.value, max_workers: workers.value }
  error.value = message.value = ''
  connecting.value = true
  try {
    const { data } = await axios.post(service + '/api/init', payload, { headers: accountHeaders(), timeout: 60000, signal: controller.signal })
    if (!data.success || !data.session_token) throw new Error(data.error || '未取得会话')
    if (url.value !== payload.base_url || key.value !== payload.api_key ||
        (model.value === 'custom-model' ? other.value : model.value) !== payload.model ||
        workers.value !== payload.max_workers) return
    session.value = data.session_token
    localStorage.setItem('terrainav_session_token', data.session_token)
    localStorage.removeItem('terrainav_api_key')
    message.value = data.message || '已连接'
  } catch (err) { error.value = failure(err) }
  finally { connecting.value = false }
}
</script>
