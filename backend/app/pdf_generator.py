"""Editorial A4 PDF recipe generator using ReportLab."""

import base64
import io
from pathlib import Path
from typing import List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.media import ExtractedFrame
from app.schemas import ProcessRecipeResponse


def _format_ts(seconds: float) -> str:
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{mins}:{secs:02d}"


def _find_best_frame(
    step_timestamps: List[float],
    frames: List[ExtractedFrame],
) -> Optional[ExtractedFrame]:
    if not frames or not step_timestamps:
        return None
    target = sum(step_timestamps) / len(step_timestamps)
    return min(frames, key=lambda f: abs(f.timestamp - target))


def _make_rl_image(frame: ExtractedFrame, max_width: float, max_height: float) -> Optional[Image]:
    try:
        raw = base64.b64decode(frame.base64_jpeg)
        buf = io.BytesIO(raw)
        img = Image(buf)
        iw, ih = float(img.imageWidth or 1), float(img.imageHeight or 1)
        scale = min(max_width / iw, max_height / ih, 1.0)
        img.drawWidth = iw * scale
        img.drawHeight = ih * scale
        return img
    except Exception:
        return None


def _draw_header_footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#78716c"))
    canvas.drawString(20 * mm, A4[1] - 12 * mm, "Andaaz Se AI — Traditional Cooking Knowledge")
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Page {doc.page}")
    canvas.restoreState()


def generate_recipe_pdf(
    response: ProcessRecipeResponse,
    frames: List[ExtractedFrame],
    output_path: Path,
) -> Path:
    """Generate a formatted A4 cooking recipe PDF from the validated response."""
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=response.recipe.title,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "RecipeTitle",
        parent=styles["Heading1"],
        fontSize=22,
        leading=26,
        textColor=colors.HexColor("#1c1917"),
        spaceAfter=6,
    )
    subtitle_style = ParagraphStyle(
        "RecipeDesc",
        parent=styles["Normal"],
        fontSize=10.5,
        leading=15,
        textColor=colors.HexColor("#44403c"),
        spaceAfter=10,
    )
    section_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#b45309"),
        spaceBefore=10,
        spaceAfter=6,
    )
    step_title_style = ParagraphStyle(
        "StepTitle",
        parent=styles["Heading3"],
        fontSize=11,
        leading=14,
        textColor=colors.HexColor("#92400e"),
        spaceAfter=3,
    )
    body_style = ParagraphStyle(
        "BodyTextCustom",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#292524"),
    )
    caption_style = ParagraphStyle(
        "CaptionCustom",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#57534e"),
    )

    story: list = []
    recipe = response.recipe
    meta = response.metadata

    # Page 1: Recipe Overview
    story.append(Paragraph(recipe.title, title_style))
    story.append(Paragraph(recipe.description, subtitle_style))

    meta_parts = [f"Duration: {_format_ts(meta.duration_seconds)}"]
    if meta.detected_language:
        meta_parts.append(f"Language: {meta.detected_language}")
    if recipe.cuisine_or_language:
        meta_parts.append(f"Cuisine: {recipe.cuisine_or_language}")
    story.append(Paragraph(" | ".join(meta_parts), caption_style))
    story.append(Spacer(1, 8))

    if frames:
        cover_img = _make_rl_image(frames[-1], max_width=165 * mm, max_height=75 * mm)
        if cover_img is not None:
            story.append(cover_img)
            story.append(Spacer(1, 8))

    story.append(Paragraph("Ingredients", section_style))
    table_data = [["Ingredient", "Quantity"]]
    for ing in recipe.ingredients:
        if ing.is_unspecified:
            qty = f"As required ({ing.original_expression})" if ing.original_expression else "As required"
        else:
            qty = f"{ing.quantity or ''} {ing.unit or ''}".strip() or "As required"
        table_data.append([ing.name, qty])

    ing_table = Table(table_data, colWidths=[105 * mm, 60 * mm], hAlign="LEFT")
    ing_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#fef3c7")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#78350f")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e7e5e4")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(ing_table)

    # Page 2 onwards: Cooking Process
    story.append(PageBreak())
    story.append(Paragraph("Cooking Process", section_style))

    for step in recipe.steps:
        step_block = []
        stage_label = f" · {step.estimated_stage}" if step.estimated_stage else ""
        ts_label = (
            f" ({', '.join(_format_ts(t) for t in step.timestamps)})"
            if step.timestamps
            else ""
        )
        step_block.append(
            Paragraph(f"Step {step.step_number}{stage_label}{ts_label}", step_title_style)
        )
        step_block.append(Paragraph(step.instruction, body_style))

        matched_frame = _find_best_frame(step.timestamps, frames)
        if matched_frame is not None:
            step_img = _make_rl_image(matched_frame, max_width=130 * mm, max_height=60 * mm)
            if step_img is not None:
                step_block.append(Spacer(1, 4))
                step_block.append(step_img)
                if step.visual_cue:
                    step_block.append(Spacer(1, 2))
                    step_block.append(Paragraph(f"Visual cue: {step.visual_cue}", caption_style))

        step_block.append(Spacer(1, 10))
        story.append(KeepTogether(step_block))

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    return output_path
