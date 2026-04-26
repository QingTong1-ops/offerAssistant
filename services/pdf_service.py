import io
from typing import Tuple
import pypdf
from fastapi import HTTPException
from core.config import Config


def parse_pdf(file_content: bytes) -> Tuple[str, int]:
    """
    解析PDF文件，返回文本内容和页数
    
    Args:
        file_content: PDF文件内容
    
    Returns:
        Tuple[str, int]: 解析后的文本内容和页数
    
    Raises:
        HTTPException: 解析失败时抛出
    """
    if len(file_content) > Config.MAX_PDF_SIZE:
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
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF 解析失败：{str(e)}")
