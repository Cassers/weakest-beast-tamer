# Cierre local del Atlas

## Intención y límite

Sergio reanudó el 30 de octubre de 2026: «Vale continua con el cierre del Atlas con el nuevo flujo». Conservar el atlas local y terminar la integración y verificación pendientes. La parada del 29 de octubre queda revocada para este trabajo; la automatización permanece eliminada. No hay autorización de publicación externa, push, nueva extracción, arte ni activación en esta unidad.

Repositorio actual: este repositorio (`Cassers/weakest-beast-tamer`). La antigua carpeta de Metis conserva solo el enlace README. Este documento es el único seguimiento del trabajo reanudado; los informes históricos siguen como evidencia, no autoridad nativa RDD.

## Estado de partida

522 ventanas / 103270 segmentos extraídos y verificados. Producción local core509/10 conservada. La selección prospectiva1326/10 (ledger fce29adf, 555 pins de grafo) sigue inactiva. Dos intentos reales excedieron RSS y fueron restaurados; diagnóstico perfilado también falló. Causa y ajuste al límite desconocidos. No repetir esos trabajos como parte de esta unidad. `.DS_Store` sucio es ajeno y se conserva.

## Tareas y aceptación

- **T1 — candidato de código recuperado (verificado; RDD pendiente):** comprobar los cambios parciales PREF5-A001/A002 contra el original revision5 y sus casos reales, conservar fuentes y reportes originales, ejecutar pruebas pequeñas en nuevos fixtures retenidos, y presentar código revisable por Git. A001 debe rechazar informe completo ausente/reemplazado/modificado después de la emisión terminal, sin adoptar bytes extraños y con fallo duradero o incertidumbre/no-cero. A002 debe validar el hash/descriptor esperado antes de parsear los bytes, sin sha-then-read con expectativa nueva. Verificar delta AST y sentinel original. Siguiente frontera: revisión nativa RDD por Metis sobre el candidato concreto.
- **T2 — integración y ejecución real (pendiente, root):** después de revisión y resolución explícita de rutas congeladas, elegir entradas/recursos actuales y ejecutar solo el trabajo integrado autorizado. Límite heredado4GiB/50ms/3600 no aumentado; pruebas pequeñas no prueban fit. Sin activación ni full522 en T1.
- **T3 — verificación real (pendiente, root):** verificar salidas contra entradas, código/config/ledger/snapshot reales. Mantener136 overlays,363 cards,401 mappings,18 relaciones(12 explícitas/6 inferidas),63 dudas/38 residuos;370 enlaces por registro en15 vistas,9 excluidos/2 hablantes internos null,29750 turnos/roles/canales y10 avisos. Sin nuevos hechos ni fusiones.
- **T4 — cierre narrativo independiente (pendiente):** auditoría final independiente y `atlas/Verificacion del atlas.json` con hashes, cobertura y dudas. No declarar atlas final antes de esos resultados.

## Evidencia y puntero actual

T1 parte de `editorial/reconciliation/full-corpus-preflight/revision-5/revision-1/` (parcial46 pruebas históricas, no aceptación). Auditoría original `full-corpus-preflight-revision5-independent/findings.json` a118a6ca identifica ambas fallas. Renderer incremental f837, motor c03 y módulos assertion227c/context9047/helpercf37 permanecen intactos. No se ha ejecutado ninguna proyección/renderer real al reanudar.

Próximo paso: inspeccionar implementación/tests y dependencias relativas, copiar únicamente el código necesario a una ubicación rastreable, adaptar los tests a fixtures actuales, comprobar resultados y documentar el bloqueo de relocalización si precisa selección root.

### T1 — recuperación en curso

