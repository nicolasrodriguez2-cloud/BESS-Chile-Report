# CLAUDE.md — BESS-Chile-Report

El Excel `Información_reportes_Mensuales.xlsx` se mantiene solo: un pipeline en Python (`pipeline/`) corre cada semana en GitHub Actions (`.github/workflows/semanal.yml`). Diseño: `docs/superpowers/specs/2026-11-27-pipeline-semanal-bess-design.md`. Plan: `docs/superpowers/plans/2026-11-27-pipeline-semanal-bess.md`.

## Qué hace el pipeline
- Detecta reportes nuevos de ACERA, Generadoras y Coordinador (sitios públicos) y de Min. Energía (PDFs que sube Nicolás a `MIN ENERGIA/`), extrae las cifras del PDF, las valida y escribe en el Excel.
- El Excel es el registro: hoja BESS (datos por reporte), Energy Matrix (Coordinador) y Main Future Projects (hoja "Market Share Estimate", solo proyectos aún no en operación y ≥ 1.000 MWh).
- Nunca sobrescribe una celda con dato. Escribe el Excel a nivel XML porque guardar con `openpyxl` borra los gráficos.
- Con la variable del repo `PUBLICAR=true` hace commit directo a `main`; sin ella solo avisa (un Issue semanal). Ante fallos abre un Issue `alerta-pipeline`.
- Energía Abierta y el gráfico "Evolución capacidad BESS" quedaron fuera. No se toca ningún `.pptx`.

## Reglas que no cambian
- **No evadir bloqueos**: ni robots.txt, ni WAF, ni captcha. Ante 401, 403 o 429: parar, sin reintentos, sin proxy ni user-agent falso ni navegador sigiloso. Nunca se consulta `energia.gob.cl` (siempre 403); sus PDFs se leen solo de `MIN ENERGIA/`.
- El período real sale del contenido del documento, nunca del nombre del archivo ni del mes de publicación.
- Si el texto y la tabla de un informe de Min. Energía difieren, vale la tabla.

## Qué hacer cuando algo falla
1. Lee el Issue de alerta o el `resumen.md` de la última corrida.
2. Si un extractor falla porque el PDF cambió de formato: arregla `pipeline/fuentes/<fuente>.py` guiándote por `pytest` (las pruebas usan los PDFs del repo y el Excel). Anota en `tests/discrepancias.md` cualquier diferencia entre un PDF y el Excel y deja que Nicolás decida cuál manda.
3. Ejecuta `pytest` completo antes de subir cambios.

## Lámina de Min. Energía (tarea de Claude)
El dato "declarado en construcción" solo está como imagen. Cuando `estado/pendientes.json` tenga láminas, sigue `pipeline/tarea_lamina.md`: lee solo dos números de la imagen; si no se leen claros, no cargues nada.
