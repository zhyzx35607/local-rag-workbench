#!/usr/bin/env python3
"""生成原创的两页中英混合纯图像 PDF，不写入文字层。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from rag_workbench.cli_i18n import ChineseArgumentParser

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "examples/scanned_pdf/双语扫描样例.pdf"


def main() -> None:
    parser = ChineseArgumentParser(description=__doc__)
    parser.add_argument(
        "--font", type=Path, required=True, metavar="字体路径",
        help="支持简体中文的字体文件（TTF、OTF 或 TTC）",
    )
    parser.add_argument("--out", type=Path, default=OUTPUT, help="输出 PDF 文件路径")
    args = parser.parse_args()
    title = ImageFont.truetype(str(args.font), 68)
    body = ImageFont.truetype(str(args.font), 42)
    small = ImageFont.truetype(str(args.font), 32)
    pages = []
    content = [
        (
            "青鹭观测站 · 入站记录",
            [
                "Blue Heron Station / Arrival Notes",
                "第一份记录：设备入站与校准。",
                "Arrival code: CEDAR-RIVER-318",
                "校准后，请将仪器放回蓝色储物柜。",
                "Keep the calibrated sensor in the blue locker.",
                "本页仅用于测试本地扫描识别。",
            ],
        ),
        (
            "青鹭观测站 · 归航记录",
            [
                "Blue Heron Station / Return Notes",
                "第二份记录：归航校验与交接。",
                "校验短语",
                "归航物资请送至青竹仓库。",
                "Return phrase: LANTERN-QUARTZ-742",
                "归航校验短语只记录在第二页。",
                "The return phrase appears only on page two.",
            ],
        ),
    ]
    for number, (heading, lines) in enumerate(content, start=1):
        image = Image.new("RGB", (1654, 2339), "#fffef9")
        draw = ImageDraw.Draw(image)
        draw.text((120, 160), heading, font=title, fill="#182c34")
        draw.line((120, 280, 1534, 280), fill="#405960", width=3)
        for index, line in enumerate(lines):
            draw.text((120, 380 + index * 160), line, font=body, fill="#15242b")
        draw.text((120, 2110), f"原创双语扫描样例 / Original scan / {number} of 2", font=small, fill="#405960")
        pages.append(image)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    pages[0].save(args.out, "PDF", save_all=True, append_images=pages[1:], resolution=200.0)
    print(f"已生成两页纯图像 PDF：{args.out}")


if __name__ == "__main__":
    main()