Se conservaron los archivos parciales originales. Candidato rastreable en `scripts/preflight/`: cuatro módulos y dos tests, sin otra arquitectura ni permisos nuevos. Runner cambia solo la profundidad relativa de PROJECT; bootstrap actualiza únicamente ese hash propio. La primera ejecución adaptada tuvo23errores/1fallo porque el temp por defecto de macOS usa `/var` alias de `/private/var`; las guardas lo rechazaron correctamente. Se corrigió exclusivamente la ubicación del fixture a `/private/tmp`, sin relajar la guarda. Los fixtures fallidos se conservan.

### Resultado T1 — 30 de octubre

- `python3 -B scripts/preflight/test_repairs.py`: **46 pruebas aprobadas en2.436s**,30 heredadas y16 del repair. Fixtures nuevos retenidos en `/private/tmp/atlas-preflight-tests-r45n_01f`. Primera ejecución con ruta temp alias fue rechazada; se conservó en una carpeta temporal local (`atlas-preflight-tests-pbzof56a`).
- Pruebas observables: informe tardío ausente/reemplazado/modificado, cambio de igual tamaño/mtime restaurado, fallo/emergencia/cierre incierto; audit real490b modificado entre sha y parse rechazado **antes de parsear**; valores false/0/null; archivos especiales/symlinks/oversize; bootstrap aislado; own-group/wait4; namespace; tiny main real c03 de un checkpoint sin facetas.25 salidas iguales al baseline2dd salvo el par exacto de procedencia del renderer; ningún enabled136/370/522 fabricado.
- Los32 helpers heredados conservan AST exacto frente a fuentes cuyo SHA se comprueba. El child completo y su sentinel de primera emisión permanecen byte a byte50627227. Counts, roles, facets y módulos puros no cambian.
- Origen: `editorial/reconciliation/full-corpus-preflight/revision-5/revision-1/`. Se copiaron únicamente los cuatro módulos necesarios para el bootstrap finito y dos tests a `scripts/preflight/`. Guard y child son byte-exactos; runner cambia solo `PROJECT=HERE.parents[4]` a `[1]` por ubicación; bootstrap actualiza solo su hash propio de runner. No nuevo harness anidado, sello ni esquema de aprobación. Tests usan fixtures temporales retenidos y no escriben logs en el archivo histórico.
- Delta de definiciones frente al revision5 sellado: runner `read`, `engine_approval`, `software_cap_approval`, `gate`, `inventory`, `private_configs`, `main`; guard solo `read_json`; child/bootstrap ninguna definición modificada. A001 comprueba la identidad/hash esperados al final manteniendo la ruta emergencia y marca FAIL/no-cero ante enlace inválido; el post-close imposible de hacer durable queda explícitamente incierto/no-cero. A002 consume bytes contra SHA/descriptor ya esperado en12 lecturas del runner y el job del bootstrap. No nuevo digest obtenido para justificar bytes modificados.

#### Relocalización: comprobación acotada, sin adaptación silenciosa

Se leyeron únicamente metadatos de autoridad y código estático, no cuerpos CP/corpus reales ni inventario global. El snapshot2742 mantiene522 descriptores CP relativos,26 fuentes y7 reviews; ledgerfce y ambos envelopesf404/7ae conservan hashes exactos. Snapshot/plan/supplement/parent-selection/context-sourceproof/crosswalk/catalog y configs activos inspeccionados no contienen el prefijo antiguo del proyecto. Los loaders unen las rutas relativas al root actual; las fuentes externas absolutas Downloads/attachments conservan su identidad original. Esto no certifica toda dependencia transitiva.

Las12 entradas de `revision-1/input-pins.json` histórico sí tienen el root antiguo: se comprobó exclusivamente el sufijo lógico contra el nuevo repositorio, conservando **los12 SHA/tamaños y también dev/inode/mtime**. Se preservó ese JSON. Los32 helpers de prueba localizan sus fuentes bajo el nuevo root mediante reemplazo de prefijo exacto solo en el test y verifican `source_sha256` original antes de comparar AST. No hay ese fallback en runtime. No se reescribió ledger/envelope/evidence ni descriptor físico congelado. Para cualquier futura dependencia absoluta antigua no inspeccionada, detenerse: root debe seleccionar el sufijo exacto y demostrar hash/tamaño originales y tipo regular/ausencia de alias, capturando identidad física nueva sin fingir que el path viejo sigue vigente. No mapear Downloads/attachments ni adoptar hashes de bytes actuales.

