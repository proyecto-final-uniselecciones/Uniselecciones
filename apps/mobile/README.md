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

## Organización del código

- lib/app/: tema, router y estado compartido.
- lib/features/auth/: registro e inicio de sesión.
- lib/features/home/: paneles distintos para jugador, entrenador e institución.
- lib/main.dart: punto de entrada y proveedores globales.
