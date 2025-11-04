import boto3
from boto3.dynamodb.conditions import Key
import sys
import json
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs
import argparse
from decimal import Decimal


# (P-Req D) Use ONLY standard http.server. No Flask/FastAPI.

# --- Helper functions (copied from query_papers.py) ---
class DecimalEncoder(json.JSONEncoder):
    """Helper to convert DynamoDB Decimals to floats for JSON."""

    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super(DecimalEncoder, self).default(o)


def get_dynamodb_resource(region="us-west-2"):
    """
    Get the DynamoDB resource.
    Assumes IAM role is attached when running on EC2.
    """
    try:
        # (P-Req E) On EC2, this will use the attached IAM role
        return boto3.resource('dynamodb', region_name=region)
    except Exception as e:
        print(f"Error creating DynamoDB resource: {e}", file=sys.stderr)
        return None


# (P-Req D) Global table object to be initialized on start
DYNAMO_TABLE = None


# --- 5 Query functions (adapted for API server) ---

def query_recent_in_category(category, limit=20):
    try:
        response = DYNAMO_TABLE.query(
            KeyConditionExpression=Key('PK').eq(f'CATEGORY#{category}'),
            ScanIndexForward=False,
            Limit=limit
        )
        return response.get('Items', [])
    except Exception as e:
        # (FIX) If the query fails, log the real error and return None
        print(f"Error in query_recent_in_category: {e}", file=sys.stderr)
        return None  # Return None on error


def query_papers_by_author(author_name):
    try:
        response = DYNAMO_TABLE.query(
            IndexName='AuthorIndex',
            KeyConditionExpression=Key('GSI1PK').eq(f'AUTHOR#{author_name}'),
            ScanIndexForward=False
        )
        return response.get('Items', [])
    except Exception as e:
        print(f"Error in query_papers_by_author: {e}", file=sys.stderr)
        return None


def get_paper_by_id(arxiv_id):
    try:
        response = DYNAMO_TABLE.query(
            IndexName='PaperIdIndex',
            KeyConditionExpression=Key('GSI2PK').eq(f'PAPER#{arxiv_id}')
        )
        return response.get('Items', [None])[0]
    except Exception as e:
        print(f"Error in get_paper_by_id: {e}", file=sys.stderr)
        return None


def query_papers_in_date_range(category, start_date, end_date):
    try:
        start_sk = f"{start_date}#"
        end_sk = f"{end_date}#zzzzzzz"
        response = DYNAMO_TABLE.query(
            KeyConditionExpression=(
                    Key('PK').eq(f'CATEGORY#{category}') &
                    Key('SK').between(start_sk, end_sk)
            )
        )
        return response.get('Items', [])
    except Exception as e:
        print(f"Error in query_papers_in_date_range: {e}", file=sys.stderr)
        return None


def query_papers_by_keyword(keyword, limit=20):
    try:
        response = DYNAMO_TABLE.query(
            IndexName='KeywordIndex',
            KeyConditionExpression=Key('GSI3PK').eq(f'KEYWORD#{keyword.lower()}'),
            ScanIndexForward=False,
            Limit=limit
        )
        return response.get('Items', [])
    except Exception as e:
        print(f"Error in query_papers_by_keyword: {e}", file=sys.stderr)
        return None


# --- End of Query Functions ---


