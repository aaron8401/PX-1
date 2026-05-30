<template>
  <div class="agent-dashboard">
    <div class="status-bar">
      <div class="bar-left">
        <span class="bar-project">PX-1 v1.0.0</span>
        <span class="bar-dot">·</span>
        <span class="bar-agent-online">在线 {{ onlineCount }}/{{ agents.length }}</span>
        <span class="bar-dot">·</span>
        <span class="bar-stat">今日任务 {{ todayDone }}/{{ todayTotal }}</span>
        <span class="bar-success">{{ pct }}% 完成</span>
        <span class="bar-dot">·</span>
        <span class="bar-conn" :class="connStatus">{{ connLabel }}</span>
      </div>
    </div>

    <div class="dept-grid">
      <div v-for="dept in departments" :key="dept.name" class="dept-card">
        <div class="dept-header">
          <el-icon :size="14" class="dept-icon"><component :is="deptIcon(dept.icon)" /></el-icon>
          <span class="dept-name">{{ dept.name }}</span>
          <span class="dept-count">{{ dept.members.length }}人</span>
        </div>

        <div class="dept-body">
          <div v-for="agent in dept.members" :key="agent.id" class="agent-card" :class="[agent.state, dept.name === '财务部' ? 'compact' : '']">
            <div class="agent-row1">
              <div class="agent-avatar" :style="{ background: agent.color }"><span class="avatar-text">{{ agent.name[0] }}</span></div>
              <div class="agent-info"><div class="agent-name">{{ agent.name }}</div><div class="agent-role">{{ agent.role }}</div></div>
              <div class="agent-state" :class="agent.state">{{ stateLabel(agent.state) }}</div>
            </div>
            <div v-if="agent.project" class="agent-field"><span class="fl">项目</span><span class="fv">{{ agent.project }}</span></div>
            <div v-if="agent.task" class="agent-field"><span class="fl">任务</span><span class="fv">{{ agent.task.name }}</span></div>
            <div v-if="agent.task" class="agent-progress"><div class="tt"><div class="tf" :style="{ width: agent.task.progress + '%' }"></div></div><span class="tp">{{ agent.task.progress }}%</span></div>
            <div v-if="agent.startDate || agent.endDate" class="agent-time">
              <span v-if="agent.startDate" class="ti"><span class="tl">开始</span><span class="tv">{{ agent.startDate }}</span></span>
              <span v-if="agent.endDate" class="ti"><span class="tl">截止</span><span class="tv">{{ agent.endDate }}</span></span>
            </div>
            <div v-if="agent.lastMsg" class="agent-msg">{{ agent.lastMsg }}</div>
          </div>
        </div>

        <!-- 财务部：Token 趋势 -->
        <div v-if="dept.name === '财务部'" class="section">
          <div class="section-title">近一周 Token 消耗</div>
          <div class="chart-wrap">
            <div class="chart-y"><span class="cy">180K</span><span class="cy">90K</span><span class="cy">0</span></div>
            <div class="chart-body">
              <div class="chart-grid"><div class="gl" v-for="i in 2" :key="i"></div></div>
              <svg class="chart-svg" viewBox="0 0 280 120" preserveAspectRatio="none">
                <polyline :points="lineDS" fill="none" stroke="#d86c5a" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
                <circle v-for="(p,i) in dsDots" :key="'ds'+i" :cx="p.x" :cy="p.y" r="2.5" fill="#d86c5a"/>
              </svg>
              <div class="chart-x"><span v-for="d in weekDays" :key="d" class="cx">{{ d }}</span></div>
            </div>
          </div>
          <div class="legend"><span class="li"><span class="dot ds"></span>{{ financeModels[0] || '模型' }}</span><span class="li total">本月 ¥{{ totalCostThisMonth }}</span></div>
        </div>

        <!-- 安保部：安全标签页 -->
        <div v-if="dept.name === '安保部'" class="section">
          <div class="sec-tabs">
            <button v-for="tab in secTabs" :key="tab.key" class="sec-tab" :class="{ active: secActive === tab.key }" @click="secActive = tab.key">
              <el-icon :size="12"><component :is="tabIcon(tab.key)" /></el-icon>
              <span>{{ tab.label }}</span>
            </button>
          </div>
          <div class="sec-body">
            <div v-if="secLoading" class="sec-loading">扫描中...</div>
            <div v-for="item in currentSecItems" :key="item.name" class="sec-item" v-else>
              <span class="sd" :class="item.status"></span>
              <span class="sn">{{ item.name }}</span>
              <span class="ss" :class="item.status">{{ item.statusLabel }}</span>
              <span v-if="item.value" class="sv">{{ item.value }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { Monitor, Document, Money, Lock, WarningFilled, Search, Connection, Finished } from '@element-plus/icons-vue'

interface Agent {
  id: string; name: string; role: string; dept: string; color: string; state: string
  project?: string; task?: { name: string; progress: number }
  startDate?: string; endDate?: string; lastMsg?: string; detail?: string
  [key: string]: unknown
}

const agents = ref<Agent[]>([])
const wsRef = ref<WebSocket | null>(null)
const connStatus = ref<'online' | 'offline' | 'conn'>('conn')

// ─── 财务数据（从后端读取） ───
const financeDaily = ref<Record<string, any>[]>([])
const financeModels = ref<string[]>([])
const totalCostThisMonth = ref(0)

// ─── 安全数据（从后端读取） ───
const secReport = ref<any>(null)
const secLoading = ref(false)

async function fetchSecurity() {
  secLoading.value = true
  try {
    const res = await fetch('/api/security')
    secReport.value = await res.json()
  } catch {}
  secLoading.value = false
}

async function fetchFinance() {
  try {
    const res = await fetch('/api/finance')
    const data = await res.json()
    totalCostThisMonth.value = data.budget?.used || 0
    financeModels.value = data.model_names || []
    // 取最近 7 天有数据的
    const all = data.daily_api_calls || []
    const last7 = all.slice(-7)
    financeDaily.value = last7.map((d: any) => {
      const tokens = d.usage?.tokens || {}
      const cost = d.usage?.cost || {}
      return { date: d.date, day: d.date, tokens, cost }
    })
  } catch {}
}

// ─── Token 图表数据（从 financeDaily 计算） ───
const weekDays = computed(() => financeDaily.value.map(d => String(d.date)))
const dsData = computed(() => {
  if (!financeDaily.value.length) return [0,0,0,0,0,0,0]
  // 取第一个模型的数据
  const mn = financeModels.value[0]
  return financeDaily.value.map(d => {
    const tokens = d.tokens?.[mn] || 0
    return Math.min(100, Math.round(tokens / 10))
  })
})

// ─── 初始化：先 REST 获取，再连接 WS ───

async function fetchAgentsRest() {
  try {
    const [agentsRes, statusRes] = await Promise.all([
      fetch('/api/agents'),
      fetch('/api/status'),
    ])
    const agentsData = await agentsRes.json()
    if (agentsData.agents) agents.value = agentsData.agents
    const statusData = await statusRes.json()
    if (statusData.today_done !== undefined) todayDone.value = statusData.today_done
    if (statusData.today_total !== undefined) todayTotal.value = statusData.today_total
  } catch { /* WS 会兜底 */ }
}

function connectStatusWS() {
  const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
  const url = `${protocol}//${location.host}/ws/status`
  const ws = new WebSocket(url)

  ws.onopen = () => { connStatus.value = 'online'; wsRef.value = ws }
  ws.onmessage = (e) => {
    try {
      const data = JSON.parse(e.data)
      if (data.type === 'agents_status' && data.agents) {
        agents.value = data.agents
      }
    } catch { /* ignore */ }
  }
  ws.onclose = () => {
    connStatus.value = 'offline'
    wsRef.value = null
    // 3 秒后自动重连
    setTimeout(connectStatusWS, 3000)
  }
  ws.onerror = () => { ws.close() }
}

onMounted(() => {
  fetchAgentsRest()
  fetchFinance()
  fetchSecurity()
  connectStatusWS()
})

onUnmounted(() => {
  wsRef.value?.close()
})

// ─── 部门分组 ───

const departments = computed(() => [
  { name: '总经办', icon: 'monitor', members: agents.value.filter(a => a.dept === '总经办') },
  { name: '技术部', icon: 'document', members: agents.value.filter(a => a.dept === '技术部') },
  { name: '财务部', icon: 'money', members: agents.value.filter(a => a.dept === '财务部') },
  { name: '安保部', icon: 'lock', members: agents.value.filter(a => a.dept === '安保部') },
])

const todayDone = ref(0)
const todayTotal = ref(1)
const onlineCount = computed(() => agents.value.filter(a => a.state !== 'offline').length)
const pct = computed(() => todayTotal.value > 0 ? Math.round(todayDone.value / todayTotal.value * 100) : 0)
const connLabel = computed(() => ({ online: '● 实时', offline: '○ 离线', conn: '⋯ 连接中' }[connStatus.value]))

// ─── Token 图表（从 financeDaily 计算） ───

function toPoints(d: number[]) {
  const w=280,h=120,m=100; return d.map((v,i)=>`${(i/(d.length-1))*w},${h-(v/m)*h}`).join(' ')
}
function toDots(d: number[]) {
  const w=280,h=120,m=100; return d.map((v,i)=>({x:(i/(d.length-1))*w,y:h-(v/m)*h}))
}
const lineDS = computed(()=>toPoints(dsData.value))
const dsDots = computed(()=>toDots(dsData.value))

// ─── 安全标签页（数据从 secReport 读取） ───

const secTabs = [
  { key: 'ports', label: '端口监控', icon: 'Connection' },
  { key: 'files', label: '文件完整性', icon: 'Finished' },
  { key: 'config', label: '安全配置', icon: 'WarningFilled' },
  { key: 'requests', label: '请求审计', icon: 'Search' },
]
const secActive = ref('ports')

function tabIcon(key: string) {
  return { ports: Connection, files: Finished, config: WarningFilled, requests: Search }[key] || Finished
}

const currentSecItems = computed(() => {
  const r = secReport.value
  if (!r) return []
  const tab = secActive.value
  if (tab === 'ports') {
    const p = r.ports || {}
    return [
      { name: '监听端口数', status: p.status === 'warn' ? 'warn' : 'safe', statusLabel: p.status === 'warn' ? '异常' : '正常', value: `${p.total} 个` },
      { name: '新增端口', status: p.new?.length ? 'warn' : 'safe', statusLabel: p.new?.length ? `${p.new.length} 个` : '无变化', value: p.new?.slice(0,3).join(', ') || '' },
      { name: '端口变化', status: 'safe', statusLabel: p.status === 'baseline' ? '首次扫描' : '稳定', value: '' },
    ]
  }
  if (tab === 'files') {
    const f = r.files || {}
    return [
      { name: '监控文件数', status: 'safe', statusLabel: '正常', value: `${f.total} 个` },
      { name: '文件变更', status: f.changed?.length ? 'warn' : 'safe', statusLabel: f.changed?.length ? `${f.changed.length} 个` : '无变化', value: f.changed?.[0] || '' },
      { name: '新增文件', status: f.added?.length ? 'info' : 'safe', statusLabel: f.added?.length ? `${f.added.length} 个` : '无', value: '' },
    ]
  }
  if (tab === 'config') {
    const c = r.config || []
    return c.map((item: any) => ({
      name: item.name,
      status: item.status,
      statusLabel: item.status_label,
      value: item.suggestion || '',
    }))
  }
  if (tab === 'requests') {
    const q = r.requests || {}
    return [
      { name: '1 分钟请求', status: q.status, statusLabel: `${q.last_1m} 次`, value: q.status === 'danger' ? '频率过高' : '' },
      { name: '5 分钟请求', status: 'safe', statusLabel: `${q.last_5m} 次`, value: '' },
      { name: '今日累计', status: 'safe', statusLabel: `${q.last_24h} 次`, value: '' },
    ]
  }
  return []
})

function stateLabel(s: string) { return { working:'工作中', idle:'待命中', offline:'离线', error:'异常' }[s]||s }
function deptIcon(n: string) { return { monitor:Monitor, document:Document, money:Money, lock:Lock }[n]||Monitor }
</script>

<style scoped>
.agent-dashboard { width:100%; height:100%; padding:16px; display:flex; flex-direction:column; gap:12px; overflow-y:auto; color:#2c2c2c; }
.status-bar { display:flex; align-items:center; padding:8px 12px; background:#fff; border-radius:8px; border:1px solid #e0dbd6; flex-shrink:0; font-size:12px; padding-right:50px; }
.bar-left { display:flex; align-items:center; gap:6px; flex:1; }
.bar-right { flex-shrink:0; }
.bar-conn { font-size:11px; padding:2px 8px; border-radius:6px; }
.bar-conn.online { color:#22c55e; background:#f0fdf4; }
.bar-conn.offline { color:#ef4444; background:#fef2f2; }
.bar-conn.conn { color:#f59e0b; background:#fffbeb; }
.bar-project { font-weight:600; color:#d86c5a; }
.bar-dot { color:#d1ccc7; }
.bar-agent-online { color:#9ca3af; }
.bar-stat { color:#9ca3af; }
.bar-success { color:#22c55e; font-weight:600; }

.dept-grid { display:grid; grid-template-columns:1fr 1fr; gap:10px; flex:1; align-content:start; }
.dept-card { display:flex; flex-direction:column; background:#fff; border:1px solid #e0dbd6; border-radius:8px; overflow:hidden; }
.dept-header { display:flex; align-items:center; gap:6px; padding:8px 12px; background:#faf7f3; border-bottom:1px solid #e0dbd6; font-size:12px; flex-shrink:0; }
.dept-icon { color:#9ca3af; }
.dept-name { font-weight:600; color:#4a4a4a; }
.dept-count { margin-left:auto; font-size:11px; color:#9ca3af; background:#e8e3de; padding:0 6px; border-radius:8px; line-height:18px; }
.dept-body { flex:1; }
.agent-card { padding:6px 12px; border-bottom:1px solid #f0ebe6; display:flex; flex-direction:column; gap:2px; }
.agent-card:last-child { border-bottom:none; }
.agent-row1 { display:flex; align-items:center; gap:8px; }
.agent-avatar { width:28px; height:28px; border-radius:6px; display:flex; align-items:center; justify-content:center; flex-shrink:0; }
.avatar-text { color:#fff; font-size:13px; font-weight:700; }
.agent-info { flex:1; min-width:0; }
.agent-name { font-size:13px; font-weight:600; }
.agent-role { font-size:11px; color:#9ca3af; }
.agent-state { font-size:11px; padding:2px 8px; border-radius:8px; font-weight:500; line-height:18px; flex-shrink:0; }
.agent-state.working { background:#eff6ff; color:#3b82f6; }
.agent-state.idle { background:#f0fdf4; color:#22c55e; }
.agent-state.offline { background:#f5f5f5; color:#9ca3af; }
.agent-state.error { background:#fef2f2; color:#ef4444; }
.agent-field { display:flex; align-items:center; gap:6px; font-size:12px; }
.fl { color:#9ca3af; width:32px; flex-shrink:0; }
.fv { color:#4a4a4a; }
.agent-progress { display:flex; align-items:center; gap:6px; padding-left:38px; }
.tt { flex:1; max-width:120px; height:5px; background:#e8e3de; border-radius:3px; overflow:hidden; }
.tf { height:100%; background:#3b82f6; border-radius:3px; transition:width .5s; }
.tp { font-size:11px; color:#9ca3af; width:30px; text-align:right; }
.agent-time { display:flex; gap:16px; padding-left:38px; font-size:11px; }
.ti { display:flex; align-items:center; gap:4px; }
.tl { color:#9ca3af; }
.tv { color:#64748b; }
.agent-msg { font-size:11px; color:#9ca3af; font-style:italic; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }

.section { padding:10px 12px; border-top:1px solid #e0dbd6; min-height:180px; }
.section-title { font-size:12px; font-weight:600; color:#4a4a4a; margin-bottom:6px; }
.chart-wrap { display:flex; gap:4px; height:130px; }
.chart-y { display:flex; flex-direction:column; justify-content:space-between; padding:0 2px 18px 0; }
.cy { font-size:9px; color:#9ca3af; }
.chart-body { flex:1; position:relative; }
.chart-grid { position:absolute; inset:0 0 18px 0; display:flex; flex-direction:column; justify-content:space-between; pointer-events:none; }
.gl { border-top:1px dashed #e8e3de; }
.chart-svg { width:100%; height:72px; display:block; }
.chart-x { display:flex; justify-content:space-between; padding-top:2px; }
.cx { font-size:9px; color:#9ca3af; }
.legend { display:flex; gap:14px; margin-top:6px; font-size:10px; color:#9ca3af; align-items:center; }
.li { display:flex; align-items:center; gap:4px; }
.dot { width:8px; height:8px; border-radius:2px; display:inline-block; }
.dot.ds { background:#d86c5a; }
.total { margin-left:auto; font-weight:600; color:#4a4a4a; }
.sec-tabs { display:flex; gap:2px; margin-bottom:8px; }
.sec-tab { flex:1; display:flex; align-items:center; justify-content:center; gap:4px; padding:4px 0; font-size:10px; border:none; background:#f5f0eb; border-radius:4px; cursor:pointer; color:#9ca3af; transition:all .15s; }
.sec-tab.active { background:#fef2f0; color:#d86c5a; font-weight:600; }
.sec-tab:hover { background:#f0ebe6; }
.sec-body { display:flex; flex-direction:column; gap:4px; }
.sec-loading { text-align:center; font-size:12px; color:#9ca3af; padding:12px; }
.sec-item { display:flex; align-items:center; gap:6px; padding:5px 8px; background:#faf7f3; border-radius:4px; font-size:11px; }
.sd { width:7px; height:7px; border-radius:50%; flex-shrink:0; }
.sd.safe { background:#22c55e; }
.sd.warn { background:#f59e0b; }
.sd.danger { background:#ef4444; }
.sd.info { background:#3b82f6; }
.sn { flex:1; color:#4a4a4a; }
.ss { font-size:10px; padding:1px 6px; border-radius:6px; }
.ss.safe { background:#f0fdf4; color:#22c55e; }
.ss.warn { background:#fffbeb; color:#f59e0b; }
.ss.danger { background:#fef2f2; color:#ef4444; }
.sv { font-size:10px; color:#9ca3af; min-width:50px; text-align:right; }
</style>
