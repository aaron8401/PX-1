<template>
  <div class="sidebar-nav">
    <div class="logo" @click="$router.push('/office')">
      <span class="logo-text">PX-1</span>
    </div>
    <nav class="nav-items">
      <div
        v-for="item in navItems"
        :key="item.path"
        class="nav-item"
        :class="{ active: $route.path === item.path }"
        @click="$router.push(item.path)"
      >
        <el-icon :size="22" class="nav-svg">
          <component :is="item.icon" />
        </el-icon>
        <span class="nav-label">{{ item.label }}</span>
      </div>
    </nav>
    <div class="sidebar-footer">
      <div class="guide-btn" @click="$emit('guide')">
        <el-icon :size="14"><QuestionFilled /></el-icon>
        <span>新手引导</span>
      </div>
      <div class="version">v1.0.0</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { OfficeBuilding, FolderOpened, TrendCharts, Setting, QuestionFilled } from '@element-plus/icons-vue'

defineEmits<{ guide: [] }>()

const navItems = [
  { path: '/office', icon: OfficeBuilding, label: '办公室' },
  { path: '/dataroom', icon: FolderOpened, label: '资料室' },
  { path: '/finance', icon: TrendCharts, label: '财务室' },
  { path: '/admin', icon: Setting, label: '总务科' },
]
</script>

<style scoped>
.sidebar-nav {
  height: 100%;
  background: #ffffff;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 12px 0;
  border-right: 1px solid #e0dbd6;
}

.logo {
  width: 44px;
  height: 44px;
  background: #d86c5a;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  margin-bottom: 24px;
}

.logo-text {
  color: white;
  font-weight: bold;
  font-size: 13px;
}

.nav-items {
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: 100%;
  padding: 0 8px;
  flex: 1;
}

.nav-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 10px 4px;
  border-radius: 8px;
  cursor: pointer;
  transition: background 0.2s;
  color: #6b7280;
}

.nav-item:hover {
  background: #f3f0eb;
  color: #374151;
}

.nav-item.active {
  background: #fef2f0;
  color: #d86c5a;
}

.nav-svg {
  display: flex;
  align-items: center;
  justify-content: center;
}

.nav-label {
  font-size: 11px;
  margin-top: 4px;
}

.sidebar-footer {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 8px 0;
  width: 100%;
  border-top: 1px solid #e8e3de;
  margin-top: auto;
}

.guide-btn {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: #9ca3af;
  cursor: pointer;
  padding: 4px 10px;
  border-radius: 6px;
  transition: all 0.15s;
}

.guide-btn:hover {
  background: #f3f0eb;
  color: #d86c5a;
}

.version {
  font-size: 10px;
  color: #d1ccc7;
}
</style>
