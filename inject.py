"""Write each sheet of an openpyxl-built workbook into the ORIGINAL anyLogistix zip (keeps POI structure)."""
import zipfile, re, sys, datetime as dt, warnings
from xml.sax.saxutils import escape
warnings.filterwarnings("ignore")
import openpyxl
from openpyxl.utils import get_column_letter

TPL = "template.xlsx"
z = zipfile.ZipFile(TPL)
wbx = z.read("xl/workbook.xml").decode()
rels = z.read("xl/_rels/workbook.xml.rels").decode()
rid2t = dict(re.findall(r'Id="(rId\d+)" Target="([^"]+)"', rels))
name2file = {escape_n: "xl/" + rid2t[rid] for escape_n, rid in re.findall(r'<sheet name="([^"]+)" r:id="(rId\d+)"', wbx)}
from html import unescape
name2file = {unescape(k): v for k, v in name2file.items()}
EPOCH = dt.datetime(1899, 12, 30)

def cell(ref, v, header):
    if v is None or v == "":
        return "" if v is None else f'<c r="{ref}" t="inlineStr"><is><t></t></is></c>'
    s = ' s="2"' if header else ""
    if isinstance(v, bool):
        return f'<c r="{ref}" t="b"><v>{int(v)}</v></c>'
    if isinstance(v, dt.datetime):
        return f'<c r="{ref}" s="1" t="n"><v>{(v - EPOCH).total_seconds() / 86400!r}</v></c>'
    if isinstance(v, (int, float)):
        return f'<c r="{ref}" t="n"><v>{float(v)!r}</v></c>'
    return f'<c r="{ref}"{s} t="inlineStr"><is><t>{escape(str(v))}</t></is></c>'

def sheet_xml(ws):
    rows = list(ws.iter_rows(values_only=True))
    ncol = max((len(r) for r in rows), default=1)
    out = [f'<?xml version="1.0" encoding="UTF-8"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><dimension ref="A1:{get_column_letter(ncol)}{max(len(rows),1)}"/><sheetViews><sheetView workbookViewId="0" tabSelected="false"/></sheetViews><sheetFormatPr defaultRowHeight="15.0"/><sheetData>\n']
    for i, r in enumerate(rows, 1):
        out.append(f'<row r="{i}">\n' + "".join(cell(f"{get_column_letter(j)}{i}", v, i == 1) for j, v in enumerate(r, 1)) + "</row>\n")
    out.append('</sheetData><pageMargins bottom="0.75" footer="0.3" header="0.3" left="0.7" right="0.7" top="0.75"/></worksheet>')
    return "".join(out).encode()

def inject(built, dest, changed):
    wb = openpyxl.load_workbook(built)
    repl = {name2file[n]: sheet_xml(wb[n]) for n in changed}
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zo:
        for it in z.infolist():
            data = repl.get(it.filename) or z.read(it.filename)
            zo.writestr(it.filename, data)
