"""Import and export helpers: load processes from CSV, save results to CSV or PDF.

Uses only the Python standard library (no outside packages).

SYSTEM CALLS: all file access here goes through syscalls.read_file() and
syscalls.write_file(), which use the open(), read(), write() and close()
system calls directly (see syscalls.py).
"""
from __future__ import annotations

import csv
import io
import textwrap
from datetime import datetime

from advisor import validate_processes
from scheduler import Process
from syscalls import SYSCALL_LOG, SYSCALL_TABLE, read_file, write_file


# ---------------------------------------------------------------------------
# CSV import
# ---------------------------------------------------------------------------

def load_processes_csv(path: str) -> list[Process]:
    """Reads processes from a CSV file with columns PID, Arrival, Burst.

    A header row is optional. Blank lines and lines starting with # are skipped.
    Raises ValueError with a clear message (including the line number) on bad input.
    """
    raw: list[dict] = []
    # >>>>>>>>>> SYSTEM CALLS: open() + read() + close() <<<<<<<<<<
    text = read_file(path).decode("utf-8-sig")
    with io.StringIO(text, newline="") as f:
        for line_no, row in enumerate(csv.reader(f), start=1):
            cells = [c.strip() for c in row]
            if not any(cells) or cells[0].startswith("#"):
                continue
            if not raw and cells[0].lower() in ("pid", "process", "process id", "id", "name"):
                continue  # header row
            if len(cells) < 3:
                raise ValueError(
                    f"Line {line_no}: expected 3 values (PID, Arrival, Burst) but found {len(cells)}."
                )
            pid, arrival_txt, burst_txt = cells[0], cells[1], cells[2]
            if not pid:
                raise ValueError(f"Line {line_no}: PID is empty.")
            try:
                arrival = int(arrival_txt)
            except ValueError:
                raise ValueError(f"Line {line_no}: Arrival '{arrival_txt}' is not a whole number.") from None
            try:
                burst = int(burst_txt)
            except ValueError:
                raise ValueError(f"Line {line_no}: Burst '{burst_txt}' is not a whole number.") from None
            if arrival < 0:
                raise ValueError(f"Line {line_no}: Arrival must be 0 or more.")
            if burst <= 0:
                raise ValueError(f"Line {line_no}: Burst must be greater than 0.")
            raw.append({"pid": pid, "arrival": arrival, "burst": burst})

    if not raw:
        raise ValueError("The CSV file has no process rows.")
    return validate_processes(raw)


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def per_process_rows(processes: list[Process], result: dict) -> list[tuple]:
    """Returns (PID, Arrival, Burst, First Start, Completion, Waiting, Turnaround) rows."""
    rows = []
    for p in processes:
        completion = result["completion"][p.pid]
        turnaround = completion - p.arrival
        waiting = turnaround - p.burst
        rows.append((p.pid, p.arrival, p.burst, result["first_start"][p.pid], completion, waiting, turnaround))
    return rows


# ---------------------------------------------------------------------------
# CSV export
# ---------------------------------------------------------------------------

def save_results_csv(path: str, processes: list[Process], results: dict[str, dict]) -> None:
    """Saves the algorithm comparison table, then per-process details for each algorithm."""
    f = io.StringIO(newline="")
    w = csv.writer(f)
    w.writerow(["Algorithm", "Avg Waiting", "Avg Turnaround", "Switches"])
    for alg, res in results.items():
        w.writerow([alg, f"{res['avg_waiting']:.2f}", f"{res['avg_turnaround']:.2f}", res["switches"]])

    w.writerow([])
    w.writerow(["Algorithm", "PID", "Arrival", "Burst", "First Start", "Completion", "Waiting", "Turnaround"])
    for alg, res in results.items():
        for row in per_process_rows(processes, res):
            w.writerow([alg, *row])

    # >>>>>>>>>> SYSTEM CALLS: open() + write() + close() <<<<<<<<<<
    write_file(path, f.getvalue().encode("utf-8"))


# ---------------------------------------------------------------------------
# PDF export (minimal PDF writer, standard library only)
# ---------------------------------------------------------------------------

PAGE_W, PAGE_H = 595, 842  # A4 in points
MARGIN = 50

PALETTE = ["#4e79a7", "#f28e2b", "#59a14f", "#e15759", "#76b7b2", "#edc948", "#b07aa1"]


