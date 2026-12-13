#!/usr/bin/env python3
"""فهرس البحث برقم الفاتورة أو رقم طلب التنفيذ — ملفات مقسّمة حسب آخر رقمين.
الاستخدام: build_lookup.py <config.json> <out_dir>
"""
import sys, json, re, os, collections
import pandas as pd
from python_calamine import CalamineWorkbook

cfg = json.load(open(sys.argv[1], encoding='utf-8')); OUT = sys.argv[2]
sys.argv = [sys.argv[0]]
ENTS = ['الأمانة', 'بلدية ينبع', 'بلدية المهد', 'بلدية المسيجيد والقاحة', 'بلدية العيص', 'بلدية العلا',
        'بلدية وادي الفرع', 'بلدية بدر', 'بلدية خيبر', 'بلدية النخيل', 'بلدية ثرب', 'بلدية الحناكية',
        'بلدية السويرقية', 'بلدية الحسو', 'بلدية الصلصلة', 'بلدية ينبع النخل', 'بلدية العشاش', 'بلدية سليلة جهينة والمربع']
def norm(s):
    s = str(s or '').strip().replace('ى', 'ي').replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    s = re.sub(r'ه\b', 'ة', s); return s.replace('محافظة ', '').replace('بلدية ', '').strip()
EK = {norm(e): i for i, e in enumerate(ENTS)}
def ent_of(n):
    n = norm(n)
    if not n or 'امانة' in n or n == 'المدينة المنورة': return 0
    if n in EK: return EK[n]
    for k, i in EK.items():
        if k and (k in n or n in k): return i
    return 0
INV = {'14155', '142163', '142162'}; TMP = {'1421912'}; FIN = {'1438001', '1431', '1438'}
IWA = {'11442'}; TOB = {'1421911', '1422121'}; MISC = {'1421901', '1421999', '144122'}; VAT = {'11411'}
def item_b(a):
    a = str(a)
    return 7 if a in VAT else 0 if a in INV else 1 if a in TMP else 2 if a in FIN else 4 if a in IWA else 5 if a in TOB else 6 if a in MISC else 3
def item_a(c, n):
    c, n = str(c), str(n)
    if 'ضريب' in c: return 7
    if 'استثمار' in c: return 0
    if 'ايواء' in n or 'إيواء' in n: return 4
    if 'مختلف' in c: return 6
    if 'جزاء' in c: return 2
    if 'تبغ' in n: return 5
    return 3
digits = lambda v: re.sub(r'\.0$', '', str(v if v is not None else '')).strip()
def d10(v, fmt=None):
    if v in (None, ''): return ''
    try:
        t = pd.to_datetime(str(v), format=fmt) if fmt else pd.to_datetime(str(v), format='mixed')
        return t.strftime('%Y-%m-%d')
    except Exception: return ''
def rows_of(p, sh=None):
    wb = CalamineWorkbook.from_path(p); return wb.get_sheet_by_name(sh or wb.sheet_names[0]).to_python()

REC = {}   # رقم الفاتورة → سجل
RANK = {'مسددة': 3, 'ملغاة': 2, 'غير مسددة': 1}
def put(inv, src, e, st, iss, pay, can, reason, acc, it, amt, ifsn=''):
    r = REC.get(inv)
    if r is None:
        r = REC[inv] = {'s': src, 'e': e, 'st': st, 'iss': iss, 'pay': pay, 'can': can, 'rs': reason, 'L': {}, 'sn': ifsn}
    elif RANK[st] > RANK[r['st']]:
        r.update({'st': st, 'pay': pay or r['pay'], 'can': can or r['can'], 'rs': reason or r['rs']})
    if ifsn and not r['sn']: r['sn'] = ifsn
    k = (acc, it); r['L'][k] = r['L'].get(k, 0) + amt

