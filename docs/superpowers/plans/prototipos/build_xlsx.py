#!/usr/bin/env python3
"""Edita Información_reportes_Mensuales.xlsx a nivel XML (preserva chart1/chart2 nativos).
Uso: build_xlsx.py <xlsx_original> <xlsx_salida>
"""
import re, sys, zipfile, copy
from lxml import etree

SRC, DST = sys.argv[1], sys.argv[2]
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
M = "{%s}" % NS
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def col2n(c):
    n = 0
    for ch in c:
        n = n * 26 + ord(ch) - 64
    return n


def split_ref(ref):
    m = re.match(r"([A-Z]+)(\d+)$", ref)
    return m.group(1), int(m.group(2))


class Sheet:
    def __init__(self, data):
        self.tree = etree.fromstring(data)
        self.sd = self.tree.find(M + "sheetData")

    def row(self, r, create=True):
        prev = None
        for row in self.sd.findall(M + "row"):
            rr = int(row.get("r"))
            if rr == r:
                return row
            if rr > r:
                break
            prev = row
        if not create:
            return None
        new = etree.Element(M + "row", r=str(r))
        if prev is None:
            self.sd.insert(0, new)
        else:
            prev.addnext(new)
        return new

    def cell(self, ref):
        col, r = split_ref(ref)
        row = self.row(r)
        prev = None
        for c in row.findall(M + "c"):
            cc, _ = split_ref(c.get("r"))
            if cc == col:
                return c
            if col2n(cc) > col2n(col):
                break
            prev = c
        new = etree.Element(M + "c", r=ref)
        if prev is None:
            row.insert(0, new)
        else:
            prev.addnext(new)
        return new

    @staticmethod
    def _clear(c):
        for ch in list(c):
            c.remove(ch)
        if "t" in c.attrib:
            del c.attrib["t"]

    def get_num(self, ref):
        c = self.cell(ref)
        v = c.find(M + "v")
        return None if v is None or c.get("t") in ("s", "str", "inlineStr") else float(v.text)

    def set_num(self, ref, val, s=None):
        c = self.cell(ref)
        self._clear(c)
        if s is not None:
            c.set("s", str(s))
        v = etree.SubElement(c, M + "v")
        v.text = repr(val) if isinstance(val, float) and val != int(val) else str(int(val)) if float(val) == int(val) else repr(val)

    def set_formula(self, ref, f, cached, s=None):
        c = self.cell(ref)
        self._clear(c)
        if s is not None:
            c.set("s", str(s))
        fe = etree.SubElement(c, M + "f")
        fe.text = f
        v = etree.SubElement(c, M + "v")
        if isinstance(cached, str):
            c.set("t", "str")
            v.text = cached
        else:
            v.text = repr(float(cached)) if float(cached) != int(cached) else str(int(cached))

    def set_cached_only(self, ref, cached):
        """actualiza solo el <v> de una celda con fórmula (p.ej. fórmulas compartidas)."""
        c = self.cell(ref)
        v = c.find(M + "v")
        v.text = repr(float(cached)) if float(cached) != int(cached) else str(int(cached))

    def set_formula_keep(self, ref, new_f_func, cached):
        c = self.cell(ref)
        fe = c.find(M + "f")
        fe.text = new_f_func(fe.text)
        c.find(M + "v").text = repr(float(cached))

    def set_inline(self, ref, text, s=None):
        c = self.cell(ref)
        self._clear(c)
        if s is not None:
            c.set("s", str(s))
        c.set("t", "inlineStr")
        is_ = etree.SubElement(c, M + "is")
        t = etree.SubElement(is_, M + "t")
        t.set(XML_SPACE, "preserve")
        t.text = text

    def set_empty(self, ref, s=None):
        c = self.cell(ref)
        self._clear(c)
        if s is not None:
            c.set("s", str(s))

    def set_shared_str(self, ref, idx, s=None):
        c = self.cell(ref)
        self._clear(c)
        if s is not None:
            c.set("s", str(s))
        c.set("t", "s")
        etree.SubElement(c, M + "v").text = str(idx)

    def dump(self):
        return etree.tostring(self.tree, xml_declaration=True, encoding="UTF-8", standalone=True)


zin = zipfile.ZipFile(SRC)
parts = {i.filename: zin.read(i.filename) for i in zin.infolist()}
order = [i.filename for i in zin.infolist()]

bess = Sheet(parts["xl/worksheets/sheet1.xml"])
em = Sheet(parts["xl/worksheets/sheet2.xml"])
ms = Sheet(parts["xl/worksheets/sheet3.xml"])

