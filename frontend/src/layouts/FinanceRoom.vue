<template>
  <div class="finance-room">
    <div class="page-header">
      <h2><el-icon :size="22"><TrendCharts /></el-icon> 财务室</h2>
      <div class="budget-info" v-if="budget">
        <span>预算: ¥{{ budget.total }} · 已用: ¥{{ budget.used }} · 剩余: ¥{{ budget.remaining }}</span>
      </div>
    </div>

    <div class="finance-grid">
      <div class="card">
        <h3><el-icon><Coin /></el-icon> 部门成本排行</h3>
        <div class="rank-list">
          <div v-for="(item, i) in deptCosts" :key="item.name" class="rank-item">
            <span class="rank-num"><el-icon :size="16" :color="medalColor(i)"><Medal /></el-icon></span>
            <span>{{ item.name }}</span>
            <span class="rank-amount">¥{{ item.amount }}</span>
            <span class="rank-pct">{{ item.pct }}%</span>
          </div>
          <div class="rank-item" v-if="modelUsed">
            <span class="rank-num"><el-icon :size="16" color="#9ca3af"><Cpu /></el-icon></span>
            <span>当前模型</span>
            <span class="rank-amount" style="color:#d86c5a">{{ modelUsed }}</span>
          </div>
        </div>
      </div>

      <div class="card">
        <h3><el-icon><DataAnalysis /></el-icon> 效率指标</h3>
        <div class="metric-list" v-if="efficiency">
          <div class="metric"><span class="metric-label">任务完成</span><span class="metric-value">{{ efficiency.tasks_completed }}</span><span class="metric-pct">次对话</span></div>
          <div class="metric"><span class="metric-label">总调用</span><span class="metric-value">{{ totalCalls }}</span><span class="metric-pct">次</span></div>
          <div class="metric"><span class="metric-label">总 Token</span><span class="metric-value">{{ totalTokens }}</span><span class="metric-pct"></span></div>
          <div class="metric"><span class="metric-label">平均响应</span><span class="metric-value">{{ efficiency.avg_response }}</span><span class="metric-pct">t/次</span></div>
          <div class="metric"><span class="metric-label">缓存命中</span><span class="metric-value">{{ efficiency.cache_hit }}</span></div>
        </div>
      </div>

      <!-- API 调用热力图 -->
      <div class="card wide">
        <div class="hm-title">
          <h3><el-icon><Histogram /></el-icon> API 调用量</h3>
          <div class="hm-nav">
            <button class="hm-nav-btn" @click="prevMonth">‹</button>
            <span class="hm-nav-label">{{ year }}年{{ month }}月</span>
            <button class="hm-nav-btn" @click="nextMonth">›</button>
          </div>
        </div>
        <div class="heatmap" v-if="dailyData.length">
          <div class="hm-header">
            <span class="hm-wd" v-for="wd in ['一','二','三','四','五','六','日']" :key="wd">{{ wd }}</span>
          </div>
          <div class="hm-body">
            <template v-for="(item, i) in dailyData" :key="i">
              <div
                class="hm-cell"
                :style="{ background: cellColor(item.total) }"
                :title="`${item.date}日 周${item.weekday}`"
              >
                <span class="hm-day">{{ item.date }}</span>
                <div class="hm-usages">
                  <div v-for="(v, mn) in item.cost" :key="mn" class="hm-usage" v-show="v">
                    <span class="hu-dot" :style="{ background: modelColor(mn as string) }"></span>
                    <span class="hu-val">{{ mn }} {{ fmtCost(v) }}</span>
                  </div>
                </div>
              </div>
            </template>
          </div>
          <div class="hm-legend">
            <span class="legend-item" v-for="mn in modelNames" :key="mn">
              <span class="legend-dot" :style="{ background: modelColor(mn) }"></span>
              {{ mn }}
            </span>
            <span class="legend-unit">单位: 元(¥)</span>
          </div>
        </div>
      </div>
    </div>
    <div class="finance-footer">
      费用为估算值，基于各模型公开定价 × API 返回的 token 数计算，未计入缓存命中折扣，实际费用可能偏低。
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { TrendCharts, Coin, DataAnalysis, Histogram, Medal, Cpu } from '@element-plus/icons-vue'

interface DailyCell { date: number; weekday: string; usage: Record<string, any>; cost: Record<string, number>; tokens: Record<string, number>; total: number }

const budget = ref<{ total: number; used: number; remaining: number } | null>(null)
const deptCosts = ref<{ name: string; amount: string; pct: number }[]>([])
const efficiency = ref<{ tasks_completed: string; avg_response: string; cache_hit: string } | null>(null)
const dailyData = ref<DailyCell[]>([])
const modelNames = ref<string[]>([])
const totalCalls = ref(0)
const totalTokens = ref(0)
const month = ref(0)
const year = ref(0)
const modelUsed = ref('')

const COLORS = ['#d86c5a', '#3b82f6', '#22c55e', '#8b5cf6', '#f59e0b', '#ef4444']

function medalColor(i: number): string {
  return ['#d4a017', '#9ca3af', '#cd7f32'][i] || '#9ca3af'
}

function modelColor(name: string): string {
  const idx = modelNames.value.indexOf(name)
  return COLORS[idx % COLORS.length]
}

function cellColor(total: number): string {
  if (total <= 0) return '#f5f0eb'
  if (total < 50) return '#fef2f0'
  if (total < 100) return '#fcd5cc'
  if (total < 200) return '#f5a898'
  return '#d86c5a'
}

