<template>
  <div class="data-room">
    <div class="page-header">
      <h2><el-icon :size="22"><FolderOpened /></el-icon> 资料室</h2>
    </div>

    <div class="tabs">
      <button v-for="tab in tabs" :key="tab.key" class="tab-btn" :class="{ active: activeTab === tab.key }" @click="activeTab = tab.key">
        <el-icon :size="14"><component :is="tab.icon" /></el-icon>
        {{ tab.label }}
      </button>
    </div>

    <!-- 项目 -->
    <div v-if="activeTab === 'projects'" class="tab-content">
      <div class="search-bar">
        <input v-model="searchQuery" class="search-input" placeholder="搜索项目..." />
      </div>
      <div v-if="loading" class="loading-text">加载中...</div>
      <div class="item-list" v-else>
        <div v-for="proj in filteredProjects" :key="proj.name" class="item-card" @click="selectedProject = proj">
          <div class="item-icon"><el-icon :size="28" color="#d86c5a"><Folder /></el-icon></div>
          <div class="item-body">
            <div class="item-title">{{ proj.name }}</div>
            <div class="item-meta">负责人: {{ proj.lead }} · 更新: {{ proj.last_update }}</div>
            <div class="progress-bar"><div class="progress-fill" :style="{ width: proj.progress + '%' }"></div></div>
          </div>
          <span class="item-tag">{{ proj.progress }}%</span>
        </div>
      </div>
    </div>

    <!-- 对话记录 -->
    <div v-if="activeTab === 'conversations'" class="tab-content">
      <div v-if="convLoading" class="loading-text">加载中...</div>
      <div class="item-list" v-else>
        <div v-for="agent in convAgents" :key="agent" class="item-card" @click="selectAgent(agent)">
          <div class="item-icon"><el-icon :size="28" color="#3b82f6"><ChatLineSquare /></el-icon></div>
          <div class="item-body">
            <div class="item-title">{{ agentLabels[agent] || agent }}</div>
            <div class="item-meta">{{ agent === 'boss' ? '主对话' : '子 Agent 对话' }}</div>
          </div>
          <span class="item-count">{{ agentCounts[agent] || 0 }} 条</span>
        </div>
      </div>
    </div>

    <!-- 记忆 -->
    <div v-if="activeTab === 'memory'" class="tab-content">
      <div class="mem-subtabs">
        <button v-for="st in memSubTabs" :key="st.key" class="mem-subtab" :class="{ active: memSubTab === st.key }" @click="memSubTab = st.key; loadMemory(st.key)">
          {{ st.label }}
        </button>
        <div class="mem-search">
          <input v-model="memSearchQuery" class="search-input" placeholder="搜索记忆..." @keydown.enter="searchMemory" />
          <button class="search-btn" @click="searchMemory">搜索</button>
        </div>
      </div>

      <!-- 长期记忆 -->
      <div v-if="memSubTab === 'longterm'">
        <div v-if="ltLoading" class="loading-text">加载中...</div>
        <div class="memory-list" v-else-if="ltMemories.length === 0">
          <div class="empty-text">暂无长期记忆</div>
        </div>
        <div class="memory-list" v-else>
          <div v-for="(m, i) in ltMemories" :key="i" class="memory-card" @click="selectedLT = m">
            <div class="mem-header"><span class="mem-trigger">{{ m.content?.slice(0, 60) }}</span></div>
            <div class="mem-meta">{{ m.metadata?.timestamp ? fmtTime(m.metadata.timestamp) : '' }}</div>
          </div>
        </div>
      </div>

      <!-- 经验记忆 -->
      <div v-if="memSubTab === 'experience'">
        <div v-if="expLoading" class="loading-text">加载中...</div>
        <div class="memory-list" v-else-if="experiences.length === 0">
          <div class="empty-text">暂无经验记忆</div>
        </div>
        <div class="memory-list" v-else>
          <div v-for="(m, i) in experiences" :key="i" class="memory-card" @click="selectedExp = m">
            <div class="mem-header">
              <span class="mem-trigger">{{ m.trigger?.slice(0, 40) }}</span>
              <span class="mem-conf" :class="confClass(m.confidence)">{{ (m.confidence * 100).toFixed(0) }}%</span>
              <button class="mem-del" @click.stop="deleteExp(m)" title="删除"><el-icon :size="12"><Close /></el-icon></button>
            </div>
            <div class="mem-preview">{{ m.action?.slice(0, 80) }}</div>
            <div class="mem-meta">{{ m.source || 'auto' }} · {{ m.status }} · {{ m.use_count || 0 }} 次使用</div>
          </div>
        </div>
      </div>

      <!-- 搜索结果 -->
      <div v-if="searchResults && memSubTab === 'search'" class="tab-content">
        <div v-if="!searchResults.long_term?.length && !searchResults.experiences?.length && !searchResults.conversations?.length" class="mem-count">无匹配结果</div>
        <div v-else>
          <div v-if="searchResults.long_term?.length" class="search-group">
            <div class="search-group-title">长期记忆</div>
            <div v-for="(m, i) in searchResults.long_term" :key="'lt'+i" class="memory-card" @click="selectedLT = m">
              <div class="mem-header"><span class="mem-trigger">{{ m.content?.slice(0, 60) }}</span></div>
            </div>
          </div>
          <div v-if="searchResults.experiences?.length" class="search-group">
            <div class="search-group-title">经验记忆</div>
            <div v-for="(m, i) in searchResults.experiences" :key="'exp'+i" class="memory-card" @click="selectedExp = m">
              <div class="mem-header"><span class="mem-trigger">{{ m.trigger?.slice(0, 40) }}</span><span class="mem-conf" :class="confClass(m.confidence)">{{ (m.confidence * 100).toFixed(0) }}%</span></div>
              <div class="mem-preview">{{ m.action?.slice(0, 60) }}</div>
            </div>
          </div>
          <div v-if="searchResults.conversations?.length" class="search-group">
            <div class="search-group-title">对话记忆</div>
            <div v-for="(m, i) in searchResults.conversations" :key="'conv'+i" class="memory-card" @click="selectedConvMsg = m">
              <div class="mem-header"><span class="mem-trigger">{{ (m.content || '').slice(0, 60) }}</span></div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 项目详情弹窗 -->
    <div v-if="selectedProject" class="overlay" @click.self="selectedProject = null">
      <div class="detail-panel">
        <div class="detail-header">
          <h3>{{ selectedProject.name }}</h3>
          <button class="close-btn" @click="selectedProject = null"><el-icon><Close /></el-icon></button>
        </div>
        <div class="detail-body">
          <div class="detail-section"><h4>进度</h4><div class="progress-bar large"><div class="progress-fill" :style="{ width: selectedProject.progress + '%' }"></div></div><span class="pct-text">{{ selectedProject.progress }}%</span></div>
          <div class="detail-section"><h4>文档</h4><div class="doc-list"><div v-for="doc in selectedProject.docs" :key="doc" class="doc-item"><el-icon :size="14"><Document /></el-icon> {{ doc }}</div></div></div>
          <div class="detail-section"><h4>团队</h4><div class="team-list"><span v-for="m in selectedProject.team" :key="m" class="team-tag">{{ m }}</span></div></div>
          <div class="detail-section"><h4>技术审阅</h4><p class="review-text">{{ selectedProject.review }}</p></div>
        </div>
      </div>
    </div>

    <!-- 对话记录详情弹窗 -->
    <div v-if="selectedConvAgent" class="overlay" @click.self="selectedConvAgent = null">
      <div class="detail-panel wide">
        <div class="detail-header">
          <h3>{{ agentLabels[selectedConvAgent] || selectedConvAgent }} 对话记录</h3>
          <button class="close-btn" @click="selectedConvAgent = null"><el-icon><Close /></el-icon></button>
        </div>
        <div class="detail-body conv-detail">
          <div v-for="(msg, i) in convMessages" :key="i" class="conv-msg" :class="msg.role">
            <div class="conv-role">{{ msg.role === 'user' ? '你' : agentLabels[selectedConvAgent] || selectedConvAgent }}</div>
            <div class="conv-content">{{ msg.content }}</div>
            <div class="conv-time">{{ fmtTime(msg.timestamp) }}</div>
          </div>
          <div v-if="convMessages.length === 0" class="loading-text">暂无记录</div>
        </div>
      </div>
    </div>

    <!-- 记忆详情弹窗 -->
    <div v-if="selectedExp" class="overlay" @click.self="selectedExp = null">
      <div class="detail-panel">
        <div class="detail-header">
          <h3>记忆详情</h3>
          <button class="close-btn" @click="selectedExp = null"><el-icon><Close /></el-icon></button>
        </div>
        <div class="detail-body">
          <div class="detail-section"><h4>触发词</h4><p>{{ selectedExp.trigger }}</p></div>
          <div class="detail-section"><h4>动作</h4><p>{{ selectedExp.action }}</p></div>
          <div class="detail-section"><h4>置信度</h4><span class="mem-conf" :class="confClass(selectedExp.confidence)">{{ (selectedExp.confidence * 100).toFixed(0) }}%</span></div>
          <div class="detail-section" v-if="selectedExp.params && Object.keys(selectedExp.params).length"><h4>参数</h4><pre>{{ JSON.stringify(selectedExp.params, null, 2) }}</pre></div>
          <div class="detail-section"><h4>元信息</h4><p>来源: {{ selectedExp.source }} · 状态: {{ selectedExp.status }} · 使用: {{ selectedExp.use_count || 0 }} 次</p></div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { FolderOpened, Folder, Close, Document, ChatLineSquare, Collection } from '@element-plus/icons-vue'

