# Enrutamiento de consultas entre fragmentos regionales

## 1. Objetivo

Implementar consultas distribuidas entre los nodos PostgreSQL de Aguascalientes (AGS), Jalisco (JAL) y Zacatecas (ZAC).

La fragmentación horizontal se realiza por `id_univ` y `universidad.region`, conforme a la decisión D-001 de `DECISIONES.md`.

## 2. Configuración de los nodos

| Región | Variable de host | Variable de puerto | Puerto local |
|---|---|---|---:|
| AGS | `PG_AGS_HOST` | `PG_AGS_PORT` | 5432 |
| JAL | `PG_JALISCO_HOST` | `PG_JALISCO_PORT` | 5433 |
| ZAC | `PG_ZACATECAS_HOST` | `PG_ZACATECAS_PORT` | 5434 |

En el perfil local, los tres hosts utilizan `127.0.0.1`. En el despliegue distribuido deben configurarse con las direcciones VPN de los equipos que alojan cada nodo.

Las variables están documentadas en `.env.example`. Los secretos y las direcciones reales deben configurarse en el entorno de ejecución y no publicarse en el repositorio.

## 3. Decisión de enrutamiento

Se distinguen dos tipos de consultas:

- **Consultas operativas locales:** conservan `connect_db()` y `settings.database_url`. El nodo local se determina mediante `APP_REGION_NODO`. Las rutas operativas existentes no se sustituyen por consultas globales.
- **Consultas globales:** utilizan `core/regional_queries.py`, que establece conexiones con los nodos AGS, JAL y ZAC mediante sus respectivos hosts y puertos.

La consulta global se ejecuta secuencialmente. En cada nodo consulta las vistas:

- `v_jugador_seudonimo`: proporciona información deportiva seudonimizada.
- `v_directorio_fragmentos`: identifica la región y el nodo esperado para cada universidad.

Antes de combinar los resultados, se valida que la región y el nombre del nodo correspondan al fragmento consultado. También se detectan duplicados mediante la combinación de `id_univ`, `id_seleccion` y `seudonimo`.

## 4. Endpoint de consulta global

La API expone el siguiente endpoint:

`GET /regional/jugadores/resumen`

Requiere autenticación mediante JWT Bearer. Consulta los tres nodos y devuelve únicamente cantidades agregadas por región, sin exponer registros individuales de jugadores.

Ejemplo de respuesta exitosa:

```json
{
  "completa": true,
  "nodos_consultados": ["AGS", "JAL", "ZAC"],
  "total_jugadores": 3,
  "jugadores_por_region": {
    "AGS": 1,
    "JAL": 1,
    "ZAC": 1
  }
}
```

## 5. Manejo de fallos e inconsistencias

Si uno o más nodos regionales no responden, la API registra las regiones afectadas y devuelve HTTP 503 (Service Unavailable). Aunque continúa consultando los demás nodos, no presenta resultados parciales como si fueran una consulta global completa.

Si se detectan registros duplicados o asignaciones de región y nodo incorrectas, la consulta también se rechaza con HTTP 503.

Si la solicitud no incluye un JWT válido, el endpoint responde con HTTP 401 (Unauthorized).

## 6. Pruebas automatizadas

Las pruebas se encuentran en:

- `tests/test_regional_queries.py`
- `tests/test_regional_routes.py`

Para ejecutar las pruebas específicas desde `apps/api`:

```bash
python -m pytest -v tests/test_regional_queries.py tests/test_regional_routes.py

```

Para ejecutar toda la suite:

```bash
python -m pytest -v
```

Las pruebas verifican la combinación de resultados de las tres regiones, la detección de duplicados, las asignaciones incorrectas, los nodos no disponibles y las respuestas HTTP del endpoint.

La suite completa ejecutada durante el desarrollo obtuvo 75 pruebas aprobadas y 2 advertencias de deprecación.

## 7. Validación de integración pendiente

Las pruebas automatizadas actuales utilizan respuestas simuladas. Por lo tanto, no demuestran todavía la conectividad real entre los nodos PostgreSQL.

Cuando los tres nodos y la VPN estén disponibles, se deberá verificar:

1. Que cada nodo regional sea accesible desde la API.
2. Que cada nodo devuelva registros identificables con su región.
3. Que la consulta global combine los resultados sin omisiones ni duplicados.
4. Que las consultas operativas locales continúen utilizando el nodo definido por `APP_REGION_NODO`.
5. Que, al desconectar un nodo, el endpoint responda HTTP 503 e identifique la región no disponible.

Esta validación deberá realizarse antes de considerar completa la integración distribuida.
