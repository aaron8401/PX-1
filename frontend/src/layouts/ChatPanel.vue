<template>
  <div class="chat-panel">
    <!-- 消息列表 -->
    <div class="chat-messages" ref="messagesRef" @scroll="onScroll">
      <div v-if="loading" class="msg-loading">加载历史记录...</div>
      <div v-for="(msg, i) in messages" :key="msg.id || i" class="message" :class="msg.role">
        <div class="msg-avatar">
          <el-icon :size="16"><component :is="msg.role === 'user' ? User : Monitor" /></el-icon>
        </div>
        <div class="msg-content">
          <div class="msg-name">{{ msg.role === 'user' ? '你' : '盘古' }}</div>
          <div class="msg-text" v-html="renderContent(msg)"></div>
          <div class="msg-meta">
            <span class="msg-time">{{ msg.time }}</span>
            <span v-if="msg.role === 'assistant' && msg.cycle" class="msg-cycle">#{{ msg.cycle }}</span>
          </div>
        </div>
      </div>
      <!-- thinking 气泡 -->
      <div v-if="isThinking" class="message assistant thinking-bubble">
        <div class="msg-avatar"><el-icon :size="16"><Monitor /></el-icon></div>
        <div class="msg-content">
          <div class="msg-name">盘古</div>
          <div class="thinking-text">
            <span class="thinking-label">思考中</span>
            <span class="thinking-dots"><span>.</span><span>.</span><span>.</span></span>
          </div>
        </div>
      </div>
      <div ref="bottomRef"></div>
    </div>

    <!-- 上传文件预览 -->
    <div v-if="pendingFiles.length" class="file-preview">
      <div v-for="(f, i) in pendingFiles" :key="i" class="fp-item">
        <span class="fp-name">{{ f.name }}</span>
        <span class="fp-size">{{ fmtSize(f.size) }}</span>
        <button class="fp-remove" @click="pendingFiles.splice(i, 1)">✕</button>
      </div>
    </div>

    <!-- 输入区 -->
    <div class="chat-input-area">
      <div class="input-wrapper">
        <textarea
          ref="textareaRef"
          v-model="inputText"
          class="chat-input"
          placeholder="说点什么...（Enter 发送，Shift+Enter 换行）"
          @keydown="onKeydown"
          @input="autoGrow"
          rows="1"
        ></textarea>
        <div class="input-actions">
          <button class="btn-attach" @click="openFilePicker" title="上传文件或图片"><el-icon :size="16"><Paperclip /></el-icon></button>
          <button
            class="btn-send"
            :class="{ thinking: isThinking }"
            @click="isThinking ? stopOutput() : sendMessage()"
            :title="isThinking ? '停止输出' : '发送'"
          >
            <el-icon :size="16"><component :is="isThinking ? Close : Top" /></el-icon>
          </button>
        </div>
      </div>
    </div>
    <input ref="fileInputRef" type="file" multiple accept="image/*,.pdf,.doc,.docx,.xls,.xlsx,.txt,.md,.json,.py,.js,.ts,.csv" style="display:none" @change="onFileSelected" />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, nextTick } from 'vue'
import { User, Monitor, Paperclip, Top, Close } from '@element-plus/icons-vue'
import { marked } from 'marked'

marked.setOptions({ breaks: true, gfm: true })

interface ChatMessage {
  id?: string
  role: 'user' | 'assistant' | 'system'
  content: string
  time: string
  cycle?: number
  files?: { url: string; name: string; size: number; mime: string }[]
}

const messages = ref<ChatMessage[]>([])
const inputText = ref('')
const isThinking = ref(false)
const stopped = ref(false)
const loading = ref(false)
const hasMore = ref(true)
const totalMessages = ref(0)
const wsRef = ref<WebSocket | null>(null)
const messagesRef = ref<HTMLElement | null>(null)
const bottomRef = ref<HTMLElement | null>(null)
const textareaRef = ref<HTMLTextAreaElement | null>(null)
const fileInputRef = ref<HTMLInputElement | null>(null)
const pendingFiles = ref<{ name: string; size: number; file: File }[]>([])
let autoScroll = true

