<template>
  <div class="app-layout">
    <GuideModal v-if="showGuide" @close="showGuide = false" />
    <Sidebar class="sidebar" @guide="openGuide" />
    <button class="chat-trigger" @click="chatOpen = !chatOpen">
      {{ chatOpen ? '▲ 收起' : '▼ 对话' }}
    </button>
    <main class="main-content">
      <router-view />
    </main>
    <transition name="slide">
      <div v-if="chatOpen" class="chat-overlay">
        <div class="chat-header">
          <span class="chat-title">对话</span>
          <span class="chat-status" :class="wsStatus">{{ wsStatus === 'connected' ? '● 已连接' : wsStatus === 'connecting' ? '⋯ 连接中' : '○ 离线' }}</span>
        </div>
        <ChatPanel class="chat-body" />
      </div>
    </transition>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import Sidebar from './layouts/Sidebar.vue'
import ChatPanel from './layouts/ChatPanel.vue'
import GuideModal from './components/GuideModal.vue'

const chatOpen = ref(false)
const showGuide = ref(false)
const wsStatus = ref('disconnected')

function openGuide() {
  showGuide.value = true
}

onMounted(async () => {
  try {
    const res = await fetch('/api/profile')
    const profile = await res.json()
    if (!profile.onboarded) {
      showGuide.value = true
      await fetch('/api/profile', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ onboarded: true }),
      })
    }
  } catch {
    showGuide.value = true
  }

  // 监听 WebSocket 连接状态
  wsStatus.value = 'connecting'
  const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
  const testWs = new WebSocket(`${protocol}//${location.host}/ws/status`)
  testWs.onopen = () => { wsStatus.value = 'connected'; testWs.close() }
  testWs.onerror = () => { wsStatus.value = 'disconnected' }
  setTimeout(() => { if (wsStatus.value === 'connecting') wsStatus.value = 'disconnected' }, 5000)
})
</script>

<style scoped>
.app-layout {
  display: flex;
  width: 100%;
  height: 100vh;
  background: #f5f0eb;
  position: relative;
  overflow: hidden;
}

.sidebar {
  flex: 0 0 calc(100% / 7);
  min-width: 80px;
  max-width: 160px;
}

.main-content {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  background: #e8e3de;
  position: relative;
  padding: 0;
}

.chat-trigger {
  position: fixed;
  top: 8px;
  right: 8px;
  z-index: 300;
  background: #d86c5a;
  color: white;
  border: none;
  border-radius: 6px;
  padding: 6px 14px;
  font-size: 13px;
  cursor: pointer;
}

.chat-trigger:hover {
  background: #c45a48;
}

.chat-overlay {
  position: fixed;
  top: 0;
  right: 0;
  width: 480px;
  height: 100vh;
  z-index: 200;
  background: #ffffff;
  border-left: 1px solid #e0dbd6;
  display: flex;
  flex-direction: column;
}

.chat-header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  border-bottom: 1px solid #e8e3de;
  flex-shrink: 0;
}

.chat-title {
  color: #2c2c2c;
  font-weight: bold;
  font-size: 14px;
}

.chat-status {
  font-size: 11px;
  color: #4caf50;
}

.chat-body {
  flex: 1;
  overflow: hidden;
  min-height: 0;
}

.slide-enter-active {
  animation: slideDown 0.25s ease;
}
.slide-leave-active {
  animation: slideUp 0.2s ease;
}
@keyframes slideDown {
  from { transform: translateY(-100%); }
  to { transform: translateY(0); }
}
@keyframes slideUp {
  from { transform: translateY(0); }
  to { transform: translateY(-100%); }
}
</style>
