# Ubuntu deployment and recovery

## Release an image

Run these commands from the repository root before pushing changes:

```sh
docker build --platform linux/amd64 -t formetry-ci:tested .
FORMETRY_IMAGE=formetry-ci:tested bash scripts/test-release.sh
```

The test script uses a disposable Compose project, isolated PostgreSQL schemas, a temporary password, and a Docker-assigned loopback port. It tests SQLite and PostgreSQL, runs the database migration and link audit, and checks homepage, health and private-preview behavior. On Apple silicon, the amd64 build and tests run under emulation.

### GitHub settings

1. Open **Settings → Actions → General** on the repository and confirm GitHub Actions and the official checkout/artifact actions are allowed. The workflow grants `packages: write` only to its publish job. Leave the repository-wide token default read-only. Add no production secrets.
2. Open **Actions → Test and publish image**. A push to `main` triggers the workflow. Use **Run workflow** on `main` to rebuild manually. Pull requests run tests and skip publication.
3. After the first successful image push, open the repository's **Packages** link, select **formetry**, then open **Package settings**. For anonymous pulls on Ubuntu, make this specific image package **Public**. The first push may create a private package even though the source repository is public. To keep the image private, give the Ubuntu deploy account a read-only package credential via `docker login ghcr.io`.
4. If GHCR denies the manifest push and a **formetry** package already exists, open **Package settings → Manage Actions access**, grant this repository **Write**, and rerun the failed job while its tested image artifact is still available.
5. Copy the full `ghcr.io/max-zinovieff/formetry@sha256:…` reference from the successful run’s **Summary**. The publish job pushes the exact image archive verified by the test job. The commit tag is for lookup. Use the digest for deployment.

## Deploy on main_ubuntu

Clone the project into a dedicated checkout on the host. Create a fresh mode-600 `.env` from `.env.example`. Set random hexadecimal values for `DB_PASSWORD` and `SECRET_KEY`, and keep them stable across releases. Set `SITE_URL=https://formetry.zinovieff.org`, `TRUSTED_HOSTS=formetry.zinovieff.org`, `COOKIE_SECURE=1`, `PROXY_HTTPS=1` and `SITE_INDEXABLE=0`. Use a free loopback `FORMETRY_PORT` and fill in real publisher and contact details.

SSH to the host, update the deployment checkout with `git pull --ff-only`, and run the script with the reference from the workflow:

```sh
bash scripts/deploy-release.sh 'ghcr.io/max-zinovieff/formetry@sha256:REPLACE_WITH_SUMMARY_DIGEST'
```

The script takes a deployment lock, pulls the release, and waits for PostgreSQL. On an update, it stops Formetry web writes and creates a timestamped database and media backup plus a record of the previous image. It runs migrations, starts the web container with the new image, and checks health, Alembic drift and public links. Expect a short maintenance window on updates. The database and media volumes persist across releases.

After the first deploy, create a production administrator interactively:

```sh
docker compose -f compose.yaml -f compose.production.yaml exec web flask --app formetry admin-create editor
```

GitHub connects only to its registry. SSH and production secrets stay with the operator and the host.

### DNS and HTTPS

The original DNS check returned Germany’s public IP. Choose the HTTPS entry point before changing public routing. For direct hosting on `main_ubuntu`, verify public 80/443 access and configure the dedicated Nginx hostname and certificate. To keep Germany as the entry point, verify its private connection to the home server first. Keep the application listener on loopback. Forward the public Host and overwrite `X-Forwarded-Proto` with the server-derived scheme. `PROXY_HTTPS=1` trusts one proxy for scheme only.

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

## Rollback

Each update backup contains `previous-image`, `database.dump`, and `media.tar`. Take a fresh backup of any writes since deployment before performing recovery. If the schema is unchanged and the old image is compatible, set `FORMETRY_IMAGE` to the saved previous digest and run `docker compose -f compose.yaml -f compose.production.yaml up -d --no-build --no-deps --wait web` over SSH.

If the schema changed incompatibly, restore the paired database and media backup with the previous image in a clean environment and verify it before directing traffic there. The deploy script leaves rollback to the operator once migration starts. It keeps the backup and does not automatically downgrade PostgreSQL.

## Back up

Choose a protected backup directory. Pause editorial writes and stop the app for a coordinated PostgreSQL and media snapshot. Database backups include private drafts, hashed credentials and editorial notes. Store encrypted copies off-host.

```sh
umask 077
export FORMETRY_IMAGE="$(cat backups/deployed-image)"
release=(docker compose -f compose.yaml -f compose.production.yaml)
backup_dir=$(mktemp -d "backups/manual-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")
"${release[@]}" stop web
"${release[@]}" exec -T db pg_dump -U formetry -d formetry -Fc > "$backup_dir/database.dump"
"${release[@]}" run --rm --no-deps -T --entrypoint tar web -C /data/media -cf - . > "$backup_dir/media.tar"
printf '%s\n' "$FORMETRY_IMAGE" > "$backup_dir/previous-image"
"${release[@]}" start web
```

Back up production configuration and the source version used for each backup in the secret store. Check both command exit codes and verify that both files are nonempty before rotating older copies.

## Restore to a clean environment

Create a separate Compose project and database volume with a new loopback port and indexing off. Start only its database. Stop any web service before restoration. The commands below assume the target database is empty and the archive was produced by Formetry:

```sh
export FORMETRY_IMAGE="$(cat "$backup_dir/previous-image")"
restore=(docker compose -p formetry-restore --env-file .env.restore -f compose.yaml -f compose.production.yaml)
"${restore[@]}" up -d --wait db
"${restore[@]}" exec -T db pg_restore --exit-on-error --no-owner -U formetry -d formetry < "$backup_dir/database.dump"
"${restore[@]}" run --rm --no-deps -T --entrypoint tar web -C /data/media -xf - < "$backup_dir/media.tar"
"${restore[@]}" run --rm --no-deps -T migrate
```

Use a dedicated restore env file with a free port, local site URL and its own secrets. Check restored article and media counts, fetch an actual image and verify draft privacy before directing live traffic to the restored data. Reset passwords and rotate API keys if restoring after a credential incident.

## Local recovery verification

The local Docker verification restored a database dump and a media archive into a separate Compose project. The restored administrator, private development draft and exact WebP bytes were checked. Anonymous access to the restored draft and image returned 404.
