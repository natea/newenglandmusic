#!/usr/bin/env bash
# builds the site on the host (render runs this as its build command).
# exit on error
set -o errexit

pip install -r requirements.txt

# the tests run in github actions (.github/workflows/django.yml), and render
# only deploys a commit once they pass -- so they don't run here, where they
# would need to create a test database on the production postgres server.
# the stylesheet: tailwind's standalone program (no node.js), fetched at its pinned version
# (TAILWIND_CLI_VERSION in settings), builds styles/site.css into core/static/core/css/site.css
python manage.py tailwind build
python manage.py collectstatic --no-input
# render's free plan has no pre-deploy command, so migrate here. a failed
# migration fails the build, so the new code isn't deployed.
python manage.py migrate --no-input
