# CyberNova Docs

Central static documentation publishing using the same shared VitePress theme as the project sites. Source repositories remain the sole documentation source.

Approved public projects run the shared snapshot workflow on main documentation changes. A read-only build job produces a content-addressed archive; an isolated publishing job verifies and publishes it to the source repository's own prerelease. A dedicated notification job dispatches the central workflow immediately after publishing, checks its live acknowledgement, and retries on failure; no scheduled polling is required. A dedicated GitHub App installed only on the central repository grants Actions write, not Contents write. The central workflow checks published pointers and commit ancestry and assembles the static site only when changed. No cross-repository write token, manual lockfile maintenance, or generated Git trees are needed. Private sources require separate approval.

See [the Chinese maintenance guide](README.md) for the build and failure model. Original documentation is CC BY-SA 4.0; original infrastructure software is MIT. Imported theme, fonts, third-party material and source-project software retain their original effective licenses. See [LICENSE.md](LICENSE.md) and [ASSETS_LICENSES.md](ASSETS_LICENSES.md).

Weftale delivers approved compiled documentation through its fixed Pages endpoint with source-side ancestry checks, a monotonic workflow sequence and SHA-256 verification. The registry records this archive scope with `public: false` and `transport: pages`. Only this entry may declare `repository_visibility`, currently `public`. Omitting it retains the previous `private` expectation. Export and the pre-deployment check verify the declared GitHub visibility. Projects with `public: true` continue to require public repositories. The central repository receives no private source credentials. The full manifest is /snapshots-v2.json; /snapshots.json preserves the original public-source receipt contract. When the existing Pages origin also hosts the approved experience, one deployment must preserve the fixed documentation transfer path together with the application. A separate transfer cutover is optional and follows the existing verification gate.

## Documentation and web experiences

The central catalog keeps each project's Chinese and English documentation links. A verified and approved experience is a separate link on the same card, explicitly recorded through `demoUrl` and `demoMode` in `manifests/projects.json`; legacy homepage URLs do not imply a demo. Only the corresponding project's HTTPS root is accepted, with the existing `native`, `playground`, or `sandbox` mode. An optional bilingual `demoLabel` can clarify the preview scope.

PageHaven, PPSSPW, PVSSPW, FrameFlow, Weftale, and LoomWard are registered. LoomWard is explicitly labeled as a read-only console demo and does not connect to the visitor’s local service. Weftale is explicitly labeled as a web preview of the editor and runtime and retains its approved documentation archive scope. Experience links do not change project visibility, source permissions, or snapshot transport. Backend projects and system tools without a registered experience keep documentation-only cards. The central site does not host application files or start backends.

## Aggregate validation and catalog versions

Each card shows the exact source commit selected for the built page, plus the Pages transfer sequence where applicable. The portal and assembler use the same selection, and assembly rejects a mismatch before replacing any published output.

Only after every selected snapshot passes provenance, size, SHA-256, archive, licensing and local-link validation does assembly write `validation-receipt.json`. Its UTC timestamp means the last successful aggregate validation, not the source project’s last update. The receipt binds the selected identities and the exact bytes of `snapshots-v2.json`; the existing manifest contract remains unchanged.

The browser compares those two fixed same-origin records with an 8-second total timeout and a 64 KiB limit per response. Cards distinguish matching snapshots, changed published identities, missing records and records that cannot be verified. No age-based expiry or unpublished upstream state is inferred. Static source versions and document links remain usable without JavaScript.

For current-publication checks, create the plan with `python3 scripts/assemble.py --reconcile --plan-only --force`, build the portal with `DOCS_SELECTION=.build/selection.json`, and assemble with `--selection .build/selection.json`. Rebuild the portal whenever the selection changes. The complete commands and Python/Node test gates are in the Chinese maintenance guide above; a seed-only offline build is a separate check and requires the full corresponding cache.

### Weftale transfer cutover

The existing documentation-only Pages transfer remains active. The central reader supports an explicitly allowlisted alternative at the default project Pages path without expanding App permissions. After the replacement hosting and DNS ownership are ready, move the old domain binding safely and run `python3 scripts/check_weftale_transfer.py`. The candidate must serve the identical live manifest and verified archive directly (no redirect). Only then change the registry to `transfer_base`, update the pinned source publisher, and verify an automatic event and receipt. Only an explicitly selected cutover changes the approved transfer source; sharing the existing Pages origin with the approved experience does not require a cutover. A failed migration leaves the previous central Pages publication intact.
