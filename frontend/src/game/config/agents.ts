import type { AgentConfig } from '../scenes/AgentSprite'

/**
 * PX-1 代理配置
 * 每个 Agent 对应一个部门角色
 */
export const AGENTS: AgentConfig[] = [
  {
    id: 'tech-lead',
    name: '技术总监',
    role: '技术总监',
    dept: '技术部',
    color: 0xffd700,
    initialArea: 'writing',
  },
  {
    id: 'dev-a',
    name: '开发A',
    role: '开发工程师',
    dept: '技术部',
    color: 0x3b82f6,
    initialArea: 'writing',
  },
  {
    id: 'dev-b',
    name: '测试B',
    role: '测试工程师',
    dept: '技术部',
    color: 0x22c55e,
    initialArea: 'writing',
  },
  {
    id: 'admin-dir',
    name: '行政总监',
    role: '行政总监',
    dept: '行政部',
    color: 0xa855f7,
    initialArea: 'breakroom',
  },
  {
    id: 'finance-dir',
    name: '财务总监',
    role: '财务总监',
    dept: '财务部',
    color: 0xf59e0b,
    initialArea: 'breakroom',
  },
]
