"""
OCR 增强模块
- 识别公众号图片中的招聘信息、薪资表格等
- 支持 PaddleOCR (本地) 和 百度OCR (云端)
"""

import os
from typing import Dict, List, Optional


class OCREngine:
    """OCR 引擎统一接口"""

    def __init__(self, provider: str = "paddleocr", config: Optional[dict] = None):
        self.provider = provider
        self.config = config or {}
        self._engine = None

    def _init_paddleocr(self):
        try:
            from paddleocr import PaddleOCR
            self._engine = PaddleOCR(use_angle_cls=True, lang="ch", show_log=False)
        except ImportError:
            raise RuntimeError("PaddleOCR not installed. Run: pip install paddleocr")

    def _init_tesseract(self):
        try:
            import pytesseract
            self._engine = pytesseract
        except ImportError:
            raise RuntimeError("pytesseract not installed. Run: pip install pytesseract")

    def recognize(self, image_path: str) -> str:
        """
        识别图片中的文字
        
        Args:
            image_path: 图片文件路径或 URL
        
        Returns:
            识别出的文本
        """
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image not found: {image_path}")

        if self.provider == "paddleocr":
            return self._ocr_paddle(image_path)
        elif self.provider == "tesseract":
            return self._ocr_tesseract(image_path)
        else:
            raise ValueError(f"Unknown OCR provider: {self.provider}")

    def _ocr_paddle(self, image_path: str) -> str:
        if self._engine is None:
            self._init_paddleocr()
        result = self._engine.ocr(image_path, cls=True)
        lines = []
        if result and result[0]:
            for line in result[0]:
                text = line[1][0] if len(line) > 1 else ""
                if text:
                    lines.append(text)
        return "\n".join(lines)

    def _ocr_tesseract(self, image_path: str) -> str:
        if self._engine is None:
            self._init_tesseract()
        from PIL import Image
        img = Image.open(image_path)
        return self._engine.image_to_string(img, lang="chi_sim+eng")

    def recognize_table(self, image_path: str) -> List[List[str]]:
        """
        识别图片中的表格结构
        返回二维列表 (行 x 列)
        """
        text = self.recognize(image_path)
        # 简单的按行分割处理
        rows = []
        for line in text.strip().split("\n"):
            if line.strip():
                # 尝试按常见分隔符拆分列
                cells = [c.strip() for c in line.split() if c.strip()]
                if cells:
                    rows.append(cells)
        return rows
