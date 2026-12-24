#
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
#

run_tests() {
  pipenv run coverage run -m pytest -s -v --asyncio-mode=strict classquiz/tests
}

stop() {
  docker container stop test_redis
  docker container stop test_meili
  docker container stop classquiz_db
  docker container rm classquiz_db > /dev/null 2>&1 || true
}

init() {
  mkdir -p /tmp/storage
  # GitHub-hosted runners ship a system Postgres that can already be bound
  # to :5432 (or holding onto it from a previous service unit), which makes
  # our container exit immediately on startup instead of just being slow.
  sudo systemctl stop postgresql > /dev/null 2>&1 || true
  docker run --rm -d -p 6379:6379 --name test_redis redis:alpine
  docker run -it --rm -d -p 7700:7700 --name test_meili getmeili/meilisearch:v0.28.0
  docker volume create classquiz_db_data
  # Pinned: postgres:latest moved to a 18+ layout that rejects this old-style
  # volume mount outright ("PostgreSQL data in: /var/lib/postgresql/data
  # (unused mount/volume)"), crashing the container before it ever starts.
  docker run --name classquiz_db -p 5432:5432 -d -e POSTGRES_PASSWORD=mysecretpassword -v classquiz_db_data:/var/lib/postgresql/data -e POSTGRES_DB=classquiz postgres:15
  wait_for_postgres
  pipenv run alembic upgrade head
}

wait_for_postgres() {
  for i in $(seq 1 60); do
    if ! docker inspect -f '{{.State.Running}}' classquiz_db 2>/dev/null | grep -q true; then
      echo "classquiz_db container is not running; logs:" >&2
      docker logs classquiz_db >&2
      exit 1
    fi
    if docker exec classquiz_db pg_isready -U postgres >/dev/null 2>&1; then
      echo "Postgres is ready (after ${i}s)"
      return 0
    fi
    sleep 1
  done
  echo "Postgres did not become ready in time; container logs:" >&2
  docker logs classquiz_db >&2
  exit 1
}

case $1 in
+) init ;;
-) stop ;;
a)
  docker volume rm classquiz_db_data
  init
  run_tests
  test_status=$?
  stop
  exit "$test_status"
  ;;
prepare)
  stop
  docker volume rm classquiz_db_data
  init
  ;;
*)
  echo "Invalid option: -$OPTARG" >&2
  exit 1
  ;;
esac
