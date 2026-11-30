# Pipeline semanal BESS Chile — Plan de construcción

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un pipeline en Python que cada semana detecta reportes nuevos de ACERA, Generadoras, Coordinador y Min. Energía, los extrae y valida, actualiza el Excel sin perder sus gráficos, y publica a `main` solo cuando Nicolás lo active; avisa solo ante fallos.

**Architecture:** Paquete `pipeline/` con un extractor por fuente anclado en textos del PDF, validaciones, un escritor del `.xlsx` a nivel XML y un orquestador idempotente con manifiesto. Corre en un cron semanal de GitHub Actions. La lámina de Min. Energía (imagen) la lee Claude en una sesión de Claude Code que atiende pendientes.

**Tech Stack:** Python 3.11+, pytest, lxml, pyyaml, openpyxl (solo verificar), poppler (`pdftotext`, `pdftoppm`), LibreOffice (solo verificar), GitHub Actions, `gh` CLI.

**Spec:** `docs/superpowers/specs/2026-11-27-pipeline-semanal-bess-design.md` (en `main`, commit `a9d0cd7`).

## Global Constraints

- Excel: escribir **a nivel XML**; nunca guardar con `openpyxl` (borra los gráficos). Las partes no tocadas quedan idénticas byte a byte. Prototipo probado: `docs/superpowers/plans/prototipos/build_xlsx.py`.
- Nunca evadir bloqueos (proxy, user-agent falso, navegador sigiloso). Ante 401/403/429: parar, sin reintentos.
- Nunca consultar `energia.gob.cl`. Los PDFs de Min. Energía se leen solo de `MIN ENERGIA/`.
- El período sale del contenido del documento, nunca del nombre del archivo ni del mes de publicación.
- Nunca sobrescribir una celda que ya tiene dato; si cambia, alertar.
- Validaciones: Coordinador, suma de categorías dentro de 0,2 % del total → publica; entre 0,2 % y 1 % → publica como "anomalía"; sobre 1 % → bloquea. MWh/MW entre 2 y 8 horas. Generadoras: las filas suman el total. Lámina: operativos + pruebas + construcción + declarado = total ±2 MW.
- Min. Energía: si texto y tabla difieren, vale la tabla y se anotan ambos. `Z` = construcción + declarado, como fórmula `=+(a+b)`.
- Modo "solo avisar" mientras `PUBLICAR` no sea `true`: sin commit; resumen semanal aunque todo salga bien. Con `PUBLICAR=true`: commit directo a `main`, alertas solo ante fallos.
- Sin API de Anthropic. E. Abierta, `chart1` y el PPT quedan fuera. No tocar ningún `.pptx`. Por ahora se asume que el PPT no existe (decisión de Nicolás del 2026-11-27).
- **Main Future Projects** (hoja "Market Share Estimate", sección 7): solo proyectos de almacenamiento que **aún no están en operación** (etapas pruebas o construcción) con **≥ 1.000 MWh** (inclusive). Alta: aparece en un reporte nuevo. Baja: el reporte lo muestra en operación → se quita la fila. Si un proyecto desaparece de las tablas sin aparecer en operación (cancelado o renombrado), no se borra: se avisa. El resto de esa hoja (market share) no se completa ni se mantiene.
- **El Excel es el registro.** Debe conservar y mantener al día: (1) los datos de cada reporte (hoja BESS, por fuente y mes), (2) la matriz energética según el Coordinador (hoja Energy Matrix) y (3) Main Future Projects. Ninguna tarea, ni la limpieza final, puede quitar ni dejar sin actualizar esas tres cosas.
- Método de ejecución elegido por Nicolás: **nativo** (se implementa en una sola sesión y al final revisa un agente nuevo sobre toda la rama).
- Todos los commits van a la rama `claude/test-scraplingserver-sources-fc59du`. Tras cada hito (tareas 1, 8, 13 y 16) se sube a `main` con un push directo (avance directo, sin force-push), **sin pedir permiso**: Nicolás lo autorizó el 2026-11-30. La confirmación por escrito de la limpieza (Tarea 16, Step 1) sigue siendo obligatoria.

## Review Focus

1. PDF con el nombre de siempre pero otro diseño (tabla movida o título cambiado): el extractor debe fallar con `ExtraccionError`, nunca devolver ceros ni números de otra tabla. (Tareas 3-6)
2. Mismo reporte republicado (`-v2`) con hash distinto: no pisa celdas ya llenas y alerta. (Tarea 12)
3. Cambio de año (diciembre → enero): las filas del Excel son 2026; escribir 2027 debe fallar con `FueraDeRango`, no caer en la fila equivocada; y el patrón de URL de ACERA debe cruzar el año. (Tareas 10 y 11)
4. Una fuente caída o sin reportes nuevos: las otras se procesan igual, no hay falsa alerta y una segunda corrida no cambia nada. (Tarea 12)
5. Dos corridas a la vez o un push a `main` que choca con una subida de PDF de Nicolás: no se pierde ningún cambio. (Tareas 13 y 14)

---

## Estructura de archivos

