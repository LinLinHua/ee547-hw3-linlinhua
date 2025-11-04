import psycopg2
import sys
import os
import argparse
import json
from datetime import time

# (Req P1-C) All queries must be in raw SQL. No ORMs.
# This dict holds all 10 required queries.
QUERIES = {
    "Q1": {
        "description": "List all stops on Route 20 in order",
        "sql": """
            SELECT
                s.stop_name,
                ls.sequence,
                ls.time_offset_minutes
            FROM line_stops ls
            JOIN lines l ON ls.line_name = l.line_name
            JOIN stops s ON ls.stop_name = s.stop_name
            WHERE l.line_name = 'Route 20'
            ORDER BY ls.sequence;
        """
    },
    "Q2": {
        "description": "Trips during morning rush (7-9 AM)",
        "sql": """
            SELECT
                t.trip_id,
                t.line_name,
                t.scheduled_departure
            FROM trips t
            WHERE EXTRACT(HOUR FROM t.scheduled_departure) >= 7
              AND EXTRACT(HOUR FROM t.scheduled_departure) < 9
            ORDER BY t.scheduled_departure, t.line_name;
        """
    },
    "Q3": {
        "description": "Transfer stops (stops on 2+ routes)",
        "sql": """
            SELECT
                stop_name,
                COUNT(DISTINCT line_name) AS line_count
            FROM line_stops
            GROUP BY stop_name
            HAVING COUNT(DISTINCT line_name) >= 2
            ORDER BY line_count DESC, stop_name;
        """
    },
    "Q4": {
        "description": "Complete route for trip T0001",
        "sql": """
            SELECT
                ls.sequence,
                s.stop_name
            FROM trips t
            JOIN line_stops ls ON t.line_name = ls.line_name
            JOIN stops s ON ls.stop_name = s.stop_name
            WHERE t.trip_id = 'T0001'
            ORDER BY ls.sequence;
        """
    },
    "Q5": {
        "description": "Routes serving both Wilshire / Veteran and Le Conte / Broxton",
        "sql": """
            SELECT line_name
            FROM line_stops
            WHERE stop_name IN ('Wilshire / Veteran', 'Le Conte / Broxton')
            GROUP BY line_name
            HAVING COUNT(DISTINCT stop_name) = 2;
        """
    },
    "Q6": {
        "description": "Average ridership by line",
        "sql": """
            SELECT
                t.line_name,
                AVG(se.passengers_on + se.passengers_off) AS avg_passengers
            FROM stop_events se
            JOIN trips t ON se.trip_id = t.trip_id
            GROUP BY t.line_name
            ORDER BY avg_passengers DESC;
        """
    },
    "Q7": {
        "description": "Top 10 busiest stops (most ons/offs)",
        "sql": """
            SELECT
                stop_name,
                SUM(passengers_on + passengers_off) AS total_activity
            FROM stop_events
            GROUP BY stop_name
            ORDER BY total_activity DESC
            LIMIT 10;
        """
    },
    "Q8": {
        "description": "Count delays by line (> 2 min late)",
        "sql": """
            SELECT
                t.line_name,
                COUNT(*) AS delay_count
            FROM stop_events se
            JOIN trips t ON se.trip_id = t.trip_id
            WHERE se.actual > se.scheduled + INTERVAL '2 minutes'
            GROUP BY t.line_name
            ORDER BY delay_count DESC;
        """
    },
    "Q9": {
        "description": "Trips with 3+ delayed stops (> 2 min late)",
        "sql": """
            SELECT
                trip_id,
                COUNT(*) AS delayed_stop_count
            FROM stop_events
            WHERE actual > scheduled + INTERVAL '2 minutes'
            GROUP BY trip_id
            HAVING COUNT(*) >= 3
            ORDER BY delayed_stop_count DESC;
        """
    },
    "Q10": {
        "description": "Stops with above-average boardings",
        "sql": """
            WITH stop_boardings AS (
                SELECT
                    stop_name,
                    SUM(passengers_on) AS total_boardings
                FROM stop_events
                GROUP BY stop_name
            )
            SELECT
                sb.stop_name,
                sb.total_boardings
            FROM stop_boardings sb
            WHERE sb.total_boardings > (SELECT AVG(total_boardings) FROM stop_boardings)
            ORDER BY sb.total_boardings DESC;
        """
    }
}


def get_db_connection(dbname, user, password, host):
    """Establishes connection to the PostgreSQL database."""
    try:
        return psycopg2.connect(
            dbname=dbname,
            user=user,
            password=password,
            host=host
        )
    except psycopg2.OperationalError as e:
        print(f"Error: Could not connect to database {dbname} at {host}.")
        print(str(e))
        sys.exit(1)


def run_query(conn, query_id, format):
    """Executes a single query and formats the output."""
    if query_id not in QUERIES:
        print(f"Error: Query '{query_id}' not found.")
        return

    query_info = QUERIES[query_id]
    description = query_info["description"]
    sql = query_info["sql"]

    # (Req P1-C) Output format must be JSON
    output = {
        "query": query_id,
        "description": description,
        "results": [],
        "count": 0
    }

    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            results = []

            # Check if there are results to fetch
            if cur.description:
                # Get column names from the cursor description
                colnames = [desc[0] for desc in cur.description]

                # Fetch all rows and format as a list of dicts
                for row in cur.fetchall():
                    results.append(dict(zip(colnames, row)))

            output["results"] = results
            output["count"] = len(results)

    except psycopg2.Error as e:
        print(f"Error executing {query_id}:\n{e}")
        conn.rollback()  # Rollback on error
        return

    # Print the final formatted output
    if format == 'json':
        # (Req P1-C) Pretty-print JSON
        print(json.dumps(output, indent=2, default=str))
    else:
        # Default text output for local debugging
        print(f"\n--- {query_id}: {description} ---")
        if output["count"] > 0:
            for i, row in enumerate(output["results"]):
                if i < 10:  # Print max 10 rows
                    print(row)
                elif i == 10:
                    print(f"... and {output['count'] - 10} more rows")
        print(f"Total rows: {output['count']}")


def main():
    # (Req P1-C) Script must support --query, --all, --format
    # (FIX) Added required DB connection args to match test.sh
    parser = argparse.ArgumentParser(description="Run SQL queries on the transit DB")

    # Query selection
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--query", help="Run a specific query (e.g., Q1)")
    group.add_argument("--all", action="store_true", help="Run all 10 queries")

    # Output format
    parser.add_argument("--format", choices=['json', 'text'], default='text', help="Output format")

    # (FIX) Add DB connection arguments
    parser.add_argument("--host", required=True, help="Database host")
    parser.add_argument("--dbname", required=True, help="Database name")
    parser.add_argument("--user", required=True, help="Database user")
    parser.add_argument("--password", required=True, help="Database password")

    args = parser.parse_args()

    # (Req P1) Use only psycopg2-binary
    conn = get_db_connection(args.dbname, args.user, args.password, args.host)
    if conn is None:
        sys.exit(1)

    if args.all:
        # Run all 10 queries
        for i in range(1, 11):
            query_id = f"Q{i}"
            run_query(conn, query_id, args.format)
    else:
        # Run the specific query
        run_query(conn, args.query, args.format)

    conn.close()


if __name__ == "__main__":
    main()