BOG = lambda s: 'رُفعت للتنفيذ القضائي (ديوان المظالم)' if 'BOG' in str(s) else (str(s)[:60] if s not in (None, '') else '')
FMT = '%m/%d/%y %I:%M:%S %p'
seen = set()
for kind, paths in list(cfg['balady'].items()) + [('debt_old', cfg.get('balady_unpaid_old', [])), ('cancel', cfg.get('cancel_bog', []))]:
    for p in paths:
        if p in seen: continue
        seen.add(p)
        rows = rows_of(p); h = [str(x) for x in rows[0]]
        g = lambda c: h.index(c) if c in h else None
        ii, im, ist, iis, ipy, ica, ian, iaa, irv = (g(c) for c in ['رقم الفاتورة  سداد', 'اسم البلدية المرتبطة', 'حالة الفاتورة', 'تاريخ إصدار الفاتورة',
                                                                  'تاريخ دفع الفاتورة', 'تاريخ إلغاء الفاتورة', 'رقم حساب الإيراد', 'اسم حساب الإيراد', 'مبلغ الإيراد'])
        irs, isn = g('السبب'), g('رقم مخالفة ايفاء')
        for r in rows[1:]:
            inv = digits(r[ii])
            if not inv or inv in ('None', 'nan'): continue
            if 'علم' in str(r[iaa]): continue
            st = 'ملغاة' if kind.startswith('cancel') else 'مسددة' if kind.startswith('paid') else 'غير مسددة'
            acc = digits(r[ian])
            put(inv, 'بلدي', ent_of(r[im]), st, d10(r[iis], FMT), d10(r[ipy], FMT) if st == 'مسددة' else '',
                d10(r[ica], FMT) if st == 'ملغاة' else '', BOG(r[irs]) if (irs is not None and st == 'ملغاة') else '',
                str(r[iaa]).strip(), item_b(acc), float(r[irv] or 0), digits(r[isn]) if isn is not None else '')
    print('balady', kind, len(REC), flush=True)

aseen = set()
for kind, paths in cfg['amana'].items():
    for p in paths:
        if p in aseen: continue
        aseen.add(p)
        rows = rows_of(p)
        hi = next(i for i, r in enumerate(rows[:10]) if 'القيمة' in [str(x).strip() for x in r])
        h = [str(x).strip() for x in rows[hi]]; g = h.index
        for r in rows[hi + 1:]:
            inv = digits(r[g('رقم الفاتوره')])
            if not inv or inv in ('None', 'nan') or 'علم' in str(r[g('البند')]): continue
            s = str(r[g('حالة السداد')])
            st = 'ملغاة' if 'ملغ' in s else 'غير مسددة' if 'غير' in s else 'مسددة'
            put(inv, 'الأمانة', ent_of(r[g('الجهة')]), st, d10(r[g('تاريخ الإنشاء')]), d10(r[g('تاريخ الدفع')]) if st == 'مسددة' else '',
                d10(r[g('تاريخ الإلغاء')]) if st == 'ملغاة' else '', '', str(r[g('البند')]).strip(), item_a(r[g('تصنيف البند')], r[g('البند')]),
                float(r[g('القيمة')] or 0))
print('amana', len(REC), flush=True)

# ---------------- طلبات إيفاء
EXR = {}   # رقم الطلب → سجل
BYSN = collections.defaultdict(list)
if cfg.get('eefaa'):
    rows = rows_of(cfg['eefaa'])
    hi = next(i for i, r in enumerate(rows[:20]) if 'رقم الطلب' in [str(x).strip() for x in r])
    h = [str(x).strip() for x in rows[hi]]; g = h.index
    for r in rows[hi + 1:]:
        no = digits(r[g('رقم الطلب')])
        if not no: continue
        f = lambda c: float(r[g(c)] or 0)
        x = {'t': 'إيفاء', 'no': no, 'st': str(r[g('حالة الطلب')]).strip(), 'sd': d10(r[g('تاريخ تقديم الطلب (ميلادي)')]),
             'snd': d10(r[g('تاريخ السند (ميلادي)')]), 'sn': digits(r[g('رقم السند')]), 'pl': str(r[g('مكان اصدار السند')]).strip(),
             'r': f('المبلغ المطلوب'), 'p': f('المبلغ المدفوع'), 'm': f('المبلغ المتبقي'), 'tr': f('المبلغ المحول لحساب الجهة'), 'inv': []}
        EXR[no] = x; BYSN[x['sn']].append(no)
    print('eefaa', len(EXR), flush=True)
