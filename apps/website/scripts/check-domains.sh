#!/usr/bin/env bash
# Checks that the old domain redirects its pages and nothing else. It only reads: ./check-domains.sh [new address] [old address]
set -u
new=${1:-https://getdashhub.app} old=${2:-https://dashhub.alexistb.com} failed=0

check() { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "FAIL  $1: expected '$3', got '$2'"; failed=1; fi; }
answer() { curl -s -m 20 -A dashhub-check -o /dev/null -w '%{http_code} %{redirect_url}' "$@"; }

for path in / /download /docs/discord '/extensions?category=media&q=a%20b' /fr/themes /developers '/login?next=%2Fshare'; do
	check "old $path moves" "$(answer "$old$path")" "301 $new$path"
	check "new $path answers" "$(answer "$new$path")" "200 "
done

for site in "$old" "$new"; do
	for path in /api/v1/latest.json /api/v1/extensions '/api/v1/shares?kind=theme' '/api/v1/shares?kind=widget' '/api/v1/updates?have=none@v1&dashhub=0.5.7' \
		/api/v1/badge/downloads /robots.txt /sitemap.xml /llms.txt /docs/guide.md /logo.svg; do
		check "$site$path is direct" "$(answer "$site$path")" "200 "
	done
	check "$site refuses an empty feedback itself" "$(answer -H 'content-type: application/json' -d '{}' "$site/api/v1/feedback")" "400 "
	check "$site refuses an empty reply itself" "$(answer -H 'content-type: application/json' -d '{}' "$site/api/v1/feedback/reply")" "400 "
	check "$site reads the feedback inbox" "$(answer -H 'content-type: application/json' -d "{\"receipts\":[\"$(printf 'A%.0s' {1..43})\"]}" "$site/api/v1/feedback/inbox")" "200 "
	check "$site download of an unknown release is direct" "$(answer "$site/api/v1/extensions/none/download/v0")" "404 "
	check "$site sitemap only lists the new address" "$(curl -s -m 20 "$site/sitemap.xml" | grep -o '<loc>[a-z]*://[^/<]*' | sort -u)" "<loc>$new"
done

check "canonical address" "$(curl -s -m 20 "$new/download" | grep -o 'rel="canonical" href="[^"]*"')" "rel=\"canonical\" href=\"$new/download\""
for picture in $(for list in extensions 'shares?kind=theme' 'shares?kind=widget'; do curl -s -m 20 "$new/api/v1/$list"; done | grep -oE 'https?://[^"]*/(svg|img)/[^"]+' | sort -u); do
	path=/${picture#*://*/}
	check "$picture" "$(answer "$new$path") $(answer "$old$path") ${picture%"$path"}" "200  200  $new"
done
exit $failed
