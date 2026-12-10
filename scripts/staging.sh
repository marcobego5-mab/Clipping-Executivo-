#!/usr/bin/env bash
set -euo pipefail

mode=${1:?Use collect, publish, ou reconcile}
root=${2:?Informe um diretório de homologação separado}
url=${3:-}
case "$mode" in
  collect|publish|reconcile) ;;
  *) echo "Modo inválido: $mode" >&2; exit 2 ;;
esac

mkdir -p -- "$root/runs"
root=$(realpath -- "$root")
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
exec 9>"$root/.staging.lock"
flock -n 9
day=$(TZ=America/Sao_Paulo date +%F)
run=$(mktemp -d "$root/runs/$day.XXXXXX")
trap 'status=$?; date -u +%FT%TZ > "$run/finished_at"; printf "%s\n" "$status" > "$run/exit_code"' EXIT
date -u +%FT%TZ > "$run/started_at"
printf '%s\n' "$mode" > "$run/mode"
git rev-parse HEAD > "$run/commit"

if ! python3 -c 'from datetime import date; import sys; from clipping_v2.edition import business_day; sys.exit(0 if business_day(date.fromisoformat(sys.argv[1])) else 3)' "$day"; then
  echo "Dia fora do calendário de homologação" >&2
  exit 3
fi

if [[ "$mode" == collect || "$mode" == reconcile ]]; then
  status=0
  python3 -m clipping_v2 collect --catalog clipping_v2/staging_sources.json \
    --state "$root/feeds.sqlite" --budget 55 --timeout 8 > "$run/collection.json" || status=$?
  cp -- "$run/collection.json" "$run/latest.json"
  mv -f -- "$run/latest.json" "$root/collection.json"
  if (( status != 0 )); then exit "$status"; fi
fi

if [[ "$mode" != collect ]]; then
  python3 -m clipping_v2 edition --date "$day" --report "$root/collection.json" \
    --site "$root/site" | tee "$run/publication.json"
  if [[ -n "$url" ]]; then
    python3 -m clipping_v2.probe "$url" "$day" | tee "$run/probe.json"
  fi
fi
