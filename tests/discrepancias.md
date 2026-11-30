# Discrepancias entre los PDFs y el Excel

Casos donde un reporte y el Excel no coinciden. Las pruebas verifican el valor del PDF y lo dejan anotado aquí; Nicolás decide cuál manda.

| Fuente | Mes | Celda | PDF dice | Excel dice | Nota |
|---|---|---|---|---|---|
| Generadoras | abril 2026 | `BESS!AD7` (construcción MWh) | 24.924 | 24.929 | El bloque del PDF dice "5.684MW (24.924 Wh)": sin espacio y con "Wh" en vez de "MWh". Puede ser un error de tipeo del boletín o de transcripción al Excel. Los 5.684 MW coinciden. |
| Coordinador | marzo 2026 (informe de abril) | texto "alcanzó los … MW" | `39.3647,4 MW` | suma de categorías 39.364,7 | Error de tipeo del informe en el total del texto. Las categorías sí coinciden con el Excel. La validación de suma de categorías (Tarea 8) lo marcará si se vuelve a ver. |