```
pipeline/
  modelos.py          Periodo, Triple, Escritura, ExtraccionError, FueraDeRango, CeldaOcupada (cada Lectura* vive en el módulo de su fuente)
  periodos.py         parseo de períodos desde el texto de cada informe
  pdf.py              texto(pdf) con pdftotext y entero('3.672') (compartido por los extractores)
  fuentes/{acera,generadoras,coordinador,minenergia}.py   extractores (texto del PDF)
  lamina.py           pendientes de lámina y su resolución
  proyectos.py        sincroniza Main Future Projects con el último reporte de Min. Energía
  validaciones.py     reglas de la sección Global Constraints
  excel_xml.py        LibroXml: escritor seguro del .xlsx
  mapeo.py            lectura -> lista de Escritura (celdas)
  manifiesto.py       estado/manifiesto.json
  descarga.py         robots + descarga + sha256 (envuelve scripts/descargar_pdf.py)
  descubrimiento.py   detecta reportes nuevos por fuente
  semanal.py          orquestador (python -m pipeline.semanal)
  publicar.py         gate de commit (PUBLICAR) y push
  alertas.py          resumen semanal e Issues de GitHub
tests/                pytest; usa los PDFs ya existentes en las carpetas del repo (no se copian)
estado/               manifiesto.json, pendientes.json, laminas/, candidatos_proyectos.md
.github/workflows/    prueba_descarga.yml, semanal.yml
```

Pruebas contra el Excel: un helper `excel_val(hoja, ref)` en `tests/conftest.py` lee el valor guardado (`openpyxl`, `data_only=True`) del Excel versionado. Donde un PDF y el Excel discrepan, el caso va a `tests/discrepancias.md` y la prueba se marca `xfail` con el motivo; decide Nicolás cuál manda.

---

### Task 1: Prueba de descarga desde GitHub Actions (primer paso aprobado)

**Files:**
- Create: `.github/workflows/prueba_descarga.yml`

**Interfaces:**
- Produces: resultado por fuente (código HTTP, bytes, sha256) en el resumen del job. Decide dónde corre el pipeline (Task 14) y cómo se descubren reportes (Task 11).

- [x] **Step 1:** Crear el workflow `workflow_dispatch` que, por cada fuente, ejecuta `python scripts/descargar_pdf.py <url> --fuente <nombre>` con estas URLs: ACERA `https://cdn.acera.cl/wp-content/uploads/2026/11/2026-10-Boletin-Estadisticas-ACERA.pdf`; Generadoras `https://generadoras.cl/wp-content/uploads/2026/11/Boletin_septiembre_2026.pdf`; Coordinador `https://www.coordinador.cl/wp-content/uploads/2026/10/CEN_Informe_Mensual_SEN_Sep26.pdf`. Sin commit.
- [x] **Step 2:** Agregar al mismo job un GET con `urllib` de las páginas de listado (ACERA `/centro-de-informacion/`, Generadoras `/category/boletines-mensuales/`, Coordinador `.../2026-informe-mensual-coordinador-electrico-nacional`) y registrar si el HTML contiene `2026-10-Boletin-Estadisticas-ACERA.pdf`, `boletin-generadoras-de-chile-septiembre-2026` y `CEN_Informe_Mensual_SEN_Sep26.pdf`.
- [x] **Step 3:** Ejecutar el workflow a mano. Resultado esperado: las 3 descargas con estado `guardado` y sha256 `61264b53a58e9f80…` (ACERA), `39570c890edc2531…` (Generadoras), `49145542b8317434…` (Coordinador).
- [x] **Step 4:** Anotar el resultado en `docs/superpowers/plans/2026-11-27-resultado-prueba-descarga.md`. **Gate:** si alguna fuente responde 403/429 desde el runner, no se evade: se anota y se decide con Nicolás (correr esa fuente desde una tarea de Claude Code o pasarla a manual). Si un listado no trae los enlaces en HTML estático, el descubrimiento de esa fuente usará su patrón de URL.
- [x] **Step 5:** Commit `prueba de descarga desde GitHub Actions` y subir a `main` (hito 1).

### Task 2: Base del paquete: modelos y períodos

**Files:**
- Create: `pipeline/__init__.py`, `pipeline/modelos.py`, `pipeline/periodos.py`, `tests/test_periodos.py`, `requirements-dev.txt` (`pytest`, `lxml`, `pyyaml`, `openpyxl`)

**Interfaces:**
- Produces: `Periodo(año:int, mes:int)` (dataclass frozen, ordenable); `ExtraccionError`, `FueraDeRango`, `CeldaOcupada` (subclases de `Exception`); `Triple = tuple[int,int]` (MW, MWh); `Escritura(hoja:str, ref:str, valor:float|None=None, formula:str|None=None, cache:float|None=None)`. En `periodos.py`: `de_titulo_acera(s)->Periodo`, `de_resumen_generadoras(s)->Periodo`, `de_cierre_coordinador(s)->Periodo`, `de_corte_min(s)->Periodo`.

