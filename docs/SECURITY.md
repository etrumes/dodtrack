# Seguridad — DoDTrack (prototipo académico)

Este repositorio es un **prototipo de segunda entrega**, no un producto listo para producción.

## Antes de desplegar en público

- Las cuentas demo y contraseñas de ejemplo están documentadas en `README.md` y se cargan en `app/seed.py`. **Cámbialas o desactiva el seed** en cualquier entorno accesible desde Internet.
- Configura `DATABASE_URL` con credenciales gestionadas por la plataforma (Render, etc.). No subas `.env` al repositorio.
- El CORS está en `allow_origins=["*"]` solo para facilitar pruebas locales; restríngelo al dominio de despliegue en producción.
- `docker-compose.yml` usa credenciales locales (`dodtrack/dodtrack`); no reutilices esos valores en la nube.

## Secretos

No incluyas tokens, claves API ni contraseñas reales en el código. Usa variables de entorno.

## Datos sensibles

La carpeta `data/` (SQLite local) está en `.gitignore` y no debe versionarse.