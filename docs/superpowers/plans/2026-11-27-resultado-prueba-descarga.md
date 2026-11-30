# Resultado de la prueba de descarga desde GitHub Actions (Tarea 1)

Fecha: 2026-11-30 · Workflow: `.github/workflows/prueba_descarga.yml` · Ejecución: `46450221758` (rama `claude/test-scraplingserver-sources-fc59du`, disparada por push) · Resultado: **success (6 de 6 pasos)**.

| Paso | Qué comprobó | Resultado |
|---|---|---|
| Descarga ACERA (oct-26) | PDF de `cdn.acera.cl` con `robots_url` de `fuentes.yml`; sha256 empieza con `61264b53a58e9f80` | success |
| Descarga Generadoras (sep-26) | PDF de `generadoras.cl`; sha256 empieza con `39570c890edc2531` | success |
| Descarga Coordinador (cierre sep-26) | PDF de `www.coordinador.cl`; sha256 empieza con `49145542b8317434` | success |
| Listado ACERA | el HTML contiene `2026-10-Boletin-Estadisticas-ACERA.pdf` | success |
| Listado Generadoras | el HTML contiene `boletin-generadoras-de-chile-septiembre-2026` | success |
| Listado Coordinador | el HTML contiene `CEN_Informe_Mensual_SEN_Sep26.pdf` | success |

## Conclusiones
- Desde un runner de GitHub **se pueden bajar los PDFs de las 3 fuentes abiertas** con `urllib` normal, respetando robots.txt. Ningún sitio bloqueó (sin 401/403/429). No hizo falta ninguna técnica de evasión.
- Los **3 listados traen los enlaces en HTML estático**: el descubrimiento (Tarea 11) puede leerlos con `urllib`, sin Firecrawl. El listado de ACERA solo muestra el último PDF, así que para completar huecos de ACERA se mantiene el patrón de URL del `CLAUDE.md`.
- Como las descargas dan `ya_existe_identico` cuando el PDF ya está en el repo, el resultado confirma que el archivo bajado es byte a byte el mismo que ya habíamos verificado.

## Límites de esta prueba
- Fue **una sola ejecución desde una IP de GitHub**. Los runners cambian de IP, así que un bloqueo posterior es posible: la corrida semanal lo mostrará como fallo de esa fuente (alerta) y no se evadirá.
- Los listados se comprobaron buscando un enlace conocido, no se parsearon completos; eso se prueba en la Tarea 11 con HTML guardado.
- Min. Energía no se probó a propósito (siempre 403): sus PDFs los sube Nicolás a `MIN ENERGIA/`.
