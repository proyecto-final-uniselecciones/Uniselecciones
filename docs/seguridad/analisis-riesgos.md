# Análisis de riesgos de seguridad – UniSelecciones

**Proyecto:** UniSelecciones
**Equipo:** 12
**Institución:** Universidad Autónoma de Aguascalientes
**Fecha:** 3 de diciembre de 2026
**Alcance:** Protección de datos médicos, particiones de red y uso de inteligencia artificial.

## 1. Objetivo

Identificar y documentar los principales riesgos de seguridad relacionados con el tratamiento de información médica de los jugadores, la comunicación entre nodos regionales y el uso de herramientas de inteligencia artificial durante el desarrollo de UniSelecciones.

El análisis identifica los controles existentes, las evidencias disponibles y las medidas que requieren revisión o validación adicional por parte del equipo.

## 2. Alcance

Se consideran tres áreas:

- **Datos médicos:** confidencialidad, autorización de acceso, almacenamiento y modificación de información sobre lesiones.
- **Particiones de red:** disponibilidad, consistencia e integridad de los datos cuando existe una interrupción de comunicación entre nodos.
- **Uso de inteligencia artificial:** privacidad de la información compartida con herramientas externas, confiabilidad de los resultados y responsabilidad sobre el código generado o asistido.

## 3. Identificación de activos

| Activo | Información o función | Propiedad de seguridad prioritaria |
|---|---|---|
| Registros de lesiones | Tipo de lesión, fecha, días de baja y observaciones | Confidencialidad e integridad |
| Datos de jugadores | Identidad, selección y disponibilidad deportiva | Confidencialidad e integridad |
| Credenciales y claves | Acceso a la API y funciones criptográficas | Confidencialidad |
| Base de datos regional | Información distribuida entre AGS, JAL y ZAC | Disponibilidad e integridad |
| Comunicación entre nodos | Sincronización y acceso remoto | Disponibilidad e integridad |
| Código fuente y configuración | API, procedimientos SQL y controles de seguridad | Integridad |
| Información compartida con IA | Código, documentación y datos utilizados como contexto | Confidencialidad |

## 4. Análisis de riesgos

### 4.1 Datos médicos

**Riesgo DM-01: Exposición de información médica.**

- **Amenaza:** acceso no autorizado a registros de lesiones.
- **Impacto potencial:** divulgación de información privada de los jugadores.
- **Controles existentes:** los campos `tipo` y `observacion_cif` se almacenan cifrados mediante `fn_cifrar()`. La API utiliza `fn_descifrar()` para recuperar el tipo de lesión en la respuesta autorizada.
- **Evidencia:** tabla `lesion` en `db/01_esquema.sql` y endpoints de lesiones en `apps/api/src/uniselecciones_api/api/routes/coach.py`.
- **Riesgo residual:** deben verificarse los permisos efectivos de base de datos, la protección de las claves y las respuestas de la API para evitar exposición de información sensible.
- **Medida recomendada:** mantener las claves fuera del código fuente, limitar los permisos de acceso y verificar que las respuestas solo incluyan los datos necesarios.
- **Estado:** controles de cifrado identificados; revisión integral pendiente.

**Riesgo DM-02: Acceso o modificación de lesiones por un entrenador no autorizado.**

- **Amenaza:** que un entrenador consulte o modifique registros pertenecientes a otra selección.
- **Impacto potencial:** alteración o divulgación de información médica.
- **Controles existentes:** los endpoints requieren autenticación y rol de entrenador. El registro filtra jugadores activos y selecciones activas pertenecientes al entrenador autenticado. La recuperación relaciona la lesión con el entrenador propietario de la selección.
- **Evidencia:** `create_injury()` y `recover_injury()` en `coach.py`; pruebas en `apps/api/tests/test_injury_routes.py`.
- **Riesgo residual:** las pruebas existentes utilizan una base de datos simulada; no equivalen a una prueba integral de autorización contra PostgreSQL.
- **Medida recomendada:** mantener pruebas negativas de autorización y realizar pruebas de integración con datos sintéticos.
- **Estado:** pruebas automatizadas existentes; integración real pendiente de validar.

**Riesgo DM-03: Registro de lesiones sin aplicar la política CP prevista.**

