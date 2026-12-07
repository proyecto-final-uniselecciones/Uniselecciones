# Publicar Flutter Web en GitHub Pages

El workflow `Deploy Flutter web to GitHub Pages` compila únicamente `apps/mobile` y publica el contenido estático de `apps/mobile/build/web`. No publica FastAPI, PostgreSQL, MongoDB ni archivos `.env`.

## Activar la publicación

1. Integrar este cambio en `develop` mediante un pull request revisado.
2. En el repositorio, abrir **Settings → Pages** y elegir **GitHub Actions** como origen de publicación. Esta opción requiere permisos de administrador del repositorio.
3. Después de integrar el cambio, revisar **Actions → Deploy Flutter web to GitHub Pages**. El workflow publica los siguientes cambios de `develop` y también se puede iniciar manualmente.
4. La dirección esperada para este repositorio es `https://proyecto-final-uniselecciones.github.io/Uniselecciones/`.

## Conexión con la API

La página consume la API en `https://api.uniselecciones.com`, que es la dirección permanente y la que el workflow usa cuando no se le indica otra. Esa API ya admite como origen web `https://proyecto-final-uniselecciones.github.io`.

Si hace falta publicar contra otra dirección, inicia el workflow manualmente y pega la URL HTTPS en `api_base_url`, sin `/health` ni `/` al final. También puede guardarse como variable de Actions `API_BASE_URL`. En esa variable no guardamos contraseñas, tokens ni llaves.

El workflow rechaza las direcciones que no usan HTTPS y descarta las de Quick Tunnel: son temporales y el enlace cambia cada vez que se reinicia el proceso, así que la página dejaría de conectarse sin que nadie tocara nada.
