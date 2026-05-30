"""
伏羲安全实验室 — 文件安全检测模块

职责：
  1. 魔数校验（文件头 vs 后缀名）
  2. 文件大小/页数限制
  3. 类型白名单
  4. 已知恶意哈希比对
  5. 输出安全报告（用户可读）

不负责：
  - 病毒查杀（那不是我们该做的）
  - 网络扫描（全部本地）
"""

from chaos_engine.fuxi.scanner import FuxiScanner, ScanResult, SafetyLevel

__all__ = ["FuxiScanner", "ScanResult", "SafetyLevel"]
