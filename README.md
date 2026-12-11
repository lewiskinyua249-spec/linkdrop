# Linkdrop

A lightweight URL shortener with a responsive web interface, custom aliases, click counts, and SQLite persistence. It uses only the Python standard library.

## Set up the environment

Create a project-local virtual environment:

```powershell
python -m venv .venv
```

Activate it in PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Linkdrop uses only the Python standard library, so there are no packages to install.

## Run locally

```powershell
python server.py
```

Open [http://localhost:8080](http://localhost:8080). Set `PORT` to use another port. By default, links are stored in `data.sqlite3` beside `server.py`; set `SHORTENER_DB` to change the database path.

## Deploy with Docker Compose

Install Docker with Compose, then run from the project directory:

```powershell
docker compose up --build -d
```

The app is available at [http://localhost:8080](http://localhost:8080). Compose keeps links in the `linkdrop-data` named volume across container restarts and upgrades. For a public deployment, terminate HTTPS at your hosting platform or reverse proxy and set `PUBLIC_BASE_URL` to the public origin (for example `https://links.example.com`) before starting Compose; the value must not include a path. You can set `HOST_PORT` to change the host port, for example `$env:HOST_PORT = "9090"`.

The container runs as a non-root user, has a read-only application filesystem, and exposes a health check at `/healthz`. SQLite is intended for a single app instance with persistent storage; do not scale this Compose service to multiple replicas. Back up the `linkdrop-data` volume before replacing or migrating it.

## Run tests

```powershell
python -m unittest discover -s tests
```
