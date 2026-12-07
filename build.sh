#!/usr/bin/env bash
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate

if [ "${SEED_DEMO:-}" = "True" ]; then
  python manage.py seed_demo
fi

if [ "${CREATE_MODERATOR:-}" = "True" ]; then
  python manage.py create_moderator
fi
