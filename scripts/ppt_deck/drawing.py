from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

from .archives import image_size

NAVY, TEAL, CORAL, PAPER = "1B2A4A", "2A9D8F", "E05A47", "F8F9FA"
INK, MUTED, LINE, PALE = "263950", "4B6070", "CAD6DA", "EAF1F1"
FONT = "Microsoft YaHei"


def style_run(run, size, color, bold=False):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)
    east = OxmlElement("a:ea")
    east.set("typeface", FONT)
    run._r.get_or_add_rPr().append(east)


def write(shape, message, size=18, color=INK, bold=False, align=PP_ALIGN.LEFT):
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    for index, line in enumerate(message.split("\n")):
        p = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        p.alignment = align
        p.space_after = Pt(0)
        p.space_before = Pt(0)
        r = p.add_run()
        r.text = line
        style_run(r, size, color, bold)
    return shape


def text(slide, x, y, w, h, msg, size=18, color=INK, bold=False, align=PP_ALIGN.LEFT):
    return write(
        slide.shapes.add_textbox(*map(Inches, (x, y, w, h))), msg, size, color, bold, align
    )


def box(slide, x, y, w, h, fill, edge=None):
    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, *map(Inches, (x, y, w, h)))
    sh.fill.solid()
    sh.fill.fore_color.rgb = RGBColor.from_string(fill)
    if edge:
        sh.line.color.rgb = RGBColor.from_string(edge)
    else:
        sh.line.fill.background()
    return sh


def table(slide, x, y, widths, h, rows, size=15):
    obj = slide.shapes.add_table(len(rows), len(widths), *map(Inches, (x, y, sum(widths), h)))
    tab = obj.table
    for col, width in zip(tab.columns, widths):
        col.width = Inches(width)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = tab.cell(i, j)
            cell.margin_left, cell.margin_right = Inches(0.1), Inches(0.05)
            cell.margin_top = cell.margin_bottom = 0
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor.from_string(
                NAVY if i == 0 else ("FFFFFF" if i % 2 else PALE)
            )
            write(cell, str(val), size, "FFFFFF" if i == 0 else INK, i == 0)
            cell.text_frame.margin_left = Inches(0.1)
    return obj


def place(slide, path, area):
    x, y, w, h = area
    iw, ih = image_size(path)
    scale = min(w / iw, h / ih)
    width, height = iw * scale, ih * scale
    slide.shapes.add_picture(
        str(path), *map(Inches, (x + (w - width) / 2, y + (h - height) / 2, width, height))
    )


def placeholder(slide, area, label, compact=False):
    x, y, w, h = area
    box(slide, x, y, w, h, PALE, LINE)
    if compact:
        msg = label
    else:
        msg = label + "\n待交接"
    text(
        slide,
        x + 0.06,
        y + 0.02,
        w - 0.12,
        h - 0.04,
        msg,
        14 if w < 3 else 17,
        MUTED,
        align=PP_ALIGN.CENTER,
    )
