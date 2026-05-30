/**
 * PX-1 Agent 角色精灵类 - RESIZE 自适应
 * 按设计分辨率坐标映射到当前画布
 */

import Phaser from 'phaser'

export interface AgentConfig {
  id: string
  name: string
  role: string
  dept: string
  color: number
  initialArea: string
}

export class AgentSprite {
  public config: AgentConfig
  public sprite: Phaser.GameObjects.Sprite
  private scene: Phaser.Scene
  private basePos: { x: number; y: number }

  constructor(scene: Phaser.Scene, config: AgentConfig, _index: number, spriteKey: string, scaleFactor: number, basePos?: { x: number; y: number }) {
    this.scene = scene
    this.config = config
    this.basePos = basePos || { x: 387, y: 360 }

    const x = this.basePos.x * scaleFactor
    const y = this.basePos.y * scaleFactor

    this.sprite = scene.add.sprite(x, y, spriteKey, 0)
    this.sprite.setDepth(100)
    this.sprite.setScale(1.2 * scaleFactor)

    const idleKey = `${config.id}_idle_down`
    if (scene.anims.exists(idleKey)) {
      this.sprite.play(idleKey)
    }
  }

  onResize(scaleFactor: number) {
    this.sprite.x = this.basePos.x * scaleFactor
    this.sprite.y = this.basePos.y * scaleFactor
    this.sprite.setScale(1.2 * scaleFactor)
  }

  setState(_state: string) {
    // 状态颜色变化
  }

  showBubble(text: string) {
    const bubble = this.scene.add.text(this.sprite.x, this.sprite.y - 32, text, {
      fontSize: '12px',
      color: '#2c2c2c',
      fontFamily: 'monospace',
      backgroundColor: 'rgba(255,255,255,0.9)',
      padding: { x: 6, y: 3 },
    }).setOrigin(0.5).setDepth(200)

    this.scene.time.delayedCall(3000, () => bubble.destroy())
  }

  update(_time: number, _delta: number) {}

  destroy() {
    this.sprite.destroy()
  }
}