// ─── 时间格式化 ───
function fmtTime(ts?: number): string {
  const d = ts ? new Date(ts * 1000) : new Date()
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

function fmtSize(b: number): string {
  if (b < 1024) return `${b}B`
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)}KB`
  return `${(b / 1024 / 1024).toFixed(1)}MB`
}

// ─── Markdown 渲染 ───
function renderContent(msg: ChatMessage): string {
  if (msg.role === 'system') return msg.content
  // 转义 HTML
  let text = msg.content.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  // 渲染 Markdown
  try {
    text = marked.parse(text) as string
  } catch { /* 回退纯文本 */ }
  // 附件处理
  if (msg.files && msg.files.length) {
    text += '<div class="msg-attachments">'
    for (const f of msg.files) {
      if (f.mime.startsWith('image/')) {
        text += `<div class="att-img"><img src="${f.url}" alt="${f.name}" /></div>`
      } else {
        text += `<div class="att-file">📎 ${f.name}</div>`
      }
    }
    text += '</div>'
  }
  return text
}

// ─── 自动滚动 ───
function scrollToBottom() {
  if (!autoScroll) return
  nextTick(() => { bottomRef.value?.scrollIntoView({ behavior: 'auto' }) })
}

function onScroll() {
  const el = messagesRef.value
  if (!el) return
  const threshold = 60
  autoScroll = el.scrollHeight - el.scrollTop - el.clientHeight < threshold
  // 滚动到顶部加载更多
  if (el.scrollTop < 50 && hasMore.value && !loading.value) {
    loadHistory()
  }
}

// ─── 加载历史 ───
async function loadHistory() {
  if (loading.value || !hasMore.value) return
  loading.value = true
  const offset = messages.value.length
  try {
    const res = await fetch(`/api/conversations?limit=50&offset=${offset}`)
    const data = await res.json()
    const allMsgs = data.date_groups?.flatMap((g: any) => g.messages) || []
    const history = allMsgs.reverse()
    if (history.length === 0 || offset + history.length >= data.total) {
      hasMore.value = false
    }
    const el = messagesRef.value
    const prevHeight = el?.scrollHeight || 0
    for (const h of history) {
      messages.value.unshift({
        role: h.role,
        content: h.content,
        time: h.timestamp ? fmtTime(h.timestamp) : fmtTime(),
        cycle: h.cycle,
        files: h.files,
      })
    }
    // 保持滚动位置
    await nextTick()
    if (el) el.scrollTop = el.scrollHeight - prevHeight
  } catch { /* ignore */ }
  loading.value = false
}

// ─── WebSocket ───
function connectWS() {
  const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
  const url = `${protocol}//${location.host}/ws/chat`
  const ws = new WebSocket(url)
  ws.onopen = () => { wsRef.value = ws }
  ws.onmessage = (e) => {
    try {
      const data = JSON.parse(e.data)
      if (data.type === 'system') {
        // 连接就绪
      } else if (data.type === 'thinking') {
        isThinking.value = true
        scrollToBottom()
      } else if (data.type === 'reply') {
        // 如果已经停止了，丢弃这条回复
        if (stopped.value) { stopped.value = false; return }
        // 至少显示 thinking 1 秒
        const hideThinking = () => {
          isThinking.value = false
          messages.value.push({
            role: 'assistant',
            content: data.content,
            time: fmtTime(),
            cycle: data.cycle,
          })
          scrollToBottom()
        }
        if (isThinking.value) {
          setTimeout(hideThinking, 1000)
        } else {
          hideThinking()
        }
      } else if (data.type === 'stopped') {
        isThinking.value = false
      }
    } catch { /* ignore */ }
  }
  ws.onclose = () => {
    wsRef.value = null
    isThinking.value = false
    stopped.value = false
    setTimeout(connectWS, 3000)
  }
  ws.onerror = () => { ws.close() }
}

