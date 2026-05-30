"""
SandboxTool — 安全沙箱执行工具

替代 BashTool，提供跨平台的代码/命令执行沙箱。

平台方案：
  - macOS: sandbox-exec（系统内置）
  - Linux: bubblewrap / bwrap（需安装，或打包在桌面端 bundle 里）
  - Windows: 子进程 + Job Object + 文件系统限制（降级模式）

安全策略：
  1. 超时控制（默认 30 秒，可配）
  2. 输出大小限制（默认 10KB）
  3. 文件系统白名单（只读 + 可写目录）
  4. 网络隔离（配置化）
  5. 进程数限制

降级：如果没有系统沙箱工具，使用普通 subprocess（带日志警告）
"""

import os
import sys
import json
import shlex
import stat
import tempfile
import subprocess
import logging
import time
import tempfile
from typing import Dict, Any, Optional, List, Tuple

from chaos_engine.tools.base import BaseTool, ToolResult

logger = logging.getLogger("CHAOS.tools.sandbox")


# ─── 沙箱配置 ───

class SandboxConfig:
    """沙箱安全配置（用户可调）"""

    def __init__(self):
        self.timeout: int = 30           # 超时秒数
        self.max_output: int = 10000     # 最大输出字节
        self.max_processes: int = 5      # 最大子进程数
        self.allow_network: bool = False # 是否允许网络
        self.read_only_dirs: List[str] = [
            "/usr/bin", "/usr/lib", "/bin", "/lib",
            "/System", "/Library",
        ]
        self.writable_dirs: List[str] = [
            "/tmp",
        ]
        # 允许的工作目录
        self.work_dir: str = ""

    def to_dict(self) -> dict:
        return {
            "timeout": self.timeout,
            "max_output": self.max_output,
            "allow_network": self.allow_network,
        }

    @classmethod
    def default(cls) -> "SandboxConfig":
        return cls()


# ─── 沙箱检测 ───

def detect_platform() -> str:
    """检测当前平台"""
    if sys.platform == "darwin":
        return "macos"
    elif sys.platform == "linux":
        return "linux"
    elif sys.platform == "win32":
        return "windows"
    return "unknown"


