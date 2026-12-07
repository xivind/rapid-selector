# Vendored files

Served from the container, so the page loads nothing from the internet (spec, principle 9). Downloaded once,
2026-12-06, from the npm registry; the version is in each file name. To update: download the new package, replace
the file, change the name and the references (`templates/base.html`, `static/css/configurator.css`), and this table.

| File | Package | Source | Licence |
|---|---|---|---|
| `htmx-2.0.11.min.js` | htmx.org 2.0.11, `dist/htmx.min.js` | https://registry.npmjs.org/htmx.org/-/htmx.org-2.0.11.tgz | Zero-Clause BSD, `htmx-2.0.11.LICENSE` |
| `fonts/inter-5.3.1-latin-{400,500,600,700}.woff2` | @fontsource/inter 5.3.1, `files/inter-latin-*-normal.woff2` | https://registry.npmjs.org/@fontsource/inter/-/inter-5.3.1.tgz | SIL Open Font License 1.1, `fonts/inter-5.3.1.LICENSE` |
| `fonts/jetbrains-mono-5.3.1-latin-{400,500}.woff2` | @fontsource/jetbrains-mono 5.3.1, `files/jetbrains-mono-latin-*-normal.woff2` | https://registry.npmjs.org/@fontsource/jetbrains-mono/-/jetbrains-mono-5.3.1.tgz | SIL Open Font License 1.1, `fonts/jetbrains-mono-5.3.1.LICENSE` |

The latin subset covers Latin-1, including æ, ø and å.