// ─── 发送 / 停止 ───
function sendMessage() {
  const text = inputText.value.trim()
  if (!text && !pendingFiles.value.length) return

  // 立即显示 thinking
  isThinking.value = true
  scrollToBottom()

  // 上传文件
  handlePendingFiles(async (files) => {
    if (text || (files && files.length)) {
      const msg: ChatMessage = { role: 'user', content: text || '(文件)', time: fmtTime(), files: files || undefined }
      messages.value.push(msg)
      scrollToBottom()
    }
    inputText.value = ''
    autoGrow()

    if (wsRef.value && wsRef.value.readyState === WebSocket.OPEN) {
      wsRef.value.send(JSON.stringify({ type: 'text', message: text }))
    } else {
      setTimeout(() => {
        isThinking.value = false
        messages.value.push({ role: 'assistant', content: '连接断开，正在重连...', time: fmtTime() })
        scrollToBottom()
      }, 500)
    }
  })
}

function stopOutput() {
  stopped.value = true
  isThinking.value = false
  if (wsRef.value) {
    wsRef.value.send(JSON.stringify({ type: 'stop' }))
  }
}

// ─── 文件处理 ───
function openFilePicker() { fileInputRef.value?.click() }

function onFileSelected(e: Event) {
  const input = e.target as HTMLInputElement
  if (!input.files) return
  for (const file of Array.from(input.files)) {
    pendingFiles.value.push({ name: file.name, size: file.size, file })
  }
  input.value = ''
}

async function handlePendingFiles(callback: (files: ChatMessage['files']) => void) {
  const items = pendingFiles.value.splice(0)
  const results: ChatMessage['files'] = []
  for (const item of items) {
    try {
      const form = new FormData()
      form.append('file', item.file)
      const res = await fetch('/api/upload', { method: 'POST', body: form })
      const data = await res.json()
      results.push({ url: data.url, name: data.filename, size: data.size, mime: data.mime })
    } catch { /* ignore */ }
  }
  callback(results.length ? results : undefined)
}

// ─── 输入框 ───
function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    sendMessage()
  }
}

function autoGrow() {
  const ta = textareaRef.value
  if (!ta) return
  ta.style.height = 'auto'
  ta.style.height = Math.min(ta.scrollHeight, 200) + 'px'
}

// ─── 生命周期 ───
onMounted(async () => {
  // 先加载历史
  try {
    const res = await fetch('/api/conversations?limit=50')
    const data = await res.json()
    totalMessages.value = data.total
    if (data.total > 0) {
      const allMsgs = data.date_groups?.flatMap((g: any) => g.messages) || []
      const history = allMsgs.reverse()
      for (const h of history) {
        messages.value.push({ role: h.role, content: h.content, time: h.timestamp ? fmtTime(h.timestamp) : fmtTime(), cycle: h.cycle, files: h.files })
      }
      if (data.total > 50) hasMore.value = true
      else hasMore.value = false
      await nextTick()
      scrollToBottom()
    }
  } catch { /* ignore */ }
  // 无历史时显示欢迎
  if (messages.value.length === 0) {
    // 从后端获取用户画像产生个性化欢迎
    try {
      const p = await (await fetch('/api/profile')).json()
      const welcome = p.identity
        ? `你好！我是 PX-1，你的专属助手。有什么可以帮你的？`
        : `初次见面，我是 PX-1，一个会成长的 AI 助手。有什么可以帮你的？`
      messages.value.push({ role: 'assistant', content: welcome, time: fmtTime() })
    } catch { /* ignore */ }
  }
  connectWS()
})

onUnmounted(() => { wsRef.value?.close() })
</script>