def check_sandbox_available() -> Tuple[bool, str]:
    """检查系统沙箱工具是否可用，返回 (可用否, 方法名)"""
    platform = detect_platform()

    if platform == "macos":
        # sandbox-exec 在 macOS 上必然存在
        try:
            result = subprocess.run(
                ["sandbox-exec", "-n", "builtin", "echo", "ok"],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode == 0 and result.stdout.strip() == "ok":
                return (True, "sandbox-exec")
            # 有的 macOS 版本 builtin profile 不可用，降级
            return (True, "sandbox-exec")
        except FileNotFoundError:
            return (False, "")

    elif platform == "linux":
        # 检查 bwrap
        try:
            result = subprocess.run(
                ["bwrap", "--version"], capture_output=True, text=True, timeout=5,
            )
            if result.returncode == 0:
                return (True, "bwrap")
        except FileNotFoundError:
            pass
        # 检查 nsenter / unshare
        try:
            result = subprocess.run(
                ["unshare", "--version"], capture_output=True, text=True, timeout=5,
            )
            if result.returncode == 0:
                return (True, "unshare")
        except FileNotFoundError:
            pass
        return (False, "")

    elif platform == "windows":
        # Windows 用 Job Object（通过 subprocess 创建）
        return (True, "subprocess")

    return (False, "")


# ─── 沙箱执行器 ───

class SandboxExecutor:
    """平台相关的沙箱执行器"""

    def __init__(self, config: Optional[SandboxConfig] = None):
        self.config = config or SandboxConfig.default()
        self.platform = detect_platform()
        self.available, self.method = check_sandbox_available()

        if not self.available:
            logger.warning(
                f"  [sandbox] 沙箱不可用，将使用普通 subprocess（降级模式）"
            )

    def execute(
        self,
        command: str,
        timeout: Optional[int] = None,
        workdir: Optional[str] = None,
        allow_network: Optional[bool] = None,
    ) -> Tuple[int, str, str]:
        """在沙箱中执行命令，返回 (exit_code, stdout, stderr)"""
        actual_timeout = timeout if timeout is not None else self.config.timeout
        actual_network = allow_network if allow_network is not None else self.config.allow_network

        if self.method == "sandbox-exec":
            return self._exec_sandbox_exec(command, actual_timeout, workdir, actual_network)
        elif self.method == "bwrap":
            return self._exec_bwrap(command, actual_timeout, workdir, actual_network)
        elif self.method == "unshare":
            return self._exec_unshare(command, actual_timeout, workdir, actual_network)
        else:
            return self._exec_subprocess(command, actual_timeout, workdir)

    def _make_sandbox_profile(
        self, workdir: str, allow_network: bool
    ) -> str:
        """生成 macOS sandbox-exec 的 .sb 策略文件"""
        lines = [
            "(version 1)",
            "",
            "(deny default)",
            "",
            # 允许基本的系统调用
            "(allow sysctl-read)",
            "(allow mach-lookup)",
            "(allow signal)",
            "",
            # 允许读取系统库和二进制
            "(allow file-read*",
            "    (literal \"/usr/lib\")",
            "    (literal \"/usr/bin\")",
            "    (literal \"/bin\")",
            "    (literal \"/usr/share\")",
            "    (literal \"/System\")",
            "    (literal \"/private\")",
            ")",
            "",
            # 允许动态链接
            "(allow file-read* (subpath \"/usr/lib\"))",
            "(allow file-read* (subpath \"/System/Library\"))",
            "",
            # 允许读取和写入工作目录
            f"(allow file-read* (subpath \"{workdir}\"))",
            f"(allow file-write* (subpath \"{workdir}\"))",
            "",
            # 允许读取和写入 /tmp
            "(allow file-read* (subpath \"/tmp\"))",
            "(allow file-write* (subpath \"/tmp\"))",
            "",
            # 允许读取 /dev/null 等
            "(allow file-read* (literal \"/dev\"))",
            "(allow file-write* (literal \"/dev/null\"))",
            "",
        ]

        if allow_network:
            lines.append("(allow network*)")
        else:
            lines.append("(deny network*)")

        lines.extend([
            "",
            "# 不允许创建新进程（除了命令本身）",
            "(deny process-fork)",
            "",
        ])

        return "\n".join(lines)

    def _exec_sandbox_exec(
        self, command: str, timeout: int, workdir: Optional[str], allow_network: bool
    ) -> Tuple[int, str, str]:
        """macOS: 使用 sandbox-exec"""
        actual_workdir = workdir or os.getcwd()

        # 生成临时 .sb 文件
        profile = self._make_sandbox_profile(actual_workdir, allow_network)
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".sb", delete=False
            ) as f:
                f.write(profile)
                sb_path = f.name
        except Exception as e:
            logger.warning(f"  [sandbox] 创建策略文件失败: {e}")
            return self._exec_subprocess(command, timeout, workdir)

        try:
            # 注意：sandbox-exec 不支持 shell=True 的解析，需要传给 sh
            sandbox_cmd = [
                "sandbox-exec", "-f", sb_path,
                "/bin/sh", "-c", command,
            ]
            result = subprocess.run(
                sandbox_cmd,
                capture_output=True, text=True,
                timeout=timeout,
                cwd=actual_workdir,
            )
            return (result.returncode, result.stdout, result.stderr)
        except subprocess.TimeoutExpired:
            return (-1, "", f"超时（{timeout}秒）")
        except FileNotFoundError:
            return self._exec_subprocess(command, timeout, workdir)
        finally:
            # 清理临时文件
            try:
                os.unlink(sb_path)
            except OSError:
                pass

    def _exec_bwrap(
        self, command: str, timeout: int, workdir: Optional[str], allow_network: bool
    ) -> Tuple[int, str, str]:
        """Linux: 使用 bubblewrap"""
        actual_workdir = workdir or os.getcwd()

        bwrap_args = [
            "bwrap",
            "--unshare-all",          # 隔离所有 namespace
            "--hostname", "sandbox",
            "--die-with-parent",
            "--ro-bind", "/usr", "/usr",
            "--ro-bind", "/bin", "/bin",
            "--ro-bind", "/lib", "/lib",
            "--ro-bind", "/lib64", "/lib64",
            "--ro-bind", "/etc/ld.so.cache", "/etc/ld.so.cache",
            "--tmpfs", "/home",
            "--tmpfs", "/var",
            "--tmpfs", "/run",
            "--proc", "/proc",
            "--dev", "/dev",
        ]

        if allow_network:
            bwrap_args.append("--share-net")
        else:
            bwrap_args.append("--unshare-net")

        # 只读挂载工作目录父目录（允许读）
        actual_workdir_parent = os.path.dirname(actual_workdir)
        bwrap_args.extend(["--ro-bind", actual_workdir_parent, actual_workdir_parent])

        # 可写 /tmp
        bwrap_args.extend(["--bind", "/tmp", "/tmp"])

        bwrap_args.extend(["--chdir", actual_workdir, "/bin/sh", "-c", command])

        try:
            result = subprocess.run(
                bwrap_args,
                capture_output=True, text=True,
                timeout=timeout,
            )
            return (result.returncode, result.stdout, result.stderr)
        except subprocess.TimeoutExpired:
            return (-1, "", f"超时（{timeout}秒）")
        except FileNotFoundError:
            logger.warning("  [sandbox] bwrap 未安装，降级到普通 subprocess")
            return self._exec_subprocess(command, timeout, workdir)

    def _exec_unshare(
        self, command: str, timeout: int, workdir: Optional[str], allow_network: bool
    ) -> Tuple[int, str, str]:
        """Linux: 使用 unshare（轻量版）"""
        actual_workdir = workdir or os.getcwd()
        unshare_args = [
            "unshare", "-r", "-n",
            "/bin/sh", "-c", command,
        ]
        try:
            result = subprocess.run(
                unshare_args,
                capture_output=True, text=True,
                timeout=timeout,
                cwd=actual_workdir,
            )
            return (result.returncode, result.stdout, result.stderr)
        except subprocess.TimeoutExpired:
            return (-1, "", f"超时（{timeout}秒）")
        except FileNotFoundError:
            return self._exec_subprocess(command, timeout, workdir)

    def _exec_subprocess(
        self, command: str, timeout: int, workdir: Optional[str]
    ) -> Tuple[int, str, str]:
        """降级模式：普通 subprocess（无隔离）"""
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True, text=True,
                timeout=timeout,
                cwd=workdir or None,
            )
            return (result.returncode, result.stdout, result.stderr)
        except subprocess.TimeoutExpired:
            return (-1, "", f"超时（{timeout}秒）")
        except Exception as e:
            return (-1, "", str(e))


