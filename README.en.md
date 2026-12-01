# CyberNova Docs

Central static documentation publishing for the CyberNova project ecosystem. Source repositories remain the single source of truth; this repository contains only publishing infrastructure, the portal and approved snapshot manifests.

Project documentation is built independently at a reviewed commit with its own base path, packaged with its licensing notices, and stored as content-addressed Release assets. The central workflow downloads only approved snapshots, checks their SHA-256 and archive contract, assembles the complete static site and deploys it to GitHub Pages. Source project code is never executed in the central CI.

Publication is manual, fail-closed and uses a separate Pages deployment job. No project Markdown copies or generated pages are committed to this repository. Private materials require explicit approval. Old domains are not redirected.

See [the Chinese maintenance guide](README.md) for commands and the release procedure. Original documentation is CC BY-SA 4.0; original infrastructure software is MIT. Imported software, assets and previously granted licenses are preserved. See [LICENSE.md](LICENSE.md) and [ASSETS_LICENSES.md](ASSETS_LICENSES.md).
