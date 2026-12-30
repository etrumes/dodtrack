# Desplegar DoDTrack y compartir el enlace

DoDTrack solo queda visible en tu computador mientras el servidor está encendido. Para que otras personas abran la página, publícala en un hospedaje con HTTPS.

## 1. Sube el proyecto a GitHub

```powershell
cd "C:\Users\Edwin Trujillo\aula-datos"
git add dodtrack
git commit -m "feat: prototipo DoDTrack con identidad CUN"
git branch -M main
git remote add origin https://github.com/TU_USUARIO/dodtrack.git
git push -u origin main
```

Si GitHub pide autenticación, inicia sesión en el navegador o usa un token personal.

## 2. Publica en Render

1. Crea una cuenta en [https://dashboard.render.com](https://dashboard.render.com).
2. Pulsa **New** → **Web Service** y conecta el repositorio.
3. Configura:
   - **Root Directory:** `dodtrack` si el repositorio es `aula-datos`. Si subes solo la carpeta `dodtrack`, deja este campo vacío.
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. Crea una base **PostgreSQL** y copia su Internal Database URL.
5. En el servicio web agrega la variable `DATABASE_URL` con esa URL.
6. Espera el despliegue. Render entregará una dirección como `https://dodtrack-xxxx.onrender.com`.

Esa URL es el enlace que puedes enviar. Cualquier persona lo abre en el navegador, sin instalar nada.

También puedes usar **New → Blueprint** si Render lee `dodtrack/render.yaml`.

### Actualizar la demo en línea

Tras cada `git push` a `main`, si los cambios no aparecen en la URL pública:

1. Abre [Render Dashboard](https://dashboard.render.com/) → servicio **dodtrack**.
2. Pulsa **Manual Deploy** → **Deploy latest commit** (o activa **Auto-Deploy** en *Settings* para que cada push despliegue solo).
3. Espera **Deploy succeeded | Live** y recarga https://dodtrack.onrender.com con **Ctrl+F5**.

## 3. Comprueba el enlace

1. Ábrelo en una ventana de incógnito.
2. Confirma que se ven el logo y los colores de la CUN, el 10.º semestre y los nombres del grupo.
3. Entra con `scrum@dodtrack.local` / `scrum123`.

## Límites del plan gratuito

- El servicio se duerme tras 15 minutos sin visitas y tarda cerca de un minuto en despertar.
- La base PostgreSQL gratuita de Render vence a los 30 días.
- Para que esté disponible en todo momento, usa el plan Always On de Render o un VPS.

## Ejecución local con PostgreSQL

```powershell
cd "C:\Users\Edwin Trujillo\aula-datos\dodtrack"
docker compose up --build
```

Abre [http://127.0.0.1:8787](http://127.0.0.1:8787). Esta opción no genera un enlace público.

Cambia las contraseñas demo antes de compartir el enlace fuera del curso.
