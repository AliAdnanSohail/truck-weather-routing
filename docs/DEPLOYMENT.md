# Deploying for free (Render)

The repo ships a `Dockerfile` and a `render.yaml` blueprint. Together they
build the React app, install the Django API, and run both as **one free web
service**: one URL, no CORS, no database, no API keys.

## 1. Put the code on GitHub

```bash
cd truck-weather-routing
git init
git add .
git commit -m "Weather-aware truck routing"
git branch -M main
git remote add origin https://github.com/<your-username>/truck-weather-routing.git
git push -u origin main
```

(Create the empty repository on github.com first: **New repository**, no README.)

## 2. Create the service on Render

1. Sign up at <https://render.com> with your GitHub account (no card needed
   for the free plan).
2. Dashboard → **New +** → **Blueprint**.
3. Connect the `truck-weather-routing` repository.
4. Render reads `render.yaml` and shows one service, `truck-weather-routing`,
   on the **Free** plan. Click **Apply**.
5. Wait for the first build (about 4–6 minutes). When the status is **Live**,
   open the URL shown at the top, e.g.
   `https://truck-weather-routing.onrender.com`.

`render.yaml` already sets `DJANGO_DEBUG=false`, generates a secret key, and
points the health check at `/api/health/`. The public hostname is added to
`ALLOWED_HOSTS` automatically.

**Without the blueprint:** New + → Web Service → pick the repo → Language
**Docker** → Instance type **Free** → add env vars `DJANGO_DEBUG=false` and
`DJANGO_SECRET_KEY=<any long random string>` → Create.

## 3. Check it

- `https://<your-app>.onrender.com/api/health/` returns `{"status":"ok"}`.
- Open the root URL, click **Use example**, then **Find safest route**.

Every push to `main` redeploys automatically.

## Things to know about the free plan

- **Cold starts.** A free service sleeps after 15 minutes without traffic and
  takes about a minute to wake. Open the app a minute before you record or
  share it. To keep it awake during review week, a free monitor such as
  UptimeRobot can ping `/api/health/` every 5–10 minutes.
- **750 free instance hours per month** per workspace: enough for one service
  running all month.
- **Weather rate limits.** Open-Meteo's free API limits by IP address, and
  Render's outgoing IPs are shared with other apps. If the app ever shows
  "The weather service is rate-limiting requests", wait a minute and retry.
- **Custom domain** (optional): add a domain you own in the service's
  Settings, then set `DJANGO_ALLOWED_HOSTS` to that domain.

## Environment variables

| Variable                 | Default                | Purpose                                   |
| ------------------------ | ---------------------- | ----------------------------------------- |
| `DJANGO_DEBUG`           | `true`                 | Set `false` in production                 |
| `DJANGO_SECRET_KEY`      | dev value              | Required in production                    |
| `DJANGO_ALLOWED_HOSTS`   | localhost              | Extra hostnames, comma-separated          |
| `CORS_ALLOWED_ORIGINS`   | Vite dev server        | Only if the UI is hosted elsewhere        |
| `TRUCK_DURATION_FACTOR`  | `1.0`                  | Multiplier on OSRM drive times            |
| `WIND_RISK_METRIC`       | `sustained`            | `gust` to classify on gusts               |
| `HEATMAP_MAX_CELLS`      | `220`                  | Heatmap resolution vs. weather API usage  |
| `API_THROTTLE_RATE`      | `120/min`              | Per-IP request limit                      |

## Alternative: split hosting

If you prefer the UI on a static host (Vercel, Netlify, Cloudflare Pages):

1. Deploy `frontend/` there with build command `npm run build`, output `dist`,
   and env var `VITE_API_BASE_URL=https://<your-api>.onrender.com`.
2. On the API service set `CORS_ALLOWED_ORIGINS=https://<your-frontend-domain>`.

The UI then loads instantly even when the API is waking up.
