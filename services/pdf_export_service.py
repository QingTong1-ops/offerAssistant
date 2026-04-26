from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


# 注册中文字体
try:
    pdfmetrics.registerFont(TTFont('SimHei', 'SimHei.ttf'))
except:
    # 如果没有SimHei字体，使用默认字体
    pass


def generate_interview_pdf(report_data: dict) -> BytesIO:
    """
    生成面试报告PDF
    
    Args:
        report_data: 面试报告数据
    
    Returns:
        BytesIO: PDF文件流
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2*cm,
        leftMargin=2*cm,
        topMargin=2*cm,
        bottomMargin=2*cm
    )
    
    # 创建样式
    styles = getSampleStyleSheet()
    
    # 自定义样式
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontName='SimHei' if 'SimHei' in pdfmetrics.getRegisteredFontNames() else 'Helvetica',
        fontSize=20,
        textColor=colors.HexColor('#165DFF'),
        spaceAfter=30
    )
    
    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading2'],
        fontName='SimHei' if 'SimHei' in pdfmetrics.getRegisteredFontNames() else 'Helvetica',
        fontSize=14,
        textColor=colors.HexColor('#333333'),
        spaceAfter=15
    )
    
    normal_style = ParagraphStyle(
        'CustomNormal',
        parent=styles['Normal'],
        fontName='SimHei' if 'SimHei' in pdfmetrics.getRegisteredFontNames() else 'Helvetica',
        fontSize=12,
        textColor=colors.HexColor('#333333'),
        leading=18
    )
    
    # 构建PDF内容
    story = []
    
    # 标题
    story.append(Paragraph('面试评估报告', title_style))
    
    # 基本信息
    story.append(Paragraph('基本信息', heading_style))
    
    data = [
        ['综合得分', str(report_data.get('overallScore', 0))],
        ['综合评级', report_data.get('rating', '待提升')],
        ['技术深度', str(report_data.get('techDepth', 0))],
        ['表达逻辑', str(report_data.get('logic', 0))],
        ['知识广度', str(report_data.get('breadth', 0))],
        ['应变能力', str(report_data.get('adaptability', 0))],
        ['细节颗粒度', str(report_data.get('granularity', 0))],
        ['回答问题', f"{report_data.get('questionCount', 0)} 题"]
    ]
    
    table = Table(data, colWidths=[8*cm, 8*cm])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f0f0f0')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#333333')),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, -1), 'SimHei' if 'SimHei' in pdfmetrics.getRegisteredFontNames() else 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 11),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#e0e0e0'))
    ]))
    
    story.append(table)
    story.append(Spacer(1, 20))
    
    # 综合评价
    story.append(Paragraph('综合评价', heading_style))
    story.append(Paragraph(report_data.get('summary', '无'), normal_style))
    story.append(Spacer(1, 20))
    
    # 优势与不足
    story.append(Paragraph('优势与不足', heading_style))
    
    strengths = report_data.get('strengths', [])
    weaknesses = report_data.get('weaknesses', [])
    
    if strengths:
        story.append(Paragraph('✅ 突出优势', normal_style))
        for strength in strengths:
            story.append(Paragraph(f'• {strength}', normal_style))
        story.append(Spacer(1, 10))
    
    if weaknesses:
        story.append(Paragraph('⚠️ 待提升点', normal_style))
        for weakness in weaknesses:
            story.append(Paragraph(f'• {weakness}', normal_style))
        story.append(Spacer(1, 20))
    
    # 改进建议
    story.append(Paragraph('💡 改进建议', heading_style))
    suggestions = report_data.get('suggestions', [])
    if suggestions:
        for suggestion in suggestions:
            story.append(Paragraph(f'• {suggestion}', normal_style))
    else:
        story.append(Paragraph('无', normal_style))
    story.append(Spacer(1, 20))
    
    # 关键词命中情况
    story.append(Paragraph('关键词命中情况', heading_style))
    keywords = report_data.get('keywords', [])
    if keywords:
        keyword_text = ', '.join([f"{kw['text']} {'✓' if kw.get('hit', False) else '✗'}" for kw in keywords])
        story.append(Paragraph(keyword_text, normal_style))
    else:
        story.append(Paragraph('无', normal_style))
    
    # 生成PDF
    doc.build(story)
    buffer.seek(0)
    return buffer