def _rgb(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return f"{r:.3f} {g:.3f} {b:.3f}"


def _pdf_text(s: str) -> str:
    s = s.replace("—", "-").replace("–", "-").replace("→", "->")
    s = s.encode("latin-1", "replace").decode("latin-1")
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class _SimplePDF:
    """Very small PDF writer: text (Helvetica/Courier), filled rectangles, lines, pages."""

    def __init__(self) -> None:
        self.pages: list[list[str]] = []
        self.ops: list[str] = []
        self.y = 0.0
        self.new_page()

    def new_page(self) -> None:
        self.ops = []
        self.pages.append(self.ops)
        self.y = PAGE_H - MARGIN

    def ensure_space(self, height: float) -> None:
        if self.y - height < MARGIN:
            self.new_page()

    def text(self, x: float, y: float, s: str, size: float = 10, bold: bool = False,
             mono: bool = False, color: str = "#000000", align: str = "left") -> None:
        font = "F3" if mono else ("F2" if bold else "F1")
        if align != "left":
            width = len(s) * size * (0.6 if mono else 0.52)
            x = x - width / 2 if align == "center" else x - width
        self.ops.append(
            f"BT {_rgb(color)} rg /{font} {size} Tf {x:.2f} {y:.2f} Td ({_pdf_text(s)}) Tj ET"
        )

    def rect(self, x: float, y: float, w: float, h: float, fill: str, stroke: str | None = "#333333") -> None:
        op = f"{_rgb(fill)} rg {x:.2f} {y:.2f} {w:.2f} {h:.2f} re "
        if stroke:
            op = f"{_rgb(stroke)} RG 0.5 w " + op + "B"
        else:
            op += "f"
        self.ops.append(op)

    def line(self, x1: float, y1: float, x2: float, y2: float, color: str = "#999999") -> None:
        self.ops.append(f"{_rgb(color)} RG 0.5 w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S")

    def save(self, path: str) -> None:
        objects: list[bytes] = []

        def add(obj: str | bytes) -> int:
            objects.append(obj.encode("latin-1") if isinstance(obj, str) else obj)
            return len(objects)

        catalog_id = add("")  # placeholder, filled below
        pages_id = add("")
        f1 = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2 = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        f3 = add("<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>")
        resources = f"<< /Font << /F1 {f1} 0 R /F2 {f2} 0 R /F3 {f3} 0 R >> >>"

        page_ids = []
        for ops in self.pages:
            stream = "\n".join(ops).encode("latin-1")
            content_id = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
            page_ids.append(add(
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
                f"/Resources {resources} /Contents {content_id} 0 R >>"
            ))

        objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("latin-1")
        kids = " ".join(f"{pid} 0 R" for pid in page_ids)
        objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("latin-1")

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for i, obj in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{i} 0 obj\n".encode("latin-1") + obj + b"\nendobj\n"
        xref_pos = len(out)
        out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("latin-1")
        for off in offsets:
            out += f"{off:010d} 00000 n \n".encode("latin-1")
        out += (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("latin-1")

        # >>>>>>>>>> SYSTEM CALLS: open() + write() + close() <<<<<<<<<<
        write_file(path, bytes(out))


def _table(pdf: _SimplePDF, headers: list[str], rows: list[tuple], col_widths: list[float]) -> None:
    row_h = 16
    pdf.ensure_space(row_h * 2)
    x0 = MARGIN
    total_w = sum(col_widths)

    def draw_row(values, bold=False, shade=None):
        if shade:
            pdf.rect(x0, pdf.y - row_h + 4, total_w, row_h, fill=shade, stroke=None)
        x = x0
        for val, w in zip(values, col_widths):
            pdf.text(x + w / 2, pdf.y - row_h + 8, str(val), size=9, bold=bold, align="center")
            x += w
        pdf.y -= row_h

    draw_row(headers, bold=True, shade="#e5e7eb")
    for i, row in enumerate(rows):
        if pdf.y - row_h < MARGIN:
            pdf.new_page()
            draw_row(headers, bold=True, shade="#e5e7eb")
        draw_row(row, shade="#f8f9fb" if i % 2 else None)
    pdf.line(x0, pdf.y + 4, x0 + total_w, pdf.y + 4)
    pdf.y -= 14


def _heading(pdf: _SimplePDF, s: str, size: float = 13) -> None:
    pdf.ensure_space(size + 30)
    pdf.y -= 6
    pdf.text(MARGIN, pdf.y - size, s, size=size, bold=True)
    pdf.y -= size + 10


def _gantt(pdf: _SimplePDF, alg: str, gantt: list[tuple[str, int, int]], color_map: dict[str, str]) -> None:
    bar_h = 24
    pdf.ensure_space(bar_h + 40)
    pdf.text(MARGIN, pdf.y - 10, alg, size=10, bold=True)
    pdf.y -= 16
    if not gantt:
        return

    total = max(end for _, _, end in gantt) or 1
    usable_w = PAGE_W - 2 * MARGIN
    top = pdf.y
    bottom = top - bar_h
    last_label_x = -100.0

    for pid, start, end in gantt:
        x1 = MARGIN + start / total * usable_w
        x2 = MARGIN + end / total * usable_w
        if pid == "IDLE":
            fill, txt = "#e5e7eb", "#374151"
        else:
            fill = color_map.get(pid, PALETTE[0])
            txt = "#ffffff"
        pdf.rect(x1, bottom, x2 - x1, bar_h, fill=fill)
        if x2 - x1 >= len(pid) * 5 + 4:
            pdf.text((x1 + x2) / 2, bottom + 8, pid, size=8, bold=True, color=txt, align="center")
        if x1 - last_label_x >= 14:  # skip time labels that would overlap
            pdf.text(x1, bottom - 10, str(start), size=7, align="center")
            last_label_x = x1
    end_x = MARGIN + usable_w
    if end_x - last_label_x < 14:
        end_x = last_label_x + 14
    pdf.text(end_x, bottom - 10, str(gantt[-1][2]), size=7, align="center")
    pdf.y = bottom - 22


def save_report_pdf(path: str, processes: list[Process], results: dict[str, dict], analysis: str,
                    os_run_text: str = "") -> None:
    """Saves a PDF report: processes, comparison table, per-process details, Gantt charts, analysis,
    and the system calls the program made."""
    pdf = _SimplePDF()

    pdf.text(MARGIN, pdf.y - 18, "CPU Scheduling Simulator - Report", size=18, bold=True)
    pdf.y -= 34
    pdf.text(MARGIN, pdf.y, f"Generated {datetime.now():%Y-%m-%d %H:%M}", size=9, color="#555555")
    pdf.y -= 14

    _heading(pdf, "1. Processes")
    _table(pdf, ["PID", "Arrival", "Burst"], [(p.pid, p.arrival, p.burst) for p in processes], [90, 90, 90])

    _heading(pdf, "2. Algorithm Comparison")
    rows = [
        (alg, f"{r['avg_waiting']:.2f}", f"{r['avg_turnaround']:.2f}", r["switches"])
        for alg, r in results.items()
    ]
    _table(pdf, ["Algorithm", "Avg Waiting", "Avg Turnaround", "Switches"], rows, [140, 110, 120, 90])

    _heading(pdf, "3. Gantt Charts")
    color_map = {p.pid: PALETTE[i % len(PALETTE)] for i, p in enumerate(processes)}
    for alg, res in results.items():
        _gantt(pdf, alg, res["gantt"], color_map)

    _heading(pdf, "4. Per-Process Details")
    for alg, res in results.items():
        pdf.ensure_space(60)
        pdf.text(MARGIN, pdf.y - 10, alg, size=10, bold=True)
        pdf.y -= 16
        _table(
            pdf,
            ["PID", "Arrival", "Burst", "First Start", "Completion", "Waiting", "Turnaround"],
            per_process_rows(processes, res),
            [65, 65, 65, 70, 70, 65, 70],
        )

    _heading(pdf, "5. Analysis & Policy Verification")
    max_chars = int((PAGE_W - 2 * MARGIN) / (8 * 0.6))
    for para in analysis.splitlines():
        indent = len(para) - len(para.lstrip())
        lines = textwrap.wrap(para, width=max_chars, subsequent_indent=" " * (indent + 2)) or [""]
        for line in lines:
            pdf.ensure_space(12)
            pdf.text(MARGIN, pdf.y - 9, line, size=8, mono=True)
            pdf.y -= 11

    _heading(pdf, "6. System Calls Used")
    pdf.ensure_space(14)
    pdf.text(MARGIN, pdf.y - 9, "Every OS service the program uses is a direct system call (see syscalls.py).",
             size=9, color="#b91c1c", bold=True)
    pdf.y -= 18
    _table(pdf, ["Python call", "Linux syscall", "Windows equivalent"],
           [(py, posix, win) for py, posix, win, _ in SYSCALL_TABLE], [165, 140, 190])
    if os_run_text:
        pdf.ensure_space(14)
        pdf.text(MARGIN, pdf.y - 9, "Schedule executed on real OS processes:", size=10, bold=True)
        pdf.y -= 16
        for line in os_run_text.splitlines():
            for part in textwrap.wrap(line, width=max_chars) or [""]:
                pdf.ensure_space(12)
                pdf.text(MARGIN, pdf.y - 9, part, size=8, mono=True)
                pdf.y -= 11
    recent = SYSCALL_LOG[-40:]
    if recent:
        pdf.ensure_space(14)
        pdf.text(MARGIN, pdf.y - 9, f"System call log (last {len(recent)} of {len(SYSCALL_LOG)} calls):",
                 size=10, bold=True)
        pdf.y -= 16
        for rec in recent:
            for part in textwrap.wrap(rec.line(), width=max_chars, subsequent_indent="    ") or [""]:
                pdf.ensure_space(12)
                pdf.text(MARGIN, pdf.y - 9, part, size=8, mono=True, color="#1d4ed8")
                pdf.y -= 11

    pdf.save(path)
