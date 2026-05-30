"""
WorkflowEngine — 自动化工作流引擎

对标 iOS 快捷指令，用户通过前端点点点创建「当 X 时执行 Y」的自动化规则。

触发类型：
  - timer: 定时触发（cron 表达式或固定间隔）
  - event: 事件触发（预留扩展）

动作类型：
  - run_skill: 执行已安装的技能包（通过 skill_executor）
  - run_command: 执行 shell 命令（通过 BashTool）
  - send_message: 发送消息通知
  - run_tool: 调用工具系统中的任意工具

工作流持久化：JSON 文件存储在 ~/.houtu/workflows/
"""

import os
import json
import time
import copy
import logging
import threading
from datetime import datetime
from typing import Dict, Any, Optional, List, Callable

logger = logging.getLogger("CHAOS.workflow")


# ─── 异常 ───

class WorkflowError(Exception):
    pass


# ─── 触发条件定义 ───

class Trigger:
    """工作流触发条件"""

    TYPE_TIMER = "timer"      # 定时触发
    TYPE_EVENT = "event"      # 事件触发（预留）

    def __init__(self, trigger_type: str, config: dict):
        if trigger_type not in (self.TYPE_TIMER, self.TYPE_EVENT):
            raise WorkflowError(f"不支持的触发类型: {trigger_type}")
        self.type = trigger_type
        self.config = config  # timer: {"schedule": "0 8 * * *"} 或 {"interval": 3600}

    def to_dict(self) -> dict:
        return {"type": self.type, "config": dict(self.config)}

    @classmethod
    def from_dict(cls, data: dict) -> "Trigger":
        return cls(data["type"], data.get("config", {}))

    def describe(self) -> str:
        """给前端展示的文字描述"""
        if self.type == self.TYPE_TIMER:
            cfg = self.config
            if "cron" in cfg:
                return f"定时: {cfg['cron']}"
            elif "interval" in cfg:
                secs = cfg["interval"]
                if secs < 60:
                    return f"每 {secs} 秒"
                elif secs < 3600:
                    return f"每 {secs // 60} 分钟"
                else:
                    return f"每 {secs // 3600} 小时"
            elif "time" in cfg:
                return f"每天 {cfg['time']}"
        return f"触发({self.type})"


# ─── 动作定义 ───

class Action:
    """工作流中的单个动作"""

    TYPE_RUN_SKILL = "run_skill"       # 执行技能包
    TYPE_RUN_COMMAND = "run_command"   # 执行 shell 命令
    TYPE_SEND_MESSAGE = "send_message" # 发送消息通知
    TYPE_RUN_TOOL = "run_tool"         # 调用工具系统

    def __init__(self, action_type: str, params: dict):
        self.type = action_type
        self.params = params  # 不同动作类型参数不同

    def to_dict(self) -> dict:
        return {"type": self.type, "params": dict(self.params)}

    @classmethod
    def from_dict(cls, data: dict) -> "Action":
        return cls(data["type"], data.get("params", {}))

    def describe(self) -> str:
        """给前端展示的文字描述"""
        descs = {
            self.TYPE_RUN_SKILL: f"执行技能: {self.params.get('skill', '?')}",
            self.TYPE_RUN_COMMAND: f"执行命令: {self.params.get('command', '?')[:30]}",
            self.TYPE_SEND_MESSAGE: f"发送消息: {self.params.get('content', '?')[:20]}",
            self.TYPE_RUN_TOOL: f"调用工具: {self.params.get('tool', '?')}",
        }
        return descs.get(self.type, f"动作({self.type})")


# ─── 工作流定义 ───

