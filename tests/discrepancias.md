# Discrepancias entre los PDFs y el Excel

Casos donde un reporte y el Excel no coinciden. Las pruebas verifican el valor del PDF y lo dejan anotado aquí; Nicolás decide cuál manda.

| Fuente | Mes | Celda | PDF dice | Excel dice | Nota |
|---|---|---|---|---|---|
| Generadoras | abril 2026 | `BESS!AD7` (construcción MWh) | 24.924 | 24.929 | El bloque del PDF dice "5.684MW (24.924 Wh)": sin espacio y con "Wh" en vez de "MWh". Puede ser un error de tipeo del boletín o de transcripción al Excel. Los 5.684 MW coinciden. |
| Coordinador | marzo 2026 (informe de abril) | texto "alcanzó los … MW" | `39.3647,4 MW` | suma de categorías 39.364,7 | Error de tipeo del informe en el total del texto. Las categorías sí coinciden con el Excel. La validación de suma de categorías (Tarea 8) lo marcará si se vuelve a ver. |
| Min. Energía | octubre 2026 | `BESS!N13` (pruebas MW) | tabla: 2.887 MW / 10.987 MWh | texto y lámina: 2.917 MW / 11.587 MWh; el Excel tenía 2.917 | La suma de las filas de la tabla respalda 2.887 (con las filas que el lector se saltaba suma el total impreso). Regla de CLAUDE.md: vale la tabla. **`N13` corregido de 2.917 a 2.887** el 2026-11-30. La lámina usa el valor del texto (2.917), por eso la validación de la lámina compara con `pruebas_mw_texto`. |
| Min. Energía | agosto 2026 | lámina vs tabla de construcción | lámina: 4.268 y declarado 705 (idénticos a julio) | tabla y texto: 4.368 | La lámina de agosto está desactualizada. `Z11` ya se cargó con la tabla (4.368 + 705) y marcado "posible dato desactualizado". Si el pipeline procesara agosto, la suma de la lámina no cuadraría y bloquearía; es un mes histórico ya cargado. |
