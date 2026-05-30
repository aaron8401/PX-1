"""
CHAOS 引擎 — Cron 定时任务调度系统

在后台以 threading 方式运行，支持两种调度模式：
  - interval: 每隔 N 秒执行一次
  - cron: 简化版 cron 表达式（5 位: minute hour day month weekday）

内置默认任务：
  - "清理旧日志": 每天凌晨 3:00 (0 3 * * *)
  - "心跳检测": 每 1800 秒（30 分钟）执行一次
"""

import threading
import time
import logging
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger("CHAOS.cron")


class CronTask:
    """单个定时任务的定义"""

    def __init__(
        self,
        name: str,
        callback: Callable[[], Any],
        schedule_type: str,
        schedule_value: str,
    ):
        self.name = name
        self.callback = callback
        self.schedule_type = schedule_type  # "interval" or "cron"
        self.schedule_value = schedule_value  # seconds or "min hour day month weekday"
        self.last_run: Optional[float] = None
        self.next_run: Optional[float] = None
        self.run_count: int = 0
        self.last_error: Optional[str] = None
        self.enabled: bool = True

    def _parse_cron_field(self, field: str, min_val: int, max_val: int) -> List[int]:
        """解析 cron 表达式中的单个字段，支持 * 和具体数字"""
        field = field.strip()
        if field == "*":
            return list(range(min_val, max_val + 1))
        try:
            val = int(field)
            if min_val <= val <= max_val:
                return [val]
            raise ValueError(f"值 {val} 超出范围 [{min_val}, {max_val}]")
        except ValueError as e:
            raise ValueError(f"cron 字段解析失败 '{field}': {e}")

    def _matches_cron(self, now: datetime) -> bool:
        """检查当前时间是否匹配 cron 表达式"""
        fields = self.schedule_value.strip().split()
        if len(fields) != 5:
            logger.warning(
                f"任务 '{self.name}' cron 表达式无效 '{self.schedule_value}'，跳过"
            )
            return False

        try:
            minutes = self._parse_cron_field(fields[0], 0, 59)
            hours = self._parse_cron_field(fields[1], 0, 23)
            days = self._parse_cron_field(fields[2], 1, 31)
            months = self._parse_cron_field(fields[3], 1, 12)
            weekdays = self._parse_cron_field(fields[4], 0, 6)
        except ValueError as e:
            logger.warning(f"任务 '{self.name}' cron 解析错误: {e}")
            return False

        return (
            now.minute in minutes
            and now.hour in hours
            and now.day in days
            and now.month in months
            and now.weekday() in weekdays
        )

    def should_run(self, now: datetime) -> bool:
        """判断任务是否该在此时执行"""
        if not self.enabled:
            return False

        if self.schedule_type == "interval":
            interval = float(self.schedule_value)
            if self.last_run is None:
                return True
            return (time.time() - self.last_run) >= interval

        elif self.schedule_type == "cron":
            # 每分钟检查一次（主循环以 60 秒为 tick）
            if self._matches_cron(now):
                # 确保在一分钟内只触发一次
                if self.last_run is None:
                    return True
                last_dt = datetime.fromtimestamp(self.last_run)
                if (
                    last_dt.minute != now.minute
                    or last_dt.hour != now.hour
                    or last_dt.day != now.day
                    or last_dt.month != now.month
                ):
                    return True
            return False

        return False

    def execute(self) -> None:
        """执行任务回调"""
        if not self.enabled:
            return
        try:
            logger.info(f"  [cron] 执行任务: {self.name}")
            self.callback()
            self.run_count += 1
            self.last_error = None
        except Exception as e:
            self.last_error = str(e)
            logger.error(f"  [cron] 任务 '{self.name}' 执行失败: {e}")
        self.last_run = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "schedule_type": self.schedule_type,
            "schedule_value": self.schedule_value,
            "run_count": self.run_count,
            "last_run": datetime.fromtimestamp(self.last_run).isoformat()
            if self.last_run
            else None,
            "last_error": self.last_error,
            "enabled": self.enabled,
        }


