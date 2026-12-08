# Implementation plan

The local workspace contains a static design prototype and several logo exports. The application uses the v5 mark and shared design tokens. Docker Compose runs a Flask/Gunicorn service and a PostgreSQL service with named database and media volumes.

1. Establish persistent article, topic, author, reference and revision records plus shared draft ingestion.
2. Connect authenticated editing, preview, publication and the draft-only ingestion API.
3. Render the public publication in Jinja with search, stable permalinks, SEO metadata, feeds and a sitemap.
4. Verify migrations, editorial and API flows, security boundaries and database/media restoration on local Docker.
5. Configure production credentials, publisher details, canonical base URL and TLS on the target Ubuntu host before release.

## Architecture decisions

- A published snapshot isolates edits and protects verified bibliography text from catalog changes made after publication. The existing public URL continues to serve until the next editorial publication.
- Share the package parser and ingestion service between the CMS and API. PostgreSQL uniqueness and optimistic article versions protect competing writes. The API has scoped hashed credentials and has no publishing action.
- Re-encode uploaded still images to WebP and store files by content digest. Serve draft-only images to authenticated editors.
- Serve publisher policies as templates and contributor profiles only when they have visible work. Development packages are blocked from publication.
- Configure TLS and compression at the production reverse proxy. Keep analytics off unless the publisher configures a provider and the visitor opts in.

## Release verification still required

The local run does not establish production DNS, certificate renewal, real-user Core Web Vitals, search indexing or provider-specific analytics. Review publisher and contributor details, confirm article sourcing, and run the deployment checklist before enabling production indexing.

## Local acceptance checks

| Spec items | Local verification |
| --- | --- |
| 1–3 | Paste and validate Markdown/YAML, create a draft, import through the authenticated JSON API, and replay with the same idempotency key. |
| 4–5 | Edit, preview, switch editorial states, and publish in an isolated test database. Parse article content and metadata from the initial HTML. Exercise the live HTMX editor in Safari. |
| 6–8 | Verify topic archives, sitemap and RSS reflect publication. Check anonymous draft and media access, archived content, and permanent slug redirects. |
| 9–11 | Parse JSON-LD and XML, follow incoming links, check heading and citation anchors, verify profiles and reference gating. |
| 12 | Review desktop and 390-pixel layouts in Safari. |
| 13 | Reject unsafe packages and render hostile Markdown through the HTML sanitizer. |
| 14 | Restore the database and exact media bytes into an isolated Compose project and verify private data remains private. |
| 15–16 | Run the automated suite on SQLite and PostgreSQL, check Alembic drift, and consult the SEO/GEO matrix for deployment-only verification. |
