# CyberNova Docs

Central static documentation publishing using the same shared VitePress theme as the project sites. Source repositories remain the sole documentation source.

Approved public projects run the shared snapshot workflow on main documentation changes. A read-only build job produces a content-addressed archive; an isolated publishing job verifies and publishes it to the source repository's own prerelease. A dedicated notification job dispatches the central workflow immediately after publishing, checks its live acknowledgement, and retries on failure; no scheduled polling is required. A dedicated GitHub App installed only on the central repository grants Actions write, not Contents write. The central workflow checks published pointers and commit ancestry and assembles the static site only when changed. No cross-repository write token, manual lockfile maintenance, or generated Git trees are needed. Private sources require separate approval.

See [the Chinese maintenance guide](README.md) for the build and failure model. Original documentation is CC BY-SA 4.0; original infrastructure software is MIT. Imported theme, fonts, third-party material and source-project software retain their original effective licenses. See [LICENSE.md](LICENSE.md) and [ASSETS_LICENSES.md](ASSETS_LICENSES.md).
