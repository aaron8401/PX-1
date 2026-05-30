<template>
  <div class="admin-room">
    <div class="page-header">
      <h2><el-icon :size="22"><Setting /></el-icon> 总务科</h2>
    </div>

    <div class="config-sections">

      <!-- 个人资料 -->
      <div class="card" id="guide-profile">
        <h3><el-icon><User /></el-icon> 个人资料</h3>
        <div class="profile-row">
          <span class="profile-label">你平时主要用我做什么？</span>
          <div class="identity-list-compact">
            <div v-for="item in identities" :key="item.id" class="id-opt" :class="{ selected: profileIdentity === item.id }" @click="profileIdentity = item.id; dirtyProfile = true">
              <span>{{ item.icon }}</span><span>{{ item.label }}</span>
            </div>
          </div>
          <button v-if="dirtyProfile" class="btn-save-sm" @click="saveProfile">保存</button>
        </div>
      </div>

      <!-- 备注信息 -->
      <div class="card">
        <h3><el-icon><EditPen /></el-icon> 备注信息</h3>
        <div class="desc-text">给 PX-1 记住一些关于你的信息，修改后即时生效。</div>
        <div class="md-editor">
          <textarea v-model="userContent" class="md-textarea" @input="dirtyUser = true"></textarea>
        </div>
        <button v-if="dirtyUser" class="btn-save-sm" @click="saveSoul">保存</button>
      </div>

      <!-- 模型配置 -->
      <div class="card" id="guide-models">
        <h3><el-icon><Cpu /></el-icon> 模型配置</h3>
        <div v-for="(model, i) in models" :key="model.id" class="model-item">
          <div class="model-header">
            <span class="model-name">{{ model.name }}</span>
            <label class="model-toggle">
              <input type="checkbox" v-model="model.enabled" @change="autoSave" />
              <span class="toggle-label" :class="{ active: model.enabled }">{{ model.enabled ? '已启用' : '已禁用' }}</span>
            </label>
            <button class="btn-delete" @click="deleteModel(i)" title="删除此模型"><el-icon :size="14"><Delete /></el-icon></button>
          </div>
          <div class="model-field"><label>API Key</label><input :type="showKey[i] ? 'text' : 'password'" v-model="model.api_key" :placeholder="model.api_key ? '已配置' : '必填'" class="config-input" @input="onEdit" /><button class="btn-eye" @click="toggleKey(i)"><el-icon :size="14"><View /></el-icon></button></div>
          <div class="model-field"><label>API 地址</label><input v-model="model.api_base" class="config-input" @input="onEdit" /></div>
          <div class="model-field"><label>模型名</label><input v-model="model.model" class="config-input" @input="onEdit" /></div>
          <div class="model-field">
            <label>提供商</label>
            <select v-model="model.provider" class="config-select" @change="onEdit">
              <option v-for="p in providers" :key="p.value" :value="p.value">{{ p.label }}</option>
            </select>
          </div>
        </div>
        <div class="add-model" @click="showAddModel = !showAddModel"><el-icon :size="14"><Plus /></el-icon> 添加模型</div>
        <div v-if="showAddModel" class="add-form">
          <div class="model-field"><label>提供商</label><select v-model="newModel.provider" class="config-select" @change="onProviderChange"><option v-for="p in providers" :key="p.value" :value="p.value">{{ p.label }}</option></select></div>
          <div class="model-field"><label>ID</label><input v-model="newModel.id" class="config-input" /></div>
          <div class="model-field"><label>名称</label><input v-model="newModel.name" class="config-input" /></div>
          <div class="model-field"><label>模型名</label><input v-model="newModel.model" class="config-input" /></div>
          <div class="model-field"><label>API 地址</label><input v-model="newModel.api_base" class="config-input" /></div>
          <div class="model-field"><label>API Key</label><input v-model="newModel.api_key" class="config-input" /></div>
          <div class="model-info">选择提供商后自动填充</div>
          <button class="btn-add-confirm" @click="confirmAdd">确认添加</button>
        </div>
        <div v-if="saveStatus" class="save-status" :class="saveStatus">{{ saveStatus === 'ok' ? '已保存' : '保存失败' }}</div>
        <button v-if="dirty" class="btn-save" @click="saveModels">保存配置</button>
      </div>

      <!-- 系统设置 + 存储状态 并排 -->
      <div class="card-row">
        <div class="card half">
          <h3><el-icon><Tools /></el-icon> 系统设置</h3>
          <div class="setting-item"><label>月预算上限</label><input v-model="monthlyBudget" type="number" class="config-input short" @blur="saveSettings" /> 元</div>
          <div class="setting-item"><label>Agent 空闲休眠</label><input v-model="idleSleep" type="number" class="config-input short" @blur="saveSettings" /> 分钟</div>
        </div>
        <div class="card half">
          <h3><el-icon><DataBoard /></el-icon> 存储状态</h3>
          <div class="storage-info">
            <div class="storage-item"><span>记忆库</span><span>{{ storage.memory }}</span></div>
            <div class="storage-item"><span>经验包</span><span>{{ storage.experiences }}</span></div>
            <div class="storage-item"><span>对话记录</span><span>{{ storage.conversations }}</span></div>
            <div class="storage-item"><span>配置文件</span><span>{{ storage.config }}</span></div>
          </div>
        </div>
      </div>

      <!-- 微信绑定 -->
      <div class="card" id="guide-wechat">
        <h3><el-icon><Message /></el-icon> 微信绑定</h3>
        <div class="wechat-status">
          <div class="wechat-info">
            <span class="wechat-indicator" :class="wechatConnected ? 'connected' : 'disconnected'"></span>
            <span>{{ wechatConnected ? '已连接' : '未连接' }}</span>
            <span v-if="wechatBotId" class="wechat-bot-id">机器人: {{ wechatBotId }}</span>
            <span class="wechat-msg-count">消息: {{ wechatMsgCount }} 条</span>
          </div>
          <div class="wechat-actions">
            <button v-if="!wechatConnected && !wechatLoggingIn" class="btn-wechat" @click="wechatLogin">扫码登录</button>
            <button v-if="wechatLoggingIn" class="btn-wechat loading" disabled>登录中...</button>
            <button v-if="wechatConnected" class="btn-wechat danger" @click="wechatLogout">断开</button>
          </div>
        </div>
        <div v-if="wechatQR" class="wechat-qr-area">
          <div class="qr-label">请使用微信扫描下方二维码登录</div>
          <pre class="qr-text">{{ wechatQR }}</pre>
          <div class="qr-hint">二维码 {{ qrAge }} 秒前生成</div>
        </div>
        <div v-if="wechatError" class="wechat-error">{{ wechatError }}</div>
        <div class="wechat-desc">微信对话将通过 wechat-adapter（端口 18081）中转，扫码登录后即可在微信中与 PX-1 对话。</div>
      </div>

    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, reactive, onUnmounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Setting, Cpu, Tools, DataBoard, Delete, Plus, View, User, Message } from '@element-plus/icons-vue'