class Workflow:
    """⼀个完整的自动化工作流"""

    STATUS_ENABLED = "enabled"
    STATUS_DISABLED = "disabled"

    def __init__(
        self,
        workflow_id: str,
        name: str,
        trigger: Trigger,
        actions: List[Action],
        description: str = "",
        status: str = STATUS_ENABLED,
    ):
        self.workflow_id = workflow_id
        self.name = name
        self.description = description
        self.trigger = trigger
        self.actions = actions
        self.status = status
        self.created_at = time.time()
        self.updated_at = time.time()
        self.last_run: Optional[float] = None
        self.run_count: int = 0
        self.last_error: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "workflow_id": self.workflow_id,
            "name": self.name,
            "description": self.description,
            "trigger": self.trigger.to_dict(),
            "actions": [a.to_dict() for a in self.actions],
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_run": self.last_run,
            "run_count": self.run_count,
            "last_error": self.last_error,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Workflow":
        w = cls(
            workflow_id=data["workflow_id"],
            name=data["name"],
            trigger=Trigger.from_dict(data["trigger"]),
            actions=[Action.from_dict(a) for a in data.get("actions", [])],
            description=data.get("description", ""),
            status=data.get("status", cls.STATUS_ENABLED),
        )
        w.created_at = data.get("created_at", time.time())
        w.updated_at = data.get("updated_at", time.time())
        w.last_run = data.get("last_run")
        w.run_count = data.get("run_count", 0)
        w.last_error = data.get("last_error")
        return w

    def is_enabled(self) -> bool:
        return self.status == self.STATUS_ENABLED

    def enable(self):
        self.status = self.STATUS_ENABLED
        self.updated_at = time.time()

    def disable(self):
        self.status = self.STATUS_DISABLED
        self.updated_at = time.time()

    def describe_trigger(self) -> str:
        return self.trigger.describe()

    def describe_actions(self) -> List[str]:
        return [a.describe() for a in self.actions]

    def summary(self) -> dict:
        """前端列表用的摘要信息"""
        return {
            "workflow_id": self.workflow_id,
            "name": self.name,
            "description": self.description,
            "trigger_desc": self.describe_trigger(),
            "actions_desc": self.describe_actions(),
            "status": self.status,
            "run_count": self.run_count,
            "last_run": self.last_run,
            "last_error": self.last_error,
            "created_at": self.created_at,
        }


# ─── 工作流引擎 ───

