"""Draw a made-up report with the same ruled layout as the real ones, so no NBA PDF is stored."""

from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

HEADER = ["Game Date", "Game Time", "Matchup", "Team", "Player Name", "Current Status", "Reason"]
EDGES = [19, 116, 196, 260, 421, 582, 662, 823]
LINE = 14


def make_report(path, pages, title_date="12/20/26"):
    """pages: a list of pages, each a list of 7-cell rows. '\\n' in a cell wraps it."""
    width, height = landscape(A4)
    pdf = canvas.Canvas(str(path), pagesize=(width, height))
    for number, rows in enumerate(pages, start=1):
        pdf.setFont("Helvetica", 14)
        pdf.drawString(289, height - 58, f"Injury Report: {title_date} 11:45 PM")
        pdf.setFont("Helvetica", 8)
        top = 80
        if number == 1:
            for x, name in zip(EDGES, HEADER, strict=False):
                pdf.drawString(x + 4, height - 115, name)
            top = 122
        for row in rows:
            tallest = max(cell.count("\n") + 1 for cell in row)
            bottom = top + LINE * tallest + 8
            for x, cell in zip(EDGES, row, strict=False):
                lines = cell.split("\n")
                # Cells are centred in the row, which is what puts a wrapped reason above the name.
                first = (top + bottom) / 2 - LINE * (len(lines) - 1) / 2 + 3
                for n, text in enumerate(lines):
                    pdf.drawString(x + 5, height - (first + n * LINE), text)
            for left, right in zip(EDGES[4:7], EDGES[5:], strict=True):
                pdf.line(left, height - bottom, right, height - bottom)
            top = bottom
        pdf.drawString(400, height - 545, f"Page {number} of {len(pages)}")
        pdf.showPage()
    pdf.save()
    return path