#### Estado para siguiente paso

Candidato listo para revisión nativa RDD de Metis sobre siete archivos (cuatro runtime, dos tests y este documento). No se inició RDD aquí ni se convirtió auditoría histórica en autoridad nativa. La primera revisión root detectó la dependencia manual de runner-audit, corregida abajo. Los pins/config y auditorías de dominio siguen obligatorios; la revisión nativa no los rellena ni autoriza recursos. Automatización sigue eliminada y planes históricos no se duplican.

SHA de runtime preparado: runner `489e3cb6795c1b3167f54792f8840814181ef4261de0960af3800773a18ce1c3`; guard `3a7356c137b3184f234962199ec05cd63ab7eac3eb120e63803932fb30e41338`; child `50627227796f7dd3a462b187511d6dca214041f2ac400c7a02ad00127ed3d69f`; bootstrap `32ff117c9baa29a6f4cf4603a444b8962947f228a86011c448d34906685c1fbf`. Producción renderer2aef y archivos originales parciales conservados. Sin fullrun, activación, recursos seleccionados, publicación ni afirmación de fit/cierre final.

### T1 — corrección del contrato de revisión solicitada por root

Root identificó que el candidato todavía exigía un reporte manual `runner_audit` PASS con cuatro campos de código. Ese artefacto no es salida de RDD nativo y recrearía el flujo retirado. Alcance aprobado: quitar solo esa dependencia y sus flags/lecturas; conservar auditorías de datos/dominio, bootstrap finito y todas las guardas. El config de recursos existente expresará expectativas de cuatro hashes `expected_{runner,child,guard,bootstrap}_sha256`, suministradas explícitamente por root; no afirmará revisión. RDD sigue fuera del runtime, antes del lanzamiento root. Se añaden cuatro pruebas enfocadas antes de modificar runtime: selección estricta sin audit/boolean, cada pin errado antes de metadata, esquema/recursos inválidos y mutación antes de parsear. Sin ejecución ni recursos elegidos.

### T1 — contrato corregido, candidato actual para RDD

Las cuatro pruebas nuevas se ejecutaron primero contra el candidato anterior: fallaron por la dependencia `runner_audit` ausente (RED real). Tras el cambio, `python3 -B scripts/preflight/test_repairs.py` aprobó **50 pruebas en2.558s** (46 anteriores+4 enfocadas). Fixtures retenidos: `/private/tmp/atlas-preflight-tests-_qjxn7f2`. Sin ejecuciones reales.

Cambio limitado: `software_cap_approval` ya no carga ni exige un reporte manual PASS; desaparecen los flags `--runner-audit`/`--runner-audit-sha256` y esa entrada de inventario. La selección root exige `--runner-sha256`, `--child-sha256`, `--guard-sha256`, `--bootstrap-sha256` y `--software-cap-config`/`--software-cap-config-sha256`. Cada hash explícito se compara con el código ya cargado y el archivo actual antes de leer el config; los cuatro descriptores se congelan y revalidan como antes. El bootstrap conserva la lista finita de bytes esperados y actualiza solo su hash propio del runner.

El config existente mantiene sus campos de recursos exactos y sustituye los nombres `reviewed_*` por cuatro expectativas `expected_runner_sha256`, `expected_child_sha256`, `expected_guard_sha256`, `expected_bootstrap_sha256`. No contiene PASS, boolean de revisión, evidencia RDD ni autorización nueva. Debe coincidir con esos cuatro pins de CLI. Las guardas siguen exigiendo4GiB/50ms/3600 y ambos flags root/run explícitos; los demás flags y auditorías de renderer/engine/dominio no cambian. No se creó config ejecutable ni se seleccionaron recursos.

