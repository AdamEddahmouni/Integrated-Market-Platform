#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: bash site/stage.sh NEW_OUTPUT_DIRECTORY" >&2
  exit 2
fi

site_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
media_dir="$site_dir/../docs/media"
output_dir="$1"

mkdir -- "$output_dir"
mkdir -- "$output_dir/assets"

install -m 0644 -- "$site_dir"/{index,research,architecture,documentation,reproducibility}.html "$output_dir/"
install -m 0644 -- "$site_dir"/{styles.css,search.js,sitemap.xml} "$output_dir/"
install -m 0644 -- "$media_dir/brand"/{logo.svg,social-preview.png} "$output_dir/assets/"
install -m 0644 -- "$media_dir/showcase"/{paper-command,market-screener,instrument-workspace,level-2-order-book,squeeze-research}.png "$output_dir/assets/"
install -m 0644 -- "$media_dir/showcase"/{product-overview.mp4,product-overview.vtt} "$output_dir/assets/"
touch -- "$output_dir/.nojekyll"