for inv, r in REC.items():
    for no in BYSN.get(r['sn'], []) if r['sn'] else []:
        EXR[no]['inv'].append(inv)

# ---------------- المنصات المشتركة (المطالبات)
for path, dent in cfg['exec']:
    wb = CalamineWorkbook.from_path(path)
    for sh in wb.sheet_names:
        if sh.startswith('نسخة'): continue
        rows = wb.get_sheet_by_name(sh).to_python()
        hi = next((i for i, r in enumerate(rows[:5]) if any('الحالة' in str(x) for x in r)), None)
        if hi is None: continue
        h = [str(x).strip() for x in rows[hi]]
        def col(*ks):
            for k in ks:
                for j, c in enumerate(h):
                    if k in c: return j
        cs, ca, cn, cc = col('الحالة'), col('مبلغ المطالبة', 'المبلغ المطالب'), col('رقم طلب التنفيذ', 'رقم التنفيذ'), col('رقم العقد')
        ct = col('نوع العقد', 'نوع السند', 'اصل المطالبة', 'أصل المطالبة')
        cacc = col('اسم حساب الإيراد')
        fi = [j for j, c in enumerate(h) if 'فواتير' in c]
        cat = 'أحكام' if 'احكام' in sh.replace('أ', 'ا') else 'عقود فرص' if 'فرص' in sh else 'عقود ومحررات'
        e0 = dent
        for kk in ['ينبع النخل', 'ينبع', 'المهد', 'خيبر', 'ثرب', 'وادي الفرع']:
            if kk in sh: e0 = ent_of('بلدية ' + kk); break
        for r in rows[hi + 1:]:
            no = digits(r[cn]) if cn is not None else ''
            if not no or not re.fullmatch(r'\d{5,}', no): continue
            invs = sorted({m for j in fi for m in re.findall(r'\d{7,}', str(r[j]))})
            try: a = float(str(r[ca]).replace(',', '').replace('٬', '')) if ca is not None else 0
            except Exception: a = 0
            x = EXR.setdefault(no, {'t': 'المنصات المشتركة', 'no': no, 'cat': cat, 'st': str(r[cs]).strip()[:80], 'a': a,
                                     'ct': digits(r[cc]) if cc is not None else '', 'typ': str(r[ct]).strip()[:40] if ct is not None else '',
                                     'sh': sh.strip(), 'e': e0, 'acc': str(r[cacc]).strip() if cacc is not None and r[cacc] not in (None, '') else '', 'btr': [], 'inv': []})
            for v in invs:
                if v not in x['inv']: x['inv'].append(v)
print('claims+eefaa', len(EXR), flush=True)