class APIServer(BaseHTTPRequestHandler):
    """
    (P-Req D) The main HTTP request handler.
    """

    def _send_response(self, status_code, data):
        """Helper function to send a JSON response."""
        self.send_response(status_code)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        output = json.dumps(data, indent=2, cls=DecimalEncoder)
        self.wfile.write(output.encode('utf-8'))

    def _parse_path_and_query(self):
        """Helper function to parse URL path and query params."""
        parsed_path = urlparse(self.path)
        path_parts = parsed_path.path.strip('/').split('/')
        query_params = parse_qs(parsed_path.query)
        return path_parts, query_params

    def do_GET(self):
        """
        (P-Req D) Handles all GET requests and routes them.
        """
        print(f"GET request: {self.path}")

        try:
            parts, params = self._parse_path_and_query()

            # --- (P-Req D) Endpoint 1: /papers/recent?category=...&limit=...
            if len(parts) == 2 and parts[0] == 'papers' and parts[1] == 'recent':
                category = params.get('category', [None])[0]
                limit = int(params.get('limit', [20])[0])
                if not category:
                    self._send_response(400, {"error": "Missing 'category' query parameter"})
                    return

                results = query_recent_in_category(category, limit)
                # (FIX) Check if query failed before calling len()
                if results is None:
                    self._send_response(500, {"error": "Internal Server Error",
                                              "message": "Failed to query database. Check server.log on EC2."})
                    return
                self._send_response(200, {"category": category, "papers": results, "count": len(results)})

            # --- (P-Req D) Endpoint 2: /papers/author/{author_name}
            elif len(parts) == 3 and parts[0] == 'papers' and parts[1] == 'author':
                author_name = parts[2].replace('%20', ' ')
                results = query_papers_by_author(author_name)
                # (FIX) Check if query failed
                if results is None:
                    self._send_response(500, {"error": "Internal Server Error",
                                              "message": "Failed to query database. Check server.log on EC2."})
                    return
                self._send_response(200, {"author": author_name, "papers": results, "count": len(results)})

            # --- (P-Z) Endpoint 3: /papers/{arxiv_id}
            elif len(parts) == 2 and parts[0] == 'papers':
                arxiv_id = parts[1]
                result = get_paper_by_id(arxiv_id)
                if result is None:  # Handle both "not found" and "query failed"
                    self._send_response(404, {"error": f"Paper {arxiv_id} not found or query failed"})
                else:
                    self._send_response(200, result)

            # --- (P-Req D) Endpoint 4: /papers/search?category=...&start=...&end=...
            elif len(parts) == 2 and parts[0] == 'papers' and parts[1] == 'search':
                category = params.get('category', [None])[0]
                start_date = params.get('start', [None])[0]
                end_date = params.get('end', [None])[0]
                if not all([category, start_date, end_date]):
                    self._send_response(400, {"error": "Missing 'category', 'start', or 'end' parameter"})
                    return

                results = query_papers_in_date_range(category, start_date, end_date)
                # (FIX) Check if query failed
                if results is None:
                    self._send_response(500, {"error": "Internal Server Error",
                                              "message": "Failed to query database. Check server.log on EC2."})
                    return
                self._send_response(200, {"category": category, "start": start_date, "end": end_date, "papers": results,
                                          "count": len(results)})

            # --- (P-Req D) Endpoint 5: /papers/keyword/{keyword}?limit=...
            elif len(parts) == 3 and parts[0] == 'papers' and parts[1] == 'keyword':
                keyword = parts[2]
                limit = int(params.get('limit', [20])[0])
                results = query_papers_by_keyword(keyword, limit)
                # (FIX) Check if query failed
                if results is None:
                    self._send_response(500, {"error": "Internal Server Error",
                                              "message": "Failed to query database. Check server.log on EC2."})
                    return
                self._send_response(200, {"keyword": keyword, "papers": results, "count": len(results)})

            else:
                self._send_response(404, {"error": "Not Found", "path": self.path})

        except Exception as e:
            print(f"Server Error: {e}", file=sys.stderr)
            self._send_response(500, {"error": "Internal Server Error", "message": str(e)})


def run_server(port, table_name, region):
    """
    Initializes the DynamoDB connection and starts the server.
    """
    global DYNAMO_TABLE

    dynamodb = get_dynamodb_resource(region)
    if dynamodb is None:
        print("Failed to initialize DynamoDB resource. Exiting.", file=sys.stderr)
        sys.exit(1)

    DYNAMO_TABLE = dynamodb.Table(table_name)
    print(f"Successfully connected to DynamoDB table: {table_name}")

    try:
        server_address = ('', port)
        httpd = HTTPServer(server_address, APIServer)
        print(f"Starting server on http://localhost:{port}...")
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server...")
        httpd.server_close()
    except OSError as e:
        print(f"Error: Could not bind to port {port}. {e}", file=sys.stderr)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="DynamoDB ArXiv API Server")
    parser.add_argument("port", type=int, default=8080, nargs='?', help="Port to run the server on (default: 8080)")
    parser.add_argument("--table", default="arxiv-papers", help="DynamoDB table name")
    parser.add_argument("--region", default="us-west-2", help="AWS region")
    args = parser.parse_args()

    run_server(args.port, args.table, args.region)

