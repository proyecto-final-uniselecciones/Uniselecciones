# UniSelecciones Flutter

Aplicación base de UniSelecciones para Android, Windows y web. La pantalla de
acceso consulta el estado de PostgreSQL a través de FastAPI y envía las
credenciales a `POST /auth/login`. Cuando el servicio autentica la cuenta, la
app muestra el nombre y rol recibidos y conserva el JWT en memoria. También
permite crear una cuenta como jugador, entrenador o institución, elegir
estado y universidad, y continuar al panel correspondiente. Cualquiera de los
tres roles queda activo al completar el registro.

Desde el panel, los tres roles pueden abrir el calendario y consultar el
detalle de cada partido con su resultado y las estadísticas disponibles. Las
pantallas muestran estados de carga, ausencia de datos y errores de conexión,
con opción para volver a intentar la consulta.

## Requisitos

- Flutter estable y Dart incluidos en Flutter.
- Para Android: Android SDK y un teléfono conectado o emulador disponible.
- Para Windows: Visual Studio Build Tools con el compilador de C++.
- Para web: Chrome o Edge.

## Ejecutar desde esta carpeta

    flutter pub get
    flutter devices
    flutter run -d chrome

Antes de iniciar Flutter, levanta PostgreSQL y FastAPI siguiendo
[`../api/README.md`](../api/README.md). La URL local predeterminada es
`http://127.0.0.1:8000`; puede cambiarse con:

    flutter run -d chrome --dart-define=API_BASE_URL=http://127.0.0.1:8000

Para ejecutar la aplicación nativa de Windows:

    flutter run -d windows

Para Android, conecta un teléfono con depuración USB y ejecuta flutter devices;
después pasa a flutter run -d <id-del-dispositivo>.

## Validar el check-in del jugador

Desde esta carpeta, ejecuta las pruebas del flujo con:

    flutter test

Para verificarlo manualmente, inicia PostgreSQL y FastAPI, inicia sesión con
una cuenta de jugador y elige **Registrar asistencia** en la tarjeta del
entrenamiento correspondiente. El servidor acepta el check-in desde 30 minutos
antes de iniciar la sesión hasta que termina. Al guardar, la tarjeta muestra
**Asistencia registrada**; si hay un error de API o conexión, muestra el
mensaje y permite reintentar.

Para comprobar qué jugador y entrenamiento quedaron asociados, consulta el
registro en PostgreSQL. Reemplaza los valores de ejemplo por los IDs de la
sesión y del jugador:

    SELECT id_entrenamiento, id_jugador, estado, hora_registro
    FROM uniselecciones.checkin
    WHERE id_entrenamiento = 123
      AND id_jugador = 77;

## Asistencia mediante QR (issue #46)

La entrenadora puede mostrar un QR desde cada entrenamiento próximo en
**Administración deportiva**. El jugador abre **Escanear QR de asistencia** y
acepta el permiso de cámara; la lectura identifica el entrenamiento y reutiliza
el endpoint autenticado de check-in. El API valida que el entrenamiento
corresponda a la selección del jugador, que esté dentro de la ventana permitida
y que no exista ya un registro duplicado.

El permiso solo se solicita al abrir el escáner. Si se rechaza, el dispositivo
no tiene cámara o el lector no puede iniciarse, la pantalla explica el problema
y permite volver al botón **Registrar asistencia** del entrenamiento. El QR no
contiene datos personales ni información del jugador. Esta función no usa
geolocalización.

Las pruebas automatizadas se ejecutan con `flutter test`. La verificación en un
teléfono Android requiere iniciar sesión en la misma selección con cuentas de
entrenadora y jugador, mostrar el QR de una sesión próxima y escanearlo; después
se puede confirmar el registro con la consulta SQL anterior. También se debe
probar rechazar el permiso de cámara y registrar asistencia manualmente.

## Pruebas y validación Android (issue #48)

