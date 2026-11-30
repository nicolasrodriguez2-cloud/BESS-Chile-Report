# Tarea de Claude: leer la lámina de Min. Energía

Corre cada semana (tarea programada de Claude Code). Si no hay pendientes, termina enseguida.

1. Ejecuta `python -c "from pipeline.lamina import pendientes; print(pendientes())"`. Si la lista está vacía, termina.
2. Para cada período pendiente, abre el PNG que indica `estado/pendientes.json` (campo `png`). Es la página 6 del reporte, "Sistemas de Almacenamiento en ejecución" (semicírculo).
3. Lee de la imagen **solo dos números**: el valor de "Declarado en construcción" (violeta) y el total (el número rojo en el extremo derecho, "11.222 MW" en octubre). No leas nada más.
4. Si algún número no se lee con claridad, **no cargues nada**: deja el pendiente abierto y termina.
5. Llama a `pipeline.lamina.resolver(Periodo(año, mes), declarado, total)`. Si lanza `ExtraccionError`, no insistas ni ajustes los números: déjalo como está (el orquestador lo avisará).
6. Haz commit de `estado/` a la rama de trabajo y súbelo a `main`.
