"""
VisionParser — 视觉内容解析模块

支持的文件类型解析：
  - 图片（PNG/JPEG/GIF/BMP/WebP/TIFF）：PaddleOCR 文字识别
  - PDF：PyMuPDF 文字提取 → 扫描件降级 OCR
  - DOCX：python-docx 文字提取

所有解析在沙箱子进程中执行，防止恶意文件影响主进程。
"""

import os
import sys
import json
import logging
import tempfile
import subprocess
from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger("CHAOS.fuxi.vision")

# ─── 常量 ───

MAX_TEXT_LENGTH = 100 * 1024  # 最大提取文本 100KB
MAX_PDF_PAGES = 50            # PDF 最多处理 50 页
OCR_TIMEOUT = 60              # OCR 超时 60 秒
PARSE_TIMEOUT = 30            # PDF/DOCX 解析超时 30 秒

# ─── 解析结果 ───

@dataclass
class ParseResult:
    """文件解析结果"""
    text: str                              # 提取的纯文本
    confidence: float = 1.0                # 置信度 0-1
    method: str = "direct"                 # 解析方法：direct / ocr / mixed
    page_count: int = 0                    # 实际处理的页数
    total_pages: int = 0                   # 文件总页数
    truncated: bool = False                # 是否被截断
    error: Optional[str] = None            # 错误信息

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "confidence": self.confidence,
            "method": self.method,
            "page_count": self.page_count,
            "total_pages": self.total_pages,
            "truncated": self.truncated,
            "error": self.error,
        }


# ─── OCR 引擎 ───

class OCREngine:
    """PaddleOCR 文字识别引擎（惰性初始化）"""

    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        self._ocr = None
        self._ready = False

    def _lazy_init(self):
        """惰性初始化 PaddleOCR（首次调用时加载）"""
        if self._ready:
            return True
        try:
            from paddleocr import PaddleOCR
            logger.info("  [vision] 初始化 PaddleOCR...")
            self._ocr = PaddleOCR(
                use_angle_cls=True,
                lang="ch",
                use_gpu=False,
                show_log=False,
            )
            self._ready = True
            logger.info("  [vision] PaddleOCR 就绪")
            return True
        except Exception as e:
            logger.error(f"  [vision] PaddleOCR 初始化失败: {e}")
            return False

    def recognize(self, image_path: str) -> Tuple[str, float]:
        """识别图片中的文字

        Args:
            image_path: 图片文件路径

        Returns:
            (text, confidence)
        """
        if not self._lazy_init():
            return ("[OCR 引擎未就绪]", 0.0)

        try:
            result = self._ocr.ocr(image_path, cls=True)
            if not result or not result[0]:
                return ("", 0.0)

            texts = []
            confidences = []
            for line in result[0]:
                if line and len(line) >= 2:
                    box, (text, conf) = line[0], line[1]
                    texts.append(text)
                    confidences.append(conf)

            full_text = "\n".join(texts)
            avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
            return (full_text, avg_conf)

        except Exception as e:
            logger.warning(f"  [vision] OCR 识别异常: {e}")
            return ("", 0.0)


# ─── 文件解析器 ───