interface ModelConfig { id: string; name: string; provider: string; api_base: string; api_key: string; model: string; context_window: number; max_tokens: number; enabled: boolean; vision: boolean }

const identities = [
  { id: 'coder', icon: '💻', label: '写代码、做项目' }, { id: 'writer', icon: '✍️', label: '写文章、做内容' },
  { id: 'learner', icon: '📚', label: '学知识、查资料' }, { id: 'designer', icon: '🎨', label: '画画、做设计' },
  { id: 'analyst', icon: '📊', label: '处理数据、做报表' }, { id: 'explorer', icon: '🔍', label: '我就是想试试' },
]

// 各身份对应的默认备注信息（选择身份后自动填充，用户可手动修改）
const IDENTITY_DEFAULT_NOTES: Record<string, string> = {
  coder: '我主要是做编程开发的，平时用 Python 和 TypeScript 比较多，希望你回答案时多给代码示例，技术细节要准确。',
  writer: '我平时写文章和做内容创作，希望你回复时注重文笔和逻辑，多给结构和思路建议。能帮我列大纲、提供素材、润色文字。',
  learner: '我主要是学习和查资料，希望你回复时要通俗易懂，多解释原理，少用专业术语。如果能举例子更好。',
  designer: '我平时做设计相关的工作，UI/UX、品牌视觉、创意方向都有涉及。希望你回复注重创意和视觉思维，多给灵感和方案。',
  analyst: '我经常处理数据和做报表，希望你回复注重数据准确性，多用表格和结构化展示。能用图表或代码处理数据最好。',
  explorer: '我刚接触这个工具，还不太清楚能做什么。希望你回复简洁友好，一步步引导我发现功能。',
}
const profileIdentity = ref('')
const dirtyProfile = ref(false)

