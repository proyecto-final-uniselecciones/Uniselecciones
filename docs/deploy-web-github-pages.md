# Publicar Flutter Web en GitHub Pages

El workflow `Deploy Flutter web to GitHub Pages` compila únicamente `apps/mobile` y publica el contenido estático de `apps/mobile/build/web`. No publica FastAPI, PostgreSQL, MongoDB ni archivos `.env`.

## Activar la publicación

1. Integrar este cambio en `develop` mediante un pull request revisado.
2. En el repositorio, abrir **Settings → Pages** y elegir **GitHub Actions** como origen de publicación. Esta opción requiere permisos de administrador del repositorio.
3. Después de integrar el cambio, revisar **Actions → Deploy Flutter web to GitHub Pages**. El workflow publica los siguientes cambios de `develop` y también se puede iniciar manualmente.
4. La dirección esperada para este repositorio es `https://proyecto-final-uniselecciones.github.io/Uniselecciones/`.

## Conexión con la API

La página puede abrirse como interfaz estática sin configurar un backend. Para iniciar sesión y consultar información desde otro equipo, la API debe tener una dirección pública HTTPS y permitir en CORS el origen de GitHub Pages. El flujo actual de la API solo autoriza `localhost` y direcciones privadas por HTTP, así que hace falta configurar ambas cosas antes de que los datos funcionen en la página publicada.

Cuando exista una URL HTTPS para la API, guardarla como variable de Actions `API_BASE_URL`. El workflow la incorpora al compilar Flutter. No debe guardarse una contraseña, token ni llave en esa variable.
