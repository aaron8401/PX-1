<template>
  <div class="onboard-overlay">
    <div class="onboard-modal">
      <div class="onboard-icon">🤖</div>
      <h2>初次见面，我是 PX-1</h2>
      <p class="onboard-desc">我是一个会成长的 AI 助手，你用得越多我越懂你。<br />先告诉我你平时主要用我做什么？</p>

      <div class="identity-list">
        <div
          v-for="item in identities"
          :key="item.id"
          class="identity-option"
          :class="{ selected: selected === item.id }"
          @click="selected = item.id"
        >
          <span class="io-icon">{{ item.icon }}</span>
          <div class="io-text">
            <div class="io-title">{{ item.label }}</div>
            <div class="io-desc">{{ item.desc }}</div>
          </div>
          <span class="io-check" v-if="selected === item.id">✓</span>
        </div>
      </div>

      <button class="btn-start" :disabled="!selected" @click="confirm">
        {{ selected ? '开始使用' : '请选择一个' }}
      </button>
      <button class="btn-skip" @click="skip">先不选，我自己摸索</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'

const emit = defineEmits<{ done: [] }>()

const identities = [
  { id: 'coder',    icon: '💻', label: '写代码、做项目',     desc: '网站、App、脚本、工具，啥都写' },
  { id: 'writer',   icon: '✍️', label: '写文章、做内容',     desc: '文案、策划、报告、创作' },
  { id: 'learner',  icon: '📚', label: '学知识、查资料',     desc: '学习新东西，查不懂的问题' },
  { id: 'designer', icon: '🎨', label: '画画、做设计',       desc: 'UI、插画、视觉创作' },
  { id: 'analyst',  icon: '📊', label: '处理数据、做报表',   desc: '数据分析、表格、统计' },
  { id: 'explorer', icon: '🔍', label: '我就是想试试',       desc: '先玩玩看，还不知道能干啥' },
]

const selected = ref('')

async function confirm() {
  if (!selected.value) return
  try {
    await fetch('/api/profile', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ identity: selected.value, onboarded: true }),
    })
  } catch {}
  emit('done')
}

async function skip() {
  try {
    await fetch('/api/profile', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ identity: 'explorer', onboarded: true }),
    })
  } catch {}
  emit('done')
}
</script>

<style scoped>
.onboard-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0,0,0,0.4);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 9999;
}
.onboard-modal {
  background: #fff;
  border-radius: 20px;
  padding: 40px;
  width: 460px;
  max-width: 90vw;
  box-shadow: 0 20px 60px rgba(0,0,0,0.15);
  text-align: center;
}
.onboard-icon {
  font-size: 48px;
  margin-bottom: 12px;
}
h2 {
  font-size: 22px;
  color: #2c2c2c;
  margin: 0 0 8px 0;
}
.onboard-desc {
  font-size: 14px;
  color: #9ca3af;
  line-height: 1.6;
  margin: 0 0 24px 0;
}
.identity-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  text-align: left;
  margin-bottom: 24px;
}
.identity-option {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  border: 2px solid #e8e3de;
  border-radius: 12px;
  cursor: pointer;
  transition: all 0.15s;
}
.identity-option:hover {
  border-color: #d1ccc7;
  background: #faf7f3;
}
.identity-option.selected {
  border-color: #d86c5a;
  background: #fef2f0;
}
.io-icon {
  font-size: 24px;
  flex-shrink: 0;
}
.io-text {
  flex: 1;
}
.io-title {
  font-size: 14px;
  font-weight: 600;
  color: #2c2c2c;
}
.io-desc {
  font-size: 12px;
  color: #9ca3af;
  margin-top: 2px;
}
.io-check {
  color: #d86c5a;
  font-weight: bold;
  font-size: 18px;
}
.btn-start {
  width: 100%;
  background: #d86c5a;
  color: white;
  border: none;
  border-radius: 10px;
  padding: 12px;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s;
}
.btn-start:disabled {
  background: #e0dbd6;
  cursor: not-allowed;
}
.btn-start:hover:not(:disabled) {
  background: #c45a48;
}
.btn-skip {
  background: none;
  border: none;
  color: #9ca3af;
  font-size: 13px;
  margin-top: 12px;
  cursor: pointer;
  padding: 8px;
}
.btn-skip:hover {
  color: #6b7280;
}
</style>