const providers = ref([
  { value: 'deepseek', label: 'DeepSeek 深度求索', id: 'deepseek-chat', name: 'DeepSeek Chat', model: 'deepseek-chat', api_base: 'https://api.deepseek.com/v1', context_window: 128000, max_tokens: 8192, vision: false },
  { value: 'qwen', label: 'Qwen 通义千问', id: 'qwen-plus', name: '通义千问 Plus', model: 'qwen-plus', api_base: 'https://dashscope.aliyuncs.com/compatible-mode/v1', context_window: 131072, max_tokens: 8192, vision: false },
  { value: 'ernie', label: '文心一言', id: 'ernie-4.0', name: '文心一言 4.0', model: 'ernie-4.0', api_base: 'https://aip.baidubce.com/rpc/2.0/ai_custom/v1/wenxinworkshop/chat', context_window: 128000, max_tokens: 4096, vision: false },
  { value: 'glm', label: 'GLM 智谱清言', id: 'glm-4-plus', name: 'GLM-4-Plus', model: 'glm-4-plus', api_base: 'https://open.bigmodel.cn/api/paas/v4', context_window: 128000, max_tokens: 4096, vision: false },
  { value: 'minimax-m2.5', label: 'MiniMax M2.5', id: 'minimax-m2.5', name: 'MiniMax-M2.5', model: 'MiniMax-M2.5', api_base: 'https://api.minimax.chat/v1', context_window: 128000, max_tokens: 8192, vision: false },
  { value: 'minimax-m2.7', label: 'MiniMax M2.7', id: 'minimax-m2.7', name: 'MiniMax-M2.7', model: 'MiniMax-M2.7', api_base: 'https://api.minimax.chat/v1', context_window: 128000, max_tokens: 8192, vision: false },
  { value: 'moonshot', label: 'Moonshot 月之暗面', id: 'moonshot-v1-8k', name: 'Moonshot v1 8K', model: 'moonshot-v1-8k', api_base: 'https://api.moonshot.cn/v1', context_window: 8192, max_tokens: 4096, vision: false },
  { value: 'hunyuan', label: '混元大模型(腾讯)', id: 'hunyuan-turbo', name: '混元 Turbo', model: 'hunyuan-turbo', api_base: 'https://api.hunyuan.cloud.tencent.com/v1', context_window: 128000, max_tokens: 4096, vision: false },
  { value: 'step', label: 'Step 阶跃星辰', id: 'step-1-8k', name: 'Step-1 8K', model: 'step-1-8k', api_base: 'https://api.stepfun.com/v1', context_window: 8192, max_tokens: 4096, vision: false },
  { value: 'baichuan', label: '百川智能', id: 'baichuan4', name: '百川4', model: 'baichuan4', api_base: 'https://api.baichuan-ai.com/v1', context_window: 32768, max_tokens: 4096, vision: false },
  { value: 'openai', label: 'OpenAI', id: 'gpt-4o', name: 'GPT-4o', model: 'gpt-4o', api_base: 'https://api.openai.com/v1', context_window: 128000, max_tokens: 16384, vision: true },
  { value: 'anthropic', label: 'Anthropic Claude', id: 'claude-sonnet-4', name: 'Claude Sonnet 4', model: 'claude-sonnet-4-20250514', api_base: 'https://api.anthropic.com', context_window: 200000, max_tokens: 8192, vision: true },
  { value: 'openrouter', label: 'OpenRouter', id: 'openrouter-default', name: 'OpenRouter', model: 'openrouter/auto', api_base: 'https://openrouter.ai/api/v1', context_window: 128000, max_tokens: 4096, vision: false },
  { value: 'siliconflow', label: '硅基流动', id: 'siliconflow-default', name: '硅基流动', model: 'Pro/DeepSeek-V3', api_base: 'https://api.siliconflow.cn/v1', context_window: 128000, max_tokens: 8192, vision: false },
])

