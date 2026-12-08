# Ubuntu deployment and recovery

## Deploy on main_ubuntu

Copy the project source to a dedicated directory and use a fresh, mode-600 `.env` based on `.env.example`. Use a separate production database password, secret key and administrator account. Configure `SITE_URL=https://formetry.zinovieff.org`, `TRUSTED_HOSTS=formetry.zinovieff.org`, `COOKIE_SECURE=1`, `PROXY_HTTPS=1` and real publisher and contact details. If another local service uses port 8080, select a free `FORMETRY_PORT`.

Run `docker compose up -d --build --wait`, then create an administrator with `docker compose exec web flask --app formetry admin-create editor`. Deploy through the existing TLS-enabled reverse proxy for this domain. Forward the public Host and overwrite `X-Forwarded-Proto` with the server-derived scheme. `PROXY_HTTPS=1` trusts one proxy for scheme only. Keep the upstream bound to loopback.

Example directives to apply within a dedicated, existing HTTPS Nginx server block:

```nginx
client_max_body_size 10m;
gzip on;
gzip_types text/css application/javascript application/xml application/json application/rss+xml;
location / {
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_pass http://127.0.0.1:8080;
}
```

Validate and reload your proxy using its normal change process. Confirm `/healthz`, login over HTTPS, secure cookies, a private preview, and a public article. Run `audit-links` and check sitemap and crawler settings. Turn on `SITE_INDEXABLE=1` and recreate the web container once contact details, public content and canonical URLs are ready.

Local Docker tests do not establish production DNS, TLS routing, mobile field performance, indexing, rich-result eligibility or analytics consent requirements. The application provides Search Console verification and CSV reporting. Optional analytics is off by default. To enable it, configure the provider’s HTTPS script URL with `ANALYTICS_SCRIPT_URL`, its HTTPS event origin with `ANALYTICS_EVENT_ORIGIN`, and its domain setting with `ANALYTICS_DOMAIN` when needed. The script loads only on eligible public pages after the visitor opts in on the Privacy page. Add provider-specific privacy information and verify the consent and event flow before enabling it in production.

## Back up

Choose a protected backup directory. Pause editorial writes and stop the app for a coordinated PostgreSQL and media snapshot. Database backups include private drafts, hashed credentials and editorial notes. Store encrypted copies off-host.

```sh
umask 077
mkdir -p backups
docker compose stop web
docker compose exec -T db pg_dump -U formetry -d formetry -Fc > backups/database.dump
docker compose run --rm --no-deps -T web tar -C /data/media -cf - . > backups/media.tar
docker compose up -d --wait web
```

Back up production configuration and the source version used for each backup in the secret store. Check both command exit codes and verify that both files are nonempty before rotating older copies.

## Restore to a clean environment

Create a separate Compose project and database volume with a new loopback port and indexing off. Start only its database. Stop any web service before restoration. The commands below assume the target database is empty and the archive was produced by Formetry:

```sh
docker compose -p formetry-restore up -d --wait db
docker compose -p formetry-restore exec -T db pg_restore --exit-on-error --no-owner -U formetry -d formetry < backups/database.dump
docker compose -p formetry-restore run --rm --no-deps -T web tar -C /data/media -xf - < backups/media.tar
docker compose -p formetry-restore run --rm --no-deps migrate flask --app formetry db upgrade
```

Use a dedicated restore env file with a free port, local site URL and its own secrets. Check restored article and media counts, fetch an actual image and verify draft privacy before directing live traffic to the restored data. Reset passwords and rotate API keys if restoring after a credential incident.

## Local recovery verification

The local Docker verification restored a database dump and a media archive into a separate Compose project. The restored administrator, private development draft and exact WebP bytes were checked. Anonymous access to the restored draft and image returned 404.