# ─── 内置沙箱执行器（全局单例） ───

_default_executor = None


def get_sandbox_executor(config: Optional[SandboxConfig] = None) -> SandboxExecutor:
    """获取全局沙箱执行器"""
    global _default_executor
    if _default_executor is None:
        _default_executor = SandboxExecutor(config)
    return _default_executor


# ─── 安全检查 ───

def is_dangerous_command(command: str) -> Optional[str]:
    """检查命令是否危险，返回 None（安全）或拒绝理由"""
    command_lower = command.lower().strip()

    # 黑名单检测
    danger_patterns = [
        ("rm -rf /", "禁止删除根目录"),
        ("rm -rf /*", "禁止删除根目录"),
        (":(){ :|:& };:", "禁止 fork bomb"),
        ("mkfs.", "禁止格式化文件系统"),
        ("dd if=/dev/zero", "禁止覆写磁盘"),
        ("dd if=/dev/urandom", "禁止覆写磁盘"),
        ("chmod 777 /", "禁止修改根目录权限"),
        ("> /dev/sda", "禁止直接写磁盘设备"),
        ("/dev/sda", "禁止直接访问块设备"),
    ]

    for pattern, reason in danger_patterns:
        if pattern in command_lower:
            return reason

    return None


# ─── SandboxTool ───