const models = ref<ModelConfig[]>([])
const showKey = ref<boolean[]>([])
const dirty = ref(false)
const saveStatus = ref<'ok' | 'error' | ''>('')
let saveTimer: ReturnType<typeof setTimeout> | null = null
const showAddModel = ref(false)
const newModel = ref({ id: '', name: '', provider: 'deepseek', api_base: 'https://api.deepseek.com/v1', api_key: '', model: '', context_window: 128000, max_tokens: 8192, enabled: true, vision: false })
const monthlyBudget = ref(200)
const idleSleep = ref(15)

// SOUL / USER
const userContent = ref('')
const dirtyUser = ref(false)

// 存储状态
const storage = reactive({ memory: '0 B', experiences: '0 B', conversations: '0 B', config: '0 B' })

// ─── 微信绑定 ───
const WECHAT_API = 'http://127.0.0.1:18081'
const wechatConnected = ref(false)
const wechatBotId = ref('')
const wechatMsgCount = ref(0)
const wechatLoggingIn = ref(false)
const wechatQR = ref('')
const wechatQRTime = ref(0)
const wechatError = ref('')
const qrAge = ref(0)
let wechatTimer: ReturnType<typeof setInterval> | null = null

async function wechatRefresh() {
  try {
    const res = await fetch(`${WECHAT_API}/status`)
    const data = await res.json()
    wechatConnected.value = !!data.connected
    wechatBotId.value = data.bot_id || ''
    wechatMsgCount.value = data.msg_count || 0
    wechatLoggingIn.value = data.login_in_progress || false
    if (data.has_qr) {
      const qrRes = await fetch(`${WECHAT_API}/qr`)
      if (qrRes.ok) {
        const qrData = await qrRes.json()
        wechatQR.value = qrData.qr || ''
        wechatQRTime.value = Date.now()
      }
    }
  } catch { /* 适配器未启动 */ }
}

async function wechatLogin() {
  wechatError.value = ''
  wechatQR.value = ''
  wechatQRTime.value = 0
  wechatLoggingIn.value = true
  try {
    const res = await fetch(`${WECHAT_API}/login`, { method: 'POST' })
    const data = await res.json()
    if (data.status === 'already_in_progress') return
  } catch (e: any) {
    wechatError.value = '微信适配器未启动，请先运行: cd wechat-adapter && node index.mjs'
    wechatLoggingIn.value = false
  }
}

async function wechatLogout() {
  try {
    await fetch(`${WECHAT_API}/logout`, { method: 'POST' })
    wechatConnected.value = false
    wechatBotId.value = ''
    wechatQR.value = ''
    wechatQRTime.value = 0
  } catch {}
}

function startWechatPoll() {
  wechatTimer = setInterval(() => {
    wechatRefresh()
    qrAge.value = wechatQRTime.value ? Math.floor((Date.now() - wechatQRTime.value) / 1000) : 0
  }, 2000)
}

function stopWechatPoll() {
  if (wechatTimer) { clearInterval(wechatTimer); wechatTimer = null }
}

onMounted(() => {
  wechatRefresh()
  startWechatPoll()
})

onUnmounted(() => {
  stopWechatPoll()
})

function onProviderChange() {
  const p = providers.value.find(x => x.value === newModel.value.provider)
  if (!p) return
  Object.assign(newModel.value, { id: p.id, name: p.name, model: p.model, api_base: p.api_base, context_window: p.context_window, max_tokens: p.max_tokens, vision: p.vision })
}

async function fetchModels() {
  try {
    const res = await fetch('/api/models')
    const data = await res.json()
    models.value = (data.models || []).map((m: ModelConfig) => ({ ...m, context_window: m.context_window ?? 128000, max_tokens: m.max_tokens ?? 8192, vision: m.vision ?? false }))
    showKey.value = models.value.map(() => false)
  } catch {}
}

