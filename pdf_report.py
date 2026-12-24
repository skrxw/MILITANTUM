"""PDF report output, Unicode fonts and automatic page breaks."""
from i18n import tr
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

FONTS = Path(__file__).resolve().parent / "assets" / "pdf_fonts"

def render(report, text):
    """Return PDF bytes, suitable for file export or an email attachment."""
    pdfmetrics.registerFont(TTFont("MilReport", str(FONTS / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("MilReportBold", str(FONTS / "DejaVuSans-Bold.ttf")))
    styles = getSampleStyleSheet()
    body = ParagraphStyle("MilBody", parent=styles["BodyText"], fontName="MilReport",
                          fontSize=11, leading=17, textColor=colors.HexColor("#202020"), spaceAfter=5)
    heading = ParagraphStyle("MilHeading", parent=body, fontName="MilReportBold",
                             fontSize=14, leading=20, textColor=colors.HexColor("#a51620"), spaceBefore=9)
    title = ParagraphStyle("MilTitle", parent=heading, fontSize=23, leading=28, spaceAfter=12)
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=42, rightMargin=42, topMargin=44,
                            bottomMargin=47, title="MILITANTUM expert analysis", author="MILITANTUM")
    story = [Paragraph("MILITANTUM", title), Paragraph(tr("Expert system").upper()+" · "+tr("Analysis #%s" % report["run_id"]).upper(), heading),
             Paragraph(escape(report["winner"]["title"]), title),
             Paragraph(tr("Weighted score %.2f / 10" % report["winner"]["total"]), body), Spacer(1, 14)]
    for line in text.splitlines()[1:]:
        if not line.strip():
            story.append(Spacer(1, 5))
        else:
            story.append(Paragraph(escape(line.strip()), heading if line.endswith(":") else body))
    def footer(canvas, document):
        canvas.saveState()
        w, _ = A4
        canvas.setStrokeColor(colors.HexColor("#d7d2d2"))
        canvas.line(42, 35, w-42, 35)
        canvas.setFont("MilReport", 8)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawString(42, 22, tr("MILITANTUM · Decision support"))
        canvas.drawRightString(w-42, 22, str(document.page))
        canvas.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