interface Project { name: string; progress: number; lead: string; last_update: string; docs: string[]; team: string[]; review: string }

const tabs = [
  { key: 'projects', label: '项目', icon: Folder },
  { key: 'conversations', label: '对话记录', icon: ChatLineSquare },
  { key: 'memory', label: '记忆', icon: Collection },
]
const activeTab = ref('projects')
const searchQuery = ref('')

// 项目
const projects = ref<Project[]>([])
const loading = ref(true)
const selectedProject = ref<Project | null>(null)
const filteredProjects = computed(() => {
  if (!searchQuery.value) return projects.value
  const q = searchQuery.value.toLowerCase()
  return projects.value.filter(p => p.name.toLowerCase().includes(q))
})

// 对话记录
const convAgents = ref<string[]>([])
const convLoading = ref(true)
const agentCounts = ref<Record<string, number>>({})
const agentLabels: Record<string, string> = { boss: '盘古(主对话)', secretary: '秘书', 'dev-a': '开发A', 'dev-b': '测试B', finance: '会计', security: '安保' }
const selectedConvAgent = ref<string | null>(null)
const convMessages = ref<any[]>([])

async function fetchConversations() {
  convLoading.value = true
  try {
    const res = await fetch('/api/conversations/agents')
    const data = await res.json()
    convAgents.value = data.agents || []
    const counts: Record<string, number> = {}
    for (const a of convAgents.value) {
      const r = await fetch(`/api/conversations?agent_id=${a}&limit=1`)
      const d = await r.json()
      counts[a] = d.total || 0
    }
    agentCounts.value = counts
  } catch {}
  convLoading.value = false
}

