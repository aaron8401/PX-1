"""PX-1 安全检测模块（第一层）

无额外依赖，全部基于 Python 标准库 + 系统命令。

检测项：
1. 网络端口监控 — lsof/netstat 检测监听端口变化
2. 文件完整性 — SHA256 快照对比
3. 请求频率审计 — API/WS 调用频率统计
4. 安全配置检查 — 防火墙、SSH、共享目录等
5. 连接审计 — 当前活跃连接数
"""

import os
import json
import time
import hashlib
import logging
import subprocess
import socket
import re
from pathlib import Path
from typing import Optional

logger = logging.getLogger("px1.security")

DATA_DIR = None
_SNAPSHOT_PATH = None
_last_port_snapshot: set[str] = set()
_last_file_snapshot: dict[str, str] = {}
_request_log: list[float] = []
_MAX_REQUEST_LOG = 1000


def init(data_dir: str):
    global DATA_DIR, _SNAPSHOT_PATH
    DATA_DIR = data_dir
    _SNAPSHOT_PATH = os.path.join(data_dir, "security_snapshot.json")
    _load_snapshot()


def _load_snapshot():
    global _last_port_snapshot, _last_file_snapshot
    if _SNAPSHOT_PATH and os.path.exists(_SNAPSHOT_PATH):
        try:
            with open(_SNAPSHOT_PATH, "r") as f:
                s = json.load(f)
            _last_port_snapshot = set(s.get("ports", []))
            _last_file_snapshot = s.get("files", {})
        except (json.JSONDecodeError, OSError):
            pass


