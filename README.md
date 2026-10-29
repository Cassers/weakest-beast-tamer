# Weakest Beast Tamer — atlas narrativo

## Encargo de Sergio — 2026-10-27

Crear fichas de personajes, lugares y bestiario a partir de las transcripciones locales de las partes 01–11. Registrar diálogos, descripciones, acciones, interacciones, parentescos y otros vínculos; escenas e importancia de cada lugar. Prioridad explícita: **descripciones físicas para ilustrarlos después** y **motivaciones**, incluidos objetivos, temores, conflictos y cambios.

Las fichas se redactan en español; las citas conservan el inglés de la transcripción. Cada dato debe remitir a parte, segmento y tiempo. No completar rasgos físicos desconocidos con decisiones de diseño. No confundir opiniones, sospechas, mentiras o interpretaciones con hechos establecidos.

## Fuentes y alcance

- Partes 01–10: `/Users/sergio/Downloads/Weakest Beast Tamer - Parts 01-10/Part XX/Weakest Beast Tamer - Part XX - Whisper.json`.
- Parte 11: `/Users/sergio/Downloads/Weakest Beast Tamer - Part 11 - Whisper/Weakest Beast Tamer - Part 11 - Whisper.json`.
- Sergio autorizó añadir los textos pegados como **partes 12 y 13 provisionales**: `The fairy's end` (`7d2f8ac9-c8c0-4acb-bb3e-b1950e466da7/Texto pegado.txt`) y `The ice manifestation` (`caae3740-f4f0-4eb4-8c4b-4eccc1043a4e/Texto pegado.txt`) bajo `/Users/sergio/.codex/attachments/`. Son transcripciones de YouTube de **menor calidad**, con numeración/orden suministrado como probable. No equiparar su fiabilidad a los JSON Whisper ni resolver sus contradicciones silenciosamente.
- Son transcripciones ASR en inglés: los nombres, puntuación y atribuciones pueden contener errores. No se consulta canon externo para rellenar lagunas ni se suben fuentes a otros servicios.
- La parte 11 ya se había terminado; las partes 01–10 finalizaron verificadas, 612 bloques, el 2026-10-27. El seguimiento de transcripción se eliminó al completarlas.

## Contrato de extracción

1. Conservar SHA de las fuentes y asignar identificadores estables `P01-S000001` a los segmentos originales. No editar sus textos.
2. Separar personajes, individuos animales/monstruosos, especies, evoluciones/formas y lugares. Las criaturas con identidad propia pueden tener ficha de personaje y enlace a su especie.
3. Mantener menciones y variantes separadas de las decisiones de identidad; un parecido de nombres no demuestra que sean el mismo individuo. «Lagos» es el nombre comunicado por Sergio para la profesora de combate de Ren en la traducción española; documentar equivalencia con evidencia/contexto y procedencia de la corrección.
4. Cada afirmación y diálogo debe conservar evidencia exacta, tiempos y grado de certeza. Un segmento Whisper no equivale necesariamente a un turno de diálogo; narración, pensamiento y habla se distinguen.
5. No atribuir diálogos ambiguos a un personaje por proximidad del nombre: registrar candidatos o atribución pendiente. Conservar todos los pasajes originales aunque no haya atribución resuelta.
6. Descripciones físicas: registrar rostro, cabello, ojos, piel, edad aparente/explícita, complexión, altura/tamaño, atuendo, accesorios, marcas, anatomía y cambios de forma, con estado temporal y evidencia. Marcar lo no especificado.
7. Motivaciones: distinguir meta expresada, pensamiento explícito, objetivo observado, deducción editorial y opinión de terceros. Conservar evolución y contradicciones.
8. Lugares: descripción visual, geografía/arquitectura, materiales, luz, escala, función, contención y rutas si están descritas; escenas, participantes e importancia explícita o inferida.
9. Bestiario: anatomía, colores, tamaño, comportamiento, hábitat, rango, habilidades, evolución, limitaciones, vínculos con domadores y variantes individuales.
10. Medir por separado la cobertura textual, la extracción semántica y la revisión de atribución. «Todos los segmentos indexados» no significa «todas las fichas verificadas».

## Ampliaciones expresas del encargo

- **Conducta y formación de los nobles:** postura, gestos, etiqueta, modales, registro de habla, hábitos de clase, disciplina, crianza, educación y entrenamientos formales/informales. Conservar diferencias individuales. Sergio señala que en el arco del quinto año adquiere importancia una formación que parece venir de antes: usarlo como pista de revisión, no como sustituto de evidencia.
- **Cronología como eje del atlas:** línea de tiempo maestra y vistas por personaje, lugar, criatura/especie, relación, motivación y entrenamiento. Registrar saltos temporales, edades, años académicos, estaciones y duraciones cuando sean explícitas.
- Separar posición de revelación (parte/tiempo/segmento) de fecha/intervalo dentro de la historia, orden relativo y confianza. «Meses después» sigue siendo una referencia relativa; no convertirlo en una fecha inventada. Una práctica revelada en quinto año puede tener inicio anterior desconocido.
- Los eventos tienen participantes, lugares y evidencias; sus identificadores se reutilizan en fichas para evitar cronologías contradictorias. Registrar flashbacks, recuerdos, relatos indirectos y duración indeterminada.
- **Transformación de lugares:** registrar estados visuales/sociales/políticos y transiciones por etapa. La pista de Sergio sobre fachadas de casas en el reino rival se buscará en las fuentes; no se convierte en hecho sin localizarla. Ilustraciones futuras deben elegir el estado/época correspondiente, con causas y promotores solo si hay evidencia.