# ------------------------------------------------------------------ HOJA BESS filas 4-15
# Sep = fila 12, Oct = fila 13, Ago = fila 11
# ACERA (E,J,P,T,AA,AE)
for ref, v in {"E12": 3125, "J12": 13555, "P12": 3017, "T12": 13735, "AA12": 5130, "AE12": 22123,
               "E13": 3672, "J13": 17202, "P13": 2880, "T13": 11659, "AA13": 4837, "AE13": 21078,
               # Generadoras sep-26 (C,I,M,S,Y,AD)
               "C12": 3565, "I12": 16089, "M12": 2521, "S12": 10941, "Y12": 5346, "AD12": 23402,
               # Min. Energia (D op, N test) sep/oct
               "D12": 3123, "N12": 3459, "D13": 3880, "N13": 2917,
               # E. Abierta construccion MW sep (Res. Ex. 537, 30-sep-2026)
               "X12": 4932}.items():
    bess.set_num(ref, v)
# Min. Energia construccion (lamina pag. 6): en construccion + declarado en construccion
bess.set_formula("Z11", "+(4368+705)", 5073)
bess.set_formula("Z12", "+(3702+799)", 4501)
bess.set_formula("Z13", "+(3607+819)", 4426)
# Coordinador Fig. 2 (cierre sept): Eolico+BESS + Solar+BESS
bess.set_formula("O12", "+(128+670)", 798)

# ------------------------------------------------------------------ HOJA BESS filas 19-57 (serie E. Abierta)
D_OLD = {r: bess.get_num(f"D{r}") for r in range(19, 58)}
C_OLD = {r: bess.get_num(f"C{r}") for r in range(19, 58)}
# recomprobar la lógica de acumulado con los valores viejos (C_n = C_{n-1} + D_{n-1})
chk = {19: C_OLD[19]}
for r in range(20, 58):
    chk[r] = chk[r - 1] + D_OLD[r - 1]
assert all(abs(chk[r] - C_OLD[r]) < 1e-9 for r in range(19, 58)), "lógica de acumulado no reproduce el caché viejo"
D_NEW = dict(D_OLD)
for r, v in {30: 1577, 36: 1018, 38: 702, 39: 150}.items():   # barras de mes único que cambiaron
    D_NEW[r] = float(v)
    bess.set_num(f"D{r}", v)
C_NEW = {19: C_OLD[19]}
for r in range(20, 58):
    C_NEW[r] = C_NEW[r - 1] + D_NEW[r - 1]
    bess.set_cached_only(f"C{r}", C_NEW[r])

# ------------------------------------------------------------------ Tabla unificada ACERA (al final de la hoja BESS)
months_idx = list(range(1, 13))   # shared strings January..December = 1..12
HEAD_S, CELL_S = 15, 1
bess.set_inline("B60", "BESS Situation in Chile (ACERA, 2026)", HEAD_S)
for col in "CDEFGH":
    bess.set_empty(f"{col}60", HEAD_S)
bess.set_empty("B61", HEAD_S)
bess.set_inline("C61", "Operation", HEAD_S); bess.set_empty("D61", HEAD_S)
bess.set_inline("E61", "Test", HEAD_S);      bess.set_empty("F61", HEAD_S)
bess.set_inline("G61", "Construction", HEAD_S); bess.set_empty("H61", HEAD_S)
bess.set_inline("B62", "Month", HEAD_S)
for col, t in zip("CDEFGH", ["MW", "MWh", "MW", "MWh", "MW", "MWh"]):
    bess.set_inline(f"{col}62", t, HEAD_S)
src_cols = ["E", "J", "P", "T", "AA", "AE"]
acera_vals = {}
for i in range(12):
    r_src = 4 + i
    r_dst = 63 + i
    bess.set_shared_str(f"B{r_dst}", months_idx[i], CELL_S)
    for col_dst, col_src in zip("CDEFGH", src_cols):
        v = bess.get_num(f"{col_src}{r_src}")
        acera_vals[(col_dst, r_dst)] = v
        f = f'IF(BESS!{col_src}{r_src}="","",BESS!{col_src}{r_src})'
        bess.set_formula(f"{col_dst}{r_dst}", f, "" if v is None else v, CELL_S)

# merges + dimension
mc = bess.tree.find(M + "mergeCells")
for ref in ("B60:H60", "C61:D61", "E61:F61", "G61:H61"):
    etree.SubElement(mc, M + "mergeCell", ref=ref)
mc.set("count", str(len(mc.findall(M + "mergeCell"))))
bess.tree.find(M + "dimension").set("ref", "A2:AE74")
for row in bess.sd.findall(M + "row"):
    if int(row.get("r")) >= 60 and "spans" in row.attrib:
        del row.attrib["spans"]

# ------------------------------------------------------------------ HOJA Energy Matrix
SEP = [4130.61, 3385.53, 5237.28, 3138.25, 3109.90, 1024.22, 6998.71, 114.40, 14081.15, 94.88]
em.set_shared_str("I2", 8, 4)       # August (pendiente)
em.set_shared_str("J2", 9, 4)       # September
for k, v in enumerate(SEP):
    r = 3 + k
    em.set_empty(f"I{r}", 4)
    em.set_num(f"J{r}", v, 4)