def _save_snapshot():
    if not _SNAPSHOT_PATH:
        return
    try:
        with open(_SNAPSHOT_PATH, "w") as f:
            json.dump({
                "ports": list(_last_port_snapshot),
                "files": _last_file_snapshot,
                "updated_at": time.time(),
            }, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


# ─── 1. 端口监控 ───

def get_listening_ports() -> set[str]:
    """获取当前所有监听端口"""
    ports = set()
    try:
        if os.name == "nt":
            # Windows: netstat -an
            r = subprocess.run(["netstat", "-an"], capture_output=True, text=True, timeout=5)
            for line in r.stdout.split("\n"):
                if "LISTENING" in line:
                    parts = line.strip().split()
                    for p in parts:
                        if ":" in p and "." in p:
                            ports.add(p)
        else:
            r = subprocess.run(
                ["lsof", "-iTCP", "-sTCP:LISTEN", "-P", "-n"],
                capture_output=True, text=True, timeout=5
            )
            for line in r.stdout.split("\n"):
                parts = line.strip().split()
                if len(parts) >= 9:
                    addr = parts[8]
                    ports.add(addr)
    except (subprocess.SubprocessError, FileNotFoundError):
        try:
            r = subprocess.run(
                ["netstat", "-an"],
                capture_output=True, text=True, timeout=5
            )
            for line in r.stdout.split("\n"):
                if "LISTEN" in line or "LISTENING" in line:
                    parts = line.strip().split()
                    for p in parts:
                        if ":" in p and "." in p:
                            ports.add(p)
        except (subprocess.SubprocessError, FileNotFoundError):
            pass
    return ports


def check_ports() -> dict:
    """检查端口变化，返回新增/消失的端口"""
    global _last_port_snapshot
    current = get_listening_ports()
    if not _last_port_snapshot:
        _last_port_snapshot = current
        _save_snapshot()
        return {"new": [], "gone": [], "total": len(current), "status": "baseline"}

    new_ports = current - _last_port_snapshot
    gone_ports = _last_port_snapshot - current
    _last_port_snapshot = current
    _save_snapshot()

    status = "safe"
    if new_ports:
        status = "warn"

    return {
        "new": sorted(new_ports)[:10],
        "gone": sorted(gone_ports)[:10],
        "total": len(current),
        "status": status,
        "all": sorted(current)[:50],
    }


# ─── 2. 文件完整性 ───

def _hash_file(path: str) -> Optional[str]:
    """计算文件 SHA256"""
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def _scan_directory(base_dir: str) -> dict[str, str]:
    """扫描目录下所有文件，返回 {相对路径: hash}"""
    result = {}
    base = Path(base_dir)
    if not base.exists():
        return result
    patterns = ["*.py", "*.vue", "*.ts", "*.js", "*.json", "*.yaml", "*.yml", "*.html", "*.css"]
    for pattern in patterns:
        for f in base.rglob(pattern):
            if ".git/" in str(f) or "__pycache__/" in str(f) or "node_modules/" in str(f) or "venv/" in str(f):
                continue
            rel = str(f.relative_to(base.parent)) if base.parent else str(f)
            h = _hash_file(str(f))
            if h:
                result[rel] = h
    return result


def check_files(project_dir: str = None) -> dict:
    """检查文件完整性变化"""
    global _last_file_snapshot
    if not project_dir:
        project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        project_dir = os.path.dirname(project_dir)  # 到 new-pangu 根目录

    current = _scan_directory(project_dir)
    if not _last_file_snapshot:
        _last_file_snapshot = current
        _save_snapshot()
        return {"changed": [], "added": [], "deleted": [], "total": len(current), "status": "baseline"}

    changed = []
    added = []
    deleted = []

    for path, h in current.items():
        old_h = _last_file_snapshot.get(path)
        if old_h is None:
            added.append(path)
        elif old_h != h:
            changed.append(path)

    for path in _last_file_snapshot:
        if path not in current:
            deleted.append(path)

    _last_file_snapshot = current
    _save_snapshot()

    status = "safe"
    if changed or added or deleted:
        status = "warn"

    return {
        "changed": changed[:10],
        "added": added[:10],
        "deleted": deleted[:10],
        "total": len(current),
        "status": status,
    }


# ─── 3. 请求频率审计 ───

def record_request():
    """记录一次 API 请求"""
    global _request_log
    _request_log.append(time.time())
    if len(_request_log) > _MAX_REQUEST_LOG:
        _request_log = _request_log[-_MAX_REQUEST_LOG:]


def check_requests() -> dict:
    """检查请求频率"""
    global _request_log
    now = time.time()
    # 清理 1 分钟前的记录
    recent = [t for t in _request_log if now - t < 60]
    _request_log = recent

    count_1m = len(recent)
    count_5m = len([t for t in _request_log if now - t < 300])
    count_24h = len(_request_log)

    status = "safe"
    if count_1m > 100:
        status = "warn"
    if count_1m > 500:
        status = "danger"

    return {
        "last_1m": count_1m,
        "last_5m": count_5m,
        "last_24h": count_24h,
        "status": status,
    }


# ─── 4. 安全配置检查 ───

def _check_macos_security() -> list[dict]:
    """macOS 安全检查项"""
    results = []

    # 防火墙
    try:
        r = subprocess.run(["/usr/libexec/ApplicationFirewall/socketfilterfw", "--getglobalstate"],
                           capture_output=True, text=True, timeout=5)
        fw_on = "enabled" in r.stdout.lower()
        results.append({
            "name": "macOS 防火墙",
            "status": "safe" if fw_on else "warn",
            "status_label": "已启用" if fw_on else "已关闭",
            "suggestion": "" if fw_on else "建议在 系统设置 > 网络 > 防火墙 中开启",
        })
    except Exception:
        results.append({"name": "macOS 防火墙", "status": "warn", "status_label": "无法检测", "suggestion": ""})

    # 远程登录 (SSH)
    try:
        r = subprocess.run(["systemsetup", "-getremotelogin"], capture_output=True, text=True, timeout=5)
        ssh_on = "on" in r.stdout.lower()
        results.append({
            "name": "远程登录 (SSH)",
            "status": "safe" if not ssh_on else "warn",
            "status_label": "已关闭" if not ssh_on else "已开启",
            "suggestion": "" if not ssh_on else "如不需要远程管理，建议关闭",
        })
    except Exception:
        results.append({"name": "远程登录 (SSH)", "status": "safe", "status_label": "无法检测", "suggestion": ""})

    # 自动登录
    try:
        r = subprocess.run(["defaults", "read", "/Library/Preferences/com.apple.loginwindow",
                            "autoLoginUser"], capture_output=True, text=True, timeout=5)
        auto_login = bool(r.stdout.strip())
        results.append({
            "name": "自动登录",
            "status": "safe" if not auto_login else "warn",
            "status_label": "已关闭" if not auto_login else "已开启",
            "suggestion": "" if not auto_login else "建议关闭自动登录，使用密码登录",
        })
    except Exception:
        results.append({"name": "自动登录", "status": "safe", "status_label": "无法检测", "suggestion": ""})

    # 屏幕锁
    try:
        r = subprocess.run(["defaults", "read", "-g", "com.apple.screensaver"],
                           capture_output=True, text=True, timeout=5)
        has_screensaver = bool(r.stdout.strip())
        results.append({
            "name": "屏幕保护/锁屏",
            "status": "safe" if has_screensaver else "warn",
            "status_label": "已设置" if has_screensaver else "未设置",
            "suggestion": "" if has_screensaver else "建议设置屏幕保护并勾选'进入休眠或屏幕保护后要求输入密码'",
        })
    except Exception:
        results.append({"name": "屏幕保护/锁屏", "status": "safe", "status_label": "无法检测", "suggestion": ""})

    return results


def _check_linux_security() -> list[dict]:
    """Linux 安全检查项"""
    results = []

    # firewalld / ufw
    for cmd in [["systemctl", "is-active", "firewalld"], ["ufw", "status"]]:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            if "active" in r.stdout.lower() or "active" in r.stderr.lower() or "enabled" in r.stdout.lower():
                results.append({"name": "防火墙", "status": "safe", "status_label": "运行中", "suggestion": ""})
                break
        except Exception:
            pass
    else:
        results.append({"name": "防火墙", "status": "warn", "status_label": "未检测到", "suggestion": "建议启用 firewalld 或 ufw"})

    # SSH
    ssh_config = Path("/etc/ssh/sshd_config")
    if ssh_config.exists():
        try:
            content = ssh_config.read_text()
            permit_root = re.search(r"^PermitRootLogin\s+(\S+)", content, re.M)
            root_login = permit_root and permit_root.group(1).lower() != "no"
            password_auth = "PasswordAuthentication no" not in content
            results.append({
                "name": "SSH 安全配置",
                "status": "warn" if root_login or password_auth else "safe",
                "status_label": "需优化" if root_login or password_auth else "良好",
                "suggestion": "建议禁止 root 登录并禁用密码认证" if root_login else "",
            })
        except Exception:
            pass

    return results


def _check_windows_security() -> list[dict]:
    """Windows 安全检查项"""
    results = []

    # Windows Defender 防火墙
    try:
        r = subprocess.run(["netsh", "advfirewall", "show", "allprofiles"],
                           capture_output=True, text=True, timeout=5)
        fw_on = "ON" in r.stdout.upper() or "启用" in r.stdout
        results.append({
            "name": "Windows Defender 防火墙",
            "status": "safe" if fw_on else "warn",
            "status_label": "已启用" if fw_on else "已关闭",
            "suggestion": "" if fw_on else "建议在 控制面板 > Windows Defender 防火墙 中开启",
        })
    except Exception:
        results.append({"name": "Windows Defender 防火墙", "status": "warn", "status_label": "无法检测", "suggestion": ""})

    # 远程桌面
    try:
        r = subprocess.run(["reg", "query", r"HKLM\SYSTEM\CurrentControlSet\Control\Terminal Server",
                            "/v", "fDenyTSConnections"], capture_output=True, text=True, timeout=5)
        rdp_disabled = "0x1" in r.stdout
        results.append({
            "name": "远程桌面 (RDP)",
            "status": "safe" if rdp_disabled else "warn",
            "status_label": "已关闭" if rdp_disabled else "已开启",
            "suggestion": "" if rdp_disabled else "如不需要远程管理，建议关闭远程桌面",
        })
    except Exception:
        results.append({"name": "远程桌面 (RDP)", "status": "safe", "status_label": "无法检测", "suggestion": ""})

    # Windows 更新
    try:
        r = subprocess.run(["powershell", "-Command",
                            "(Get-WmiObject -Class Win32_QuickFixEngineering).Count"],
                           capture_output=True, text=True, timeout=10)
        update_count = r.stdout.strip()
        results.append({
            "name": "系统更新",
            "status": "safe" if update_count and update_count != "0" else "warn",
            "status_label": f"{update_count} 个补丁" if update_count and update_count != "0" else "建议更新",
            "suggestion": "" if update_count and update_count != "0" else "建议运行 Windows Update 安装最新补丁",
        })
    except Exception:
        results.append({"name": "系统更新", "status": "warn", "status_label": "无法检测", "suggestion": ""})

    # 用户账户控制 (UAC)
    try:
        r = subprocess.run(["reg", "query", r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System",
                            "/v", "EnableLUA"], capture_output=True, text=True, timeout=5)
        uac_on = "0x1" in r.stdout
        results.append({
            "name": "用户账户控制 (UAC)",
            "status": "safe" if uac_on else "warn",
            "status_label": "已启用" if uac_on else "已关闭",
            "suggestion": "" if uac_on else "建议开启 UAC 以增强系统安全性",
        })
    except Exception:
        results.append({"name": "用户账户控制 (UAC)", "status": "safe", "status_label": "无法检测", "suggestion": ""})

    return results


def check_security_config() -> list[dict]:
    """检查系统安全配置"""
    if os.name == "nt":
        return _check_windows_security()
    if os.name == "posix":
        if os.uname().sysname == "Darwin":
            return _check_macos_security()
        return _check_linux_security()
    return []


# ─── 5. 连接审计 ───

def check_connections(ws_count: int = 0) -> dict:
    """检查当前连接状态"""
    try:
        if os.name == "nt":
            r = subprocess.run(["netstat", "-an"], capture_output=True, text=True, timeout=5)
            lines = [l for l in r.stdout.split("\n") if "ESTABLISHED" in l]
            return {
                "established": len(lines),
                "websocket": ws_count,
                "status": "safe" if len(lines) < 100 else "warn",
            }
        else:
            r = subprocess.run(
                ["lsof", "-i", "-P", "-n"],
                capture_output=True, text=True, timeout=5
            )
            lines = [l for l in r.stdout.split("\n") if "ESTABLISHED" in l]
            return {
                "established": len(lines),
                "websocket": ws_count,
                "status": "safe" if len(lines) < 100 else "warn",
            }
    except (subprocess.SubprocessError, FileNotFoundError):
        pass
    return {"established": 0, "websocket": ws_count, "status": "safe"}


# ─── 汇总 ───

def get_full_report(project_dir: str = None, ws_count: int = 0) -> dict:
    """获取完整安全报告"""
    return {
        "ports": check_ports(),
        "files": check_files(project_dir),
        "requests": check_requests(),
        "config": check_security_config(),
        "connections": check_connections(ws_count),
        "timestamp": time.time(),
    }