async function selectAgent(agent: string) {
  selectedConvAgent.value = agent
  try {
    const res = await fetch(`/api/conversations?agent_id=${agent}&limit=100`)
    const data = await res.json()
    // date_groups 格式: 按日期分组
    const allMsgs = data.date_groups?.flatMap((g: any) => g.messages) || []
    convMessages.value = allMsgs.reverse()
  } catch { convMessages.value = [] }
}

// ─── 记忆 ───
const memSubTabs = [
  { key: 'longterm', label: '长期记忆' },
  { key: 'experience', label: '经验记忆' },
]
const memSubTab = ref('longterm')
const memSearchQuery = ref('')
const searchResults = ref<any>(null)

// 对话记忆
const selectedConvMsg = ref<any>(null)

// 长期记忆
const ltMemories = ref<any[]>([])
const ltLoading = ref(false)
const selectedLT = ref<any>(null)

// 经验记忆
const experiences = ref<any[]>([])
const expLoading = ref(false)
const selectedExp = ref<any>(null)

async function loadMemory(tab: string) {
  if (tab === 'longterm') {
    ltLoading.value = true
    try {
      const res = await fetch('/api/memory/long-term')
      const data = await res.json()
      ltMemories.value = data.memories || []
    } catch {}
    ltLoading.value = false
  } else if (tab === 'experience') {
    expLoading.value = true
    try {
      const res = await fetch('/api/experiences')
      const data = await res.json()
      experiences.value = data.experiences || []
    } catch {}
    expLoading.value = false
  }
}

