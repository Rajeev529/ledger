#!/bin/bash
# Runs during Vercel's build step (@vercel/static-build).
# Installs deps, applies migrations, and collects static files.
echo "Building the project..."
pip install --break-system-packages -r requirements.txt

echo "Running migrations..."
python3 manage.py migrate --noinput

echo "Collecting static files..."
python3 manage.py collectstatic --noinput --clear