<style scoped>
.chat-panel { display:flex; flex-direction:column; height:100%; background:#fff; color:#2c2c2c; }

/* ─── 消息列表 ─── */
.chat-messages { flex:1; overflow-y:auto; padding:12px; display:flex; flex-direction:column; gap:10px; }
.msg-loading { text-align:center; font-size:12px; color:#9ca3af; padding:8px; }
.message { display:flex; gap:8px; }
.message.assistant { flex-direction:row; }
.message.user { flex-direction:row-reverse; }
.msg-avatar { width:28px; height:28px; border-radius:50%; background:#f0ebe6; display:flex; align-items:center; justify-content:center; flex-shrink:0; }
.msg-content { max-width:80%; min-width:0; }
.msg-name { font-size:11px; color:#9ca3af; margin-bottom:2px; }
.message.user .msg-name { text-align:right; }
.msg-text { padding:8px 12px; border-radius:12px; font-size:13px; line-height:1.6; word-break:break-word; overflow-wrap:break-word; }
.msg-text :deep(p) { margin:4px 0; }
.msg-text :deep(pre) { background:#f5f0eb; padding:10px; border-radius:8px; overflow-x:auto; font-size:12px; }
.msg-text :deep(code) { background:#f0ebe6; padding:1px 4px; border-radius:3px; font-size:12px; }
.msg-text :deep(pre code) { background:none; padding:0; }
.msg-text :deep(ul), .msg-text :deep(ol) { padding-left:20px; margin:4px 0; }
.msg-text :deep(table) { border-collapse:collapse; width:100%; font-size:12px; margin:8px 0; }
.msg-text :deep(th), .msg-text :deep(td) { border:1px solid #e0dbd6; padding:6px 8px; text-align:left; }
.msg-text :deep(th) { background:#faf7f3; font-weight:600; }
.msg-text :deep(img) { max-width:100%; border-radius:8px; margin:4px 0; }
.assistant .msg-text { background:#f0ebe6; color:#2c2c2c; }
.user .msg-text { background:#d86c5a; color:white; }
.msg-meta { display:flex; gap:8px; font-size:10px; color:#9ca3af; margin-top:2px; }
.message.user .msg-meta { justify-content:flex-end; }
.msg-attachments { margin-top:8px; }
.att-img img { max-width:200px; max-height:200px; border-radius:8px; }
.att-file { font-size:12px; padding:4px 8px; background:#f5f0eb; border-radius:6px; display:inline-block; }

/* ─── Thinking ─── */
.thinking-bubble .thinking-text { padding:8px 12px; background:#f0ebe6; border-radius:12px; display:flex; align-items:center; gap:2px; }
.thinking-label { font-size:13px; color:#6b7280; }
.thinking-dots { font-size:20px; letter-spacing:2px; color:#9ca3af; line-height:1; display:flex; }
.thinking-dots span { animation:blink 1.4s infinite; }
.thinking-dots span:nth-child(2) { animation-delay:0.2s; }
.thinking-dots span:nth-child(3) { animation-delay:0.4s; }
@keyframes blink { 0%,80%,100% { opacity:0; } 40% { opacity:1; } }

/* ─── 文件预览 ─── */
.file-preview { display:flex; gap:6px; flex-wrap:wrap; padding:0 12px 4px; }
.fp-item { display:flex; align-items:center; gap:6px; padding:4px 8px; background:#f5f0eb; border-radius:6px; font-size:11px; }
.fp-name { max-width:120px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.fp-size { color:#9ca3af; }
.fp-remove { background:none; border:none; color:#9ca3af; cursor:pointer; padding:0; font-size:12px; }

/* ─── 输入区 ─── */
.chat-input-area { display:flex; flex-direction:column; border-top:1px solid #e8e3de; background:#fff; padding:8px 12px 10px; }
.input-wrapper { position:relative; width:100%; }
.chat-input { width:100%; background:#f5f0eb; border:1px solid #e0dbd6; border-radius:12px; padding:14px 48px 14px 14px; color:#2c2c2c; font-size:14px; outline:none; resize:none; min-height:80px; max-height:240px; line-height:1.5; font-family:inherit; box-sizing:border-box; }
.chat-input:focus { border-color:#d86c5a; }
.chat-input::placeholder { color:#b0aba6; }
.input-actions { position:absolute; right:4px; bottom:4px; display:flex; align-items:center; gap:2px; }
.btn-attach { background:none; border:none; color:#9ca3af; cursor:pointer; padding:4px; display:flex; align-items:center; border-radius:4px; }
.btn-attach:hover { background:#e8e3de; color:#4a4a4a; }
.btn-send { width:30px; height:30px; border-radius:50%; border:none; display:flex; align-items:center; justify-content:center; cursor:pointer; background:#d86c5a; color:white; transition:all .15s; }
.btn-send:hover { background:#c45a48; }
.btn-send.thinking { width:28px; height:28px; border-radius:6px; background:#6b7280; }
.btn-send.thinking:hover { background:#4b5563; }
</style>
