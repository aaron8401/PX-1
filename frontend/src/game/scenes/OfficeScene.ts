/**
 * PX-1 办公室主场景 - 自适应 RESIZE 模式
 * 所有坐标按设计分辨率 774x720 写，运行时映射到实际画布
 */

import Phaser from 'phaser'
import { AGENTS } from '../config/agents'
import { AgentSprite } from './AgentSprite'

const DESIGN_W = 1280
const DESIGN_H = 720

// Agent 在设计分辨率下的位置
const BASE_POSITIONS: Record<string, { x: number; y: number }> = {
  'tech-lead':   { x: 120, y: 200 },
  'dev-a':       { x: 220, y: 200 },
  'dev-b':       { x: 120, y: 300 },
  'admin-dir':   { x: 450, y: 200 },
  'finance-dir': { x: 1100, y: 200 },
}

export class OfficeScene extends Phaser.Scene {
  private agents: AgentSprite[] = []
  private bg!: Phaser.GameObjects.Image
  private scaleFactor = 1

  constructor() {
    super({ key: 'OfficeScene' })
  }

  preload() {
    this.load.image('bg-office', '/assets/backgrounds/office_bg.png')
    this.load.spritesheet('agent_tech_lead', '/assets/sprites/agent_tech_lead.png', { frameWidth: 48, frameHeight: 64 })
    this.load.spritesheet('agent_boss', '/assets/sprites/agent_boss.png', { frameWidth: 48, frameHeight: 64 })
    this.load.spritesheet('agent_dev_a', '/assets/sprites/agent_dev_a.png', { frameWidth: 48, frameHeight: 64 })
    this.load.spritesheet('agent_dev_b', '/assets/sprites/agent_dev_b.png', { frameWidth: 48, frameHeight: 64 })
    this.load.spritesheet('agent_admin', '/assets/sprites/agent_admin.png', { frameWidth: 48, frameHeight: 64 })
    this.load.spritesheet('agent_finance', '/assets/sprites/agent_finance.png', { frameWidth: 48, frameHeight: 64 })
  }

  create() {
    this.scaleFactor = this.calcScale()

    // 背景图
    this.bg = this.add.image(this.scale.width / 2, this.scale.height / 2, 'bg-office')
    this.bg.setDepth(-1)
    this.fitBg()

    // Agent
    AGENTS.forEach((config, index) => {
      const key = this.spriteKey(config.id)
      if (this.textures.exists(key)) {
        const dirs = ['down', 'left', 'right', 'up']
        dirs.forEach((dir, di) => {
          this.anims.create({
            key: `${config.id}_walk_${dir}`,
            frames: this.anims.generateFrameNumbers(key, { start: di * 2, end: di * 2 + 1 }),
            frameRate: 6, repeat: -1,
          })
        })
        this.anims.create({
          key: `${config.id}_idle_down`,
          frames: [{ key, frame: 0 }],
          frameRate: 1, repeat: -1,
        })
      }
      const agent = new AgentSprite(this, config, index, key, this.scaleFactor, BASE_POSITIONS[config.id])
      this.agents.push(agent)
    })

    this.scale.on('resize', () => {
      this.scaleFactor = this.calcScale()
      this.fitBg()
      this.agents.forEach(a => a.onResize(this.scaleFactor))
    })

    window.addEventListener('px1-agent-action', ((e: CustomEvent) => {
      this.handleAgentAction(e.detail)
    }) as EventListener)
  }

  private calcScale(): number {
    return Math.min(this.scale.width / DESIGN_W, this.scale.height / DESIGN_H)
  }

  private fitBg() {
    if (!this.bg || !this.bg.texture.key) return
    const s = this.calcScale()
    this.bg.setScale(s)
    this.bg.setPosition(this.scale.width / 2, this.scale.height / 2)
  }

  private spriteKey(agentId: string): string {
    const map: Record<string, string> = {
      'tech-lead': 'agent_tech_lead', 'dev-a': 'agent_dev_a', 'dev-b': 'agent_dev_b',
      'admin-dir': 'agent_admin', 'finance-dir': 'agent_finance',
    }
    return map[agentId] || 'agent_tech_lead'
  }

  handleAgentAction(action: { type: string; agentId: string; message?: string }) {
    const agent = this.agents.find(a => a.config.id === action.agentId)
    if (!agent) return
    switch (action.type) {
      case 'bubble': agent.showBubble(action.message || '...'); break
      case 'state': agent.setState(action.message || 'idle'); break
    }
  }
}
