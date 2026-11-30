"""Escritor seguro del .xlsx a nivel XML.

Guardar con openpyxl borra los gráficos nativos del libro, así que se edita el XML de las hojas y se
reescribe el zip dejando byte a byte idéntico todo lo que no se tocó. Prototipo probado:
docs/superpowers/plans/prototipos/build_xlsx.py.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

import openpyxl
from lxml import etree

from .modelos import CeldaOcupada

_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_M = "{%s}" % _NS
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def _col_a_n(col: str) -> int:
    n = 0
    for ch in col:
        n = n * 26 + ord(ch) - 64
    return n


def _separar(ref: str) -> tuple[str, int]:
    m = re.match(r"([A-Z]+)(\d+)$", ref)
    return m.group(1), int(m.group(2))


def _fmt(v: float) -> str:
    return str(int(v)) if float(v) == int(v) else repr(float(v))


class _Hoja:
    def __init__(self, datos: bytes):
        self.arbol = etree.fromstring(datos)
        self.datos = self.arbol.find(_M + "sheetData")

    def fila(self, r: int) -> etree._Element:
        previa = None
        for fila in self.datos.findall(_M + "row"):
            n = int(fila.get("r"))
            if n == r:
                return fila
            if n > r:
                break
            previa = fila
        nueva = etree.Element(_M + "row", r=str(r))
        if previa is None:
            self.datos.insert(0, nueva)
        else:
            previa.addnext(nueva)
        return nueva

    def celda(self, ref: str) -> etree._Element:
        col, r = _separar(ref)
        fila = self.fila(r)
        previa = None
        for c in fila.findall(_M + "c"):
            cc, _ = _separar(c.get("r"))
            if cc == col:
                return c
            if _col_a_n(cc) > _col_a_n(col):
                break
            previa = c
        nueva = etree.Element(_M + "c", r=ref)
        if previa is None:
            fila.insert(0, nueva)
        else:
            previa.addnext(nueva)
        return nueva

    @staticmethod
    def ocupada(c: etree._Element) -> bool:
        return any(c.find(_M + tag) is not None for tag in ("v", "f", "is"))

    @staticmethod
    def limpiar(c: etree._Element) -> None:
        for h in list(c):
            c.remove(h)
        c.attrib.pop("t", None)

    def ampliar_dimension(self) -> None:
        """La dimensión de la hoja nunca se achica: es la unión de la actual y de todas las celdas."""
        dim = self.arbol.find(_M + "dimension")
        if dim is None:
            return
        refs = [c.get("r") for c in self.datos.iter(_M + "c")]
        if not refs:
            return
        cols = [_col_a_n(_separar(r)[0]) for r in refs]
        filas = [_separar(r)[1] for r in refs]
        m = re.match(r"([A-Z]+)(\d+)(?::([A-Z]+)(\d+))?$", dim.get("ref"))
        c1, f1 = _col_a_n(m.group(1)), int(m.group(2))
        c2, f2 = (_col_a_n(m.group(3)), int(m.group(4))) if m.group(3) else (c1, f1)

        def letra(n: int) -> str:
            s = ""
            while n:
                n, r = divmod(n - 1, 26)
                s = chr(65 + r) + s
            return s
        dim.set("ref", f"{letra(min(c1, *cols))}{min(f1, *filas)}:{letra(max(c2, *cols))}{max(f2, *filas)}")

    def serializar(self) -> bytes:
        self.ampliar_dimension()
        return etree.tostring(self.arbol, xml_declaration=True, encoding="UTF-8", standalone=True)


class LibroXml:
    def __init__(self, partes: dict[str, bytes], orden: list[str], hojas: dict[str, str]):
        self._partes = partes
        self._orden = orden
        self._parte_de_hoja = hojas            # nombre de hoja -> ruta de la parte (xl/worksheets/sheetN.xml)
        self._abiertas: dict[str, _Hoja] = {}
        self._modificadas: set[str] = set()

    # ------------------------------------------------------------------ apertura y guardado
    @classmethod
    def abrir(cls, ruta: Path) -> "LibroXml":
        with zipfile.ZipFile(ruta) as z:
            orden = z.namelist()
            partes = {n: z.read(n) for n in orden}
        libro = etree.fromstring(partes["xl/workbook.xml"])
        rels = etree.fromstring(partes["xl/_rels/workbook.xml.rels"])
        destino = {r.get("Id"): r.get("Target") for r in rels.findall(_PKG + "Relationship")}
        hojas = {s.get("name"): "xl/" + destino[s.get(_REL + "id")] for s in libro.find(_M + "sheets")}
        return cls(partes, orden, hojas)

    def guardar(self, destino: Path) -> None:
        for nombre, hoja in self._abiertas.items():
            if self._parte_de_hoja[nombre] in self._modificadas:
                self._partes[self._parte_de_hoja[nombre]] = hoja.serializar()
        with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
            for n in self._orden:
                z.writestr(n, self._partes[n])

    def _hoja(self, nombre: str) -> _Hoja:
        if nombre not in self._abiertas:
            self._abiertas[nombre] = _Hoja(self._partes[self._parte_de_hoja[nombre]])
        self._modificadas.add(self._parte_de_hoja[nombre])
        return self._abiertas[nombre]

    # ------------------------------------------------------------------ escritura de celdas
    def _celda_libre(self, hoja: str, ref: str) -> tuple[_Hoja, etree._Element]:
        h = self._hoja(hoja)
        c = h.celda(ref)
        if h.ocupada(c):
            raise CeldaOcupada(f"{hoja}!{ref} ya tiene un dato; no se sobrescribe")
        return h, c

    def set_num(self, hoja: str, ref: str, valor: float, estilo: int | None = None) -> None:
        h, c = self._celda_libre(hoja, ref)
        if estilo is not None:
            c.set("s", str(estilo))
        h.limpiar(c)
        etree.SubElement(c, _M + "v").text = _fmt(valor)

    def set_texto(self, hoja: str, ref: str, texto: str, estilo: int | None = None) -> None:
        h, c = self._celda_libre(hoja, ref)
        if estilo is not None:
            c.set("s", str(estilo))
        h.limpiar(c)
        c.set("t", "inlineStr")
        t = etree.SubElement(etree.SubElement(c, _M + "is"), _M + "t")
        t.set(_XML_SPACE, "preserve")
        t.text = texto

    def set_formula(self, hoja: str, ref: str, formula: str, cache: float, estilo: int | None = None) -> None:
        """`formula` sin el signo `=`."""
        h, c = self._celda_libre(hoja, ref)
        if estilo is not None:
            c.set("s", str(estilo))
        h.limpiar(c)
        etree.SubElement(c, _M + "f").text = formula
        etree.SubElement(c, _M + "v").text = _fmt(cache)

    def actualizar_formula(self, hoja: str, ref: str, formula: str, cache: float) -> None:
        """Para celdas derivadas (p. ej. la tabla resumen de Energy Matrix): sí reemplaza una fórmula existente."""
        h = self._hoja(hoja)
        c = h.celda(ref)
        f = c.find(_M + "f")
        if f is None:
            raise CeldaOcupada(f"{hoja}!{ref} no es una celda con fórmula")
        f.text = formula
        for atributo in ("t", "ref", "si"):
            f.attrib.pop(atributo, None)
        c.find(_M + "v").text = _fmt(cache)

    def actualizar_cache(self, hoja: str, ref: str, cache: float) -> None:
        """Actualiza solo el valor guardado de una celda con fórmula."""
        c = self._hoja(hoja).celda(ref)
        if c.find(_M + "f") is None:
            raise CeldaOcupada(f"{hoja}!{ref} no tiene fórmula")
        c.find(_M + "v").text = _fmt(cache)

    def actualizar_texto(self, hoja: str, ref: str, texto: str) -> None:
        """Reemplaza el texto de una celda (a diferencia de `set_texto`, sí pisa el valor existente: para rótulos y fuentes)."""
        h = self._hoja(hoja)
        c = h.celda(ref)
        estilo = c.get("s")
        h.limpiar(c)
        if estilo is not None:
            c.set("s", estilo)
        c.set("t", "inlineStr")
        t = etree.SubElement(etree.SubElement(c, _M + "is"), _M + "t")
        t.set(_XML_SPACE, "preserve")
        t.text = texto

    def _textos_compartidos(self) -> list[str]:
        raiz = etree.fromstring(self._partes["xl/sharedStrings.xml"])
        return ["".join(t.text or "" for t in si.iter(_M + "t")) for si in raiz.findall(_M + "si")]

    def leer_filas(self, hoja: str, desde: int, hasta: int, columnas: int = 8) -> list[list]:
        """Valores de las filas `desde`..`hasta` (columnas A…): texto, número o None. No modifica la hoja."""
        raiz = etree.fromstring(self._partes[self._parte_de_hoja[hoja]]) if hoja not in self._abiertas else self._abiertas[hoja].arbol
        compartidos = None
        salida = []
        for r in range(desde, hasta + 1):
            valores: list = [None] * columnas
            fila = next((f for f in raiz.find(_M + "sheetData").findall(_M + "row") if int(f.get("r")) == r), None)
            for c in (fila.findall(_M + "c") if fila is not None else []):
                n = _col_a_n(_separar(c.get("r"))[0]) - 1
                if n >= columnas:
                    continue
                tipo, v = c.get("t"), c.find(_M + "v")
                if tipo == "inlineStr":
                    valores[n] = "".join(t.text or "" for t in c.iter(_M + "t"))
                elif tipo == "s" and v is not None:
                    compartidos = compartidos or self._textos_compartidos()
                    valores[n] = compartidos[int(v.text)]
                elif v is not None and tipo in (None, "n"):
                    x = float(v.text)
                    valores[n] = int(x) if x == int(x) else x
                elif v is not None:
                    valores[n] = v.text
            salida.append(valores)
        return salida

    def leer_parte(self, parte: str) -> str:
        return self._partes[parte].decode("utf-8")

    def formula(self, hoja: str, ref: str) -> str | None:
        """Texto de la fórmula de una celda (sin '='), o None si no tiene."""
        f = self._hoja(hoja).celda(ref).find(_M + "f")
        return None if f is None else f.text

    # ------------------------------------------------------------------ bloques de filas
    def reemplazar_filas(self, hoja: str, desde: int, hasta: int, filas: list[list]) -> None:
        """Reescribe las filas `desde`..`hasta` con `filas` (columnas A, B, C…; str -> texto, número -> valor, None -> vacío)
        y corre arriba o abajo las que quedan debajo. Solo para hojas sin fórmulas ni celdas combinadas."""
        h = self._hoja(hoja)
        if h.arbol.findall(f".//{_M}f") or h.arbol.find(_M + "mergeCells") is not None:
            raise ValueError(f"{hoja}: reemplazar_filas no soporta hojas con fórmulas o celdas combinadas")
        todas = h.datos.findall(_M + "row")
        antes = [f for f in todas if int(f.get("r")) < desde]
        despues = [f for f in todas if int(f.get("r")) > hasta]
        delta = len(filas) - (hasta - desde + 1)
        for f in todas:
            h.datos.remove(f)
        for f in despues:
            nuevo = int(f.get("r")) + delta
            f.set("r", str(nuevo))
            f.attrib.pop("spans", None)
            for c in f.findall(_M + "c"):
                c.set("r", re.sub(r"\d+$", str(nuevo), c.get("r")))
        nuevas = []
        for i, valores in enumerate(filas):
            r = desde + i
            fila = etree.Element(_M + "row", r=str(r))
            for j, v in enumerate(valores):
                if v is None:
                    continue
                ref = f"{chr(65 + j)}{r}"
                c = etree.SubElement(fila, _M + "c", r=ref)
                if isinstance(v, str):
                    c.set("t", "inlineStr")
                    t = etree.SubElement(etree.SubElement(c, _M + "is"), _M + "t")
                    t.set(_XML_SPACE, "preserve")
                    t.text = v
                else:
                    etree.SubElement(c, _M + "v").text = _fmt(v)
            nuevas.append(fila)
        for f in [*antes, *nuevas, *despues]:
            h.datos.append(f)
        ultima = max(int(f.get("r")) for f in h.datos.findall(_M + "row"))
        dim = h.arbol.find(_M + "dimension")
        if dim is not None:
            dim.set("ref", re.sub(r"\d+$", str(ultima), dim.get("ref")))

    # ------------------------------------------------------------------ gráficos
    def set_cache_grafico(self, parte: str, ref: str, valores: list[float]) -> None:
        """Reescribe el caché numérico de la serie `ref` (p. ej. "'Energy Matrix'!$C$17:$C$24") en una parte de gráfico."""
        xml = self._partes[parte].decode("utf-8")
        m = re.search(r"<c:f>%s</c:f><c:numCache>.*?</c:numCache>" % re.escape(ref), xml, re.S)
        if not m:
            raise KeyError(f"{parte}: no hay serie {ref}")
        bloque = m.group(0)
        nuevo = re.sub(r'<c:pt idx="(\d+)"><c:v>[^<]*</c:v></c:pt>',
                       lambda p: '<c:pt idx="%s"><c:v>%s</c:v></c:pt>' % (p.group(1), _fmt(valores[int(p.group(1))])), bloque)
        self._partes[parte] = xml.replace(bloque, nuevo).encode("utf-8")
        self._modificadas.add(parte)

    def reemplazar_en_parte(self, parte: str, viejo: str, nuevo: str) -> None:
        """Reemplaza un texto (p. ej. el título de un gráfico) exactamente una vez."""
        xml = self._partes[parte].decode("utf-8")
        if xml.count(viejo) != 1:
            raise KeyError(f"{parte}: {viejo!r} aparece {xml.count(viejo)} veces")
        self._partes[parte] = xml.replace(viejo, nuevo).encode("utf-8")
        self._modificadas.add(parte)

    def mover_grafico_derecha(self, parte: str, min_col: int) -> None:
        """Si el gráfico parte antes de la columna `min_col` (base 0), lo corre a la derecha conservando su ancho."""
        xml = self._partes[parte].decode("utf-8")
        desde = re.search(r"(<xdr:from><xdr:col>)(\d+)(</xdr:col>)", xml)
        hasta = re.search(r"(<xdr:to><xdr:col>)(\d+)(</xdr:col>)", xml)
        if int(desde.group(2)) >= min_col:
            return
        delta = min_col - int(desde.group(2))
        xml = xml.replace(desde.group(0), f"{desde.group(1)}{int(desde.group(2)) + delta}{desde.group(3)}", 1)
        xml = xml.replace(hasta.group(0), f"{hasta.group(1)}{int(hasta.group(2)) + delta}{hasta.group(3)}", 1)
        self._partes[parte] = xml.encode("utf-8")
        self._modificadas.add(parte)

    # ------------------------------------------------------------------ verificación
    def verificar(self, original: Path, destino: Path) -> list[str]:
        """Problemas del archivo guardado (lista vacía si todo está bien)."""
        problemas: list[str] = []
        with zipfile.ZipFile(original) as a, zipfile.ZipFile(destino) as b:
            if a.namelist() != b.namelist():
                problemas.append("cambió la lista o el orden de las partes del archivo")
            for n in a.namelist():
                if n in b.namelist() and n not in self._modificadas and a.read(n) != b.read(n):
                    problemas.append(f"la parte {n} cambió sin haberse modificado a propósito")
            for n in b.namelist():
                if n.endswith((".xml", ".rels")):
                    try:
                        etree.fromstring(b.read(n))
                    except etree.XMLSyntaxError as e:
                        problemas.append(f"XML mal formado en {n}: {e}")
        try:
            wb = openpyxl.load_workbook(destino)
            n_formulas = sum(1 for ws in wb for fila in ws.iter_rows() for c in fila if isinstance(c.value, str) and c.value.startswith("="))
            n_original = sum(1 for ws in openpyxl.load_workbook(original) for fila in ws.iter_rows() for c in fila
                             if isinstance(c.value, str) and c.value.startswith("="))
            if n_formulas < n_original:
                problemas.append(f"hay menos fórmulas que en el original ({n_formulas} < {n_original})")
        except Exception as e:  # noqa: BLE001 - cualquier fallo al reabrir es un problema
            problemas.append(f"no se pudo reabrir con openpyxl: {e}")
        return problemas


def comparar_con_libreoffice(ruta: Path, tolerancia: float = 1e-6) -> list[str]:
    """Recalcula una copia con LibreOffice y compara con los valores guardados de cada fórmula."""
    with tempfile.TemporaryDirectory() as d:
        copia = Path(d) / "in.xlsx"
        shutil.copyfile(ruta, copia)
        r = subprocess.run(["soffice", "--headless", "--calc", "--convert-to", "xlsx:Calc MS Excel 2007 XML", "--outdir",
                            str(Path(d) / "out"), str(copia)], capture_output=True, text=True, timeout=180)
        recalculado = Path(d) / "out" / "in.xlsx"
        if not recalculado.exists():
            return [f"LibreOffice no generó el archivo recalculado: {r.stderr.strip()[:100]}"]
        formulas = openpyxl.load_workbook(ruta)
        guardados = openpyxl.load_workbook(ruta, data_only=True)
        lo = openpyxl.load_workbook(recalculado, data_only=True)
        problemas = []
        for ws in formulas:
            for fila in ws.iter_rows():
                for c in fila:
                    if isinstance(c.value, str) and c.value.startswith("="):
                        a = guardados[ws.title][c.coordinate].value
                        b = lo[ws.title][c.coordinate].value
                        a = 0 if a in (None, "") else a
                        b = 0 if b in (None, "") else b
                        if a != b and not (isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) <= tolerancia):
                            problemas.append(f"{ws.title}!{c.coordinate}: guardado {a} vs LibreOffice {b}")
        return problemas