## Estado

Corpus de 13 fuentes preparado: **103 270 segmentos, 1 188 307 palabras y 522 ventanas**. Partes 01–11 intactas, suplementos 12/13 con todos sus bytes y 9747 líneas conservados/clasificados, cero líneas desconocidas; sus finales de segmento se derivan del inicio siguiente y el último final es desconocido. No se inventa precisión de voz.

Pilotos completos en P01-W0001…4 y P11-W0001…4: 1600 segmentos, 648 afirmaciones, 236 registros de habla/pensamiento y 113 eventos, antes de reconciliación global. Piloto adicional P10-W0026 completado e integrado para el ejemplo de fachadas, territorio arácnido y cambios previstos de seda; 98 afirmaciones, 45 registros de habla/pensamiento y 20 eventos. La revisión independiente halló y corrigió generalizaciones individuo→especie, metáforas físicas, pérdida de variantes/relaciones entrantes y evidencias de hablantes. Reauditoría enfocada PASS: hashes y 918 spans de fuente/atribución comprobados independientemente en P01-W0001 y P11-W0001.

Las fichas provisionales y la cronología se regeneran con `python3 -B scripts/render_atlas.py`; el índice está en `atlas/Indice.md`. **La extracción de las 522 ventanas y 103 270 segmentos ya está completa y comprobada** en `editorial/extraccion-completa-522.json`. Las fichas siguen en reconciliación e integración editorial, con auditoría independiente final pendiente. `atlas/Progreso.json` mide la publicación compilada; no equivale a certificación semántica ni al cierre del atlas. La suite de producción más reciente acumula 182 pruebas de invariantes/regresión aprobadas. Los candidatos temporales de `atlas/candidatos-temporales.jsonl` son solo recuperación de pasajes, nunca lectura semántica contabilizada.

La proyección editorial parcial está activa desde el 27 de octubre: el renderer conserva las decisiones explícitas de `editorial/reconciliation/active-render.json`, cuyo ledger está fijado por hash. La primera publicación incluye 99 decisiones y 10 correcciones de referencias, con las identificaciones equivocadas narradas y 26 decisiones pendientes visibles. No incorpora propuestas nuevas por su estado `supported` ni modifica las fuentes. La integración pasó 100 pruebas y revisión independiente de sus límites; `editorial/reconciliation/first-canonical-render-validation.json` vincula la primera salida de 496 ventanas con sus entradas y comprueba que no se perdió ningún registro ni campo original. Esto no sustituye la reconciliación completa, la auditoría narrativa ni la verificación final. La actualización core añade una selección parental explícita hasta **509 decisiones y 10 correcciones**, con 28 decisiones pendientes. Pasó revisión semántica independiente y 164 pruebas de código; `editorial/reconciliation/accepted-core-v1/publication-validation.json` comprueba la publicación de 506 ventanas / 100 122 segmentos contra sus 535 entradas fijadas, con todos los campos originales e IDs conservados salvo los vínculos tipados aprobados. La publicación actual de **522 ventanas / 103 270 segmentos**, con navegación por tipos activa, está comprobada en `editorial/reconciliation/accepted-core-v1/publication-validation-522-presentation.json`: 551 hashes intactos, 29 750 turnos particionados una vez y 10 avisos de reconocimiento conservados. Las revisiones de lugares/bestiario, el contexto de límites y dudas y la reconciliación restante siguen en integración; esto tampoco equivale a las fichas finales. Los números de publicaciones anteriores conservados arriba documentan su historial.

## Método investigado

El investigador revisó BookNLP, TEI y W3C PROV. Se adopta un registro de evidencias y decisiones reversibles; ventanas de lectura con contexto solapado y propiedad única de segmentos. No se instala BookNLP: su extracción y correferencia no garantizan corrección en nombres ficticios/ASR y sus resúmenes pueden omitir personajes de una sola mención.

- https://github.com/booknlp/booknlp
- https://tei-c.org/release/doc/tei-p5-doc/en/html/ref-u.html
- https://tei-c.org/release/doc/tei-p5-doc/en/html/ref-relation.html
- https://tei-c.org/release/doc/tei-p5-doc/en/html/ref-place.html
- https://www.w3.org/TR/prov-overview/

Gap analysis: procedencia y persistencia parcialmente cubiertas por skills de investigación/transcripción; faltan identidad narrativa, atribución de diálogos, estados temporales y contrato de cobertura. Creada y validada la skill `ME/SKILLS/CUSTOM/narrative-canon-atlas/SKILL.md` con contrato local, empleando los agentes existentes.

Los artefactos generados se guardarán en `atlas/` (ignorado por Git); el código de construcción y las decisiones editoriales quedan junto a este documento. No borrar fuentes ni checkpoints de Whisper.


## Ejecución semántica activa

Distribución sin solapamientos en `editorial/plan-extraccion.json`: agente inicial P01–04; agente medio P05–08 y piloto P10-W0026; agente tardío P09–13 excepto ese piloto. Cada agente persiste progreso propio bajo `atlas/worker-progress/` tras cada ventana validada. La compilación global sigue a cargo de la orquestadora. Sergio autorizó un seguimiento nuevo: `vigilar-atlas-weakest-beast-tamer`, ACTIVE cada 15 minutos, avisos solo por parada, intervención o final verificado. Runbook: `editorial/seguimiento.md`.
