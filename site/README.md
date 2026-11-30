# IMP project website

The site uses static HTML, CSS, and a small documentation filter. Site staging copies the allowlisted public media from `docs/media/` into the site so the deployed pages work under the GitHub Pages repository path.

## Preview locally

Run from the repository root. The destination must be a new directory within an existing parent directory.

```bash
bash site/stage.sh /tmp/imp-pages-preview
python -m http.server 4178 --bind 127.0.0.1 --directory /tmp/imp-pages-preview
```

Open <http://127.0.0.1:4178/>.

## Publish

1. In repository settings under **Pages**, set the source to **GitHub Actions**.
2. From **Actions**, run **Publish project website** on the default branch. The workflow uses the `github-pages` environment and reports the deployed URL.
3. Once the site is reachable, add its URL to the repository's **About** website field. The current canonical and social preview metadata use `https://adameddahmouni.github.io/Integrated-Market-Platform/`.

If the Pages URL changes, update the canonical, Open Graph and social card URLs in the HTML files and the links in `sitemap.xml`.
