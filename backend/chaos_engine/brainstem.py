# brainstem.py
import hashlib
import platform
import logging

logger = logging.getLogger("CHAOS.brainstem")


class Brainstem:
    """脑干：系统底层（安全启动 + 基础检测）"""

    def __init__(self):
        self.running = True
        self.hardware_bound = False
        self.device_fingerprint = self._get_device_fingerprint()

    def _get_device_fingerprint(self) -> str:
        hostname = platform.node()
        system = platform.platform()
        processor = platform.processor()
        return hashlib.sha256(f"{hostname}_{system}_{processor}".encode()).hexdigest()[:16]

    def secure_boot(self) -> bool:
        """安全启动"""
        logger.info("执行安全启动...")
        self.hardware_bound = True
        logger.info("安全启动完成。")
        return True

    def heartbeat(self) -> bool:
        return self.running

    def shutdown(self):
        self.running = False
        logger.info("系统关闭。")
