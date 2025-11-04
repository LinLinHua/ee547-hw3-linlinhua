#!/bin/bash
# (Part E) Runs the full build, load, and test cycle.

# (FIX 1) Clean up old volumes to prevent "relation already exists" error.
echo "Cleaning up old data volumes..."
docker-compose down -v

# (P-Req E) Call build.sh
./build.sh

# (P-Req E) Call run.sh (which now runs queries.py correctly)
./run.sh

echo ""
echo "Testing all queries..."

# (FIX 2) Add required --host, --user, --password args to the loop
for i in {1..10}; do
    docker-compose run --rm app python queries.py \
        --query Q$i \
        --dbname transit \
        --format json \
        --host db \
        --user transit \
        --password transit123
done

echo "Cleaning up..."
docker-compose down -v