# ---------------- تحويلات البنك المركزي (ملف العمل المشترك): تاريخ التحويل والبند لكل رقم تنفيذ
if cfg.get('bank_transfers'):
    rows = rows_of(cfg['bank_transfers'], 'التحويلات')
    h = [str(x).strip() for x in rows[0]]; g = lambda c: h.index(c) if c in h else None
    for r in rows[1:]:
        no = digits(r[g('رقم التنفيذ')])
        if not no or not re.fullmatch(r'\d{5,}', no): continue
        try: a = float(str(r[g('المبلغ')]).replace(',', ''))
        except Exception: a = 0
        accn, itn = str(r[g('اسم حساب الإيراد')] or '').strip(), str(r[g('البند')] or '').strip()
        x = EXR.get(no)
        if x is None:
            x = EXR[no] = {'t': 'المنصات المشتركة', 'no': no, 'cat': 'تحويل بنكي', 'st': str(r[g('حالة أمر التنفيذ')] or '').strip(), 'a': 0,
                           'ct': digits(r[g('رقم العقد')]), 'typ': '', 'sh': 'التحويلات', 'e': ent_of(r[g('الجهة')]), 'acc': '', 'btr': [], 'inv': []}
        x.setdefault('btr', []).append([d10(r[g('تاريخ التحويل')]), round(a, 2), accn, itn])
        if accn and not x.get('acc'): x['acc'] = accn
        if itn and not x.get('item'): x['item'] = itn
        v = digits(r[g('رقم الفاتورة')])
        if re.fullmatch(r'\d{6,}', v) and v not in x['inv']: x['inv'].append(v)
    print('bank transfers linked', sum(1 for x in EXR.values() if x.get('btr')), flush=True)

# ---------------- ربط الفواتير بطلباتها
INVX = collections.defaultdict(list)
for no, x in EXR.items():
    for v in x['inv']: INVX[v].append(no)

import gzip
DICT = {'acc': [], 'st': [], 'pl': [], 'sh': [], 'typ': []}; DIX = {k: {} for k in DICT}
def di(k, v):
    v = str(v or '')
    if v not in DIX[k]: DIX[k][v] = len(DICT[k]); DICT[k].append(v)
    return DIX[k][v]
dd = lambda s: int(s.replace('-', '')[2:]) if s else 0          # YYMMDD
STC = {'مسددة': 0, 'غير مسددة': 1, 'ملغاة': 2}
def rec_out(inv, r):
    L = [[di('acc', a), i, round(v, 2)] for (a, i), v in r['L'].items()]
    rs = 1 if r['rs'].startswith('رُفعت') else r['rs']
    return [0 if r['s'] == 'بلدي' else 1, r['e'], STC[r['st']], dd(r['iss']), dd(r['pay']), dd(r['can']), rs, L, r['sn'], INVX.get(inv, [])]
ITN = ['الاستثمار', 'التأجير المؤقت', 'الجزاءات والغرامات', 'الرسوم', 'الإيواء', 'التبغ', 'الإيرادات المختلفة', 'الضريبة', 'غير محدد']
def citem_name(x):
    if x.get('item'): return x['item']
    t = (x.get('acc') or '') + ' ' + (x.get('typ') or '')
    if 'إيواء' in t or 'ايواء' in t: return 'الإيواء'
    if 'تبغ' in t: return 'التبغ'
    if any(k in t for k in ['عقد', 'فرص', 'ورقي', 'تأجير', 'ريع']): return 'الاستثمار'
    if 'جزاء' in t or 'غرام' in t: return 'الجزاءات والغرامات'
    return 'غير محدد'
def ex_out(x):
    if x['t'] == 'إيفاء':
        return [0, di('st', x['st']), dd(x['sd']), dd(x['snd']), x['sn'], di('pl', x['pl']), round(x['r'], 2), round(x['p'], 2),
                round(x['m'], 2), round(x['tr'], 2), x['inv'][:40], len(x['inv'])]
    return [1, x['cat'], di('st', x['st']), round(x['a'], 2), x['ct'], di('typ', x['typ']), di('sh', x['sh']), x['inv'][:40], len(x['inv']),
            citem_name(x), di('acc', x.get('acc', '')), x.get('btr', [])]

import shutil; shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(f'{OUT}/i', exist_ok=True); os.makedirs(f'{OUT}/x', exist_ok=True)
SH = lambda k: k[-2:].zfill(2)
bi = collections.defaultdict(dict); bx = collections.defaultdict(dict)
for inv, r in REC.items(): bi[SH(inv)][inv] = rec_out(inv, r)
for inv in INVX:
    if inv not in REC: bi[SH(inv)][inv] = [None, INVX[inv]]