class CronScheduler:
    """Cron 定时任务调度器，后台 threading 运行"""

    def __init__(self):
        self.tasks: Dict[str, CronTask] = {}
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._stop_event = threading.Event()

    # ─── 任务注册 ───

    def add_interval_task(self, name: str, callback: Callable[[], Any], interval_seconds: int) -> CronTask:
        """注册一个按固定间隔执行的任务"""
        if interval_seconds <= 0:
            raise ValueError("interval_seconds 必须大于 0")
        task = CronTask(name, callback, "interval", str(interval_seconds))
        with self._lock:
            self.tasks[name] = task
        logger.info(f"  [cron] 添加间隔任务: {name} ({interval_seconds}s)")
        return task

    def add_cron_task(self, name: str, callback: Callable[[], Any], cron_expr: str) -> CronTask:
        """注册一个按 cron 表达式执行的任务（5 位: minute hour day month weekday）"""
        task = CronTask(name, callback, "cron", cron_expr)
        with self._lock:
            self.tasks[name] = task
        logger.info(f"  [cron] 添加 cron 任务: {name} ({cron_expr})")
        return task

    def remove_task(self, name: str) -> bool:
        """移除一个任务"""
        with self._lock:
            if name in self.tasks:
                del self.tasks[name]
                logger.info(f"  [cron] 移除任务: {name}")
                return True
            return False

    def get_task(self, name: str) -> Optional[CronTask]:
        return self.tasks.get(name)

    def list_tasks(self) -> List[Dict[str, Any]]:
        """列出所有任务的状态"""
        with self._lock:
            return [task.to_dict() for task in self.tasks.values()]

    # ─── 默认任务 ───

    def _setup_default_tasks(self) -> None:
        """注册内置默认任务"""

        def clean_old_logs():
            """清理旧日志示例任务"""
            logger.info("[cron-task] 清理旧日志执行中...")
            # 实际清理逻辑可由引擎扩展
            data_dir = getattr(self, "_data_dir", None)
            if data_dir:
                import os

                log_files = [
                    os.path.join(data_dir, f)
                    for f in os.listdir(data_dir)
                    if f.endswith(".log") and os.path.isfile(os.path.join(data_dir, f))
                ]
                now = time.time()
                removed = 0
                for fpath in log_files:
                    # 清理 7 天前的日志
                    if now - os.path.getmtime(fpath) > 7 * 86400:
                        try:
                            os.remove(fpath)
                            removed += 1
                        except OSError:
                            pass
                if removed:
                    logger.info(f"[cron-task] 已清理 {removed} 个旧日志文件")
                else:
                    logger.info("[cron-task] 无旧日志需清理")

        def heartbeat():
            """心跳检测示例任务"""
            logger.info("[cron-task] 心跳检测 OK")

        # 每天凌晨 3:00 清理旧日志
        self.add_cron_task("清理旧日志", clean_old_logs, "0 3 * * *")
        # 每 30 分钟（1800 秒）心跳检测
        self.add_interval_task("心跳检测", heartbeat, 1800)

    # ─── 启动/停止 ───

    def start(self) -> None:
        """启动调度器后台线程"""
        if self._running:
            logger.warning("  [cron] 调度器已在运行")
            return

        self._setup_default_tasks()
        self._running = True
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="cron-scheduler")
        self._thread.start()
        logger.info("  [cron] 定时任务调度器已启动")

    def stop(self) -> None:
        """停止调度器"""
        if not self._running:
            return
        self._running = False
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        logger.info("  [cron] 定时任务调度器已停止")

    # ─── 内部循环 ───

    def _run_loop(self) -> None:
        """后台主循环：每秒 tick 一次，每分钟（60 ticks）检查 cron 任务"""
        tick = 0
        while self._running and not self._stop_event.is_set():
            try:
                now = datetime.now()
                tick += 1

                # 每秒检查 interval 任务
                with self._lock:
                    for task in self.tasks.values():
                        if task.schedule_type == "interval" and task.should_run(now):
                            # 在线程中执行，不阻塞调度器
                            threading.Thread(
                                target=task.execute,
                                daemon=True,
                                name=f"cron-task-{task.name}",
                            ).start()

                # 每 60 秒（或每分钟的整秒）检查 cron 任务
                if tick >= 60 or now.second == 0:
                    tick = 0
                    with self._lock:
                        for task in self.tasks.values():
                            if task.schedule_type == "cron" and task.should_run(now):
                                threading.Thread(
                                    target=task.execute,
                                    daemon=True,
                                    name=f"cron-task-{task.name}",
                                ).start()

                # 睡眠 1 秒
                self._stop_event.wait(1.0)

            except Exception as e:
                logger.error(f"  [cron] 调度循环异常: {e}")
                self._stop_event.wait(1.0)
