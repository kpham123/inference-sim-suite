#!/usr/bin/env python3
"""Recalculates the generated workbook in LibreOffice and compares every checked cell with the Python models.
Needs soffice and openpyxl; skips (exit 0 with a note) where soffice is missing.
usage: python3 check_workbook.py [target]"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

import openpyxl

name = sys.argv[1] if len(sys.argv) > 1 else "normal"
if not shutil.which("soffice"):
    print("skip: soffice not installed on this machine")
    sys.exit(0)
d = tempfile.mkdtemp()
x = os.path.join(d, "wb.xlsx")
subprocess.run([sys.executable, "make_workbook.py", name, x], check=True)
subprocess.run(["soffice", "--headless", "--convert-to", "xlsx", "--outdir", os.path.join(d, "out"), x], check=True, capture_output=True, timeout=180)
wb = openpyxl.load_workbook(os.path.join(d, "out", "wb.xlsx"), data_only=True)
checks = json.load(open(x + ".checks.json"))
bad = 0
for sh, cell, exp, label in checks:
    v = wb[sh][cell].value
    if not (isinstance(v, (int, float)) and abs(v - exp) <= 1e-4 * max(abs(exp), 1e-3)):
        bad += 1
        print(f"MISMATCH {sh} {cell} {label}: sheet {v}, python {exp}")
errs = [(ws.title, c.coordinate) for ws in wb for row in ws.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("#")]
print(f"{len(checks)} checked, {bad} mismatches, {len(errs)} error cells")
sys.exit(1 if bad or errs else 0)
