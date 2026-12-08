# Formetry

Scientific fitness publishing with Flask, Jinja, HTMX and PostgreSQL. The public design uses the existing Formetry v5 identity. The repository also contains the earlier static design prototype in `design/`.

## Run locally

Docker Desktop or Docker Engine with Compose is required. If `.env` already exists, keep its existing database password and session key.

```sh
umask 077
cp .env.example .env
```

Set `DB_PASSWORD` and `SECRET_KEY` to separate random hex strings generated with `openssl rand -hex 32`. Then run:

```sh
docker compose up -d --build --wait
docker compose exec web flask --app formetry admin-create editor
```

Open [the homepage](http://localhost:8080/) and [the CMS](http://localhost:8080/admin/). The one-shot migration service exits successfully before Gunicorn starts. The database and uploads persist in named volumes. The app binds to loopback with indexing disabled by default.

Use the [Markdown](examples/development-article.md) and [JSON](examples/development-article.json) fixtures to try import and preview. They carry a publication block. Create real contributor and content records for public pages.

## Test

```sh
docker compose run --rm --no-deps migrate pytest -q -p no:cacheprovider
docker compose run --rm --no-deps migrate sh -ec 'FORMETRY_TEST_DATABASE_URL="$DATABASE_URL" pytest -q -p no:cacheprovider'
docker compose exec web flask --app formetry db check
docker compose exec web flask --app formetry audit-links
```

The PostgreSQL suite uses isolated test schemas and removes them after each test. It leaves local editorial tables intact.

## API

The [OpenAPI document](formetry/openapi.yaml) is also served at `/api/v1/openapi.yaml`. Generate an integration credential with only the required scopes:

```sh
docker compose exec web flask --app formetry api-key-create local-import --scope draft --scope read
```

Store the displayed token in a password manager or secret store. Use an environment variable or an API client's secret storage for requests. Example:

```sh
curl -fsS http://localhost:8080/api/v1/articles \
  -H "Authorization: Bearer ${FORMETRY_API_TOKEN}" \
  -H 'Idempotency-Key: development-json-v1' \
  -H 'Content-Type: application/json' \
  --data-binary @examples/development-article.json
```

Retry a creation with the same key and payload. To replace a draft through PUT, send `If-Match: "<version>"` with its most recent version. References remain editorially unverified when supplied through the API. Revoke a group of credentials with `flask --app formetry api-key-revoke <label>`.

## Documentation

- [Ubuntu deployment and backup](docs/deployment.md)
- [Editorial workflow](docs/editorial-workflow.md)
- [Competitor analysis](docs/competitor-analysis.md)
- [SEO and GEO traceability](docs/seo-geo-requirements.md)
- [Implementation plan](docs/implementation-plan.md)

## Design system

Use [design/DESIGN_GUIDELINES.md](design/DESIGN_GUIDELINES.md) as the brief for all Formetry interface work. Reference it by path in a prompt, then name the screen or component and its acceptance checks. For example:

> Follow design/DESIGN_GUIDELINES.md. Update the article library for desktop and mobile. Use the existing components and verify System, Dark and Light appearance, keyboard focus and readability.

Edit shared values in `design/tokens.json` and regenerate the Flask stylesheet with `python3 design/build_tokens.py`. Use `python3 design/build_tokens.py --check` to check for drift. Approved asset pointers are in `design/assets/`. The standalone HTML files in `design/` are historical prototypes. The live site uses `formetry/templates/` and `formetry/static/`.

## License

Formetry’s original software is available under the [PolyForm Noncommercial License 1.0.0](LICENSE). Contact the copyright holder for separate commercial licensing. The Formetry name, logos, icons, and original artwork remain all rights reserved. See the [copyright and scope notice](NOTICE) and [third-party notices](THIRD_PARTY_NOTICES.md).
