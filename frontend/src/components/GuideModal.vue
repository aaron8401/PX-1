<template>
  <div v-if="current < steps.length - 1" class="guide-overlay">
    <!-- 半透明遮罩 -->
    <div class="guide-mask" @click="$emit('close')"></div>
    <!-- 气泡 -->
    <div class="guide-bubble">
      <div class="gb-header">
        <span class="gb-step">{{ current + 1 }}/{{ steps.length - 1 }}</span>
        <button class="gb-close" @click="$emit('close')">✕</button>
      </div>
      <div class="gb-icon">{{ steps[current].icon }}</div>
      <div class="gb-title">{{ steps[current].title }}</div>
      <div class="gb-desc">{{ steps[current].desc }}</div>
      <div class="gb-actions">
        <button class="gb-skip" @click="$emit('close')">跳过引导</button>
        <button class="gb-next" @click="goNext">下一步</button>
      </div>
    </div>
  </div>
  <!-- 最后一步：全屏祝贺 -->
  <div v-else class="guide-overlay">
    <div class="guide-mask"></div>
    <div class="guide-done">
      <div class="gd-icon">🚀</div>
      <div class="gd-title">配置完成！</div>
      <div class="gd-desc">点右上角「▼ 对话」开始聊天，有问题随时点左侧「新手引导」。</div>
      <button class="gd-btn" @click="$emit('close')">开始使用</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'

const emit = defineEmits<{ close: [] }>()
const router = useRouter()

const current = ref(0)

interface GuideStep {
  title: string
  icon: string
  desc: string
  route: string
  highlight: string
}

const steps: GuideStep[] = [
  {
    title: '选择身份',
    icon: '💻',
    route: '/admin?guide=guide-profile',
    highlight: 'guide-profile',
    desc: '告诉 PX-1 你平时主要用它做什么，影响回复的风格和侧重。之后可随时修改。',
  },
  {
    title: '配置模型',
    icon: '🧠',
    route: '/admin?guide=guide-models',
    highlight: 'guide-models',
    desc: '至少配一个 API Key 才能开始用。推荐 DeepSeek（国内可用，性价比高）。把 Key 填到输入框，确保开关打开。',
  },
  {
    title: '绑定微信',
    icon: '💬',
    route: '/admin?guide=guide-wechat',
    highlight: 'guide-wechat',
    desc: '扫码绑定后微信也能跟 PX-1 聊天。可选，不绑不影响使用。',
  },
  {
    title: '完成',
    icon: '🚀',
    route: '',
    highlight: '',
    desc: '',
  },
]

function goNext() {
  const nextIdx = current.value + 1
  current.value = nextIdx
  const step = steps[nextIdx]
  if (step.route) {
    router.push(step.route)
  }
}

onMounted(() => {
  // 首次加载跳第一步
  const step = steps[0]
  router.push(step.route)
})
</script>

<style scoped>
.guide-overlay {
  position: fixed;
  inset: 0;
  z-index: 9998;
  pointer-events: none;
}

.guide-mask {
  position: absolute;
  inset: 0;
  background: transparent;
  pointer-events: auto;
}

.guide-bubble {
  position: fixed;
  top: 50%;
  right: 24px;
  transform: translateY(-50%);
  width: 300px;
  background: #fff;
  border-radius: 14px;
  box-shadow: 0 8px 32px rgba(0,0,0,0.15);
  padding: 24px;
  pointer-events: auto;
  z-index: 9999;
}

.gb-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.gb-step {
  font-size: 11px;
  color: #9ca3af;
  font-weight: 600;
}

.gb-close {
  background: none;
  border: none;
  font-size: 16px;
  color: #9ca3af;
  cursor: pointer;
  padding: 2px;
  line-height: 1;
}

.gb-close:hover { color: #6b7280; }

.gb-icon {
  font-size: 36px;
  text-align: center;
  margin-bottom: 8px;
}

.gb-title {
  font-size: 16px;
  font-weight: 600;
  color: #2c2c2c;
  text-align: center;
  margin-bottom: 8px;
}

.gb-desc {
  font-size: 13px;
  color: #6b7280;
  line-height: 1.7;
  text-align: center;
  margin-bottom: 20px;
}

.gb-actions {
  display: flex;
  justify-content: space-between;
  gap: 8px;
}

.gb-skip {
  padding: 8px 16px;
  border: none;
  border-radius: 8px;
  background: #f3f0eb;
  color: #9ca3af;
  font-size: 12px;
  cursor: pointer;
  pointer-events: auto;
}

.gb-skip:hover { background: #e8e3de; color: #6b7280; }

.gb-next {
  flex: 1;
  padding: 8px 20px;
  border: none;
  border-radius: 8px;
  background: #d86c5a;
  color: white;
  font-size: 13px;
  cursor: pointer;
  font-weight: 600;
  pointer-events: auto;
}

.gb-next:hover { background: #c45a48; }

/* 完成页 */
.guide-done {
  position: fixed;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  background: #fff;
  border-radius: 20px;
  padding: 40px;
  width: 400px;
  text-align: center;
  box-shadow: 0 20px 60px rgba(0,0,0,0.15);
  pointer-events: auto;
  z-index: 9999;
}

.gd-icon {
  font-size: 56px;
  margin-bottom: 12px;
}

.gd-title {
  font-size: 20px;
  font-weight: 700;
  color: #2c2c2c;
  margin-bottom: 8px;
}

.gd-desc {
  font-size: 14px;
  color: #6b7280;
  line-height: 1.6;
  margin-bottom: 24px;
}

.gd-btn {
  padding: 10px 32px;
  border: none;
  border-radius: 10px;
  background: #d86c5a;
  color: white;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}

.gd-btn:hover { background: #c45a48; }
</style>
