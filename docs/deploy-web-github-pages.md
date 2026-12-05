# Publicar Flutter Web en GitHub Pages

El workflow `Deploy Flutter web to GitHub Pages` compila únicamente `apps/mobile` y publica el contenido estático de `apps/mobile/build/web`. No publica FastAPI, PostgreSQL, MongoDB ni archivos `.env`.

## Activar la publicación

1. Integrar este cambio en `develop` mediante un pull request revisado.
2. En el repositorio, abrir **Settings → Pages** y elegir **GitHub Actions** como origen de publicación. Esta opción requiere permisos de administrador del repositorio.
3. Después de integrar el cambio, revisar **Actions → Deploy Flutter web to GitHub Pages**. El workflow publica los siguientes cambios de `develop` y también se puede iniciar manualmente.
4. La dirección esperada para este repositorio es `https://proyecto-final-uniselecciones.github.io/Uniselecciones/`.

## Conexión con la API

La página puede abrirse como interfaz estática sin configurar un backend. La API admite como origen web `https://proyecto-final-uniselecciones.github.io`; después de integrar este cambio, hay que actualizar/reconstruir la API para aplicar esa regla.

Para probar con un Quick Tunnel, inicia el workflow manualmente y pega la URL HTTPS temporal en `api_base_url`, sin `/health` ni `/` al final. El túnel y la API deben permanecer activos; el enlace cambia cuando se reinicia.

Para una dirección estable, guarda la URL HTTPS de la API como variable de Actions `API_BASE_URL`. No guardes contraseñas, tokens ni llaves en esa variable. El workflow rechaza direcciones de API que no usen HTTPS.