- [x] **Step 1:** Escribir `test_periodos.py` con: `de_titulo_acera("Octubre-26") == Periodo(2026,10)`; `de_cierre_coordinador("al cierre de septiembre de 2026") == Periodo(2026,9)`; `de_corte_min("al 30 de octubre de 2026") == Periodo(2026,10)`; `de_resumen_generadoras("SEPTIEMBRE 2026") == Periodo(2026,9)`; y que una cadena sin mes lanza `ExtraccionError`.
- [x] **Step 2:** Ejecutar `pytest tests/test_periodos.py -v`. Esperado: FAIL (módulos no definidos).
- [x] **Step 3:** Implementar `modelos.py` y `periodos.py` (regex sobre nombres de mes en español, sin distinguir mayúsculas).
- [x] **Step 4:** Ejecutar la prueba. Esperado: PASS.
- [x] **Step 5:** Commit `base del paquete: modelos y períodos`.

### Task 3: Extractor ACERA

**Files:**
- Create: `pipeline/fuentes/acera.py`, `tests/test_acera.py`

**Interfaces:**
- Consumes: `Periodo`, `Triple`, `ExtraccionError`, `de_titulo_acera`.
- Produces: `extraer(pdf: Path) -> LecturaAcera(periodo: Periodo, operacion: Triple, pruebas: Triple, construccion: Triple)`.

- [x] **Step 1:** Escribir `test_acera.py`, parametrizada con los PDFs existentes (`ACERA/2026-0X-Boletin-Estadisticas-ACERA.pdf`, `ACERA/2026060X_ACERA.pdf`) y los valores esperados leídos del Excel con `excel_val` (columnas E, J, P, T, AA, AE; fila = 3 + mes). Casos fijos: mar-26 `operacion == (1691, 6964)`, `pruebas == (1832, 7102)`, `construccion == (6385, 29018)`; sep-26 `(3125, 13555)`, `(3017, 13735)`, `(5130, 22123)`; oct-26 `(3672, 17202)`, `(2880, 11659)`, `(4837, 21078)`. Más `test_falla_sin_tabla_6`: un PDF de otra fuente lanza `ExtraccionError`.
- [x] **Step 2:** Ejecutar `pytest tests/test_acera.py -v`. Esperado: FAIL.
- [x] **Step 3:** Implementar `extraer` con `pdftotext -layout`: localizar el título "Tabla 6. Capacidad instalada de Almacenamiento…" (de ahí el período) y la fila `BESS` con tres pares "MW – MWh".
- [x] **Step 4:** Ejecutar. Esperado: PASS; los meses con discrepancia contra el Excel van a `tests/discrepancias.md` como `xfail`.
- [x] **Step 5:** Commit `extractor ACERA`.

### Task 4: Extractor Generadoras

**Files:**
- Create: `pipeline/fuentes/generadoras.py`, `tests/test_generadoras.py`

**Interfaces:**
- Consumes: `Periodo`, `Triple`, `ExtraccionError`, `de_resumen_generadoras`.
- Produces: `extraer(pdf: Path) -> LecturaGeneradoras(periodo, operacion: Triple, pruebas: Triple, construccion: Triple, filas: dict[str, tuple[int,int,int]])`.

- [x] **Step 1:** Escribir `test_generadoras.py`: sep-26 (`GENERADORAS/Boletin_septiembre_2026.pdf`) `operacion == (3565, 16089)`, `pruebas == (2521, 10941)`, `construccion == (5346, 23402)`; las filas suman 3565 / 2521 / 5346; los PDFs de enero a mayo contra el Excel (columnas C, I, M, S, Y, AD); `test_falla_si_filas_no_suman`: tabla con una fila omitida lanza `ExtraccionError`.
- [x] **Step 2:** Ejecutar. Esperado: FAIL.
- [x] **Step 3:** Implementar con `pdftotext -layout`: tabla de configuraciones (filas BESS, BESS (+ FV)… y `Total`) y los pares "MW (MWh)" del texto de resumen. Si los diseños de enero-mayo difieren del de septiembre, soportar cada uno y dejar documentado cuáles.
- [x] **Step 4:** Ejecutar. Esperado: PASS.
- [x] **Step 5:** Commit `extractor Generadoras`.

### Task 5: Extractor Coordinador

**Files:**
- Create: `pipeline/fuentes/coordinador.py`, `tests/test_coordinador.py`

**Interfaces:**
- Consumes: `Periodo`, `ExtraccionError`, `de_cierre_coordinador`.
- Produces: `extraer(pdf: Path) -> LecturaCoordinador(periodo, categorias: dict[str,float], total_reportado: float, pruebas_bess_mw: int)`. Claves de `categorias`: `"Reservoir Hydraulics"`, `"Run of the River Hydraulics"`, `"Natural Gas"`, `"Coal"`, `"Diesel"`, `"Other thermal"`, `"Eolic"`, `"Solar Thermal"`, `"Solar PV"`, `"Geothermal"` (nombres de la hoja Energy Matrix).