Desde `apps/mobile`, ejecuta las pruebas de inicio de sesión, calendario,
check-in y componentes QR, y revisa el análisis estático:

    flutter pub get
    flutter test
    flutter analyze

Para validar en un teléfono Android conectado:

    flutter devices
    flutter build apk --debug
    flutter run -d <id-del-dispositivo> --dart-define=API_BASE_URL=http://127.0.0.1:8000

Con USB, si FastAPI se ejecuta en el mismo equipo, habilita el reenvío local
antes de abrir la app:

    adb reverse tcp:8000 tcp:8000

La prueba de integración de permiso denegado usa un workspace y respuestas de
API simulados; no registra asistencia ni modifica PostgreSQL. Para ejecutarla en
un dispositivo, primero deniega el permiso de cámara desde Android o prepara el
estado denegado con ADB, y luego ejecuta:

    adb shell pm revoke mx.edu.uaa.uniselecciones android.permission.CAMERA
    adb shell pm set-permission-flags mx.edu.uaa.uniselecciones android.permission.CAMERA user-fixed
    flutter test integration_test/camera_permission_test.dart -d <id-del-dispositivo>

Al terminar, restaura el permiso para el uso normal de la app:

    adb shell pm clear-permission-flags mx.edu.uaa.uniselecciones android.permission.CAMERA user-fixed
    adb shell pm grant mx.edu.uaa.uniselecciones android.permission.CAMERA

Cuando Android niega permanentemente el permiso, el escáner debe mostrar el
motivo y permitir volver al check-in manual. La app solo pide cámara para leer
el QR; no solicita geolocalización.

## Persistencia local y uso sin conexión (issue #47)

La app crea una base SQLite versionada (`user_version = 1`) dentro del directorio
privado de soporte de cada dispositivo. La caché se separa por ID de usuario e
incluye el panel deportivo y el detalle de partidos consultados. Solo conserva
campos necesarios para selecciones, jugadores, entrenamientos, calendarios,
rutinas y estadísticas. **No guarda lesiones, observaciones médicas, correo,
matrícula, teléfono, contacto de emergencia, tipo de sangre ni alergias.** Al
ver una copia offline, la interfaz advierte que los datos médicos requieren
conexión.

El JWT y el perfil mínimo de sesión se guardan en el almacén seguro de Android o
Windows; la contraseña no se guarda. Al abrir la app, una sesión vigente permite
mostrar la última copia del panel y del calendario aun si no hay red. La caché
no permite autenticar a otra cuenta ni se mezcla entre usuarios.

La única escritura que se encola offline es el check-in del jugador. Tiene una
clave única por usuario y entrenamiento y conserva su estado (`pending`,
`synced` o `blocked`) tras reiniciar la app. Se intenta sincronizar al recuperar
conectividad, al reanudar la app y al restaurar una sesión. La API sigue siendo
la autoridad: si el entrenamiento ya quedó fuera de la ventana de check-in
(respuesta HTTP 409), o no corresponde al jugador (404), la fila pasa a
`blocked` y muestra el motivo; no se declara asistencia confirmada. Errores de
red o del servidor conservan la operación como pendiente para un nuevo intento.
El resto de altas y cambios sigue requiriendo conexión.

Validación automatizada desde esta carpeta:

    flutter analyze
    flutter test

Prueba manual: inicia sesión con conexión y abre el panel para descargar la
caché; cierra y vuelve a abrir la app sin conexión, y revisa el panel y el
calendario. Para probar la cola, registra un check-in durante la ventana válida
sin red, comprueba que diga **Pendiente de sincronizar**, recupera la conexión y
reanuda la app. Debe cambiar a registrado si la API lo acepta; si el servidor
rechaza el horario o la pertenencia del entrenamiento, debe conservar el motivo
del conflicto y no marcar asistencia confirmada.

## Organización del código

- lib/app/: tema, router y estado compartido.
- lib/features/auth/: registro e inicio de sesión.
- lib/features/home/: paneles distintos para jugador, entrenador e institución.
- lib/main.dart: punto de entrada y proveedores globales.
