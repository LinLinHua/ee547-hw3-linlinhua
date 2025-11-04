#!/bin/bash
# (Part E) Runs the data loading and sample queries.

echo "Starting PostgreSQL..."
docker-compose up -d db

echo "Waiting for database..."
sleep 3

echo "Loading data..."
# (P-Req E) Pass all args to load_data.py
docker-compose run --rm app python load_data.py \
    --host db --dbname transit --user transit --password transit123 --datadir /app/data

echo ""
echo "Running sample queries..."

# (FIX) Added required --host, --user, --password args
docker-compose run --rm app python queries.py \
    --query Q1 --dbname transit \
    --host db --user transit --password transit123

# (FIX) Added required --host, --user, --password args
docker-compose run --rm app python queries.py \
    --query Q3 --dbname transit \
    --host db --user transit --password transit123

