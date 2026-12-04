# IDS de UniSelecciones con Fail2Ban

## 1. Objetivo

Implementar la detección de intentos de autenticación fallidos mediante
FastAPI, registros de seguridad y Fail2Ban.

Esta solución complementa la protección SSH existente con una jail
independiente para la API.

## 2. Arquitectura

El flujo de detección funciona de la siguiente manera:

1. El cliente solicita autenticación en POST /auth/login.
2. La API valida las credenciales.
3. Si las credenciales son incorrectas o la cuenta está desactivada,
   se genera un evento de seguridad.
4. El evento se almacena en un archivo local.
5. Fail2Ban supervisa ese archivo.
6. Al alcanzar el umbral configurado, puede bloquear la IP mediante
   nftables en el puerto TCP 8000.

## 3. Registro de eventos

Módulo:
apps/api/src/uniselecciones_api/core/security_events.py

Archivo:
/var/log/uniselecciones/auth.log

Variable configurada en .env:
AUTH_SECURITY_LOG=/var/log/uniselecciones/auth.log

El registro utiliza RotatingFileHandler:
- Tamaño máximo: 1 MiB.
- Archivos de respaldo: 5.
- Permisos del archivo: 640.
- Permisos del directorio: 750.

No se almacenan contraseñas, hashes, correos ni tokens JWT.

## 4. Filtro de Fail2Ban

Archivo:
deploy/fail2ban/filter.d/uniselecciones-auth.conf

El filtro reconoce exclusivamente los eventos con motivo:
reason=invalid_credentials

Los eventos de cuentas desactivadas se registran, pero no incrementan
el contador de intentos que provoca el bloqueo.

## 5. Política de bloqueo

La jail uniselecciones-auth aplica la siguiente política:

- Cinco intentos fallidos.
- Ventana de detección de diez minutos.
- Bloqueo temporal de diez minutos.
- Protección del puerto TCP 8000 mediante nftables.
- Exclusión de las direcciones locales 127.0.0.1/8 y ::1.

La protección SSH permanece independiente.

## 6. Instalación y limitaciones

Los archivos de deploy/fail2ban contienen el filtro y la configuración
necesarios para instalar la jail en Linux Mint.

Después de instalarlos en /etc/fail2ban, se debe validar la configuración
con fail2ban-client -t y cargarla mediante fail2ban-client reload.

La prueba realizada demuestra el registro de eventos y el reconocimiento
del filtro. No se ha validado un bloqueo efectivo desde una IP remota.

La API escucha actualmente en 127.0.0.1:8000. Para producción se requiere
una interfaz de red o proxy confiable, HTTPS y una identificación correcta
de la IP de origen. No se debe confiar indiscriminadamente en
X-Forwarded-For.

## 7. Resultados de las pruebas

### Pruebas automatizadas
- 64 pruebas aprobadas.
- Cobertura global: 62%.
- auth.py: 100%.
- security.py: 100%.
- security_events.py: 94%.

### Auditorías
- Bandit: 0 hallazgos en el código analizado.
- pip-audit: ninguna vulnerabilidad conocida en las dependencias auditadas.
- Ruff: sin errores de lint ni formato.

### Validación del filtro
Se analizaron seis registros sintéticos:
- Cinco intentos de credenciales incorrectas reconocidos.
- Un evento de cuenta desactivada ignorado.
- Ningún error de expresión regular.

### Prueba real
Se envió una solicitud de login con un correo sintético inexistente:
- Respuesta HTTP 401.
- Evento AUTH_FAILURE generado.
- IP registrada: 127.0.0.1.
- El filtro reconoció el evento del archivo real.

Fail2Ban mantiene activas las jails sshd y uniselecciones-auth.

No hubo direcciones IP bloqueadas durante las pruebas.