async function searchMemory() {
  const q = memSearchQuery.value.trim()
  if (!q) return
  memSubTab.value = 'search'
  searchResults.value = null
  try {
    const res = await fetch(`/api/memory/search?q=${encodeURIComponent(q)}`)
    searchResults.value = await res.json()
  } catch {}
}

async function deleteExp(m: any) {
  if (!confirm(`确定删除经验记忆「${m.trigger?.slice(0, 30)}」吗？`)) return
  try {
    await fetch(`/api/experiences?exp_id=${m.exp_id}`, { method: 'DELETE' })
    experiences.value = experiences.value.filter(e => e.exp_id !== m.exp_id)
  } catch {}
}

function confClass(c: number) {
  if (c >= 0.7) return 'high'
  if (c >= 0.4) return 'mid'
  return 'low'
}

function fmtTime(ts?: number) {
  if (!ts) return ''
  const d = new Date(ts * 1000)
  return `${d.getMonth()+1}/${d.getDate()} ${d.getHours()}:${String(d.getMinutes()).padStart(2,'0')}`
}

onMounted(() => {
  // 加载项目
  fetch('/api/projects').then(r=>r.json()).then(d=>{ projects.value = d.projects || []; loading.value = false }).catch(()=>{ loading.value = false })
  fetchConversations()
  loadMemory('longterm')
})
</script>

