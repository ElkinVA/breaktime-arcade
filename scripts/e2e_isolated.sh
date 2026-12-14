#!/usr/bin/env bash
# Disposable isolated browser-E2E stack (LR-3 option B).
#
# Only the dedicated ba-e2e compose project is ever created or removed here.
# The dev-lite project (breaktime-arcade) and its volumes are never touched.
# Requires Docker Compose >= 2.24 for the `!override` merge tag.
set -euo pipefail

PROJECT="ba-e2e"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

COMPOSE_FILES=(-f compose.yml -f compose.dev-lite.yml -f compose.e2e.yml)

guard_project() {
    if [[ "$PROJECT" != "ba-e2e" ]]; then
        echo "refusing unknown project: $PROJECT" >&2
        exit 1
    fi
}

compose() {
    docker compose -p "$PROJECT" "${COMPOSE_FILES[@]}" "$@"
}

usage() {
    cat >&2 <<'EOF'
usage: scripts/e2e_isolated.sh <up|seed|run|down|status> [pytest args...]

  up      recreate only the ba-e2e project volumes and start web+nginx
  seed    pack and import/publish Neon Snake and both Undercover games in ba-e2e
  run     run the full browser E2E suite against https://portal.test:8543
  down    remove only the ba-e2e project containers and volumes
  status  show ba-e2e project status
EOF
    exit 2
}

[[ $# -ge 1 ]] || usage
action="$1"
shift || true

guard_project

case "$action" in
    up)
        if [[ ! -f static/dist/app.css ]]; then
            echo "static/dist/app.css is missing; run 'make assets' first" >&2
            exit 1
        fi
        compose down -v --remove-orphans
        # zip-worker owns the real extraction queue used by `seed`; mailpit
        # keeps the dev e-mail sandbox available for account scenarios.
        compose up -d --wait --wait-timeout 240 web nginx zip-worker mailpit
        ;;
    seed)
        compose exec -T web python games-src/neon_snake/pack.py --output /tmp/neon_snake.zip
        compose exec -T web python manage.py seed_dev_game /tmp/neon_snake.zip \
            --genre arcade --genre-name-en Arcade --genre-name-ru Аркады
        compose exec -T web sh -c \
            'python games-src/whos_undercover/pack.py --output /tmp/whos_undercover.zip'
        compose exec -T web python manage.py seed_dev_game /tmp/whos_undercover.zip \
            --genre casual --genre-name-en Casual --genre-name-ru Казуальные
        compose exec -T web sh -c \
            'python games-src/whos_undercover_live/pack.py --output /tmp/whos_undercover_live.zip'
        compose exec -T web python manage.py seed_dev_game /tmp/whos_undercover_live.zip \
            --genre casual --genre-name-en Casual --genre-name-ru Казуальные
        ;;
    run)
        COMPOSE_PROJECT_NAME="$PROJECT" \
        BA_E2E=1 \
        BA_E2E_BASE_URL=https://portal.test:8543 \
            .venv/bin/python -m pytest tests/e2e -m e2e "$@"
        ;;
    down)
        compose down -v --remove-orphans
        ;;
    status)
        compose ps
        ;;
    *)
        usage
        ;;
esac
