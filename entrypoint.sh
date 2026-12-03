#!/bin/sh
set -eu

# The web container prepares static files and the schema; the worker skips it.
if [ "${SKIP_SETUP:-0}" != "1" ]; then
    echo "Collecting static files…"
    python manage.py collectstatic --noinput

    echo "Applying database migrations…"
    python manage.py migrate --noinput

    # Seed the demo content once, on an empty database, when requested.
    if [ "${LOAD_FIXTURES:-0}" = "1" ]; then
        users=$(python -c "import django; django.setup(); from django.contrib.auth import get_user_model; print(get_user_model().objects.count())")
        if [ "$users" = "0" ]; then
            echo "Loading demo data…"
            python manage.py loaddata fixtures/legacy_data.json
        fi
    fi
fi

exec "$@"
