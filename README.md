# BESS-Chile-Report

Registro de la capacidad de almacenamiento (BESS) y la matriz eléctrica de Chile. El archivo `Información_reportes_Mensuales.xlsx` se mantiene solo: un pipeline en Python (`pipeline/`) corre cada semana en GitHub Actions.

## Qué hay acá

| Archivo / carpeta | Qué es |
|---|---|
| `Información_reportes_Mensuales.xlsx` | El registro. Hoja **BESS** (datos por reporte y mes), **Energy Matrix** (matriz por tecnología según el Coordinador, con su gráfico de torta) y **Market Share Estimate** (solo la tabla "Main Future Projects": proyectos aún no en operación y de 1.000 MWh o más). |
| `ACERA/`, `GENERADORAS/`, `COORDINADOR/`, `MIN ENERGIA/` | PDFs que respaldan cada cifra. Los tres primeros los descarga el pipeline desde los sitios públicos; los de `MIN ENERGIA/` los sube Nicolás a mano (energia.gob.cl bloquea siempre). |
| `pipeline/` | El código: un extractor por fuente, validaciones, escritura del Excel a nivel XML (guardar con `openpyxl` borraría los gráficos), publicación y alertas. |
| `estado/` | Estado del pipeline: `manifiesto.json` (qué reportes ya se procesaron) y `aceptadas.json` (diferencias ya revisadas que no deben alertar). |
| `tests/` | Pruebas con los PDFs del repo y el Excel. `tests/discrepancias.md` anota dónde un PDF y el Excel no coinciden. |
| `fuentes.yml` | Las fuentes y su método (público o manual). |
| `docs/superpowers/` | Diseño y plan del pipeline. |
| `CLAUDE.md` | Reglas para Claude Code cuando algo falla. |

## Cómo funciona

Cada lunes (también a mano desde Actions → *semanal* → Run workflow):

1. Busca reportes nuevos de ACERA, Generadoras y Coordinador, y PDFs nuevos en `MIN ENERGIA/`.
2. Extrae las cifras, saca el período del contenido del documento (nunca del nombre del archivo) y las valida: suma de categorías, horas de almacenamiento entre 2 y 8, variación contra el histórico.
3. Escribe solo celdas vacías. Si la celda ya tiene el mismo valor, el reporte queda "reflejado"; si tiene otro, avisa y no toca nada de ese reporte.
4. Verifica que el Excel resultante conserve sus gráficos y recalcula con LibreOffice.

**Modo solo avisar** (por defecto): no cambia nada en el repo; si hay algo que contar (celdas por escribir, cambios de proyectos o fallos) deja un Issue `resumen-semanal` con lo que escribiría y el Excel propuesto como artefacto de la corrida.
**Modo publicar**: con la variable del repo `PUBLICAR=true` (Settings → Secrets and variables → Actions → Variables) hace commit directo a `main` y, si algo falla, abre un Issue `alerta-pipeline`.

## Lo que sigue siendo manual

- Subir a `MIN ENERGIA/` el PDF mensual del Ministerio.
- El PowerPoint (confidencial, nunca se sube al repo).

`BESS!Z` (construcción, Min. Energía): hasta octubre de 2026 suma además el "declarado" que solo estaba en una imagen; desde noviembre es solo la tabla del informe, para que todo corra sin Claude. La serie tiene un salto en ese punto.