async function loadProfile() {
  try {
    const [profileRes, soulRes, statusRes] = await Promise.all([
      fetch('/api/profile'), fetch('/api/soul'), fetch('/api/status'),
    ])
    const profile = await profileRes.json()
    if (profile.identity) profileIdentity.value = profile.identity
    const soul = await soulRes.json()
    userContent.value = soul.user || ''
    const status = await statusRes.json()
    if (status.storage) {
      storage.memory = status.storage.memory || '0 B'
      storage.experiences = status.storage.experiences || '0 B'
      storage.config = status.storage.config || '0 B'
    }
    // 对话记录大小从 API 获取
    const convRes = await fetch('/api/conversations?limit=1')
    const convData = await convRes.json()
    storage.conversations = `${convData.total} 条`
    // 加载系统设置
    try {
      const settingsRes = await fetch('/api/settings')
      const settings = await settingsRes.json()
      monthlyBudget.value = settings.monthly_budget ?? 200
      idleSleep.value = settings.idle_sleep_minutes ?? 15
    } catch {}
  } catch {}
}

async function saveProfile() {
  try {
    await fetch('/api/profile', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ identity: profileIdentity.value }) })
    dirtyProfile.value = false
    // 选择身份后自动填充默认备注（用户可修改）
    const defaultNote = IDENTITY_DEFAULT_NOTES[profileIdentity.value]
    if (defaultNote && !userContent.value.trim()) {
      userContent.value = defaultNote
      dirtyUser.value = true
    }
  } catch { alert('保存失败') }
}

async function saveSettings() {
  try {
    await fetch('/api/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ monthly_budget: monthlyBudget.value, idle_sleep_minutes: idleSleep.value }),
    })
  } catch {}
}

async function saveSoul() {
  try {
    // 只保存用户信息（备注），SOUL 由系统管理
    await fetch('/api/soul', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ soul: '', user: userContent.value }) })
    dirtyUser.value = false
  } catch { alert('保存失败') }
}

function toggleKey(i: number) { showKey.value[i] = !showKey.value[i] }
function onEdit() { dirty.value = true; saveStatus.value = ''; if (saveTimer) clearTimeout(saveTimer) }
function autoSave() { dirty.value = true; saveModels() }

async function saveModels() {
  if (!dirty.value) return
  try {
    const res = await fetch('/api/models/save', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ models: models.value }) })
    const data = await res.json()
    saveStatus.value = data.status === 'ok' ? 'ok' : 'error'
    if (data.status === 'ok') dirty.value = false
  } catch { saveStatus.value = 'error' }
  if (saveTimer) clearTimeout(saveTimer)
  saveTimer = setTimeout(() => { saveStatus.value = '' }, 2000)
}

async function confirmAdd() {
  const m = newModel.value
  if (!m.id || !m.name) return
  try {
    const res = await fetch('/api/models/add', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model: { ...m, enabled: true } }) })
    const data = await res.json()
    if (data.status === 'ok') {
      await fetchModels(); showAddModel.value = false
      const dp = providers.value.find(x => x.value === m.provider) || providers.value[0]
      newModel.value = { id: dp.id, name: dp.name, provider: dp.value, api_base: dp.api_base, api_key: '', model: dp.model, context_window: dp.context_window, max_tokens: dp.max_tokens, enabled: true, vision: dp.vision }
    } else { alert(data.message || '添加失败') }
  } catch { alert('网络错误') }
}

async function deleteModel(index: number) {
  const m = models.value[index]
  if (!confirm(`确定删除模型「${m.name}」吗？`)) return
  try {
    const res = await fetch('/api/models/delete', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model_id: m.id }) })
    const data = await res.json()
    if (data.status === 'ok') { models.value.splice(index, 1); showKey.value.splice(index, 1); dirty.value = true }
    else { alert(data.message || '删除失败') }
  } catch { alert('网络错误') }
}

onMounted(() => { fetchModels(); loadProfile() })

// 监听路由参数变化，引导高亮
const route = useRoute()
watch(() => route.query, () => { checkGuideHighlight() }, { immediate: true })

