#!/usr/bin/env python3
"""يبني ملف بيانات الداش بورد التشغيلي من الملفات الخام.
الإيرادات: تقارير بلدي (مكين) + مفوتر الأمانة (داش بورد الإيرادات) — بقواعد بطاقة الإيرادات.
المديونيات: ملف المديونيات المدموج (مفوتر الأمانة + مفوتر بلدي، مصنّف).
التنفيذ القضائي: ملفات المطالبات المالية المشتركة (Google Sheets).
الاستخدام: build_data.py <config.json> <out.json>
"""
import sys, json, re
import pandas as pd
from python_calamine import CalamineWorkbook

cfg = json.load(open(sys.argv[1], encoding='utf-8'))
OUT = sys.argv[2]
Y0 = pd.Timestamp('2025-12-31')            # فواتير السنة من 31-12-2025
FEE = 15 / 85                              # الرسم البلدي بطريقة تقارير بلدي

ITEMS = ['العقود الاستثمارية', 'التأجير المؤقت', 'الجزاءات والغرامات', 'الرسوم والمقابلات المالية الأخرى',
         'الإيواء', 'رسم تقديم منتجات التبغ', 'الإيرادات المختلفة', 'غير مصنف / الضريبة', 'غير محدد']
ENTS = ['الأمانة', 'بلدية ينبع', 'بلدية المهد', 'بلدية المسيجيد والقاحة', 'بلدية العيص', 'بلدية العلا',
        'بلدية وادي الفرع', 'بلدية بدر', 'بلدية خيبر', 'بلدية النخيل', 'بلدية ثرب', 'بلدية الحناكية',
        'بلدية السويرقية', 'بلدية الحسو', 'بلدية الصلصلة', 'بلدية ينبع النخل', 'بلدية العشاش',
        'بلدية سليلة جهينة والمربع']

def norm(s):
    s = str(s or '').strip()
    s = s.replace('ى', 'ي').replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    s = re.sub(r'ه\b', 'ة', s)
    s = s.replace('محافظة ', '').replace('بلدية ', '').strip()
    return s
ENT_KEY = {norm(e): i for i, e in enumerate(ENTS)}
def ent_of(name):
    n = norm(name)
    if not n or 'امانة' in n: return 0
    if n in ENT_KEY: return ENT_KEY[n]
    for k, i in ENT_KEY.items():
        if k and (k in n or n in k): return i
    return 0                                # أي فاتورة بدون اسم بلدية تُضاف للأمانة

def rows_of(path, sheet=None):
    wb = CalamineWorkbook.from_path(path)
    sh = sheet or wb.sheet_names[0]
    return wb.get_sheet_by_name(sh).to_python()

def frame(rows, must):
    hi = next(i for i, r in enumerate(rows[:10]) if must in [str(x).strip() for x in r])
    cols = [str(x).strip() for x in rows[hi]]
    seen = {}; uc = []
    for c in cols:                          # أعمدة مكررة الاسم
        seen[c] = seen.get(c, 0) + 1; uc.append(c if seen[c] == 1 else f'{c}#{seen[c]}')
    df = pd.DataFrame([r for r in rows[hi + 1:] if any(v not in (None, '') for v in r)], columns=uc)
    return df

def dt(s, fmt=None):
    s = s.astype(str).replace({'': None, 'None': None, 'nan': None})
    return pd.to_datetime(s, format=fmt, errors='coerce') if fmt else pd.to_datetime(s, format='mixed', errors='coerce')

# ------------------------------------------------------------ الإيرادات: بلدي
INV = {'14155', '142163', '142162'}; TMP = {'1421912'}; FIN = {'1438001', '1431', '1438'}
IWA = {'11442'}; TOB = {'1421911', '1422121'}; MISC = {'1421901', '1421999', '144122'}
VAT = {'11411'}; NOFEE_ACC = {'1421901'}; ELM_PAT = 'علم'
def item_b(acc, name):
    a = str(acc)
    if a in VAT: return 7
    if a in INV: return 0
    if a in TMP: return 1
    if a in FIN: return 2
    if a in IWA: return 4
    if a in TOB: return 5
    if a in MISC: return 6
    return 3
BCOLS = ['رقم الفاتورة  سداد', 'اسم البلدية المرتبطة', 'حالة الفاتورة', 'تاريخ إصدار الفاتورة', 'تاريخ دفع الفاتورة',
         'تاريخ إلغاء الفاتورة', 'رقم حساب الإيراد', 'اسم حساب الإيراد', 'مبلغ الإيراد', 'مبلغ الفاتورة']