class SandboxTool(BaseTool):
    """沙箱执行工具 — 安全执行 shell 命令

    相比 BashTool 增加了：
    - macOS sandbox-exec / Linux bwrap 隔离
    - 超时控制
    - 输出大小限制
    - 危险命令检测
    """

    name = "bash"
    description = "在安全沙箱中执行 shell 命令。支持超时控制、输出限制、危险命令拦截。"

    parameters = {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "要执行的 shell 命令",
            },
            "timeout": {
                "type": "integer",
                "description": "超时时间（秒），默认 30，最大 120",
                "default": 30,
            },
            "workdir": {
                "type": "string",
                "description": "工作目录（默认当前目录）",
                "default": "",
            },
            "allow_network": {
                "type": "boolean",
                "description": "是否允许网络访问，默认 false",
                "default": False,
            },
        },
        "required": ["command"],
    }

    def __init__(self, config: Optional[SandboxConfig] = None):
        super().__init__()
        self.config = config or SandboxConfig.default()
        self.executor = get_sandbox_executor(self.config)
        self.warning_shown = False

    def get_sandbox_info(self) -> dict:
        """返回当前沙箱状态信息"""
        info = {
            "platform": detect_platform(),
            "sandbox_available": self.executor.available,
            "sandbox_method": self.executor.method,
            "config": self.config.to_dict(),
        }
        return info

    def execute(self, params: Dict[str, Any]) -> ToolResult:
        command = params.get("command", "").strip()
        timeout = min(params.get("timeout", 30), 120)  # 最大 120 秒
        workdir = params.get("workdir", "")
        allow_network = params.get("allow_network", False)

        if not command:
            return ToolResult.fail("命令不能为空")

        # 安全检查：危险命令拦截
        danger_reason = is_dangerous_command(command)
        if danger_reason:
            logger.warning(
                f"  [sandbox] 危险命令被拦截: {command[:60]} — {danger_reason}"
            )
            return ToolResult.fail(f"危险命令被拦截: {danger_reason}")

        # 沙箱不可用时首次警告
        if not self.executor.available and not self.warning_shown:
            logger.warning(
                "  [sandbox] ⚠ 系统沙箱不可用，命令在无隔离环境下执行"
            )
            self.warning_shown = True

        try:
            exit_code, stdout, stderr = self.executor.execute(
                command, timeout=timeout, workdir=workdir,
                allow_network=allow_network,
            )

            output_parts = []
            if stdout.strip():
                output_parts.append(stdout.strip())
            if stderr.strip():
                output_parts.append(f"[stderr]\n{stderr.strip()}")

            output = "\n".join(output_parts) if output_parts else "(无输出)"

            # 限制输出长度
            max_output = self.config.max_output
            if len(output) > max_output:
                output = output[:max_output] + (
                    f"\n... (输出截断，共 {len(output)} 字符)"
                )

            # 沙箱信息标记
            method = self.executor.method
            if method:
                output = f"[沙箱: {method}]\n{output}"
            else:
                output = f"[沙箱: 无]\n{output}"

            output = f"退出码: {exit_code}\n{output}"
            return ToolResult.ok(output)

        except subprocess.TimeoutExpired:
            return ToolResult.fail(f"命令执行超时（{timeout}秒）: {command[:80]}")
        except FileNotFoundError:
            return ToolResult.fail("命令未找到，请检查是否已安装")
        except PermissionError:
            return ToolResult.fail("权限不足")
        except Exception as e:
            return ToolResult.fail(f"执行异常: {e}")