class WorkflowEngine:
    """自动化工作流引擎 — 管理加载/检查/执行"""

    def __init__(self, workflows_dir: str = None):
        if workflows_dir is None:
            base = os.path.expanduser("~/.houtu")
            workflows_dir = os.path.join(base, "workflows")
        self.workflows_dir = workflows_dir
        os.makedirs(workflows_dir, exist_ok=True)

        self.workflows: Dict[str, Workflow] = {}
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()

        # 外部依赖（初始化时注入）
        self._executor = None   # skill_executor 引用
        self._tool_registry = None  # tool_registry 引用

    def set_dependencies(self, executor=None, tool_registry=None):
        """注入外部依赖"""
        self._executor = executor
        self._tool_registry = tool_registry

    # ─── 持久化 ───

    def _workflow_path(self, workflow_id: str) -> str:
        return os.path.join(self.workflows_dir, f"{workflow_id}.json")

    def save_workflow(self, workflow: Workflow) -> str:
        """保存工作流到 JSON 文件"""
        path = self._workflow_path(workflow.workflow_id)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(workflow.to_dict(), f, ensure_ascii=False, indent=2)
        return path

    def load_workflows(self):
        """加载所有工作流"""
        if not os.path.isdir(self.workflows_dir):
            return
        count = 0
        for fname in sorted(os.listdir(self.workflows_dir)):
            if not fname.endswith(".json"):
                continue
            path = os.path.join(self.workflows_dir, fname)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                workflow = Workflow.from_dict(data)
                self.workflows[workflow.workflow_id] = workflow
                count += 1
            except Exception as e:
                logger.warning(f"  [workflow] 加载失败 {fname}: {e}")
        logger.info(f"  [workflow] 已加载 {count} 个工作流")
        return count

    def delete_workflow_file(self, workflow_id: str):
        """删除工作流文件"""
        path = self._workflow_path(workflow_id)
        if os.path.exists(path):
            os.remove(path)

    # ─── API ───

    def create_workflow(
        self,
        name: str,
        trigger_type: str,
        trigger_config: dict,
        actions: List[dict],
        description: str = "",
    ) -> Workflow:
        """创建一个新工作流"""
        import uuid
        workflow_id = f"wf_{uuid.uuid4().hex[:12]}"
        trigger = Trigger(trigger_type, trigger_config)
        action_objs = [Action(a["type"], a.get("params", {})) for a in actions]
        workflow = Workflow(workflow_id, name, trigger, action_objs, description)
        self.workflows[workflow_id] = workflow
        self.save_workflow(workflow)
        logger.info(f"  [workflow] 已创建: {name} ({workflow_id})")
        return workflow

    def update_workflow(
        self,
        workflow_id: str,
        name: str = None,
        trigger_type: str = None,
        trigger_config: dict = None,
        actions: List[dict] = None,
        description: str = None,
    ) -> Optional[Workflow]:
        """更新工作流"""
        wf = self.workflows.get(workflow_id)
        if not wf:
            return None
        if name is not None:
            wf.name = name
        if description is not None:
            wf.description = description
        if trigger_type and trigger_config is not None:
            wf.trigger = Trigger(trigger_type, trigger_config)
        if actions is not None:
            wf.actions = [Action(a["type"], a.get("params", {})) for a in actions]
        wf.updated_at = time.time()
        self.save_workflow(wf)
        return wf

    def delete_workflow(self, workflow_id: str) -> bool:
        """删除工作流"""
        if workflow_id not in self.workflows:
            return False
        del self.workflows[workflow_id]
        self.delete_workflow_file(workflow_id)
        logger.info(f"  [workflow] 已删除: {workflow_id}")
        return True

    def toggle_workflow(self, workflow_id: str) -> Optional[Workflow]:
        """开关工作流"""
        wf = self.workflows.get(workflow_id)
        if not wf:
            return None
        if wf.is_enabled():
            wf.disable()
        else:
            wf.enable()
        self.save_workflow(wf)
        logger.info(f"  [workflow] {'启用' if wf.is_enabled() else '禁用'}: {wf.name}")
        return wf

    def get_workflow(self, workflow_id: str) -> Optional[Workflow]:
        return self.workflows.get(workflow_id)

    def list_workflows(self) -> List[dict]:
        """返回所有工作流的摘要列表"""
        return [wf.summary() for wf in sorted(
            self.workflows.values(),
            key=lambda w: w.created_at,
            reverse=True,
        )]

    # ─── 执行 ───

    def execute_workflow(self, workflow: Workflow) -> bool:
        """执行一个工作流的所有动作"""
        if not workflow.is_enabled():
            return False

        logger.info(f"  [workflow] ▶ 执行: {workflow.name}")
        all_ok = True

        for i, action in enumerate(workflow.actions):
            try:
                ok = self._execute_action(action)
                if not ok:
                    logger.warning(f"  [workflow]   动作 {i+1} 失败: {action.describe()}")
                    all_ok = False
                else:
                    logger.info(f"  [workflow]   动作 {i+1} ✅ {action.describe()}")
            except Exception as e:
                logger.error(f"  [workflow]   动作 {i+1} 异常: {e}")
                all_ok = False
                workflow.last_error = str(e)
                break

        workflow.last_run = time.time()
        if all_ok:
            workflow.run_count += 1
            workflow.last_error = None
        self.save_workflow(workflow)
        return all_ok

    def _execute_action(self, action: Action) -> bool:
        """执行单个动作"""
        if action.type == Action.TYPE_RUN_SKILL:
            return self._exec_run_skill(action.params)
        elif action.type == Action.TYPE_RUN_COMMAND:
            return self._exec_run_command(action.params)
        elif action.type == Action.TYPE_SEND_MESSAGE:
            return self._exec_send_message(action.params)
        elif action.type == Action.TYPE_RUN_TOOL:
            return self._exec_run_tool(action.params)
        else:
            logger.warning(f"  [workflow] 未知动作类型: {action.type}")
            return False

    def _exec_run_skill(self, params: dict) -> bool:
        """执行技能包"""
        if not self._executor:
            logger.warning("  [workflow] skill_executor 未注入")
            return False
        skill_name = params.get("skill", "")
        skill_params = params.get("params", {})
        # 按名称匹配技能包
        for sinfo in self._executor.loader.loaded_skills.values():
            if sinfo.name == skill_name or sinfo.skill_id == skill_name:
                result = self._executor.execute_skill(sinfo, skill_params)
                logger.info(f"  [workflow]   技能结果: {str(result)[:100]}")
                return True
        logger.warning(f"  [workflow] 技能包未找到: {skill_name}")
        return False

    def _exec_run_command(self, params: dict) -> bool:
        """执行 shell 命令"""
        import subprocess
        command = params.get("command", "")
        timeout = params.get("timeout", 30)
        if not command:
            return False
        try:
            result = subprocess.run(
                command, shell=True, capture_output=True, text=True,
                timeout=timeout,
            )
            logger.info(f"  [workflow]   命令退出码: {result.returncode}")
            return result.returncode == 0
        except subprocess.TimeoutExpired:
            logger.warning(f"  [workflow]   命令超时: {command[:50]}")
            return False
        except Exception as e:
            logger.warning(f"  [workflow]   命令异常: {e}")
            return False

    def _exec_send_message(self, params: dict) -> bool:
        """发送消息通知（写入消息队列或日志）"""
        content = params.get("content", "")
        if not content:
            return False
        logger.info(f"  [workflow]   📨 消息: {content[:100]}")
        return True

    def _exec_run_tool(self, params: dict) -> bool:
        """调用工具系统"""
        if not self._tool_registry:
            logger.warning("  [workflow] tool_registry 未注入")
            return False
        tool_name = params.get("tool", "")
        tool_params = params.get("params", {})
        try:
            result = self._tool_registry.execute_tool_call(tool_name, tool_params)
            logger.info(f"  [workflow]   工具结果: {str(result)[:100]}")
            return True
        except Exception as e:
            logger.warning(f"  [workflow]   工具异常: {e}")
            return False

    # ─── 定时检查 ───

    def _check_timer_triggers(self):
        """检查所有 timer 类型的工作流是否需要触发"""
        now = datetime.now()
        now_ts = time.time()

        for wf in self.workflows.values():
            if not wf.is_enabled():
                continue
            if wf.trigger.type != Trigger.TYPE_TIMER:
                continue

            cfg = wf.trigger.config

            # cron 表达式
            if "cron" in cfg:
                from chaos_engine.cron_scheduler import CronTask as _CT
                # 用 CronTask 的 _matches_cron 逻辑
                try:
                    fields = cfg["cron"].strip().split()
                    if len(fields) == 5:
                        # 简易匹配
                        from chaos_engine.cron_scheduler import CronTask
                        task = CronTask(
                            wf.workflow_id, lambda: None, "cron", cfg["cron"]
                        )
                        if task._matches_cron(now):
                            # 确保同一分钟内不重复触发
                            if wf.last_run is None or \
                               (now_ts - wf.last_run) > 55:
                                logger.info(
                                    f"  [workflow] ⏰ 定时触发: {wf.name}"
                                )
                                self.execute_workflow(wf)
                except Exception:
                    pass

            # 固定间隔
            elif "interval" in cfg:
                interval = cfg["interval"]
                if wf.last_run is None or (now_ts - wf.last_run) >= interval:
                    logger.info(f"  [workflow] ⏰ 间隔触发: {wf.name}")
                    self.execute_workflow(wf)

            # 每天固定时间
            elif "time" in cfg:
                time_str = cfg["time"]  # "HH:MM"
                try:
                    h, m = time_str.split(":")
                    if now.hour == int(h) and now.minute == int(m):
                        if wf.last_run is None or \
                           (now_ts - wf.last_run) > 55:
                            logger.info(
                                f"  [workflow] ⏰ 定时触发: {wf.name}"
                            )
                            self.execute_workflow(wf)
                except Exception:
                    pass

    # ─── 启动/停止 ───

    def start(self):
        """启动工作流引擎后台线程"""
        if self._running:
            return

        self.load_workflows()
        self._running = True
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop, daemon=True, name="workflow-engine"
        )
        self._thread.start()
        logger.info("  [workflow] 自动化工作流引擎已启动")

    def stop(self):
        """停止工作流引擎"""
        if not self._running:
            return
        self._running = False
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        logger.info("  [workflow] 自动化工作流引擎已停止")

    def _run_loop(self):
        """后台主循环：每秒检查一次"""
        tick = 0
        while self._running and not self._stop_event.is_set():
            try:
                with self._lock:
                    self._check_timer_triggers()
                self._stop_event.wait(1.0)
                tick += 1
            except Exception as e:
                logger.error(f"  [workflow] 循环异常: {e}")
                self._stop_event.wait(1.0)