<style scoped>
.data-room { width:100%; height:100%; padding:24px; overflow-y:auto; color:#2c2c2c; box-sizing:border-box; }
.page-header { margin-bottom:16px; padding-right:50px; }
.page-header h2 { font-size:20px; display:flex; align-items:center; gap:8px; margin:0; }

/* ─── 标签页 ─── */
.tabs { display:flex; gap:4px; margin-bottom:16px; }
.tab-btn { display:flex; align-items:center; gap:6px; padding:8px 16px; border:none; background:#f5f0eb; border-radius:8px; cursor:pointer; font-size:13px; color:#6b7280; transition:all .15s; }
.tab-btn:hover { background:#e8e3de; }
.tab-btn.active { background:#d86c5a; color:white; font-weight:600; }
.tab-content { min-height:200px; }
.search-bar { margin-bottom:12px; }
.search-input { width:100%; max-width:300px; background:#f5f0eb; border:1px solid #d1ccc7; border-radius:8px; padding:8px 12px; color:#2c2c2c; font-size:13px; outline:none; box-sizing:border-box; }
.search-input:focus { border-color:#d86c5a; }
.loading-text { text-align:center; color:#9ca3af; font-size:13px; padding:24px; }

/* ─── 列表 ─── */
.item-list { display:flex; flex-direction:column; gap:8px; }
.item-card { display:flex; gap:12px; background:#fff; border:1px solid #e0dbd6; border-radius:10px; padding:12px 16px; cursor:pointer; transition:background .2s; align-items:center; }
.item-card:hover { background:#faf7f3; }
.item-icon { flex-shrink:0; display:flex; align-items:center; }
.item-body { flex:1; min-width:0; }
.item-title { font-weight:600; font-size:14px; margin-bottom:4px; }
.item-meta { font-size:12px; color:#9ca3af; }
.item-tag { font-size:12px; color:#d86c5a; font-weight:600; flex-shrink:0; }
.item-count { font-size:12px; color:#9ca3af; flex-shrink:0; }
.progress-bar { max-width:160px; height:5px; background:#e8e3de; border-radius:3px; overflow:hidden; margin-top:6px; }
.progress-bar.large { height:10px; max-width:none; margin-top:0; }
.progress-fill { height:100%; background:#d86c5a; border-radius:3px; transition:width .3s; }
.pct-text { font-size:12px; color:#9ca3af; margin-left:8px; }

/* ─── 弹窗 ─── */
.overlay { position:fixed; inset:0; background:rgba(0,0,0,0.3); display:flex; align-items:center; justify-content:center; z-index:1000; }
.detail-panel { width:500px; max-height:80vh; background:#fff; border:1px solid #e0dbd6; border-radius:16px; box-shadow:0 8px 32px rgba(0,0,0,0.1); overflow:hidden; }
.detail-panel.wide { width:640px; }
.detail-header { display:flex; align-items:center; justify-content:space-between; padding:16px 20px; border-bottom:1px solid #e8e3de; }
.detail-header h3 { font-size:16px; color:#2c2c2c; margin:0; }
.close-btn { background:none; border:none; color:#9ca3af; cursor:pointer; display:flex; align-items:center; padding:4px; border-radius:4px; }
.close-btn:hover { background:#f0ebe6; }
.detail-body { padding:20px; overflow-y:auto; max-height:calc(80vh - 60px); }
.detail-section { margin-bottom:16px; }
.detail-section h4 { font-size:13px; color:#9ca3af; margin:0 0 6px 0; }
.detail-section p { margin:0; font-size:13px; line-height:1.6; color:#2c2c2c; }
.doc-list { display:flex; flex-wrap:wrap; gap:6px; }
.doc-item { background:#f5f0eb; padding:4px 10px; border-radius:6px; font-size:12px; color:#2c2c2c; display:flex; align-items:center; gap:4px; }
.team-list { display:flex; flex-wrap:wrap; gap:6px; }
.team-tag { background:#fef2f0; padding:4px 10px; border-radius:6px; font-size:12px; color:#d86c5a; }
.review-text { background:#faf7f3; padding:12px; border-radius:8px; font-size:13px; line-height:1.6; border-left:3px solid #d86c5a; margin:0; }

/* ─── 对话详情 ─── */
.conv-detail { display:flex; flex-direction:column; gap:8px; }
.conv-msg { padding:8px 12px; border-radius:8px; background:#faf7f3; }
.conv-msg.user { background:#fef2f0; }
.conv-role { font-size:11px; color:#d86c5a; font-weight:600; margin-bottom:2px; }
.conv-msg.user .conv-role { color:#3b82f6; }
.conv-content { font-size:13px; line-height:1.5; color:#2c2c2c; white-space:pre-wrap; word-break:break-word; }
.conv-time { font-size:10px; color:#9ca3af; margin-top:2px; }

/* ─── 记忆子标签 ─── */
.mem-subtabs { display:flex; align-items:center; gap:4px; margin-bottom:12px; flex-wrap:wrap; }
.mem-subtab { padding:6px 14px; border:none; background:#f5f0eb; border-radius:6px; cursor:pointer; font-size:12px; color:#6b7280; transition:all .15s; }
.mem-subtab:hover { background:#e8e3de; }
.mem-subtab.active { background:#d86c5a; color:white; font-weight:600; }
.mem-search { display:flex; gap:4px; margin-left:auto; }
.mem-search .search-input { width:160px; padding:6px 10px; font-size:12px; }
.search-btn { padding:4px 12px; background:#d86c5a; color:white; border:none; border-radius:6px; cursor:pointer; font-size:12px; }
.search-btn:hover { background:#c45a48; }
.search-group { margin-bottom:16px; }
.search-group-title { font-size:13px; font-weight:600; color:#9ca3af; margin-bottom:8px; padding-left:4px; }

/* ─── 记忆卡片 ─── */
.memory-list { display:flex; flex-direction:column; gap:6px; }
.memory-card { background:#fff; border:1px solid #e0dbd6; border-radius:8px; padding:10px 14px; cursor:pointer; transition:background .2s; }
.memory-card:hover { background:#faf7f3; }
.mem-header { display:flex; align-items:center; gap:8px; margin-bottom:2px; }
.mem-trigger { font-weight:600; font-size:13px; flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.mem-conf { font-size:11px; padding:1px 8px; border-radius:6px; flex-shrink:0; }
.mem-conf.high { background:#f0fdf4; color:#22c55e; }
.mem-conf.mid { background:#fffbeb; color:#f59e0b; }
.mem-conf.low { background:#f5f5f5; color:#9ca3af; }
.mem-preview { font-size:12px; color:#6b7280; margin-bottom:2px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.mem-meta { font-size:11px; color:#9ca3af; }
.mem-del { background:none; border:none; color:#9ca3af; cursor:pointer; padding:2px; border-radius:3px; }
.mem-del:hover { color:#ef4444; background:#fef2f2; }
.mem-count { text-align:center; color:#9ca3af; padding:24px; font-size:13px; }
</style>
