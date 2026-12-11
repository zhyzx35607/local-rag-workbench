"""扫描 PDF 的本地中英 OCR，与现有逐页导入和引用坐标共用。"""

from __future__ import annotations

import importlib
import os
import re
import shutil

_CJK = r"\u3400-\u9fff"
_OCR_TIMEOUT_SECONDS = 120


def normalize_ocr_text(text: str) -> str:
    """去除识别引擎在中文字符和中英标识之间插入的空白。"""
    text = re.sub(
        rf"(?<=[{_CJK}])\s+(?=[{_CJK}0-9A-Za-z])|(?<=[0-9A-Za-z])\s+(?=[{_CJK}])",
        "",
        text,
    )
    return re.sub(r"(?<=[0-9A-Za-z]-)\s+(?=[0-9A-Za-z])", "", text)


def load_ocr_modules():
    """在扫描页确需识别时加载本地运行环境。"""
    try:
        pytesseract = importlib.import_module("pytesseract")
        pdfium = importlib.import_module("pypdfium2")
    except ImportError as error:
        raise ValueError(
            "缺少 OCR 可选 Python 依赖。请在项目目录运行 `uv sync --extra ocr`，或运行 "
            "`python -m pip install '.[ocr]'`，然后安装 Tesseract OCR。"
        ) from error

    if not shutil.which(pytesseract.pytesseract.tesseract_cmd):
        raise ValueError(
            "找不到 Tesseract OCR 程序。Debian 或 Ubuntu 可运行 `sudo apt install "
            "tesseract-ocr tesseract-ocr-chi-sim tesseract-ocr-eng`；macOS 可运行 "
            "`brew install tesseract tesseract-lang`；Windows 请安装 Tesseract OCR "
            "并将程序目录加入 PATH。"
        )
    return pytesseract, pdfium


def ocr_languages(pytesseract) -> str:
    """确认简体中文和英文语言包均已安装。"""
    try:
        available = set(pytesseract.get_languages(config=""))
    except (OSError, pytesseract.TesseractError) as error:
        raise ValueError(f"无法读取 Tesseract 语言包：{error}") from error
    missing = {"chi_sim", "eng"} - available
    if missing:
        names = {"chi_sim": "简体中文", "eng": "英文"}
        missing_names = "、".join(names[item] for item in ("chi_sim", "eng") if item in missing)
        raise ValueError(
            f"缺少 Tesseract {missing_names}语言包。Debian 或 Ubuntu 可运行 "
            "`sudo apt install tesseract-ocr-chi-sim tesseract-ocr-eng`；macOS 可运行 "
            "`brew install tesseract-lang`；Windows 请安装对应的 chi_sim 和 eng "
            "traineddata，并将其目录设置为 TESSDATA_PREFIX。"
        )
    return "chi_sim+eng"


def ocr_status() -> dict[str, object]:
    """返回本地 OCR 的可用状态及中文安装提示。"""
    try:
        pytesseract, _ = load_ocr_modules()
        language = ocr_languages(pytesseract)
    except ValueError as error:
        return {"available": False, "message": str(error)}
    return {"available": True, "message": f"本地 Tesseract OCR 已就绪（{language}）。"}


def recognize_pdf_page(
    document, page_index: int, pytesseract, language: str
) -> list[tuple[str, dict[str, float]]]:
    """识别一页并返回段落及相对于原页的归一化区域坐标。"""
    page = document[page_index]
    try:
        bitmap = page.render(scale=200 / 72)
        try:
            image = bitmap.to_pil()
            try:
                image_width, image_height = image.size
                os.environ.setdefault("OMP_THREAD_LIMIT", "1")
                data = pytesseract.image_to_data(
                    image,
                    lang=language,
                    config="--dpi 200",
                    output_type=pytesseract.Output.DICT,
                    timeout=_OCR_TIMEOUT_SECONDS,
                )
            except (OSError, RuntimeError, pytesseract.TesseractError) as error:
                raise ValueError(f"第 {page_index + 1} 页本地 OCR 识别失败：{error}") from error
            finally:
                image.close()
        finally:
            bitmap.close()
    finally:
        page.close()

    groups: dict[tuple[int, int], list[tuple[str, int, int, int, int]]] = {}
    for index, word in enumerate(data["text"]):
        word = word.strip()
        if not word:
            continue
        try:
            confidence = float(data["conf"][index])
        except (TypeError, ValueError):
            confidence = -1
        if confidence < 0:
            continue
        key = (int(data["block_num"][index]), int(data["par_num"][index]))
        groups.setdefault(key, []).append(
            (
                word,
                int(data["left"][index]),
                int(data["top"][index]),
                int(data["width"][index]),
                int(data["height"][index]),
            )
        )

    passages: list[tuple[str, dict[str, float]]] = []
    for words in groups.values():
        text = normalize_ocr_text(" ".join(word[0] for word in words).strip())
        if not text:
            continue
        left = min(word[1] for word in words)
        top = min(word[2] for word in words)
        right = max(word[1] + word[3] for word in words)
        bottom = max(word[2] + word[4] for word in words)
        region = {
            "x": left / image_width,
            "y": top / image_height,
            "width": (right - left) / image_width,
            "height": (bottom - top) / image_height,
        }
        passages.append((text, region))
    return passages
