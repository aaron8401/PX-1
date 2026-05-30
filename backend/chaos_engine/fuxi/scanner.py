"""
FuxiScanner — 伏羲文件安全检测器

流程：
  1. 读取文件头 magic bytes → 识别真实类型
  2. 校验文件大小/页数是否在限制范围内
  3. 检查类型白名单
  4. 计算 SHA256 哈希，比对已知恶意库
  5. 输出 ScanResult（安全报告）
"""

import os
import json
import hashlib
import logging
from dataclasses import dataclass, field
from typing import Optional, List, Tuple

logger = logging.getLogger("CHAOS.fuxi")

# ─── 安全等级 ───

class SafetyLevel:
    SAFE = "safe"           # 安全通过
    WARNING = "warning"     # 有风险但可处理（如类型不匹配）
    BLOCKED = "blocked"     # 阻止（超限/黑名单）
    ERROR = "error"         # 检测出错


# ─── 文件类型魔数 ───

# (魔数, 偏移量, 对应MIME, 说明)
MAGIC_PATTERNS = [
    (b"%PDF", 0, "application/pdf", "PDF 文档"),
    (b"\x50\x4B\x03\x04", 0, "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "DOCX 文档"),
    (b"\x50\x4B\x03\x04", 0, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "XLSX 表格"),
    (b"\x89PNG\r\n\x1a\n", 0, "image/png", "PNG 图片"),
    (b"\xFF\xD8\xFF", 0, "image/jpeg", "JPEG 图片"),
    (b"GIF87a", 0, "image/gif", "GIF 图片"),
    (b"GIF89a", 0, "image/gif", "GIF 图片"),
    (b"BM", 0, "image/bmp", "BMP 图片"),
    (b"RIFF", 0, "image/webp", "WebP 图片"),
    (b"\x49\x49\x2A\x00", 0, "image/tiff", "TIFF 图片"),
    (b"\x4D\x4D\x00\x2A", 0, "image/tiff", "TIFF 图片"),
    (b"PK\x03\x04", 0, "application/zip", "ZIP 压缩包"),
    (b"\\x1f\\x8b", 0, "application/gzip", "GZIP 压缩包"),
]

# 文件后缀 → 期望的魔数类型映射
SUFFIX_MAGIC_MAP = {
    ".pdf": ["application/pdf"],
    ".docx": ["application/vnd.openxmlformats-officedocument.wordprocessingml.document"],
    ".xlsx": ["application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"],
    ".png": ["image/png"],
    ".jpg": ["image/jpeg"],
    ".jpeg": ["image/jpeg"],
    ".gif": ["image/gif"],
    ".bmp": ["image/bmp"],
    ".webp": ["image/webp"],
    ".tiff": ["image/tiff"],
    ".tif": ["image/tiff"],
    ".txt": ["text/plain"],
}

# 类型白名单（允许处理）
ALLOWED_TYPES = [
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/bmp",
    "image/webp",
    "image/tiff",
]

# 图片类型（需 OCR）
IMAGE_TYPES = {
    "image/png", "image/jpeg", "image/gif",
    "image/bmp", "image/webp", "image/tiff",
}

# 文档类型（需 PDF/DOCX 解析）
DOC_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


# ─── 限制常量 ───

MAX_FILE_SIZE = 10 * 1024 * 1024       # 10MB
MAX_PDF_PAGES = 50                     # PDF 最多处理 50 页
MAX_TEXT_LENGTH = 100 * 1024           # 提取文本最多 100KB
MAX_IMAGE_PIXELS = 20_000_000          # 图片最大 2000万像素（约 5K×4K）


# ─── 扫描结果 ───

@dataclass
class ScanResult:
    """文件扫描结果 + 安全报告"""
    file_name: str
    file_size: int
    detected_mime: str                 # 魔数检测的真实 MIME
    claimed_suffix: str                # 用户文件的后缀
    mime_match: bool                   # 魔数 vs 后缀是否一致
    is_allowed_type: bool              # 是否在白名单中
    sha256: str                        # 文件哈希
    is_known_malicious: bool           # 是否已知恶意文件
    safety_level: str                  # SafetyLevel.SAFE / WARNING / BLOCKED
    warnings: List[str] = field(default_factory=list)
    page_count: Optional[int] = None   # PDF 页数
    text_length: Optional[int] = None  # 提取文本长度

    def is_safe(self) -> bool:
        return self.safety_level == SafetyLevel.SAFE

    def is_blocked(self) -> bool:
        return self.safety_level == SafetyLevel.BLOCKED

    def to_report(self) -> dict:
        """生成用户可读的安全报告"""
        icon = "✅" if self.is_safe() else ("⚠️" if self.safety_level == SafetyLevel.WARNING else "🚫")

        lines = [
            f"{icon} 文件安全报告 — {self.file_name}",
            "─" * 40,
        ]

        # 类型检测
        type_status = "✅ 通过" if self.mime_match else "⚠️ 不匹配"
        lines.append(f"📄 类型: {self.detected_mime}（后缀: {self.claimed_suffix}）{type_status}")

        # 大小
        size_mb = self.file_size / (1024 * 1024)
        size_ok = self.file_size <= MAX_FILE_SIZE
        size_status = "✅ 通过" if size_ok else "🚫 超限"
        lines.append(f"📦 大小: {size_mb:.1f}MB {size_status}")

        # 页数（PDF）
        if self.page_count is not None:
            page_ok = self.page_count <= MAX_PDF_PAGES
            page_status = "✅ 通过" if page_ok else "🚫 超限"
            lines.append(f"📃 页数: {self.page_count}页 {page_status}")

        # 哈希
        lines.append(f"🔑 哈希: {self.sha256[:16]}...")

        # 警告列表
        if self.warnings:
            lines.append("")
            lines.append("⚠️ 注意事项:")
            for w in self.warnings:
                lines.append(f"  • {w}")

        # 安全结论
        lines.append("")
        if self.is_safe():
            lines.append("✅ 安全通过，未检测到风险")
        elif self.is_blocked():
            lines.append("🚫 文件已阻止，存在安全风险")
        else:
            lines.append("⚠️ 文件存在异常，请注意")

        return {"report": "\n".join(lines), "level": self.safety_level}

    def short_status(self) -> str:
        """简短状态（显示在文件图标旁）"""
        if self.is_safe():
            return "🛡"
        elif self.is_blocked():
            return "🚫"
        return "⚠️"


# ─── 魔数检测 ───

def _detect_mime_from_magic(data: bytes) -> Optional[str]:
    """通过文件头魔数检测真实 MIME 类型"""
    for magic, offset, mime, _ in MAGIC_PATTERNS:
        if data[offset:offset + len(magic)] == magic:
            return mime
    return None


def _detect_mime_description(data: bytes) -> str:
    """获取魔数匹配的描述文字"""
    for magic, offset, _, desc in MAGIC_PATTERNS:
        if data[offset:offset + len(magic)] == magic:
            return desc
    return "未知类型"


def _format_bytes(n: int) -> str:
    """可读的文件大小"""
    if n < 1024:
        return f"{n}B"
    elif n < 1024 * 1024:
        return f"{n/1024:.1f}KB"
    else:
        return f"{n/(1024*1024):.1f}MB"


# ─── 恶意文件哈希库（内置已知恶意样本，可热更新） ───

class MalwareHashDB:
    """已知恶意文件哈希库（简化版）"""

    def __init__(self):
        self._hashes: set = set()
        self._load_builtin()

    def _load_builtin(self):
        """加载内置已知恶意哈希"""
        # 实际部署时从本地文件加载
        # self._hashes.update(["d4c9b9...", ...])
        pass

    def check(self, sha256: str) -> bool:
        """检查哈希是否已知恶意"""
        return sha256 in self._hashes

    def add_hash(self, sha256: str):
        """添加新的恶意哈希"""
        self._hashes.add(sha256)

    def save(self, path: str):
        """持久化哈希库"""
        with open(path, "w") as f:
            for h in sorted(self._hashes):
                f.write(h + "\n")

    def load(self, path: str):
        """加载哈希库"""
        if os.path.exists(path):
            with open(path) as f:
                self._hashes.update(line.strip() for line in f if line.strip())


# ─── 伏羲扫描器 ───

class FuxiScanner:
    """伏羲安全检测器"""

    def __init__(self):
        self.malware_db = MalwareHashDB()

    def scan(self, file_path: str, file_name: str = "") -> ScanResult:
        """对本地文件执行安全检测

        Args:
            file_path: 文件绝对路径
            file_name: 原始文件名（用于提取后缀）

        Returns:
            ScanResult
        """
        if not os.path.exists(file_path):
            return ScanResult(
                file_name=file_name or os.path.basename(file_path),
                file_size=0,
                detected_mime="",
                claimed_suffix="",
                mime_match=False,
                is_allowed_type=False,
                sha256="",
                is_known_malicious=False,
                safety_level=SafetyLevel.ERROR,
                warnings=["文件不存在"],
            )

        # 读取文件信息
        file_size = os.path.getsize(file_path)
        ext = os.path.splitext(file_name or file_path)[1].lower()

        # 读取文件头（前 32 字节足够判断绝大多数格式）
        with open(file_path, "rb") as f:
            header = f.read(32)

        # 魔数检测
        detected_mime = _detect_mime_from_magic(header) or "application/octet-stream"

        # 后缀匹配检查
        expected_mimes = SUFFIX_MAGIC_MAP.get(ext, [])
        mime_match = detected_mime in expected_mimes if expected_mimes else False
        # 没有已知后缀映射的（如无后缀文件），不做匹配检查
        if not expected_mimes:
            mime_match = True

        # 白名单检查
        is_allowed = detected_mime in ALLOWED_TYPES

        # 哈希
        sha256 = self._compute_hash(file_path)

        # 恶意哈希比对
        is_malicious = self.malware_db.check(sha256)

        # 构建结果
        warnings = []
        safety = SafetyLevel.SAFE

        # 大小检查
        if file_size > MAX_FILE_SIZE:
            warnings.append(
                f"文件过大（{_format_bytes(file_size)}），超过 {_format_bytes(MAX_FILE_SIZE)} 限制"
            )
            safety = SafetyLevel.BLOCKED

        # 魔数不匹配
        if not mime_match:
            warnings.append(
                f"文件后缀（{ext}）与真实类型（{detected_mime}）不匹配，"
                f"可能是改后缀的伪装文件"
            )
            if safety == SafetyLevel.SAFE:
                safety = SafetyLevel.WARNING

        # 类型白名单
        if not is_allowed and detected_mime != "application/octet-stream":
            warnings.append(f"文件类型（{detected_mime}）不在处理白名单中")
            if safety == SafetyLevel.SAFE:
                safety = SafetyLevel.WARNING

        # 已知恶意
        if is_malicious:
            warnings.append("该文件哈希匹配已知恶意样本")
            safety = SafetyLevel.BLOCKED

        # PDF 页数检测（尝试快速读取页数）
        page_count = None
        if detected_mime == "application/pdf":
            page_count = self._quick_pdf_page_count(file_path)
            if page_count is not None and page_count > MAX_PDF_PAGES:
                warnings.append(
                    f"PDF 共 {page_count} 页，超过 {MAX_PDF_PAGES} 页限制，"
                    f"将只处理前 {MAX_PDF_PAGES} 页"
                )
                # 超页数不阻止，只是警告+截断

        return ScanResult(
            file_name=file_name or os.path.basename(file_path),
            file_size=file_size,
            detected_mime=detected_mime,
            claimed_suffix=ext,
            mime_match=mime_match,
            is_allowed_type=is_allowed,
            sha256=sha256,
            is_known_malicious=is_malicious,
            safety_level=safety,
            warnings=warnings,
            page_count=page_count,
        )

    def _compute_hash(self, file_path: str) -> str:
        """计算文件 SHA256"""
        sha = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                sha.update(chunk)
        return sha.hexdigest()

    def _quick_pdf_page_count(self, file_path: str) -> Optional[int]:
        """快速读取 PDF 页数（只解析文件头，不加载全文件）"""
        try:
            with open(file_path, "rb") as f:
                data = f.read(65536)
            # 简单统计 /Type /Page 标签数量
            return data.count(b"/Type")  # 近似值
        except Exception:
            return None

    def estimate_pages(self, mime_type: str, file_size: int) -> int:
        """估算文件页数（用于非PDF文件的限制）"""
        if mime_type in IMAGE_TYPES:
            return 1
        if mime_type in DOC_TYPES:
            return max(1, file_size // (50 * 1024))  # 粗略：每50KB一页
        return 1