for no, x in EXR.items(): bx[SH(no)][no] = ex_out(x)
import base64
def wz(path, obj):
    raw = gzip.compress(json.dumps(obj, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 9)
    open(path.replace('.gz', '.txt'), 'w').write(base64.b64encode(raw).decode())
for k in [f'{i:02d}' for i in range(100)]:
    wz(f'{OUT}/i/{k}.gz', bi.get(k, {})); wz(f'{OUT}/x/{k}.gz', bx.get(k, {}))
json.dump(DICT, open(f'{OUT}/dict.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

# ---------------- قوائم التفاصيل (عند الضغط على المؤشرات)
def st_norm(s):
    s = str(s or '').strip()
    if not s: return 'غير محدد'
    if 'سداد' in s and 'ترك' not in s: return 'تم السداد'
    if 'ترك' in s: return 'تم الترك للسداد'
    if 'غير مقبول' in s or 'عدم القبول' in s or 'عدم الاختصاص' in s or 'مرفوض' in s: return 'غير مقبول'
    if 'صدر' in s: return 'صدر أمر التنفيذ'
    if any(k in s for k in ['ارجاع', 'إرجاع', 'ينقص', 'استكمال', 'نواقص', 'أحيل', 'احيل', 'تعديل']): return 'معاد للاستكمال'
    if any(k in s for k in ['رفع', 'الفصل', 'قيد', 'دراسة']): return 'تحت الإجراء'
    return 'أخرى'
def eg(st):
    st = str(st)
    if 'انتظار تحويل' in st: return 'بانتظار تحويل الأموال'
    if 'ترك' in st: return 'متروك'
    if 'تم التنفيذ' in st: return 'منفّذ'
    if 'الحجز والتحويل' in st or 'إفصاح وحجز' in st: return 'حجز وتحويل'
    if 'الافصاح' in st or 'إفصاح' in st: return 'إفصاح'
    if 'امر تنفيذ' in st or 'أمر تنفيذ' in st: return 'صدر أمر التنفيذ'
    return 'إجراءات أخرى'
CL = [[no, x['e'], x['cat'], st_norm(x['st']), x['st'], x['typ'] or 'غير محدد', round(x['a'], 2), x['ct'], len(x['inv']), citem_name(x),
       round(sum(t[1] for t in x.get('btr', [])), 2)]
      for no, x in EXR.items() if x['t'] != 'إيفاء' and x['cat'] != 'تحويل بنكي']
EFG = collections.defaultdict(list)
for no, x in EXR.items():
    if x['t'] == 'إيفاء':
        e = 0 if x['pl'] in ('المدينه المنوره', '') else ent_of('بلدية ' + x['pl'])
        EFG[eg(x['st'])].append([no, e, x['st'][:50], x['sd'], round(x['r'], 2), round(x['p'], 2), round(x['tr'], 2)])
EFT = {k: sorted(v, key=lambda r: -r[4])[:400] for k, v in EFG.items()}
IFSN = {x['sn'] for x in EXR.values() if x['t'] == 'إيفاء'}
M1 = []
for inv, r in REC.items():
    if r['st'] == 'ملغاة' and r['rs'].startswith('رُفعت') and not (r['sn'] and r['sn'] in IFSN):
        L = [(a, i, v) for (a, i), v in r['L'].items()]
        a, i, v = max(L, key=lambda z: z[2])
        M1.append([inv, r['e'], i, a, round(sum(z[2] for z in L if z[1] != 7), 2), r['iss'], r['can'], r['sn']])
M1.sort(key=lambda z: -z[4])
json.dump({'cl': CL, 'ef': EFT, 'm1': M1}, open(f'{OUT}/drill.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

st = collections.Counter(r['st'] for r in REC.values())
print('invoices', len(REC), dict(st), 'with exec', sum(1 for v in INVX if v in REC), 'exec', len(EXR),
      'linked exec', sum(1 for x in EXR.values() if x['inv']), {k: len(v) for k, v in DICT.items()})