function fmtCost(v: number): string {
  if (v >= 0.01) return '¥' + v.toFixed(2)
  if (v > 0) return '¥' + v.toFixed(4)
  return '¥0'
}

async function fetchFinance(y?: number, m?: number) {
  try {
    let url = '/api/finance'
    if (y && m) url += `?year=${y}&month=${m}`
    const res = await fetch(url)
    const data = await res.json()
    budget.value = data.budget
    deptCosts.value = data.dept_costs || []
    efficiency.value = data.efficiency
    modelUsed.value = data.model_used || ''
    totalCalls.value = data.total_calls || 0
    totalTokens.value = data.total_tokens || 0
    modelNames.value = data.model_names || []
    month.value = data.month || 0
    year.value = data.year || 0

    if (data.daily_api_calls) {
      dailyData.value = data.daily_api_calls.map((d: any) => {
        const cost = d.usage?.cost || {}
        const tokens = d.usage?.tokens || {}
        const total = Object.values(tokens).reduce((s: number, v: any) => s + (v as number), 0)
        return { ...d, cost, tokens, total }
      })
    }
  } catch { /* 降级 */ }
}

function prevMonth() {
  let m = month.value - 1
  let y = year.value
  if (m < 1) { m = 12; y-- }
  // 不超过 12 个月前
  const now = new Date()
  const minY = now.getFullYear() - 1
  const minM = now.getMonth() + 1
  if (y < minY || (y === minY && m < minM)) return
  fetchFinance(y, m)
}

function nextMonth() {
  let m = month.value + 1
  let y = year.value
  if (m > 12) { m = 1; y++ }
  // 不超过当前年月
  const now = new Date()
  if (y > now.getFullYear() || (y === now.getFullYear() && m > now.getMonth() + 1)) return
  fetchFinance(y, m)
}

onMounted(() => { fetchFinance() })
</script>

<style scoped>
.finance-room { width:100%; height:100%; padding:24px; overflow-y:auto; color:#2c2c2c; box-sizing:border-box; }
.page-header { display:flex; align-items:center; justify-content:space-between; margin-bottom:24px; padding-right:50px; }
.page-header h2 { font-size:20px; display:flex; align-items:center; gap:8px; margin:0; }
.budget-info { font-size:13px; color:#9ca3af; }

.finance-grid { display:grid; grid-template-columns:1fr 1fr; gap:16px; }
.card { background:#fff; border:1px solid #e0dbd6; border-radius:12px; padding:20px; }
.card.wide { grid-column:span 2; }
.card h3 { font-size:14px; margin:0 0 16px 0; color:#9ca3af; display:flex; align-items:center; gap:6px; }
.finance-footer { margin-top:12px; font-size:11px; color:#b0aba6; text-align:center; }

/* ─── 热力图标题+导航 ─── */
.hm-title { display:flex; align-items:center; justify-content:space-between; margin-bottom:16px; }
.hm-title h3 { font-size:14px; color:#9ca3af; display:flex; align-items:center; gap:6px; margin:0; }
.hm-nav { display:flex; align-items:center; gap:8px; }
.hm-nav-btn { width:28px; height:28px; border-radius:6px; border:1px solid #e0dbd6; background:#faf7f3; color:#4a4a4a; font-size:16px; cursor:pointer; display:flex; align-items:center; justify-content:center; }
.hm-nav-btn:hover { background:#f0ebe6; }
.hm-nav-label { font-size:14px; font-weight:600; color:#2c2c2c; min-width:80px; text-align:center; }

.rank-list { display:flex; flex-direction:column; gap:10px; }
.rank-item { display:flex; align-items:center; gap:8px; font-size:13px; }
.rank-num { width:24px; flex-shrink:0; }
.rank-amount { margin-left:auto; color:#22c55e; font-weight:bold; }
.rank-pct { width:40px; text-align:right; color:#9ca3af; }

.metric-list { display:flex; flex-direction:column; gap:10px; }
.metric { display:flex; align-items:center; gap:8px; font-size:13px; }
.metric-label { color:#9ca3af; }
.metric-value { margin-left:auto; font-weight:bold; }
.metric-pct { color:#9ca3af; }

/* ─── 热力图 ─── */
.heatmap { display:flex; flex-direction:column; gap:4px; }
.hm-header { display:grid; grid-template-columns:repeat(7,1fr); gap:2px; padding:0 2px; }
.hm-wd { text-align:center; font-size:10px; color:#9ca3af; padding:2px 0; }
.hm-body { display:grid; grid-template-columns:repeat(7,1fr); gap:2px; }
.hm-cell { aspect-ratio:1; border-radius:6px; display:flex; flex-direction:column; align-items:flex-start; cursor:pointer; transition:opacity .15s; padding:4px 5px; min-height:48px; }
.hm-cell:hover { opacity:0.8; }
.hm-day { font-size:15px; font-weight:700; color:#2c2c2c; line-height:1.3; }
.hm-usages { display:flex; flex-direction:column; gap:2px; align-items:flex-start; }
.hm-usage { display:flex; align-items:center; gap:3px; }
.hu-dot { width:6px; height:6px; border-radius:2px; flex-shrink:0; }
.hu-val { font-size:10px; color:#4a4a4a; line-height:1.2; font-weight:500; }
.hm-legend { display:flex; gap:14px; margin-top:8px; flex-wrap:wrap; align-items:center; }
.legend-item { display:flex; align-items:center; gap:4px; font-size:11px; color:#9ca3af; }
.legend-dot { width:8px; height:8px; border-radius:2px; display:inline-block; }
.legend-unit { font-size:10px; color:#b0aba6; margin-left:auto; }
</style>