- [x] **Step 1:** Escribir `test_coordinador.py`: cierre sep (`COORDINADOR/202609_Coordinador_InformeMensual.pdf`) `periodo == Periodo(2026,9)`, `categorias["Solar PV"] == 14081.15`, `categorias["Other thermal"] == 1024.22`, `total_reportado == 41314.9`, `pruebas_bess_mw == 798` (128 + 670); el PDF `CEN_Informe_Mensual_SEN_Ago26_v2.pdf` (cierre julio) contra la columna H del Excel (filas 3-12); `test_falla_sin_tabla_capacidad`.
- [x] **Step 2:** Ejecutar. Esperado: FAIL.
- [x] **Step 3:** Implementar: tabla "1.1 Capacidad Instalada" (Termosolar va dentro de Térmica, no se suma dos veces) y Fig. 2 "Potencia PES por tipo de central": suma de las barras "Eólico + BESS" y "Solar + BESS".
- [x] **Step 4:** Ejecutar. Esperado: PASS.
- [x] **Step 5:** Commit `extractor Coordinador`.

### Task 6: Extractor Min. Energía (texto, imagen de lámina, proyectos)

**Files:**
- Create: `pipeline/fuentes/minenergia.py`, `tests/test_minenergia.py`

**Interfaces:**
- Consumes: `Periodo`, `ExtraccionError`, `de_corte_min`.
- Produces: `extraer(pdf: Path) -> LecturaMin(periodo, operativos_mw:int, pruebas_mw:int, pruebas_mw_texto:int|None, construccion_mw:int, construccion_mw_texto:int|None)`; `renderizar_lamina(pdf: Path, destino: Path) -> int` (devuelve el número de página y escribe el PNG); `proyectos(pdf: Path) -> list[Proyecto(nombre:str, titular:str, etapa:str, mw:int, mwh:int, fecha_estimada:str|None)]` con `etapa` en `{"operacion","pruebas","construccion"}` (`fecha_estimada` p. ej. `"mar-27"`, solo en construcción).

- [x] **Step 1:** Escribir `test_minenergia.py`: ago-26 `(operativos, pruebas, construccion) == (3123, 2686, 4368)` con `pruebas_mw_texto == 2688`; sep-26 `(3123, 3459, 3702)`; oct-26 `(3880, 2917, 3607)` y `periodo == Periodo(2026,10)`; `renderizar_lamina` devuelve 6 para ago/sep/oct y el PNG existe; `proyectos(oct)` incluye Elena Fase I (Grenergy, 430 MW, 3010 MWh) en `"operacion"` y `proyectos(sep)` lo incluye en `"pruebas"`; `proyectos(oct)` trae "Sandstone BESS IV (Ex-Patache BESS)" en construcción con 300 MW, 1500 MWh; `test_falla_sin_resumen`.
- [x] **Step 2:** Ejecutar. Esperado: FAIL.
- [x] **Step 3:** Implementar: párrafo "…con X MW ya operativos… Y MW en proceso de pruebas y Z MW en construcción"; totales de las tablas de sistemas (la tabla manda sobre el texto); página de la lámina por el título "Estado de avance sistemas de almacenamiento", renderizada con `pdftoppm -r 110`; `proyectos` desde las tablas "Sistemas de almacenamiento en {operación|pruebas|construcción}".
- [x] **Step 4:** Ejecutar. Esperado: PASS.
- [x] **Step 5:** Commit `extractor Min. Energía`.

### Task 7: Lámina: pendientes y lectura por Claude

**Files:**
- Create: `pipeline/lamina.py`, `tests/test_lamina.py`, `pipeline/tarea_lamina.md` (instrucciones para la tarea de Claude Code)

**Interfaces:**
- Consumes: `LecturaMin`, `ExtraccionError`.
- Produces: `registrar_pendiente(periodo: Periodo, png: Path, lectura: LecturaMin, *, estado: Path = ESTADO) -> None` (anota en `estado/pendientes.json`); `resolver(periodo: Periodo, declarado: int, total: int, *, estado: Path = ESTADO) -> dict` (valida y escribe `estado/laminas/AAAAMM.json` con `{"construccion","declarado","total","marca"}`; `marca` es `"posible dato desactualizado"` si el declarado es igual al del mes anterior); `pendientes(*, estado: Path = ESTADO) -> list[Periodo]`; `ESTADO = <raíz del repo>/estado`. La suma se valida con los valores del **texto** del informe (`operativos_mw`, `pruebas_mw_texto`, `construccion_mw_texto`), porque la lámina usa esos.

- [x] **Step 1:** Escribir `test_lamina.py` en un directorio temporal: oct-26 (`operativos 3880`, `pruebas 2917`, `construccion 3607`): `resolver(Periodo(2026,10), 819, 11222)["declarado"] == 819` (suma 11 223 vs 11 222, dentro de ±2); `resolver(Periodo(2026,10), 819, 11300)` lanza `ExtraccionError`; ago-26 con declarado 705 igual al de julio devuelve `marca == "posible dato desactualizado"`; tras resolver, `pendientes()` ya no lista el período.
- [x] **Step 2:** Ejecutar. Esperado: FAIL.
- [x] **Step 3:** Implementar los tres métodos con JSON en `estado/`.
- [x] **Step 4:** Ejecutar. Esperado: PASS.
- [x] **Step 5:** Escribir `pipeline/tarea_lamina.md`: para cada pendiente, abrir el PNG, leer **solo** "declarado en construcción" y el total del semicírculo, llamar a `resolver`, y si la imagen no se lee clara no cargar y dejarlo anotado.
- [x] **Step 6:** Commit `lámina de Min. Energía: pendientes y resolución`. (La tarea programada de Claude Code se crea en el Task 14, con el visto bueno de Nicolás.)

