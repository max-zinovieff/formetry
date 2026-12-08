# Editorial workflow

1. Add real contributor profiles and meaningful topic introductions in **People** and **Topics**. Keep topic slugs stable. Set a featured pillar after the article exists.
2. Add scientific records in **References**. Reuse an existing record when a DOI, PMID or URL matches. A valid identifier is only a format check. Confirm the paper’s bibliographic details, methods and applicability before checking verification.
3. Upload figures in **Media**, then paste a complete article package into **Import**. The preview validates the package without creating records. Save it as a draft when the preview is correct. A JSON array imports up to 20 drafts in a single transaction.
4. Edit Markdown and metadata, using the live split pane and private full-page preview. Metadata accepts the fields in the [OpenAPI document](../formetry/openapi.yaml). You can export the package at any point.
5. Check references, disclosures, links, visual presentation, and gaps in the evidence. Place citations as `[@1]`, `[@2]`, and so on, in the order of the `references` ID list. Store source Reel URLs under `expert_sources`. Attach explicit claim relationships under `claims`.
6. Request review, complete the checklist, and mark the article ready. Publish from the editor when sign-off is complete. Unverified references and development fixtures block publication.
7. Save corrections as drafts, review them, and publish the new snapshot. The former public slug redirects when the new slug is published. Archive removes the public version from the site and discovery files. Restore from revision history to make an earlier version editable.

## Article markup

Standard Markdown headings produce stable anchors. The body supports accessible tables, sanitized figures and MathML. Use local media URLs in Markdown images. Add `featured_image` and `image_alt` for the main image and `image_caption` when needed. For a scientific diagram, upload a rendered image with an informative text alternative or use an accessible HTML table.

## Editorial metadata

Choose concise answers or takeaways where they help the reader. Include the population, methods and units next to numerical claims. Use `evidence_limitations` for scope and uncertainty. Record the original contribution for review and keep unresolved observations in private editorial notes.

Group experiments with `experiment_group` and use `ingestion_source`, `keyword_research_method` and optional `production_cost` for attribution. Import or export Search Console-derived rows as `article_id,date,clicks,impressions`. The report aggregates imported clicks and impressions by article, primary topic, and experiment group. Topic and group summaries use current article assignments. Referral traffic can indicate visits from a source. Citation frequency requires separate evidence.