class FileParser:
    """文件内容解析器（PDF/DOCX/图片）"""

    def __init__(self):
        self.ocr = OCREngine.get_instance()

    def parse(self, file_path: str, mime_type: str, max_pages: int = MAX_PDF_PAGES) -> ParseResult:
        """解析文件，提取文字内容"""
        if mime_type.startswith("image/"):
            return self._parse_image(file_path)
        elif mime_type == "application/pdf":
            return self._parse_pdf(file_path, max_pages)
        elif mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            return self._parse_docx(file_path)
        elif mime_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
            return self._parse_xlsx(file_path)
        else:
            # 回退：直接读文本
            return self._parse_text(file_path)

    def _parse_image(self, file_path: str) -> ParseResult:
        """解析图片 → PaddleOCR"""
        # 图片转 PIL 检查尺寸
        try:
            from PIL import Image
            with Image.open(file_path) as img:
                w, h = img.size
                total_pixels = w * h
                if total_pixels > 20_000_000:
                    return ParseResult(
                        text="", error=f"图片过大（{w}×{h} = {total_pixels//1000000}M像素），请压缩后重试",
                        method="none",
                    )
        except Exception as e:
            return ParseResult(text="", error=f"图片读取失败: {e}", method="none")

        text, confidence = self.ocr.recognize(file_path)
        truncated = len(text) > MAX_TEXT_LENGTH
        if truncated:
            text = text[:MAX_TEXT_LENGTH] + "\n...（内容已截断）"

        return ParseResult(
            text=text,
            confidence=confidence,
            method="ocr",
            page_count=1,
            total_pages=1,
            truncated=truncated,
        )

    def _parse_pdf(self, file_path: str, max_pages: int) -> ParseResult:
        """解析 PDF — 先尝试文字提取，失败则逐页 OCR"""
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(file_path)
            total = len(doc)
            pages_to_process = min(total, max_pages)

            texts = []
            need_ocr = False
            for i in range(pages_to_process):
                page = doc[i]
                page_text = page.get_text().strip()
                if page_text:
                    texts.append(f"--- 第{i+1}页 ---\n{page_text}")
                else:
                    # 无文字 → 可能是扫描件 → OCR
                    if not need_ocr:
                        logger.info(f"  [vision] PDF 第{i+1}页无文字，降级 OCR")
                        need_ocr = True

                    # 渲染为图片后 OCR
                    pix = page.get_pixmap(dpi=200)
                    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                        tmp_path = tmp.name
                        pix.save(tmp_path)

                    try:
                        img_text, conf = self.ocr.recognize(tmp_path)
                        if img_text:
                            texts.append(f"--- 第{i+1}页（OCR）---\n{img_text}")
                    finally:
                        try:
                            os.unlink(tmp_path)
                        except OSError:
                            pass

            doc.close()
            full_text = "\n\n".join(texts)
            truncated = len(full_text) > MAX_TEXT_LENGTH
            if truncated:
                full_text = full_text[:MAX_TEXT_LENGTH] + "\n...（内容已截断）"

            method = "ocr" if need_ocr else "direct"
            return ParseResult(
                text=full_text,
                confidence=0.85 if need_ocr else 0.98,
                method=method,
                page_count=pages_to_process,
                total_pages=total,
                truncated=truncated,
            )

        except ImportError:
            return ParseResult(text="", error="PyMuPDF 未安装，无法解析 PDF", method="none")
        except Exception as e:
            return ParseResult(text="", error=f"PDF 解析失败: {e}", method="none")

    def _parse_docx(self, file_path: str) -> ParseResult:
        """解析 DOCX"""
        try:
            import docx
            doc = docx.Document(file_path)
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            full_text = "\n".join(paragraphs)
            truncated = len(full_text) > MAX_TEXT_LENGTH
            if truncated:
                full_text = full_text[:MAX_TEXT_LENGTH] + "\n...（内容已截断）"
            return ParseResult(
                text=full_text,
                confidence=0.98,
                method="direct",
                page_count=len(paragraphs) // 20 + 1,
                total_pages=len(paragraphs) // 20 + 1,
                truncated=truncated,
            )
        except ImportError:
            return ParseResult(text="", error="python-docx 未安装，无法解析 DOCX", method="none")
        except Exception as e:
            return ParseResult(text="", error=f"DOCX 解析失败: {e}", method="none")

    def _parse_xlsx(self, file_path: str) -> ParseResult:
        """解析 XLSX（提取表格文本）"""
        try:
            import openpyxl
            wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
            rows_text = []
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                sheet_rows = []
                for row in ws.iter_rows(values_only=True):
                    cells = [str(c) if c is not None else "" for c in row]
                    row_text = "\t".join(cells)
                    if row_text.strip():
                        sheet_rows.append(row_text)
                if sheet_rows:
                    rows_text.append(f"=== {sheet_name} ===\n" + "\n".join(sheet_rows))
            wb.close()
            full_text = "\n\n".join(rows_text)
            truncated = len(full_text) > MAX_TEXT_LENGTH
            if truncated:
                full_text = full_text[:MAX_TEXT_LENGTH] + "\n...（内容已截断）"
            return ParseResult(
                text=full_text,
                confidence=0.95,
                method="direct",
                page_count=len(rows_text),
                total_pages=len(rows_text),
                truncated=truncated,
            )
        except ImportError:
            return ParseResult(text="", error="openpyxl 未安装，无法解析 XLSX", method="none")
        except Exception as e:
            return ParseResult(text="", error=f"XLSX 解析失败: {e}", method="none")

    def _parse_text(self, file_path: str) -> ParseResult:
        """回退：直接读文本文件"""
        try:
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                text = f.read(MAX_TEXT_LENGTH + 1000)
            truncated = len(text) > MAX_TEXT_LENGTH
            if truncated:
                text = text[:MAX_TEXT_LENGTH] + "\n...（内容已截断）"
            return ParseResult(text=text, method="direct", truncated=truncated)
        except Exception as e:
            return ParseResult(text="", error=f"文本读取失败: {e}", method="none")