### Task 8: Validaciones

**Files:**
- Create: `pipeline/validaciones.py`, `tests/test_validaciones.py`

**Interfaces:**
- Produces: `Veredicto` (enum `OK`, `ANOMALIA`, `BLOQUEO`); `suma_categorias(total_reportado: float, categorias: dict[str,float]) -> Veredicto`; `horas(mw: float, mwh: float) -> Veredicto` (OK si 2 ≤ MWh/MW ≤ 8); `suma_filas(total: int, filas: list[int]) -> Veredicto`; `variacion(anterior: float|None, nuevo: float, max_ratio: float) -> Veredicto`; `calibrar_rangos(excel: Path) -> dict` (rango por columna a partir de los cambios mes a mes del histórico).

- [x] **Step 1:** Escribir `test_validaciones.py`: Coordinador sep `suma_categorias(41314.9, <categorías sep>) == OK`; agosto (suma 41192.77 vs 41196.1) `== OK`; un total desviado 0,5 % `== ANOMALIA`; desviado 1,5 % `== BLOQUEO`; `horas(3672, 17202) == OK`; `horas(100, 900) == BLOQUEO`; `suma_filas(3565, [2093,45,1356,71]) == OK`; `calibrar_rangos` sobre el Excel versionado devuelve un rango que contiene todos los cambios mensuales históricos.
- [x] **Step 2:** Ejecutar. Esperado: FAIL.
- [x] **Step 3:** Implementar con los umbrales de Global Constraints. `max_ratio` = 2 × el mayor cambio relativo histórico de esa columna, con piso de 100 % (un valor legítimo, M12 de Generadoras con +47,5 %, fue bloqueado por un rango de 1,5 × y piso de 25 %), guardado en `estado/rangos.json`.
- [x] **Step 4:** Ejecutar. Esperado: PASS.
- [x] **Step 5:** Commit `validaciones`. Subir a `main` (hito 8: extractores y validaciones).

### Task 9: Escritor XML del Excel

**Files:**
- Create: `pipeline/excel_xml.py`, `tests/test_excel_xml.py`
- Referencia: `docs/superpowers/plans/prototipos/build_xlsx.py` (probado en la corrida de noviembre)

**Interfaces:**
- Produces: `LibroXml.abrir(ruta: Path) -> LibroXml`; `.set_num(hoja: str, ref: str, valor: float) -> None`; `.set_formula(hoja: str, ref: str, formula: str, cache: float) -> None`; `.reemplazar_filas(hoja: str, desde: int, hasta: int, filas: list[list[str|float]]) -> None` (para Main Future Projects: reescribe el bloque y corre hacia arriba o abajo las filas que quedan debajo, renumerando filas y celdas; la hoja usa texto en línea y no tiene fórmulas ni celdas combinadas); `.guardar(destino: Path) -> None`; `.verificar(original: Path, destino: Path) -> list[str]` (lista de problemas; vacía si todo bien). `set_*` lanza `CeldaOcupada` si la celda ya tiene valor. También: `.set_texto(hoja, ref, texto, estilo=None)`, `.actualizar_formula(hoja, ref, formula, cache)` y `.actualizar_cache(hoja, ref, cache)` (celdas derivadas), `.set_cache_grafico(parte, ref, valores)`, `.reemplazar_en_parte(parte, viejo, nuevo)`, `.mover_grafico_derecha(parte, min_col)`, `.leer_parte(parte) -> str`, `.formula(hoja, ref) -> str|None`; función `comparar_con_libreoffice(ruta) -> list[str]`.

- [x] **Step 1:** Escribir `test_excel_xml.py` sobre una copia del Excel versionado: escribir `BESS!E12 = 3125` → `openpyxl` lo lee; escribir otra vez en `E12` lanza `CeldaOcupada`; tras escribir solo en `BESS`, `xl/charts/chart2.xml` y `xl/drawings/drawing2.xml` son idénticos byte a byte y los miembros del zip tienen el mismo orden; `verificar` devuelve `[]`; `reemplazar_filas("Market Share Estimate", 93, 101, <7 filas>)` deja las notas de abajo (antes en la fila 103) 2 filas más arriba y el resto de la hoja intacto;
  marcada `@pytest.mark.slow`: recalcular una copia con LibreOffice y comparar fórmulas contra los valores guardados.
- [x] **Step 2:** Ejecutar `pytest tests/test_excel_xml.py -v`. Esperado: FAIL.
- [x] **Step 3:** Portar la lógica del prototipo (`lxml` sobre `sheetN.xml`, celdas en orden de columna, `fullCalcOnLoad` ya presente) y agregar la protección contra celdas ocupadas.
- [x] **Step 4:** Ejecutar (incluida `slow`). Esperado: PASS.
- [x] **Step 5:** Commit `escritor XML del Excel`.