- **Amenaza:** que una escritura de información médica no aplique la comprobación de disponibilidad de réplica síncrona prevista por el diseño.
- **Impacto potencial:** que una operación sensible se confirme sin cumplir la política de consistencia esperada.
- **Controles existentes:** existe el procedimiento `sp_registrar_lesion`, que consulta `app.enforce_cp`, comprueba `fn_replica_sincrona_disponible()` y configura `synchronous_commit` como `remote_apply`.
- **Evidencia:** procedimiento `sp_registrar_lesion` en `db/02_logica.sql`.
- **Brecha identificada:** el endpoint `create_injury()` ejecuta un `INSERT` directo y no invoca dicho procedimiento. Aunque `connect_db()` configura `app.enforce_cp`, esa configuración por sí sola no ejecuta la lógica CP del procedimiento.
- **Medida recomendada:** revisar con el equipo responsable de base de datos si el endpoint debe invocar el procedimiento o aplicar explícitamente una política equivalente.
- **Estado:** brecha identificada; corrección pendiente de decisión del equipo.

### 4.2 Particiones de red y nodos regionales

**Riesgo RED-01: Pérdida de comunicación entre nodos regionales.**

- **Amenaza:** interrupción de la VPN o pérdida de conectividad entre Aguascalientes, Jalisco y Zacatecas.
- **Impacto potencial:** indisponibilidad de operaciones que requieren consistencia entre nodos.
- **Controles documentados:** la decisión D-002 establece un tratamiento CP para operaciones sensibles, como lesiones y datos personales, y un tratamiento AP para operaciones como calendario, estadísticas, rutinas y check-in.
- **Evidencia:** `docs/DECISIONES.md`, decisión D-002.
- **Riesgo residual:** la documentación arquitectónica no demuestra por sí sola el comportamiento de todos los servicios durante una partición real.
- **Medida recomendada:** ejecutar pruebas controladas de desconexión y recuperación, verificando qué operaciones se rechazan y cuáles pueden continuar.
- **Estado:** estrategia documentada; validación integral pendiente.

**Riesgo RED-02: Pérdida del nodo principal regional.**

- **Amenaza:** caída del servidor principal de una región.
- **Impacto potencial:** interrupción temporal del servicio y posible pérdida de disponibilidad.
- **Controles documentados:** la decisión D-003 contempla una réplica física síncrona dentro de cada región, promoción manual del nodo de respaldo y aislamiento del servidor anterior para evitar split-brain.
- **Evidencia:** `docs/DECISIONES.md`, decisión D-003; registro de pruebas de réplica en `docs/BITACORA_IA.md`.
- **Riesgo residual:** la bitácora registra pruebas de sincronización y recuperación en Jalisco y Zacatecas, pero señala que la validación de Aguascalientes quedó pendiente por falta de certificados TLS locales.
- **Medida recomendada:** completar la prueba de recuperación de Aguascalientes y documentar los resultados de cada región.
- **Estado:** procedimiento documentado y pruebas parciales registradas.

**Riesgo RED-03: Exposición de información durante la comunicación remota.**

- **Amenaza:** interceptación o alteración de comunicaciones entre los nodos.
- **Impacto potencial:** exposición de credenciales o información transmitida.
- **Controles documentados:** la arquitectura contempla conexión remota mediante VPN y se registra trabajo de configuración TLS en la bitácora.
- **Evidencia:** `docs/DECISIONES.md`, decisión D-003; entrada TLS del 27 de noviembre en `docs/BITACORA_IA.md`.
- **Riesgo residual:** la validación TLS registrada corresponde a Aguascalientes; no debe asumirse que los tres nodos están verificados.
- **Medida recomendada:** verificar certificados, validación de identidad del servidor y configuración TLS en cada región.
- **Estado:** configuración y validación parcial documentadas.

### 4.3 Uso de inteligencia artificial

**Riesgo IA-01: Exposición de datos sensibles a herramientas externas.**

- **Amenaza:** compartir información personal, médica, credenciales, claves o certificados con una herramienta de IA.
- **Impacto potencial:** divulgación de información confidencial del proyecto o de sus usuarios.
- **Controles existentes:** la Carta de Acuerdo de Uso de IA prohíbe compartir datos personales reales, contraseñas, claves y certificados. Establece el uso de información sintética o anonimizada.
- **Evidencia:** `docs/propuesta/Carta_Acuerdo_Uso_IA_UniSelecciones.docx`.
- **Riesgo residual:** el cumplimiento depende de las prácticas de cada integrante.
- **Medida recomendada:** revisar los datos antes de compartirlos con herramientas externas y evitar incluir secretos en consultas.
- **Estado:** política documentada; cumplimiento continuo por verificar.

**Riesgo IA-02: Incorporación de código o recomendaciones incorrectas.**