bl = []
for kind, paths in cfg['balady'].items():
    for p in paths:
        rows = rows_of(p)
        h = [str(x) for x in rows[0]]; ix = [h.index(c) for c in BCOLS]
        d = pd.DataFrame([[r[i] for i in ix] for r in rows[1:] if any(v not in (None, '') for v in r)],
                         columns=['inv', 'muni', 'status', 'issue', 'pay', 'cancel', 'acc_no', 'acc', 'rev', 'amt'])
        d['kind'] = kind; bl.append(d)
B = pd.concat(bl, ignore_index=True)
for c in ['issue', 'pay', 'cancel']: B[c] = dt(B[c], '%m/%d/%y %I:%M:%S %p')
for c in ['rev', 'amt']: B[c] = pd.to_numeric(B[c], errors='coerce').fillna(0)
B['acc_no'] = B['acc_no'].astype(str).str.replace(r'\.0$', '', regex=True)
B['inv'] = B['inv'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
B = B[~B.inv.isin(['', 'None', 'nan'])]
B['acc'] = B['acc'].astype(str).str.strip()
B = B[~B.acc.str.contains(ELM_PAT)]                       # أجور شركة علم تُشال من الإيراد
B['i'] = [item_b(a, n) for a, n in zip(B.acc_no, B.acc)]
B['e'] = B.muni.map(ent_of)
B['src'] = 'بلدي'
B = B.drop_duplicates(subset=['inv', 'acc_no', 'rev', 'kind'])

# ------------------------------------------------------------ الإيرادات: مفوتر الأمانة
def item_a(c, n):
    c, n = str(c), str(n)
    if 'ضريب' in c: return 7
    if 'استثمار' in c: return 0
    if 'ايواء' in n or 'إيواء' in n: return 4
    if 'مختلف' in c: return 6
    if 'جزاء' in c: return 2
    if 'تبغ' in n: return 5
    return 3
al = []
for kind, paths in cfg['amana'].items():
    for p in paths:
        d = frame(rows_of(p), 'القيمة'); d['kind'] = kind; al.append(d)
A = pd.concat(al, ignore_index=True)
A = pd.DataFrame({
    'inv': A['رقم الفاتوره'].astype(str).str.replace(r'\.0$', '', regex=True),
    'muni': A['الجهة'], 'status': A['حالة السداد'].astype(str),
    'issue': dt(A['تاريخ الإنشاء']), 'pay': dt(A['تاريخ الدفع']), 'cancel': dt(A['تاريخ الإلغاء']),
    'acc_no': A['رقم البند'].astype(str), 'acc': A['البند'].astype(str).str.strip(),
    'rev': pd.to_numeric(A['القيمة'], errors='coerce').fillna(0), 'amt': pd.to_numeric(A['القيمة'], errors='coerce').fillna(0),
    'kind': A['kind'], 'cls': A['تصنيف البند']})
A = A[~A.inv.str.strip().isin(['', 'None', 'nan'])]
A = A[~A.acc.str.contains(ELM_PAT)]
A['i'] = [item_a(c, n) for c, n in zip(A.cls, A.acc)]
A['e'] = A.muni.map(ent_of); A['src'] = 'الأمانة'
# حذف المكرر بين المصدرين: الفاتورة الموجودة في الأمانة تُحذف من بلدي
B = B[~B.inv.isin(set(A.inv))]

ASOF_REV = max(B.pay.max(), A.pay.max())
def paid26(df, kinds):
    return df[(df.kind.isin(kinds)) & (df.issue >= Y0) & (df.pay.notna()) & (df.pay <= ASOF_REV)]
bp = paid26(B, ['paid']); ap = paid26(A, ['paid'])
bu = B[(B.kind == 'unpaid26') & (B.issue >= Y0)]
au = A[(A.kind == 'unpaid_cancel') & (A.status.str.contains('غير'))]
bc = B[(B.kind == 'cancel26')]; ac = A[(A.kind.isin(['unpaid_cancel', 'cancel_only'])) & (A.status.str.contains('ملغ'))].drop_duplicates(subset=['inv', 'acc', 'rev'])
bo = B[(B.kind.isin(['paid_old', 'paid'])) & (B.issue < Y0) & (B.pay >= Y0)]
ao = A[(A.kind == 'paid_old') & (A.pay >= Y0)]

ACC = {}
def acc_id(src, name):
    k = (src, name)
    if k not in ACC: ACC[k] = len(ACC)
    return ACC[k]
def agg(df, keys, val='rev'):
    return df.groupby(keys, dropna=False)[val].agg(['sum', 'size']).reset_index()

R = []  # [نوع, جهة, بند, حساب, شهر, مبلغ, رسم, عدد]  نوع: p محصل 2026، u غير محصل 2026، o محصل من أعوام سابقة، c ملغي 2026
for code, df, src, mcol in [('p', bp, 'بلدي', 'pay'), ('p', ap, 'الأمانة', 'pay'), ('u', bu, 'بلدي', 'issue'), ('u', au, 'الأمانة', 'issue'),
                            ('o', bo, 'بلدي', 'pay'), ('o', ao, 'الأمانة', 'pay'), ('c', bc, 'بلدي', 'issue'), ('c', ac, 'الأمانة', 'issue')]:
    if df.empty: continue
    d = df.copy(); d['m'] = d[mcol].dt.month.where(d[mcol].dt.year >= 2026, 1).fillna(0).astype(int)  # 31-12-2025 يُحسب مع يناير
    d['fee'] = 0.0
    if code == 'p' and src == 'بلدي':
        ok = (~d.i.isin([0, 1, 2, 7])) & (~d.acc_no.isin(NOFEE_ACC))
        d.loc[ok, 'fee'] = d.loc[ok, 'rev'] * FEE
    g = d.groupby(['e', 'i', 'acc', 'm']).agg(rev=('rev', 'sum'), fee=('fee', 'sum'), n=('rev', 'size')).reset_index()
    for r in g.itertuples():
        R.append([code, int(r.e), int(r.i), acc_id(src, r.acc), int(r.m), round(r.rev, 2), round(r.fee, 2), int(r.n)])

# أكبر الفواتير غير المحصلة 2026 للمتابعة
uu = pd.concat([bu.assign(src='بلدي'), au.assign(src='الأمانة')])
top_u = uu.sort_values('rev', ascending=False).head(200)
TOPU = [[r.inv, int(r.e), int(r.i), r.acc, round(r.rev, 2), r.issue.strftime('%Y-%m-%d') if pd.notna(r.issue) else '', r.src] for r in top_u.itertuples()]

# ------------------------------------------------------------ المديونيات
DITEM = {'الاستثمار': 0, 'العقود الاستثمارية': 0, 'التأجير المؤقت': 1, 'الجزاءات والغرامات': 2, 'الرسوم': 3,
         'الرسوم والمقابلات المالية الأخرى': 3, 'الإيواء': 4, 'التبغ': 5, 'رسم تقديم منتجات التبغ': 5,
         'الإيرادات المختلفة': 6, 'الضريبة': 7}
def ditem(s):
    s = str(s).strip()
    for k, v in DITEM.items():
        if s == k or s.startswith(k): return v
    if 'مختلف' in s or 'زوائد' in s: return 6
    if 'غير مصنف' in s or 'ضريب' in s: return 7
    return 3
dp = cfg['debts']
Db = frame(rows_of(dp, 'مفوتر بلدي'), 'رقم الفاتورة')
Db = pd.DataFrame({'inv': Db['رقم الفاتورة'].astype(str), 'e': Db['البلدية'].map(ent_of),
                   'i': Db['البند (التصنيف)'].map(ditem), 'amt': pd.to_numeric(Db['مبلغ الإيراد'], errors='coerce').fillna(0),
                   'y': dt(Db['تاريخ الإصدار']).dt.year, 'plat': Db['المنصة'].astype(str), 'bind': Db['نوع البند'].astype(str),
                   'struck': (Db['ملاحظة'].astype(str).str.contains('مشطوب')).astype(int), 'src': 'مفوتر بلدي'})
Da = frame(rows_of(dp, 'مفوتر الأمانة'), 'القيمة')
Da = pd.DataFrame({'inv': Da['رقم الفاتوره'].astype(str).str.replace(r'\.0$', '', regex=True), 'e': Da['الجهة'].map(ent_of),
                   'i': Da['البند (التصنيف)'].map(ditem), 'amt': pd.to_numeric(Da['القيمة'], errors='coerce').fillna(0),
                   'y': dt(Da['تاريخ الإنشاء']).dt.year, 'plat': Da['تصنيف البند'].astype(str), 'bind': Da['نوع البند'].astype(str),
                   'struck': 0, 'src': 'مفوتر الأمانة'})
D = pd.concat([Db, Da], ignore_index=True)
D['y'] = D['y'].fillna(0).astype(int)
D['bind'] = D['bind'].where(D['bind'].isin(['ملزم', 'غير ملزم']), 'غير محدد')
PLAT = {}
def plat_id(s):
    if s not in PLAT: PLAT[s] = len(PLAT)
    return PLAT[s]
DEBT = []  # [جهة, بند, سنة, مصدر, منصة, نوع البند, مشطوب, مبلغ, عدد]
g = D.groupby(['e', 'i', 'y', 'src', 'plat', 'bind', 'struck']).agg(a=('amt', 'sum'), n=('amt', 'size')).reset_index()
for r in g.itertuples():
    DEBT.append([int(r.e), int(r.i), int(r.y), 0 if r.src == 'مفوتر الأمانة' else 1, plat_id(r.plat),
                 ['ملزم', 'غير ملزم', 'غير محدد'].index(r.bind), int(r.struck), round(r.a, 2), int(r.n)])
TOPD = [[r.inv, int(r.e), int(r.i), round(r.amt, 2), int(r.y), r.src, r.plat, int(r.struck)]
        for r in D.sort_values('amt', ascending=False).head(200).itertuples()]
# السجلات المشطوبة المرفوعة للتنفيذ
S = frame(rows_of(dp, 'سجلات مشطوبة - تنفيذ قضائي'), 'رقم السجل')
num = lambda c: pd.to_numeric(S[c], errors='coerce').fillna(0)
cols = list(S.columns)
S2 = pd.DataFrame({'e': S['البلدية'].map(ent_of), 'ref_n': num(cols[3]), 'ref_a': num(cols[4]), 'col': num('المحصل عبر إيفاء'),
                   'rem': num('المتبقي تحت التنفيذ'), 'open_n': num(cols[7]), 'open_a': num(cols[8])})
STRUCK = [[int(e)] + [round(float(x), 2) for x in r] + [int(n)] for e, r, n in
          zip(*[S2.groupby('e').sum().index, S2.groupby('e').sum()[['ref_n', 'ref_a', 'col', 'rem', 'open_n', 'open_a']].values,
                S2.groupby('e').size().values])]

# ------------------------------------------------------------ التنفيذ القضائي (المطالبات)
def st_norm(s):
    s = str(s or '').strip()
    if not s: return 'غير محدد'
    if 'سداد' in s and 'ترك' not in s: return 'تم السداد'
    if 'ترك' in s: return 'تم الترك للسداد'
    if 'غير مقبول' in s or 'عدم القبول' in s or 'عدم الاختصاص' in s or 'مرفوض' in s: return 'غير مقبول'
    if 'صدر' in s: return 'صدر أمر التنفيذ'
    if 'ارجاع' in s or 'إرجاع' in s or 'ينقص' in s or 'استكمال' in s or 'نواقص' in s or 'أحيل' in s or 'احيل' in s or 'تعديل' in s: return 'معاد للاستكمال'
    if 'رفع' in s or 'الفصل' in s or 'قيد' in s or 'دراسة' in s: return 'تحت الإجراء'
    return 'أخرى'
def amt_parse(v):
    s = str(v or '').replace('٬', '').replace(',', '').strip()
    try: return float(s)
    except: return 0.0
def ent_sheet(name, default):
    for k in ['ينبع النخل', 'ينبع', 'المهد', 'خيبر', 'ثرب', 'وادي الفرع']:
        if k in name: return ent_of('بلدية ' + k)
    return default
EX = []; seen = set()
for path, default_ent in cfg['exec']:
    wb = CalamineWorkbook.from_path(path)
    for sh in wb.sheet_names:
        if sh.strip() in ('نبا',) or sh.startswith('نسخة من نسخة'): continue
        rows = wb.get_sheet_by_name(sh).to_python()
        if len(rows) < 2: continue
        hi = next((i for i, r in enumerate(rows[:5]) if any('الحالة' in str(x) for x in r)), None)
        if hi is None: continue
        h = [str(x).strip() for x in rows[hi]]
        def col(*keys):
            for k in keys:
                for j, c in enumerate(h):
                    if k in c: return j
            return None
        cs, ca, cn, ct = col('الحالة'), col('مبلغ المطالبة', 'المبلغ المطالب'), col('رقم طلب التنفيذ', 'رقم التنفيذ'), col('نوع العقد', 'نوع السند', 'اصل المطالبة', 'أصل المطالبة')
        e0 = ent_sheet(sh, default_ent)
        cat = 'أحكام' if 'احكام' in sh.replace('أ', 'ا') else ('عقود فرص' if 'فرص' in sh else ('قيد الرفع' if 'قيد الرفع' in sh else 'عقود ومحررات'))
        for r in rows[hi + 1:]:
            if not any(v not in (None, '') for v in r): continue
            a = amt_parse(r[ca]) if ca is not None else 0
            no = str(r[cn]).replace('.0', '').strip() if cn is not None else ''
            key = (no, round(a, 2), e0) if no else None
            if key and key in seen: continue
            if key: seen.add(key)
            typ = str(r[ct]).strip() if ct is not None else ''
            EX.append([e0, cat, st_norm(r[cs] if cs is not None else ''), typ[:30], round(a, 2), 1 if no else 0])
EXA = {}
for e0, cat, st, typ, a, has in EX:
    k = (e0, cat, st, typ or 'غير محدد'); x = EXA.setdefault(k, [0, 0.0, 0]); x[0] += 1; x[1] += a; x[2] += has
EXEC = [[k[0], k[1], k[2], k[3], v[0], round(v[1], 2), v[2]] for k, v in EXA.items()]


# ------------------------------------------------------------ إيفاء: تقرير طلبات التنفيذ
def eg(st):
    st = str(st)
    if 'انتظار تحويل' in st: return 'بانتظار تحويل الأموال'
    if 'ترك' in st: return 'متروك'
    if 'تم التنفيذ' in st: return 'منفّذ'
    if 'الحجز والتحويل' in st or 'إفصاح وحجز' in st: return 'حجز وتحويل'
    if 'الافصاح' in st or 'إفصاح' in st: return 'إفصاح'
    if 'امر تنفيذ' in st or 'أمر تنفيذ' in st: return 'صدر أمر التنفيذ'
    return 'إجراءات أخرى'
EF = []; EFTOP = []
if cfg.get('eefaa'):
    rows = rows_of(cfg['eefaa'])
    hi = next(i for i, r in enumerate(rows[:20]) if 'رقم الطلب' in [str(x).strip() for x in r])
    h = [str(x).strip() for x in rows[hi]]
    E = pd.DataFrame([r for r in rows[hi + 1:] if str(r[0]).strip()], columns=h)
    for c in ['المبلغ المطلوب', 'المبلغ المدفوع', 'المبلغ المتبقي', 'المبلغ المحول لحساب الجهة']:
        E[c] = pd.to_numeric(E[c], errors='coerce').fillna(0)
    PL = {'المدينه المنوره': 0}
    E['e'] = E['مكان اصدار السند'].astype(str).str.strip().map(lambda x: PL.get(x, ent_of('بلدية ' + x) if x else 0))
    E['g'] = E['حالة الطلب'].map(eg)
    E['ym'] = E['تاريخ تقديم الطلب (ميلادي)'].astype(str).str[:7].str.replace('/', '-')
    g = E.groupby(['e', 'g', 'ym']).agg(n=('المبلغ المطلوب', 'size'), r=('المبلغ المطلوب', 'sum'), p=('المبلغ المدفوع', 'sum'),
                                       m=('المبلغ المتبقي', 'sum'), t=('المبلغ المحول لحساب الجهة', 'sum')).reset_index()
    EF = [[int(x.e), x.g, x.ym, int(x.n), round(x.r, 2), round(x.p, 2), round(x.m, 2), round(x.t, 2)] for x in g.itertuples()]
    E['gap'] = E['المبلغ المدفوع'] - E['المبلغ المحول لحساب الجهة']
    t = E[E.gap > 0.5].sort_values('gap', ascending=False).head(150)
    EFTOP = [[str(x['رقم الطلب']).replace('.0', ''), int(x.e), str(x['حالة الطلب'])[:60], str(x['تاريخ تقديم الطلب (ميلادي)'])[:10],
              round(x['المبلغ المطلوب'], 2), round(x['المبلغ المدفوع'], 2), round(x['المبلغ المحول لحساب الجهة'], 2)] for _, x in t.iterrows()]

# ------------------------------------------------------------ حالات المديونية
# q قائمة (غير محصّلة) · m1 ملغاة للتنفيذ ولم تُرفع · m2 مرفوعة في إيفاء ولم تُحوّل · m3 مطالبات تحت التنفيذ
# x1 محوّل من إيفاء · x2 مسدّد من المطالبات      [حالة, جهة, بند, سنة الفاتورة, مبلغ, عدد]
DS = {}
def ds(st, e, i, y, a, n=1):
    k = (st, int(e), int(i), int(y)); x = DS.setdefault(k, [0.0, 0]); x[0] += a; x[1] += n
# قائمة: غير محصّل 2026 + ملف المديونيات (سنوات سابقة)
for r in R:
    if r[0] == 'u' and r[2] != 7: ds('q', r[1], r[2], 2026, r[5], r[7])
for r in DEBT: ds('q', r[0], r[1], r[2] if r[2] else 0, r[7], r[8])
# الملغاة للتنفيذ القضائي (ديوان المظالم) مربوطة بطلبات إيفاء عبر رقم المخالفة
CX = []
for p in cfg.get('cancel_bog', []):
    rows = rows_of(p); h = [str(x) for x in rows[0]]
    ix = {c: h.index(c) for c in ['رقم الفاتورة  سداد', 'اسم البلدية المرتبطة', 'تاريخ إصدار الفاتورة', 'رقم حساب الإيراد', 'اسم حساب الإيراد', 'مبلغ الإيراد', 'رقم مخالفة ايفاء', 'السبب']}
    for r in rows[1:]:
        if not str(r[ix['رقم الفاتورة  سداد']]).strip() or 'BOG' not in str(r[ix['السبب']]): continue
        CX.append([str(r[ix['رقم مخالفة ايفاء']]).replace('.0', '').strip(), r[ix['اسم البلدية المرتبطة']], r[ix['تاريخ إصدار الفاتورة']],
                   str(r[ix['رقم حساب الإيراد']]).replace('.0', ''), str(r[ix['اسم حساب الإيراد']]), float(r[ix['مبلغ الإيراد']] or 0)])
CX = pd.DataFrame(CX, columns=['sn', 'muni', 'issue', 'acc_no', 'acc', 'amt'])
CX['y'] = dt(CX['issue'], '%m/%d/%y %I:%M:%S %p').dt.year.fillna(0).astype(int)
CX['e'] = CX.muni.map(ent_of); CX['i'] = [item_b(a, n) for a, n in zip(CX.acc_no, CX.acc)]
if cfg.get('eefaa'):
    E['sn'] = E['رقم السند'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
    E['ys'] = dt(E['تاريخ السند (ميلادي)']).dt.year.fillna(0).astype(int)
    inv = CX.groupby('sn').agg(amt=('amt', 'sum'), n=('amt', 'size')).reset_index()
    EE = E[['sn', 'المبلغ المطلوب', 'المبلغ المحول لحساب الجهة']].rename(columns={'المبلغ المطلوب': 'req', 'المبلغ المحول لحساب الجهة': 'tr'}).drop_duplicates('sn')
    lk = CX.merge(EE, on='sn', how='left')
    # ملغاة ولم تُرفع
    for r in lk[lk.req.isna()].itertuples(): ds('m1', r.e, r.i, r.y, r.amt)
    # المرفوعة المرتبطة بفاتورة: توزيع المحوّل والمتبقي على فواتير المخالفة بنسبة مبالغها
    lk = lk[lk.req.notna()].merge(inv[['sn', 'amt']].rename(columns={'amt': 'tot'}), on='sn')
    lk['sh'] = lk.amt / lk.tot.where(lk.tot != 0, 1)
    for r in lk.itertuples():
        req, tr = r.req * r.sh, r.tr * r.sh
        if tr > 0: ds('x1', r.e, r.i, r.y, tr)
        if req - tr > 0.005: ds('m2', r.e, r.i, r.y, req - tr)
    # طلبات إيفاء بدون فاتورة ملغاة مرتبطة: الجزاءات، وسنة السند
    un = E[~E.sn.isin(set(CX.sn))]
    for e_, ys_, req, tr in zip(un.e, un.ys, un['المبلغ المطلوب'], un['المبلغ المحول لحساب الجهة']):
        if tr > 0: ds('x1', e_, 2, ys_, tr)
        if req - tr > 0.005: ds('m2', e_, 2, ys_, req - tr)
# المطالبات المالية (عقود وأحكام): غير المسدّد تحت التنفيذ، والمسدّد محصّل
def citem(t):
    t = str(t)
    if 'إيواء' in t or 'ايواء' in t: return 4
    if 'تبغ' in t: return 5
    if 'عقد' in t or 'فرص' in t or 'ورقي' in t: return 0
    return 8
for e0, cat, st, typ, a, has in EX:
    if st == 'غير مقبول': continue
    ds('x2' if st in ('تم السداد', 'تم الترك للسداد') else 'm3', e0, citem(typ), 0, a)
DSTATE = [[k[0], k[1], k[2], k[3], round(v[0], 2), v[1]] for k, v in DS.items()]

# المحصّل من التنفيذ القضائي (آخر احتساب: كشوفات إيفاء + التحويلات المصنفة)
EXCOL = cfg.get('exec_col')

# ------------------------------------------------------------ المحوّل للجهة من إيفاء (حساب الجزاءات 1438001 فقط)
TRF = None
if cfg.get('transfers'):
    cl = lambda x: re.sub(r'[‪-‮‎‏\r\n]+', ' ', str(x or '')).strip()
    rr = []
    for p_ in cfg['transfers']:
        rows = rows_of(p_)
        h = [cl(x) for x in rows[0]]
        ia, idt, ic, ib = h.index('مبلغ الإيرادات'), h.index('تاريخ الإيراد'), h.index('رقم الحساب'), h.index('إسم الجهة المستفيدة')
        for r in rows[1:]:
            if str(r[ic]).replace('.0', '').strip() != '1438001': continue
            rr.append([cl(r[idt]).replace('/', '-')[:10], ent_of(cl(r[ib])), float(r[ia] or 0)])
    if rr:
        T = pd.DataFrame(rr, columns=['d', 'e', 'a']).drop_duplicates()
        T['ym'] = T.d.str[:7]
        g = T.groupby(['ym', 'e']).a.agg(['sum', 'size']).reset_index()
        TRF = {'from': T.d.min(), 'to': T.d.max(), 'days': int(T.d.nunique()),
               'rows': [[x.ym, int(x.e), round(x['sum'], 2), int(x['size'])] for _, x in g.iterrows()]}

data = {
    'items': ITEMS, 'ents': ENTS,
    'acc': [[s, n] for (s, n), _ in sorted(ACC.items(), key=lambda kv: kv[1])],
    'plat': [p for p, _ in sorted(PLAT.items(), key=lambda kv: kv[1])],
    'dstate': DSTATE, 'trf': TRF, 'eefaa': EF, 'eftop': EFTOP, 'excol': EXCOL, 'rev': R, 'topu': TOPU, 'debt': DEBT, 'topd': TOPD, 'struck': STRUCK, 'exec': EXEC,
    'dates': {'rev': ASOF_REV.strftime('%Y-%m-%d'), 'debt': cfg['debt_date'], 'exec': cfg['exec_date'], 'eefaa': cfg.get('eefaa_date', ''), **cfg.get('dates_extra', {}), 'built': cfg['built']},
    'fee_rule': '15/85 من مبلغ الإيراد على محصل فواتير بلدي 2026 (عدا الاستثمار والتأجير المؤقت والجزاءات وبيع الوثائق)',
}
json.dump(data, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('rev rows', len(R), 'debt rows', len(DEBT), 'exec rows', len(EXEC), 'asof', ASOF_REV)
tot = lambda c: sum(x[5] for x in R if x[0] == c) / 1e6
print('paid', round(tot('p'), 2), 'fee', round(sum(x[6] for x in R) / 1e6, 2), 'unpaid', round(tot('u'), 2), 'old', round(tot('o'), 2), 'cancel', round(tot('c'), 2))
print('eefaa', len(EF), round(sum(x[7] for x in EF)/1e6,2))
import collections as _c
_t=_c.defaultdict(float)
for x in DSTATE: _t[x[0]]+=x[4]
print('states', {k: round(v/1e6,2) for k,v in _t.items()})
print('debt total', round(sum(x[7] for x in DEBT) / 1e6, 2), 'exec claims', len(EX), round(sum(x[4] for x in EX) / 1e6, 2))