em.set_empty("I13", 8)
tot = sum(SEP)
em.set_formula("J13", "+SUM(J3:J12)", tot, 8)
# tabla resumen: referencias H -> J
pct = {}
def toJ(f):
    return re.sub(r"(\$?)H(\$?)(\d+)", r"\1J\2\3", f)
vals = dict(zip(range(3, 13), SEP))
calc = {17: (vals[3] + vals[4]) / tot, 18: vals[5] / tot, 19: vals[6] / tot, 20: vals[7] / tot,
        21: vals[8] / tot, 22: vals[9] / tot, 23: (vals[10] + vals[11]) / tot, 24: vals[12] / tot}
for r, p in calc.items():
    em.set_formula_keep(f"C{r}", toJ, p)
    em.set_cached_only(f"B{r}", p * tot)
em.set_formula_keep("C25", toJ, tot)
em.set_cached_only("B25", tot)
em.tree.find(M + "dimension").set("ref", "A1:J25")
for row in em.sd.findall(M + "row"):
    if 2 <= int(row.get("r")) <= 13 and "spans" in row.attrib:
        row.set("spans", "1:10")

# ------------------------------------------------------------------ Hoja Market Share Estimate: Main Future Projects
ms.set_inline("A91", "Fuente: Ministerio de Energia, Reporte de Proyectos octubre 2026 (/MIN ENERGIA/), Tablas 2, 4 y 6.")
ms.set_inline("E93", "En operacion desde oct-2026")
ms.set_inline("F93", "BAJA: entro en operacion (Min. Energia oct-26, Tabla 2)")
ms.set_inline("E96", "En pruebas")
ms.set_inline("F96", "Cambia de etapa: construccion -> pruebas (Min. Energia sep-26, Tabla 3)")

parts["xl/worksheets/sheet1.xml"] = bess.dump()
parts["xl/worksheets/sheet2.xml"] = em.dump()
parts["xl/worksheets/sheet3.xml"] = ms.dump()

# ------------------------------------------------------------------ sharedStrings: titulo de la serie
sst = parts["xl/sharedStrings.xml"].decode("utf-8")
old_t = "Evolución capacidad BESS según fecha estimada de interconexión (Updated August 2026 — E. Abierta, datos al 31-jul-2026)"
new_t = "Evolución capacidad BESS según fecha estimada de interconexión (Updated November 2026 — E. Abierta, datos al 30-sep-2026; barras de mes ambiguo sin actualizar)"
assert old_t in sst
parts["xl/sharedStrings.xml"] = sst.replace(old_t, new_t).encode("utf-8")

# ------------------------------------------------------------------ cachés de los gráficos
def fix_cache(xml, ref, values):
    pat = re.compile(r"(<c:f>%s</c:f><c:numCache>.*?</c:numCache>)" % re.escape(ref), re.S)
    m = pat.search(xml)
    assert m, ref
    blk = m.group(1)
    def rep(mm):
        i = int(mm.group(1))
        v = values[i]
        return '<c:pt idx="%d"><c:v>%s</c:v></c:pt>' % (i, repr(float(v)) if float(v) != int(v) else str(int(v)))
    new = re.sub(r'<c:pt idx="(\d+)"><c:v>[^<]*</c:v></c:pt>', rep, blk)
    return xml.replace(blk, new)

c1 = parts["xl/charts/chart1.xml"].decode("utf-8")
c1 = fix_cache(c1, "BESS!$D$19:$D$57", [D_NEW[r] for r in range(19, 58)])
c1 = fix_cache(c1, "BESS!$C$19:$C$57", [C_NEW[r] for r in range(19, 58)])
parts["xl/charts/chart1.xml"] = c1.encode("utf-8")

c2 = parts["xl/charts/chart2.xml"].decode("utf-8")
c2 = fix_cache(c2, "'Energy Matrix'!$C$17:$C$24", [calc[r] for r in range(17, 25)])
assert "(JUNE 2026)" in c2
c2 = c2.replace("(JUNE 2026)", "(SEPTEMBER 2026)")
parts["xl/charts/chart2.xml"] = c2.encode("utf-8")

# chart2 anclado desde la columna J: correrlo una columna a la derecha para no tapar la columna de septiembre
d2 = parts["xl/drawings/drawing2.xml"].decode("utf-8")
d2n = re.sub(r"(<xdr:from><xdr:col>)9(</xdr:col>)", r"\g<1>10\2", d2, count=1)
d2n = re.sub(r"(<xdr:to><xdr:col>)19(</xdr:col>)", r"\g<1>20\2", d2n, count=1)
assert d2n != d2
parts["xl/drawings/drawing2.xml"] = d2n.encode("utf-8")

with zipfile.ZipFile(DST, "w", zipfile.ZIP_DEFLATED) as zout:
    for name in order:
        zout.writestr(name, parts[name])
print("OK ->", DST)
print("Suma D (serie E. Abierta) nueva:", sum(D_NEW.values()), "| vieja:", sum(D_OLD.values()))
print("J13 total:", round(tot, 2))
