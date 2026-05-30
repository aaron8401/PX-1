"""
MCP Manager — MCP 服务器进程生命周期管理

职责：
1. 根据 PXP manifest 中的 mcp_config 启动/停止 MCP 服务器子进程
2. 管理 MCP 传输协议（stdio / sse）
3. 提供 MCP 工具列表查询和调用接口
4. 进程健康检查和自动重启
"""
import asyncio
import json
import logging
import os
import signal
import subprocess
import time
from typing import Dict, Any, Optional, List

logger = logging.getLogger("CHAOS.mcp_manager")


class MCPServerProcess:
    """单个 MCP 服务器进程"""

    def __init__(self, skill_id: str, mcp_config: dict):
        self.skill_id = skill_id
        self.config = mcp_config
        self.process: Optional[subprocess.Popen] = None
        self.started_at: Optional[float] = None
        self._tools_cache: List[Dict[str, Any]] = []
        self._tools_cached_at: float = 0

    @property
    def is_running(self) -> bool:
        if self.process is None:
            return False
        return self.process.poll() is None

    def start(self) -> bool:
        """启动 MCP 服务器子进程"""
        if self.is_running:
            logger.info(f"  [mcp] {self.skill_id} 已在运行")
            return True

        cmd = self.config.get("command", "")
        args = self.config.get("args", [])
        env = self.config.get("env", {})
        transport = self.config.get("transport", "stdio")

        if not cmd:
            logger.warning(f"  [mcp] {self.skill_id} 缺少启动命令")
            return False

        # 合并环境变量
        full_env = os.environ.copy()
        for k, v in env.items():
            # 跳过占位符 (*** 或空值表示需要用户填写)
            if v and v != "***" and not v.startswith("${"):
                full_env[k] = v

        # 自包含 MCP 支持：如果配置中有 _cwd，设置工作目录
        cwd = self.config.get("_cwd", None)

        try:
            self.process = subprocess.Popen(
                [cmd] + args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=full_env,
                cwd=cwd,
                text=True,
                bufsize=1,
            )
            self.started_at = time.time()
            logger.info(f"  [mcp] {self.skill_id} 已启动 (pid={self.process.pid}, transport={transport})")
            return True
        except FileNotFoundError:
            logger.warning(f"  [mcp] {self.skill_id} 命令未找到: {cmd}")
            return False
        except Exception as e:
            logger.warning(f"  [mcp] {self.skill_id} 启动失败: {e}")
            return False

    def stop(self):
        """停止 MCP 服务器进程"""
        if self.process is None:
            return

        try:
            if self.process.poll() is None:
                # 先发 SIGTERM
                if hasattr(signal, 'SIGTERM'):
                    os.kill(self.process.pid, signal.SIGTERM)
                else:
                    self.process.terminate()

                # 等最多 3 秒
                for _ in range(30):
                    if self.process.poll() is not None:
                        break
                    time.sleep(0.1)

                # 如果还在跑，强制 kill
                if self.process.poll() is None:
                    if hasattr(signal, 'SIGKILL'):
                        os.kill(self.process.pid, signal.SIGKILL)
                    else:
                        self.process.kill()
                    self.process.wait(timeout=2)

            logger.info(f"  [mcp] {self.skill_id} 已停止")
        except Exception as e:
            logger.warning(f"  [mcp] {self.skill_id} 停止异常: {e}")
        finally:
            self.process = None
            self.started_at = None
            self._tools_cache = []

    def get_tools(self, force_refresh: bool = False) -> List[Dict[str, Any]]:
        """获取 MCP 服务器的工具列表（带缓存）"""
        now = time.time()
        if not force_refresh and self._tools_cache and (now - self._tools_cached_at) < 30:
            return self._tools_cache

        if not self.is_running:
            return []

        try:
            # MCP 初始化
            self._write_stdin(json.dumps({
                "jsonrpc": "2.0",
                "method": "initialize",
                "params": {
                    "protocolVersion": "0.1.0",
                    "capabilities": {},
                    "clientInfo": {"name": "CHAOS", "version": "3.0.0"},
                },
                "id": 1,
            }))

            # 等待初始化响应
            resp = self._read_stdout(timeout=3)
            if resp and "result" in resp:
                pass  # 初始化成功

            # 发送 initialized 通知
            self._write_stdin(json.dumps({
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
                "params": {},
            }))

            # 查询工具列表
            self._write_stdin(json.dumps({
                "jsonrpc": "2.0",
                "method": "tools/list",
                "params": {},
                "id": 2,
            }))

            resp = self._read_stdout(timeout=5)
            if resp and "result" in resp:
                tools = resp["result"].get("tools", [])
                self._tools_cache = tools
                self._tools_cached_at = now
                return tools
        except Exception as e:
            logger.warning(f"  [mcp] {self.skill_id} 获取工具列表失败: {e}")

        return []

    def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """调用 MCP 工具"""
        if not self.is_running:
            return {"error": "MCP 服务器未运行"}

        try:
            self._write_stdin(json.dumps({
                "jsonrpc": "2.0",
                "method": "tools/call",
                "params": {
                    "name": tool_name,
                    "arguments": arguments,
                },
                "id": 3,
            }))

            resp = self._read_stdout(timeout=30)
            return resp
        except Exception as e:
            return {"error": f"MCP 调用失败: {e}"}

    def _write_stdin(self, data: str):
        """写入 stdin"""
        if self.process and self.process.stdin:
            self.process.stdin.write(data + "\n")
            self.process.stdin.flush()

    def _read_stdout(self, timeout: float = 3.0) -> Optional[Dict]:
        """从 stdout 读取一行 JSON 响应"""
        if not self.process or not self.process.stdout:
            return None

        import select
        import sys

        if sys.platform == "win32":
            # Windows 不支持 select 在管道上，走阻塞读取+超时
            import threading
            result = [None]

            def reader():
                try:
                    line = self.process.stdout.readline()
                    if line:
                        result[0] = json.loads(line.strip())
                except:
                    pass

            t = threading.Thread(target=reader, daemon=True)
            t.start()
            t.join(timeout=timeout)
            return result[0]
        else:
            # Unix: 用 select 做非阻塞读取
            import select as sel
            import sys as _sys

            # 使用最高效的方式：直接 poll
            import select as _select
            try:
                readable, _, _ = _select.select([self.process.stdout], [], [], timeout)
                if readable:
                    line = self.process.stdout.readline()
                    if line:
                        return json.loads(line.strip())
            except Exception:
                pass
            return None