Pruebas adicionales demuestran selección normal sin lectura de audit, rechazo de cada pin errado antes de metadata, esquema/valores de recursos/pins incorrectos (incluido boolean falso de revisión), config stale y mutación entre hash/parse antes de consumir bytes. A001/A002, bootstrap aislado,25 salidas tiny main,32 helpers y sentinel siguen aprobados. `git diff --check` limpio.

Hashes actuales (sustituyen los hashes de trabajo anteriores, no los archivos históricos): runner `7e7a1410c03c99b50b7df77896e2dbfb23e4a30a962a0d535595514b529588a7`; bootstrap `543d5583e0effb9dd6b84c9444e52853802feb5ed2007ca8cbb3a7ab9d6971fc`; guard3a7356c1 y child50627227 intactos. Root pidió stage completo de **solo estos siete archivos** para `--projection staged`; sin commit/push y `.DS_Store` excluido. Próximo paso: RDD nativo sobre ese candidato, luego selección root de la ejecución posterior. No aprobación manual fabricada, activación, fullrun ni conclusión de fit.

### T1 — revisión nativa completada (2026-10-31)

Tras consentimiento explícito de Sergio, GentleAI revisó el candidato staged `sha256:99aca38e8d9204cfb5d19a488fe535c51e94b7da44eaae647f25ec4284c87e84`, siete archivos/1807 líneas, linaje `review-5edf9f4d6d8a361c`. Las cuatro lentes nativas (risk, resilience, readability, reliability) devolvieron findings vacíos y estado approved. Se ejecutó su acknowledgement exacto: acknowledged, authority burned. Esta nota registra el resultado observado; no es un recibo reutilizable ni reemplaza autoridad nativa. Los revisores inspeccionaron estáticamente los parches; no ejecutaron las pruebas ni el corpus. Las 50 pruebas anteriores son evidencia funcional separada. No se alteró código, índice Git, configuración de recursos, corpus ni producción; fullrun y verificación final siguen pendientes.

### T2 — selección de ejecución privada (2026-10-31)

Sergio autorizó continuar tras RDD. Root selecciona el renderer incremental f837 y las autoridades exactas ya fijadas en el ejecutor revisado: motor c03, snapshot2742 y ledger fce29. Config real `odd/tasks/cierre-atlas-resources.json`, SHA256 `94feae0c103bea504de15911565464fbbda7248771f308d715d276bc833a48b6`: software RSS4GiB/50ms/3600, sin aumento ni garantía kernel. Una ejecución privada completa sin profiler, con intercepción antes de primera escritura publicada; clone retenido para inspección, fuentes/corpus/publicación original bajo verificación antes y después. No implica fit previo, publicación ni certificado final.

### T2 — prueba privada completa verificada

Ejecución `scripts/preflight/runs/full-20261031T131650Z-a264a01a990745d09b270afd59246289/`: exit0, PASS_preflight_no_publication, wait4exact1, GROUP_GONE; peak4104749056/4294967296 bytes, 301.343084s incluyendo preparación. Terminal SHA05f1bf9b50d97f65a321f05735efa4d3b039a427f85e8f3937486fc627033407 enlaza reporte SHA b06b30bf014cf42923bfc38166c15cbdf6f5c999bb8d1f5600c321e954c12b4c. 24842 archivos/1853365657 bytes UTF8 planificados, primera escritura interceptada; original_inputs_unchanged y clone_tree_unchanged true. Invariantes136/363/401/18/63/38,370 enlaces,9 exclusiones/2 null,29750 turnos y10 avisos aprobados. 1139 entradas copiadas/13 fuentes externas. No publicación, no ajuste probado para sesión de publicación ni certificado final.