// 检查引导高亮，从 URL 参数获取目标，高亮后自动清除参数
function checkGuideHighlight() {
  const target = (route.query as any).guide || ''
  if (!target) return
  // 高亮后清除参数，防止刷新后残留
  const cleanUrl = window.location.hash.split('?')[0]
  window.history.replaceState(null, '', cleanUrl)
  setTimeout(() => {
    const el = document.getElementById(target)
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' })
      el.classList.add('guide-highlight')
      setTimeout(() => el.classList.remove('guide-highlight'), 3000)
    }
  }, 300)
}
</script>

<style scoped>
.admin-room { width:100%; height:100%; padding:24px; overflow-y:auto; color:#2c2c2c; box-sizing:border-box; }
.page-header { margin-bottom:24px; padding-right:50px; }
.page-header h2 { font-size:20px; display:flex; align-items:center; gap:8px; margin:0; }
.config-sections { display:flex; flex-direction:column; gap:16px; }
.card { background:#fff; border:1px solid #e0dbd6; border-radius:12px; padding:20px; }
.card h3 { font-size:14px; margin:0 0 16px 0; color:#9ca3af; display:flex; align-items:center; gap:6px; }
.desc-text { font-size:12px; color:#9ca3af; margin-bottom:8px; }

/* 个人资料 */
.profile-row { display:flex; flex-direction:column; gap:10px; }
.profile-label { font-size:13px; color:#4a4a4a; font-weight:500; }
.identity-list-compact { display:flex; flex-wrap:wrap; gap:6px; }
.id-opt { display:flex; align-items:center; gap:5px; padding:6px 12px; border:1px solid #e0dbd6; border-radius:8px; cursor:pointer; font-size:13px; color:#4a4a4a; background:#faf7f3; transition:all .15s; }
.id-opt.selected { border-color:#d86c5a; background:#fef2f0; color:#d86c5a; font-weight:600; }
.btn-save-sm { background:#d86c5a; color:white; border:none; border-radius:6px; padding:6px 16px; font-size:13px; cursor:pointer; align-self:flex-start; margin-top:8px; }
.btn-save-sm:hover { background:#c45a48; }
.desc-text { font-size:12px; color:#9ca3af; margin-bottom:12px; }

/* ─── 字段组 ─── */
.field-group { margin-bottom:10px; }
.field-row { display:flex; align-items:center; gap:10px; margin-bottom:8px; }
.field-label { font-size:13px; color:#4a4a4a; font-weight:500; width:80px; flex-shrink:0; }
.field-input { flex:1; background:#f5f0eb; border:1px solid #e0dbd6; border-radius:8px; padding:8px 12px; color:#2c2c2c; font-size:14px; outline:none; }
.field-input:focus { border-color:#d86c5a; }

/* ─── 并排卡片 ─── */
.card-row { display:flex; gap:16px; }
.card.half { flex:1; min-width:0; }

/* ─── Markdown 编辑器 ─── */
.md-editor { border:1px solid #e0dbd6; border-radius:10px; overflow:hidden; background:#faf7f3; }
.md-editor:focus-within { border-color:#d86c5a; }
.md-textarea { width:100%; min-height:200px; border:none; background:transparent; padding:12px; color:#2c2c2c; font-size:13px; font-family:ui-monospace,SFMono-Regular,monospace; line-height:1.7; resize:vertical; outline:none; box-sizing:border-box; }

/* 模型配置 */
.model-item { margin-bottom:16px; padding-bottom:12px; border-bottom:1px solid #f0ebe6; }
.model-item:last-child { margin-bottom:8px; border-bottom:none; padding-bottom:0; }
.model-header { display:flex; align-items:center; gap:8px; margin-bottom:10px; }
.model-name { font-weight:bold; font-size:14px; flex:1; }
.model-toggle { display:flex; align-items:center; gap:6px; cursor:pointer; }
.model-toggle input { display:none; }
.toggle-label { font-size:11px; color:#9ca3af; padding:2px 8px; border-radius:6px; background:#f5f0eb; }
.toggle-label.active { color:#22c55e; background:#f0fdf4; }
.btn-delete { background:none; border:none; color:#9ca3af; cursor:pointer; display:flex; align-items:center; padding:4px; border-radius:4px; }
.btn-delete:hover { color:#ef4444; background:#fef2f2; }
.model-field { display:flex; align-items:center; gap:8px; margin-bottom:6px; }
.model-field label { width:70px; font-size:12px; color:#9ca3af; flex-shrink:0; }
.config-input { flex:1; background:#f5f0eb; border:1px solid #d1ccc7; border-radius:6px; padding:6px 10px; color:#2c2c2c; font-size:13px; outline:none; }
.config-input.short { max-width:80px; }
.config-input:focus { border-color:#d86c5a; }
.config-select { background:#f5f0eb; border:1px solid #d1ccc7; border-radius:6px; padding:6px 10px; color:#2c2c2c; font-size:13px; outline:none; }
.btn-eye { background:none; border:none; color:#9ca3af; cursor:pointer; display:flex; align-items:center; padding:4px; }
.model-info { font-size:11px; color:#9ca3af; margin-top:4px; }
.add-model { color:#d86c5a; font-size:13px; cursor:pointer; padding:8px 0; display:flex; align-items:center; gap:4px; }
.add-model:hover { color:#c45a48; }
.add-form { background:#faf7f3; border:1px solid #e0dbd6; border-radius:8px; padding:14px; margin-bottom:12px; }
.btn-add-confirm { background:#d86c5a; color:white; border:none; border-radius:6px; padding:8px 20px; cursor:pointer; font-size:13px; margin-top:8px; }
.btn-add-confirm:hover { background:#c45a48; }
.save-status { font-size:12px; padding:4px 0; }
.save-status.ok { color:#22c55e; }
.save-status.error { color:#ef4444; }
.btn-save { background:#22c55e; color:white; border:none; border-radius:6px; padding:8px 20px; cursor:pointer; font-size:13px; }
.btn-save:hover { background:#16a34a; }

.setting-item { display:flex; align-items:center; gap:8px; margin-bottom:12px; font-size:13px; }
.setting-item label { width:120px; color:#9ca3af; }

.storage-info { display:flex; flex-direction:column; gap:8px; }
.storage-item { display:flex; justify-content:space-between; font-size:13px; color:#9ca3af; }

/* ─── 微信绑定 ─── */
.wechat-status { display:flex; justify-content:space-between; align-items:center; }
.wechat-info { display:flex; align-items:center; gap:10px; font-size:13px; }
.wechat-indicator { width:8px; height:8px; border-radius:50%; display:inline-block; }
.wechat-indicator.connected { background:#4caf50; }
.wechat-indicator.disconnected { background:#9ca3af; }
.wechat-bot-id { color:#9ca3af; font-size:12px; }
.wechat-msg-count { color:#9ca3af; font-size:12px; }
.wechat-actions { display:flex; gap:8px; }
.btn-wechat { padding:6px 14px; border:none; border-radius:6px; font-size:13px; cursor:pointer; background:#07c160; color:white; }
.btn-wechat:hover { background:#06ad56; }
.btn-wechat.loading { background:#9ca3af; cursor:default; }
.btn-wechat.danger { background:#ef4444; }
.btn-wechat.danger:hover { background:#dc2626; }
.wechat-qr-area { margin-top:12px; padding:12px; background:#faf7f3; border-radius:8px; text-align:center; }
.qr-label { font-size:12px; color:#2c2c2c; margin-bottom:8px; }
.qr-text { font-size:10px; color:#6b7280; background:#fff; padding:8px; border-radius:4px; word-break:break-all; max-height:300px; overflow-y:auto; font-family:monospace; white-space:pre-wrap; }
.qr-hint { font-size:11px; color:#9ca3af; margin-top:4px; }
.wechat-error { margin-top:8px; padding:8px 12px; background:#fef2f0; color:#ef4444; border-radius:6px; font-size:12px; }
.wechat-desc { margin-top:8px; font-size:11px; color:#9ca3af; }

/* ─── 新手引导高亮 ─── */
.guide-highlight {
  animation: guideFlash 2s ease;
  border-radius: 12px;
}
@keyframes guideFlash {
  0%, 100% { box-shadow: none; }
  20%, 80% { box-shadow: 0 0 0 3px #d86c5a, 0 0 20px rgba(216,108,90,0.2); }
}
</style>
