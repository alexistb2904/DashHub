#!/bin/sh
# Usage: ./push.sh http://127.0.0.1:<port>
# From another machine, set DASHHUB_KEY to the webhook key shown in Editor > Extensions > Webhooks.
set -eu
url=${1:?"Give the address of DashHub, such as http://127.0.0.1:<port>"}

post() {
	path=$1
	shift
	curl --fail --silent --show-error -X POST "$url$path" ${DASHHUB_KEY:+-H "Authorization: Bearer $DASHHUB_KEY"} "$@"
	echo
}

post /api/push/temperature -d 21.5
post /api/push/build -H "Content-Type: application/json" -d '{"value":"passed","sub":"main, 3m 12s"}'
post "/api/push/door?ttl=600" -d open
post /api/notify -H "Content-Type: application/json" -d '{"title":"Deploy","text":"Production is live","level":"ok"}'