### Task 10: Mapeo de lecturas a celdas

**Files:**
- Create: `pipeline/mapeo.py`, `tests/test_mapeo.py`

**Interfaces:**
- Consumes: `Lectura*`, `Escritura`, `FueraDeRango`.
- Produces: `escrituras_acera(l: LecturaAcera) -> list[Escritura]`, `escrituras_generadoras(l)`, `escrituras_min(l: LecturaMin, lamina: dict|None)`, `escrituras_coordinador(l: LecturaCoordinador)` (solo la columna O), `aplicar(libro, escrituras)` y `aplicar_energy_matrix(libro, l: LecturaCoordinador)` (columna del mes, resumen, caché y posición/título de `chart2`; si el mes es anterior al del resumen vigente, el resumen no retrocede). Fila de la hoja BESS = `3 + mes` (solo 2026). Columna de Energy Matrix = letra de `mes + 1` (enero = B, septiembre = J).

- [x] **Step 1:** Escribir `test_mapeo.py`: ACERA sep → `("BESS","E12",3125)`, `J12 13555`, `P12 3017`, `T12 13735`, `AA12 5130`, `AE12 22123`; Generadoras sep → `C12`, `I12`, `M12`, `S12`, `Y12`, `AD12`; Min oct con lámina `{declarado: 819}` → `D13 3880`, `N13 2917`, `Z13` con fórmula `+(3607+819)` y cache 4426; Min sin lámina → no escribe `Z`; Coordinador sep → `O12` fórmula `+(128+670)` cache 798, `Energy Matrix!J3..J12`, `J13` fórmula `+SUM(J3:J12)`, y `C17:C24`/`C25` apuntando a `J` (p. ej. `C25 == "+J13"`); `test_2027_fuera_de_rango`: cualquier lectura de enero de 2027 lanza `FueraDeRango`. El mapeo **no** escribe columnas H ni X.
- [x] **Step 2:** Ejecutar. Esperado: FAIL.
- [x] **Step 3:** Implementar los cuatro mapeos.
- [x] **Step 4:** Ejecutar. Esperado: PASS.
- [x] **Step 5:** Commit `mapeo de lecturas a celdas`.

### Task 10b: Main Future Projects en el Excel

**Files:**
- Create: `pipeline/proyectos.py`, `tests/test_proyectos.py`

**Interfaces:**
- Consumes: `Proyecto`, `LibroXml.reemplazar_filas`.
- Produces: `leer_tabla(libro: LibroXml) -> list[FilaProyecto]` (filas 93 en adelante de "Market Share Estimate": proyecto, titular, MW, MWh, etapa, movimiento); `sincronizar(actual: list[FilaProyecto], reporte: list[Proyecto], etiqueta: str) -> Cambios(altas, bajas, cambios_etapa, sin_aparecer, filas_nuevas)` (una fila ya marcada "En operacion…" también es baja); `actualizar_tabla(libro: LibroXml, reporte: list[Proyecto], periodo: Periodo) -> Cambios` (reescribe la tabla y la línea de fuente A91); `LibroXml.leer_filas(hoja, desde, hasta, columnas=8)` y `.actualizar_texto(hoja, ref, texto)` (`etiqueta` p. ej. `"Min. Energia oct-26"`); constante `UMBRAL_MWH = 1000`.

- [x] **Step 1:** Escribir `test_proyectos.py` con el Excel versionado y los reportes de septiembre y octubre: `sincronizar(<tabla actual>, proyectos(oct), "Min. Energia oct-26")` da `bajas == ["BESS Elena Fase I", "BESS - Gabriela Solar"]` (Gabriela ya estaba en operación desde agosto; sale en esta primera sincronización); `altas == []`; Pampas aparece en `cambios_etapa` de construcción a pruebas con "(sept-26)" fuera de la etapa; `filas_nuevas` tiene 7 proyectos, todos con `mwh >= 1000` y ninguno en operación; un proyecto de 960 MWh (Monte Águila) no entra; un proyecto de 1500 MWh nuevo en pruebas entra como alta con movimiento `"ALTA (Min. Energia oct-26)"`; `test_desaparece_sin_operacion`: un proyecto de la tabla que no aparece en ninguna tabla del reporte queda en `sin_aparecer` y se conserva su fila.
- [x] **Step 2:** Ejecutar `pytest tests/test_proyectos.py -v`. Esperado: FAIL.
- [x] **Step 3:** Implementar. Etapa en la fila: `"En pruebas"` o `"En construccion (mar-27)"`; movimiento: `"Se mantiene"`, `"ALTA (<etiqueta>)"` o `"Cambia de etapa: <a> -> <b> (<etiqueta>)"`. Comparar nombres sin acentos ni mayúsculas.
- [x] **Step 4:** Ejecutar. Esperado: PASS.
- [x] **Step 5:** Commit `Main Future Projects: sincronización con Min. Energía`.

### Task 11: Manifiesto, descarga y descubrimiento

