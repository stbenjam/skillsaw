# Pi 1.11.0 settings schema

`settings.schema.json` is copied byte-for-byte from tag
[`v1.11.0`](https://github.com/earendil-works/pi/blob/v1.11.0/packages/coding-agent/schemas/settings.schema.json)
(commit `968e93846beaa5c881d32ed95dd8b7be072e323f`) of the Pi repository.
Pi also hosts the schema at `https://pi.dev/schemas/settings.schema.json`,
but that copy can lag the tagged release. The schema and source repository
are licensed under MIT; the upstream copyright and permission notice is
bundled beside the schema as `LICENSE`.

Pi generates the schema from its settings types. The tagged copy is bundled
because it matches the 1.11.0 loader. Refresh from the release tag, not from
pi.dev. Linting never downloads a schema.
