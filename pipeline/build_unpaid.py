#!/usr/bin/env python3
"""قائمة كل فواتير 2026 غير المحصّلة (سطر لكل فاتورة وحساب إيراد) للفلترة في اللوحة.
الاستخدام: build_unpaid.py <config.json> <out_dir>"""
import sys, json, re, gzip, base64, collections
from python_calamine import CalamineWorkbook
cfg = json.load(open(sys.argv[1], encoding='utf-8')); OUT = sys.argv[2]
src = open(__file__.replace('build_unpaid.py', 'build_lookup.py'), encoding='utf-8').read()
G = {'re': re, 'CalamineWorkbook': CalamineWorkbook}
import pandas as pd; G['pd'] = pd
exec(src[src.index('ENTS = ['):src.index('REC = {}')], G)
digits, ent_of, d10, item_b, item_a, rows_of = (G[k] for k in ['digits', 'ent_of', 'd10', 'item_b', 'item_a', 'rows_of'])
FMT = '%m/%d/%y %I:%M:%S %p'
L = collections.defaultdict(lambda: [0, 0, 0, 0.0, '', 0])   # (inv,acc) -> [e, item, src, amt, iss]
ACC = []; AX = {}
def ai(n):
    if n not in AX: AX[n] = len(ACC); ACC.append(n)
    return AX[n]
for p in cfg['balady']['unpaid26']:
    rows = rows_of(p); h = [str(x) for x in rows[0]]; g = h.index
    for r in rows[1:]:
        inv = digits(r[g('رقم الفاتورة  سداد')]); acc = str(r[g('اسم حساب الإيراد')]).strip()
        if not inv or inv in ('None', 'nan') or 'علم' in acc: continue
        it = item_b(digits(r[g('رقم حساب الإيراد')]))
        if it == 7: continue
        iss = d10(r[g('تاريخ إصدار الفاتورة')], FMT)
        if iss < '2025-12-31': continue
        x = L[(inv, acc)]; x[0] = ent_of(r[g('اسم البلدية المرتبطة')]); x[1] = it; x[2] = 0; x[3] += float(r[g('مبلغ الإيراد')] or 0); x[4] = iss
seen = set()
for p in cfg['amana']['unpaid_cancel']:
    if p in seen: continue
    seen.add(p)
    rows = rows_of(p)
    hi = next(i for i, r in enumerate(rows[:10]) if 'القيمة' in [str(x).strip() for x in r])
    h = [str(x).strip() for x in rows[hi]]; g = h.index
    for r in rows[hi + 1:]:
        if 'غير' not in str(r[g('حالة السداد')]): continue
        inv = digits(r[g('رقم الفاتوره')]); acc = str(r[g('البند')]).strip()
        if not inv or 'علم' in acc: continue
        it = item_a(r[g('تصنيف البند')], acc)
        if it == 7: continue
        iss = d10(r[g('تاريخ الإنشاء')])
        if iss < '2025-12-31': continue
        x = L[(inv, acc)]; x[0] = ent_of(r[g('الجهة')]); x[1] = it; x[2] = 1; x[3] += float(r[g('القيمة')] or 0); x[4] = iss
R = [[inv, x[0], x[1], ai(acc), round(x[3], 2), int(x[4].replace('-', '')[2:]), x[2]] for (inv, acc), x in L.items() if x[3] > 0.004]
R.sort(key=lambda z: -z[4])
raw = gzip.compress(json.dumps({'acc': ACC, 'rows': R}, ensure_ascii=False, separators=(',', ':')).encode(), 9)
open(f'{OUT}/unpaid.txt', 'w').write(base64.b64encode(raw).decode())
print(len(R), round(sum(z[4] for z in R) / 1e6, 2), len(ACC), len(raw))