**Files:**
- Create: `pipeline/manifiesto.py`, `pipeline/descarga.py`, `pipeline/descubrimiento.py`, `tests/test_manifiesto.py`, `tests/test_descubrimiento.py`, `tests/fixtures/` (HTML de listados guardados)

**Interfaces:**
- Produces: `Manifiesto.cargar(ruta)`, `.es_nuevo(fuente: str, periodo: Periodo, sha256: str) -> bool`, `.registrar(fuente, periodo, url, sha256, valores: dict)`, `.guardar()`; `descargar(url: str, fuente: str) -> Descarga(ruta: Path, sha256: str, estado: str)` (usa la verificación de robots de `scripts/descargar_pdf.py`, respeta `robots_url`, para ante 401/403/429); `url_acera(p: Periodo) -> str`; `descubrir_nuevos(manifiesto) -> list[Hallazgo(fuente, url|ruta, periodo|None)]`.

- [x] **Step 1:** Escribir pruebas: `url_acera(Periodo(2026,9))` termina en `/2026/10/2026-09-Boletin-Estadisticas-ACERA.pdf`; `(2026,10)` → `/2026/11/…2026-10-…`; `(2026,3)` → `/2026/04/…`; `(2026,12)` → `/2027/01/…2026-12-…`; `es_nuevo` es `False` para el mismo hash y `True` para otro; con un listado guardado en `tests/fixtures/`, el descubrimiento de Coordinador prefiere el `-v2`; un PDF nuevo en `MIN ENERGIA/` que no está en el manifiesto aparece como hallazgo; `descargar` con respuesta 403 simulada devuelve `estado == "bloqueado"` y no reintenta.
- [x] **Step 2:** Ejecutar. Esperado: FAIL.
- [x] **Step 3:** Implementar. ACERA: patrón de URL (si da 404, probar mes de publicación + 1); Generadoras y Coordinador: según el resultado del Task 1 (HTML estático o patrón de URL); Min. Energía: solo la carpeta.
- [x] **Step 4:** Ejecutar. Esperado: PASS.
- [x] **Step 5:** Commit `manifiesto, descarga y descubrimiento`.

### Task 12: Orquestador semanal (modo solo avisar)

**Files:**
- Create: `pipeline/semanal.py`, `tests/test_semanal.py`

**Interfaces:**
- Consumes: todo lo anterior.
- Produces: `ejecutar(raiz: Path, publicar: bool) -> Resultado(escritas: list[Escritura], fallos: dict[str,str], excel_propuesto: Path, resumen: str)`; punto de entrada `python -m pipeline.semanal`.

- [x] **Step 1:** Escribir `test_semanal.py` en un repo temporal con red simulada: (a) sin reportes nuevos → `escritas == []` y `resumen` dice "sin novedades"; (b) una fuente falla y las otras se escriben, con la falla en `fallos` y sin excepción; (c) una segunda corrida inmediata no escribe nada (idempotente); (d) mismo período con otro hash y celdas ya llenas → no se pisa, aparece en `fallos`; (e) con `publicar=False` no se crea ningún commit.
- [x] **Step 2:** Ejecutar. Esperado: FAIL.
- [x] **Step 3:** Implementar el flujo: descubrir → descargar → extraer → validar → mapear → escribir en una copia del Excel → `LibroXml.verificar` → actualizar manifiesto; cada fuente aislada con `try/except`. Con cada reporte nuevo de Min. Energía, sincroniza Main Future Projects directamente en el Excel (`proyectos.sincronizar` + `reemplazar_filas`), sin tocar el resto de la hoja, y registra la lámina como pendiente. Los proyectos `sin_aparecer` van al resumen como aviso, no como fallo.
- [x] **Step 4:** Ejecutar. Esperado: PASS.
- [x] **Step 5:** Commit `orquestador semanal`.

### Task 13: Publicación y alertas

**Files:**
- Create: `pipeline/publicar.py`, `pipeline/alertas.py`, `tests/test_publicar.py`, `tests/test_alertas.py`

**Interfaces:**
- Consumes: `Resultado`.
- Produces: `publicar(resultado: Resultado, raiz: Path, activo: bool) -> str` (`"commit"`, `"solo_aviso"` o `"nada"`); `resumen_semanal(resultado) -> str`; `sincronizar_issue(fallos: dict[str,str], repo: str) -> None` (abre o actualiza un Issue y lo cierra cuando ya no hay fallos; usa `gh`).

- [x] **Step 1:** Escribir pruebas con `subprocess` simulado: con `activo=False` no se llama a `git commit` y se devuelve `"solo_aviso"`; con `activo=True` y sin fallos se hace commit y push; con `activo=True` y un push rechazado se hace un solo `git pull --rebase` y se reintenta una vez, y si vuelve a fallar se levanta el error; sin fallos en modo activo no se abre Issue; con fallos se abre uno, y cuando desaparecen se cierra; en modo solo avisar el resumen se publica aunque no haya fallos.
- [x] **Step 2:** Ejecutar. Esperado: FAIL.
- [x] **Step 3:** Implementar. El mensaje de commit lista las celdas por fuente y mes.
- [x] **Step 4:** Ejecutar. Esperado: PASS.
- [x] **Step 5:** Commit `publicación y alertas`. Subir a `main` (hito 13).