class MCPManager:
    """MCP 服务器进程管理器

    管理所有 type=mcp 的 PXP 技能包的进程生命周期。
    """

    def __init__(self):
        self._servers: Dict[str, MCPServerProcess] = {}
        self._initialized = False

    def initialize(self):
        """初始化管理器"""
        self._initialized = True
        logger.info("  [mcp_manager] MCP 管理器 v1.0 就绪")

    @property
    def is_ready(self) -> bool:
        return self._initialized

    def register(self, skill_id: str, mcp_config: dict) -> bool:
        """注册并启动 MCP 服务器

        Args:
            skill_id: PXP 技能包 ID
            mcp_config: manifest 中的 mcp_config 字典

        Returns:
            是否启动成功
        """
        if skill_id in self._servers:
            logger.info(f"  [mcp] {skill_id} 已注册，先停止旧进程")
            self.unregister(skill_id)

        server = MCPServerProcess(skill_id, mcp_config)
        ok = server.start()
        if ok:
            self._servers[skill_id] = server
            tools = server.get_tools()
            logger.info(f"  [mcp] {skill_id} 注册成功，{len(tools)} 个工具可用")
        else:
            logger.warning(f"  [mcp] {skill_id} 注册失败")
        return ok

    def unregister(self, skill_id: str):
        """停止并卸载 MCP 服务器"""
        server = self._servers.pop(skill_id, None)
        if server:
            server.stop()
            logger.info(f"  [mcp] {skill_id} 已卸载")

    def stop_all(self):
        """停止所有 MCP 服务器"""
        for sid in list(self._servers.keys()):
            self.unregister(sid)
        logger.info("  [mcp] 所有 MCP 服务器已停止")

    def get_server(self, skill_id: str) -> Optional[MCPServerProcess]:
        """获取 MCP 服务器实例"""
        return self._servers.get(skill_id)

    def is_running(self, skill_id: str) -> bool:
        """检查 MCP 服务器是否在运行"""
        server = self._servers.get(skill_id)
        return server is not None and server.is_running

    def list_servers(self) -> List[Dict[str, Any]]:
        """列出所有已注册的 MCP 服务器"""
        result = []
        for sid, server in self._servers.items():
            tools = server._tools_cache or []
            result.append({
                "skill_id": sid,
                "running": server.is_running,
                "started_at": server.started_at,
                "tools_count": len(tools),
                "tools": [t.get("name", "") for t in tools],
            })
        return result

    def get_all_tools(self) -> List[Dict[str, Any]]:
        """获取所有 MCP 服务器的工具列表"""
        all_tools = []
        for sid, server in self._servers.items():
            if server.is_running:
                tools = server.get_tools()
                for t in tools:
                    t["_skill_id"] = sid
                all_tools.extend(tools)
        return all_tools

    def get_server_count(self) -> int:
        return len(self._servers)