Siguiente unidad T2/T3: adaptar el publicador transaccional existente y el verificador a la ruta actual y renderer f837, conservando backup/journal/rollback y controles mecánicos. Eliminar únicamente su dependencia de informes manuales de aprobación del ejecutor; revisión nativa externa y expectativas de código/config exactas. Código rastreable en scripts/publication, originales históricos intactos. Tests proporcionales pequeños antes de revisión nativa; ninguna activación ni publicación por el código en preparación.

### T2/T3 — candidato de publicación local actualizado

Adaptación rastreable en scripts/publication: reutiliza guarded_io histórico byte-exacto (backup/journal/rollback), con worker transaccional original y renderer f837; guarda de procesos reutiliza preflight_guard revisado (bootstrap capturado, intérprete aislado, safe env, grupo propio y wait4exact1). Selección exige expectativas exactas de cinco módulos y recursos separados publicación/verificación4GiB/50ms/3600; se retiró el informe manual de aprobación de runner. Verificador cambia únicamente sus dos constantes de raíz/renderer; funciones/clases AST y helpers7f48/d55 idénticos, sin mapas ni boolean ficticios. Su código actual be7d92c0 requiere revisión nativa del nuevo candidato. Bundle inactivo preparado/validado:8payloads y1167 identidades; no backup de outputs, activación ni publicación.

Pruebas:3 RED de raíz/renderer/intake antes del cambio;4 GREEN después. La primera suite heredada falló por fixtures macOS/var alias y lanzamiento sin flags aislados; corregida la invocación de pruebas (TMPDIR=/private/tmp, -I -S -B), guardas intactas.80 pruebas pequeñas PASS en0.749s. Se añaden tres controles de expectativas de recursos/verificador y lifecycle real del proceso para la comprobación final. Ninguna prueba stubea facetas522 ni inventa aprobación del corpus. Artefactos de ejecución y bundle se ignoran en Git; no se modifica .DS_Store.

Comprobación final del candidato de publicación:83 pruebas PASS en0.810s con intérprete aislado; nuevo proceso tiny confirmó wait4exact1/GROUP_GONE y terminal duradero, configuraciones y verificador alterados rechazados. Bundle inactivo validado contra los ocho payloads exactos y sus baselines. Pendiente RDD nativo de este nuevo código; no ejecutar prepare/publish/verify antes de esa frontera.

### Publicación del repositorio — 23 de diciembre de 2026

Sergio autorizó hacer público solo este repositorio de herramientas, tras quitar las rutas locales de la documentación. Las fichas del atlas, la carpeta `editorial/` y las fuentes siguen fuera de GitHub, como hasta ahora. Esto no autoriza a ejecutar prepare/publish/verify, publicar el atlas ni reanudar la extracción.

### Correcciones de ebooks (Domando el Viejo Mundo) — 23 de diciembre de 2026

Con la aprobación de Sergio («Sí, aplicar correcciones», ítem 407) se verificó el mecanismo vigente (puntero `active-render.json` → `accepted-core-v1/acceptance.json` con SHA `9cffbb55…` coincidente, hashes de código revisado intactos) y se preparó la propuesta en `editorial/reconciliation/ebooks-corrections-proposal/propuestas.json`: nueve puntos de la lista cerrada por Clio mapeados a operaciones reales (`name_label` solo donde cambia una etiqueta canónica; el resto son equivalencias/anotaciones sin operación en `_project`, identificados como tales), con citas cortas verificadas en la extracción local de los ebooks. **No se activó nada**: el validador exige artefacto de revisión independiente fijado por hash dentro de un snapshot nuevo y actualización del puntero por el padre, y esos artefactos no existen para estas correcciones; fabricarlos violaría la prohibición expresa. Tampoco se regeneró el atlas por la vía explícita del renderer, porque equivaldría a publicar decisiones sin aceptación independiente. Bloqueo reportado a Metis (ítem 407) con la ruta de activación detallada en la propuesta. Sin cambios en `atlas/`, ledger activo, snapshot ni scripts; esta nota queda sin commitear para revisión de Metis.
