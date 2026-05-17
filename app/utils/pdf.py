"""PDF 工具：简历解析 + 面试报告导出"""

import io
from io import BytesIO
from typing import Tuple

import pypdf
from fastapi import HTTPException
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from app.config import settings

# 注册中文字体
try:
    pdfmetrics.registerFont(TTFont("SimHei", "SimHei.ttf"))
except Exception:
    pass

_FONT = "SimHei" if "SimHei" in pdfmetrics.getRegisteredFontNames() else "Helvetica"


def parse_pdf(file_content: bytes) -> Tuple[str, int]:
    """解析 PDF 简历，返回 (文本内容, 页数)"""
    if len(file_content) > settings.MAX_PDF_SIZE:
        raise HTTPException(status_code=400, detail="文件大小不能超过 10MB")

    try:
        reader = pypdf.PdfReader(io.BytesIO(file_content))
        text_parts = []
        for page in reader.pages:
            text_parts.append(page.extract_text() or "")
        resume_text = "\n".join(text_parts).strip()

        if not resume_text:
            raise HTTPException(status_code=422, detail="无法从 PDF 中提取文本，请确认文件内容正常")

        return resume_text, len(reader.pages)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF 解析失败：{str(e)}")


def generate_interview_pdf(report_data: dict) -> BytesIO:
    """生成面试报告 PDF"""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "CustomTitle",
        parent=styles["Heading1"],
        fontName=_FONT,
        fontSize=20,
        textColor=colors.HexColor("#165DFF"),
        spaceAfter=30,
    )

    heading_style = ParagraphStyle(
        "CustomHeading",
        parent=styles["Heading2"],
        fontName=_FONT,
        fontSize=14,
        textColor=colors.HexColor("#333333"),
        spaceAfter=15,
    )

    normal_style = ParagraphStyle(
        "CustomNormal",
        parent=styles["Normal"],
        fontName=_FONT,
        fontSize=12,
        textColor=colors.HexColor("#333333"),
        leading=18,
    )

    story = []

    story.append(Paragraph("面试评估报告", title_style))
    story.append(Paragraph("基本信息", heading_style))

    data = [
        ["综合得分", str(report_data.get("overallScore", 0))],
        ["综合评级", report_data.get("rating", "待提升")],
        ["技术深度", str(report_data.get("techDepth", 0))],
        ["表达逻辑", str(report_data.get("logic", 0))],
        ["知识广度", str(report_data.get("breadth", 0))],
        ["应变能力", str(report_data.get("adaptability", 0))],
        ["细节颗粒度", str(report_data.get("granularity", 0))],
        ["回答问题", f"{report_data.get('questionCount', 0)} 题"],
    ]

    table = Table(data, colWidths=[8 * cm, 8 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f0f0f0")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#333333")),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("FONTNAME", (0, 0), (-1, -1), _FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 11),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
        ("GRID", (0, 0), (-1, -1), 1, colors.HexColor("#e0e0e0")),
    ]))

    story.append(table)
    story.append(Spacer(1, 20))

    story.append(Paragraph("综合评价", heading_style))
    story.append(Paragraph(report_data.get("summary", "无"), normal_style))
    story.append(Spacer(1, 20))

    story.append(Paragraph("优势与不足", heading_style))

    strengths = report_data.get("strengths", [])
    weaknesses = report_data.get("weaknesses", [])

    if strengths:
        story.append(Paragraph("突出优势", normal_style))
        for strength in strengths:
            story.append(Paragraph(f"  {strength}", normal_style))
        story.append(Spacer(1, 10))

    if weaknesses:
        story.append(Paragraph("待提升点", normal_style))
        for weakness in weaknesses:
            story.append(Paragraph(f"  {weakness}", normal_style))
        story.append(Spacer(1, 20))

    story.append(Paragraph("改进建议", heading_style))
    suggestions = report_data.get("suggestions", [])
    if suggestions:
        for suggestion in suggestions:
            story.append(Paragraph(f"  {suggestion}", normal_style))
    else:
        story.append(Paragraph("无", normal_style))
    story.append(Spacer(1, 20))

    story.append(Paragraph("关键词命中情况", heading_style))
    keywords = report_data.get("keywords", [])
    if keywords:
        keyword_text = ", ".join(
            [f"{kw['text']} {'Y' if kw.get('hit', False) else 'N'}" for kw in keywords]
        )
        story.append(Paragraph(keyword_text, normal_style))
    else:
        story.append(Paragraph("无", normal_style))

    doc.build(story)
    buffer.seek(0)
    return buffer