- **Amenaza:** utilizar código generado por IA que contenga errores, vulnerabilidades o decisiones técnicas inadecuadas.
- **Impacto potencial:** fallas de seguridad, errores funcionales o exposición de información.
- **Controles existentes:** el acuerdo exige revisión humana, pruebas, comprensión del código y revisión por otro integrante mediante Pull Request.
- **Evidencia:** Carta de Acuerdo de Uso de IA y registros de `docs/BITACORA_IA.md`.
- **Riesgo residual:** las pruebas automatizadas no garantizan por sí solas la ausencia de vulnerabilidades.
- **Medida recomendada:** mantener revisión de código, pruebas automatizadas y análisis estático antes de integrar cambios.
- **Estado:** controles establecidos y actividades registradas en la bitácora.

**Riesgo IA-03: Dependencia de la IA para decisiones técnicas.**

- **Amenaza:** aceptar recomendaciones de IA sin análisis independiente del equipo.
- **Impacto potencial:** decisiones incorrectas sobre arquitectura, seguridad, consistencia o tratamiento de datos.
- **Controles existentes:** el acuerdo prohíbe delegar a la IA las decisiones de diseño y exige que los integrantes comprendan y puedan explicar el trabajo realizado.
- **Evidencia:** Carta de Acuerdo de Uso de IA.
- **Riesgo residual:** requiere supervisión y cumplimiento por parte de todos los integrantes.
- **Medida recomendada:** documentar las decisiones técnicas, su justificación y la revisión humana correspondiente.
- **Estado:** política documentada.

## 5. Matriz resumida de riesgos

| ID | Riesgo | Impacto potencial | Estado |
|---|---|---|---|
| DM-01 | Exposición de información médica | Alto | Cifrado identificado; revisión pendiente |
| DM-02 | Acceso no autorizado a lesiones | Alto | Pruebas automatizadas; integración pendiente |
| DM-03 | Escritura sin política CP prevista | Alto | Brecha identificada |
| RED-01 | Partición de red | Alto | Arquitectura documentada; pruebas pendientes |
| RED-02 | Caída de nodo principal | Alto | Recuperación documentada; pruebas parciales |
| RED-03 | Exposición en comunicación remota | Alto | Validación TLS parcial |
| IA-01 | Exposición de datos a herramientas de IA | Alto | Política documentada |
| IA-02 | Código o recomendaciones incorrectas | Medio/Alto | Revisión y pruebas establecidas |
| IA-03 | Dependencia de decisiones de IA | Medio | Política documentada |

*La valoración de impacto es preliminar y debe ser revisada por el equipo. No representa una evaluación cuantitativa de probabilidad ni un cálculo formal de riesgo residual.*

## 6. Evidencias consultadas

- `db/01_esquema.sql`: estructura y almacenamiento de la tabla `lesion`.
- `db/02_logica.sql`: funciones de validación y procedimiento `sp_registrar_lesion`.
- `db/03_roles.sql`: roles y privilegios de acceso a la base de datos.
- `apps/api/src/uniselecciones_api/api/routes/coach.py`: endpoints de registro y recuperación de lesiones.
- `apps/api/src/uniselecciones_api/core/database.py`: configuración de variables de sesión por transacción.
- `apps/api/src/uniselecciones_api/core/config.py`: configuración de `APP_ENFORCE_CP`.
- `apps/api/tests/test_injury_routes.py`: pruebas automatizadas de autorización.
- `docs/DECISIONES.md`: decisiones de fragmentación, consistencia y nodos regionales.
- `docs/BITACORA_IA.md`: registro de actividades y validaciones asistidas por IA.
- `docs/propuesta/Carta_Acuerdo_Uso_IA_UniSelecciones.docx`: reglas del equipo para el uso de IA.

## 7. Validaciones pendientes del equipo

- [ ] Revisar la brecha entre `create_injury()` y `sp_registrar_lesion`.
- [ ] Validar autorización y cifrado mediante pruebas de integración con PostgreSQL.
- [ ] Completar pruebas de partición de red y recuperación en los tres nodos.
- [ ] Validar TLS en todas las regiones.
- [ ] Confirmar el cumplimiento de las reglas de uso de IA por los integrantes.
- [ ] Revisar y aprobar la valoración de impacto de cada riesgo.

## 8. Conclusiones del equipo

**Esta sección debe ser redactada y aprobada por los integrantes del equipo**, conforme a la Carta de Acuerdo de Uso de IA. La conclusión deberá valorar los riesgos identificados, la eficacia de los controles implementados y las medidas que el equipo considera prioritarias.
