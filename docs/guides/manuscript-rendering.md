# Manuscript rendering

Manuscript sources live in `docs/manuscript/`:

- `config.yaml` — paper metadata (`paper.title`, `paper.version`, `authors`, `files`)
- `references.bib` — bibliography
- sections listed in `files`
- `figures/` — figure assets or registry

The [local verification commands](../verification.md) validate the listed
sections and check their hashes and a temporary Markdown render. The list
excludes the tokenized abstract and results. See the
[rendering guide](../rendering_pipeline.md) for the separate process that
regenerates the full manuscript and figures.