### Task 14: Workflow semanal y documentación corta

**Files:**
- Create: `.github/workflows/semanal.yml`
- Modify: `CLAUDE.md` (reescribir a ~30 líneas), `README.md`, `fuentes.yml` (quitar Min. Energía del fallback)

- [x] **Step 1:** Crear `semanal.yml`: cron semanal (lunes 13:00 UTC, mi decisión), `concurrency` con un solo grupo para evitar solapes, permisos `contents: write` e `issues: write`, pasos: checkout, `pip install -r requirements-dev.txt`, `apt-get install poppler-utils libreoffice-calc`, `python -m pipeline.semanal`, subir `excel_propuesto` y `resumen.md` como artefacto. `PUBLICAR` se lee de la variable del repo (por defecto vacía = solo avisar).
- [x] **Step 2:** Reescribir `CLAUDE.md` (≤ 40 líneas): política de acceso (no evadir bloqueos), cómo está organizado el pipeline, qué hacer cuando un extractor falla, y la tarea de la lámina (apuntar a `pipeline/tarea_lamina.md`). Actualizar `README.md` y poner `fallback_scrapling: false` y `metodo_primario: manual` para Ministerio_Energia en `fuentes.yml`.
- [x] **Step 3:** Ejecutar el workflow a mano (modo solo avisar). Esperado: termina en verde, el artefacto trae el Excel propuesto y el resumen, y no se crea ningún commit. *(Hecho 2026-11-30 con el disparo por push a la rama de desarrollo: corrida 46469828146 en verde, Issue de resumen #14, sin commits.)*
- [ ] **Step 4:** Con el visto bueno de Nicolás, crear la tarea programada de Claude Code que corre cada semana y atiende los pendientes de lámina según `pipeline/tarea_lamina.md` (termina enseguida si no hay). **Pendiente: falta el visto bueno de Nicolás.**
- [x] **Step 5:** Commit `workflow semanal y documentación`.

### Task 15: Activar el commit directo (gate de Nicolás)

- [ ] **Step 1:** Tras 3 o 4 corridas semanales en modo solo avisar, revisar con Nicolás los resúmenes: sin falsos errores y con al menos 2 reportes nuevos procesados. Si hubo pocos reportes, extender el modo.
- [ ] **Step 2:** Si Nicolás aprueba, él cambia la variable `PUBLICAR` a `true` en Settings → Variables. Verificar que la siguiente corrida con reporte nuevo hace commit a `main` y que sin fallos no envía alertas.

### Task 16: Limpieza final (commit aparte)

**Files:**
- Modify: `Información_reportes_Mensuales.xlsx` (quitar `chart1`, filas 17-57, columnas H y X), `pipeline/mapeo.py` (sin cambios, ya no escribe H ni X)
- Delete: `E ABIERTA/`, `historial/`
- Create: `docs/superpowers/plans/2026-11-27-verificacion-ppt.md`

- [ ] **Step 1:** **PPT: se omite la verificación** (Nicolás pidió asumir que el PPT no existe). En su lugar, escribir en `verificacion-ppt.md` esa decisión con fecha y pedir a Nicolás una confirmación por escrito antes de borrar. **Gate:** esa confirmación; además, comprobar que `chart1`, las filas 17-57 y las columnas H y X no contienen nada de las tres cosas que el Excel debe conservar (ver Global Constraints). Si hubiera un `.pptx` más adelante, se revisa antes de seguir.
- [ ] **Step 2:** Crear el tag `pre-limpieza` sobre el commit actual y subirlo.
- [ ] **Step 3:** Escribir en `tests/test_limpieza.py`: el Excel limpio abre con `openpyxl`; conserva `chart2` (partes idénticas) y la tabla unificada ACERA (B60:H74) sin errores de fórmula; el pipeline sigue pasando todas las pruebas.
- [ ] **Step 4:** Quitar `chart1` y sus partes (`drawing1`, `chart1`, relaciones y tipos de contenido), vaciar filas 17-57 y las columnas H y X del XML, y borrar `E ABIERTA/` y `historial/`. Ejecutar `pytest -v`. Esperado: PASS.
- [ ] **Step 5:** Commit aparte `limpieza: quitar chart1, serie de E. Abierta y carpetas obsoletas`. Subir a `main` (hito 16).

---

## Autorrevisión

- **Cobertura del diseño:** extractores con pruebas históricas (3-6), lámina por Claude (7), validaciones (8), escritor XML (9), mapeo (10), manifiesto y solo actualizar lo nuevo (11-12), commit gateado y alertas (13), solo avisar (12-15), prueba de Actions primero (1), CLAUDE.md corto (14), limpieza con tag y verificación del PPT (16), Main Future Projects como candidatos (6 y 12).
- **Tipos y nombres:** `Periodo`, `Triple`, `Escritura`, `Lectura*`, `Veredicto`, `Resultado` se definen en las tareas 2, 8 y 12 y se usan con la misma firma en las siguientes.
