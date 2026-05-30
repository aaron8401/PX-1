import { createRouter, createWebHashHistory } from 'vue-router'

const routes = [
  { path: '/', redirect: '/office' },
  {
    path: '/office',
    name: 'Office',
    component: () => import('@/layouts/OfficeArea.vue'),
    meta: { title: '办公室' },
  },
  {
    path: '/dataroom',
    name: 'DataRoom',
    component: () => import('@/layouts/DataRoom.vue'),
    meta: { title: '资料室' },
  },
  {
    path: '/finance',
    name: 'Finance',
    component: () => import('@/layouts/FinanceRoom.vue'),
    meta: { title: '财务室' },
  },
  {
    path: '/admin',
    name: 'Admin',
    component: () => import('@/layouts/AdminRoom.vue'),
    meta: { title: '总务科' },
  },
]

const router = createRouter({
  history: createWebHashHistory(),
  routes,
})

export default router
