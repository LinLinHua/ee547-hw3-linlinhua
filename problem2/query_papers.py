import boto3
from boto3.dynamodb.conditions import Key
import sys
import argparse
import json
import time
from decimal import Decimal


# (P-Req C) Implement all 5 query access patterns

class DecimalEncoder(json.JSONEncoder):
    """
    Helper class to convert DynamoDB Decimal objects to floats for JSON.
    """

    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super(DecimalEncoder, self).default(o)


def get_dynamodb_resource(region):
    """
    Initialize Boto3 DynamoDB resource.
    Resource API (Table) is cleaner for queries.
    """
    try:
        # (P-Req) Use only boto3
        return boto3.resource('dynamodb', region_name=region)
    except Exception as e:
        print(f"Error creating DynamoDB resource: {e}", file=sys.stderr)
        sys.exit(1)


def format_output(query_type, params, results, exec_time):
    """
    (P-Req C) Formats the output as JSON as required by the prompt.
    """
    output = {
        "query_type": query_type,
        "parameters": params,
        "results": results,
        "count": len(results),
        "execution_time_ms": exec_time
    }
    # (P-Req C) Print JSON to stdout
    print(json.dumps(output, indent=2, cls=DecimalEncoder))


# --- (P-Req C) 5 Query Functions ---

def query_recent_in_category(table, category, limit=20):
    """
    (Query 1) Browse recent papers in category.
    Uses: Main table PK query with Sort Key descending.
    """
    try:
        response = table.query(
            # (P-Req A) Access Pattern 1: PK = CATEGORY#...
            KeyConditionExpression=Key('PK').eq(f'CATEGORY#{category}'),
            ScanIndexForward=False,  # False = Descending (most recent)
            Limit=limit
        )
        return response.get('Items', [])
    except Exception as e:
        print(f"Error querying recent papers: {e}", file=sys.stderr)
        return []


def query_papers_by_author(table, author_name):
    """
    (Query 2) Find all papers by author.
    Uses: GSI-1 (AuthorIndex) PK query.
    """
    try:
        response = table.query(
            # (P-Req A) Access Pattern 2: GSI1PK = AUTHOR#...
            IndexName='AuthorIndex',
            KeyConditionExpression=Key('GSI1PK').eq(f'AUTHOR#{author_name}'),
            ScanIndexForward=False  # Sort by date
        )
        return response.get('Items', [])
    except Exception as e:
        print(f"Error querying by author: {e}", file=sys.stderr)
        return []


def get_paper_by_id(table, arxiv_id):
    """
    (Query 3) Get specific paper by ID.
    Uses: GSI-2 (PaperIdIndex) for direct lookup.
    """
    try:
        response = table.query(
            # (P-Req A) Access Pattern 3: GSI2PK = PAPER#...
            IndexName='PaperIdIndex',
            KeyConditionExpression=Key('GSI2PK').eq(f'PAPER#{arxiv_id}')
        )
        # GSI2PK is unique, so just return the first (and only) item
        return response.get('Items', [None])[0]
    except Exception as e:
        print(f"Error getting paper by ID: {e}", file=sys.stderr)
        return None


def query_papers_in_date_range(table, category, start_date, end_date):
    """
    (Query 4) Papers in category within date range.
    Uses: Main table with composite sort key range query.
    """
    try:
        # (P-Req A) Access Pattern 4: PK = CATEGORY#... and SK between dates
        start_sk = f"{start_date}#"
        end_sk = f"{end_date}#zzzzzzz"  # zzzzz ensures we include all items on the end_date

        response = table.query(
            KeyConditionExpression=(
                    Key('PK').eq(f'CATEGORY#{category}') &
                    Key('SK').between(start_sk, end_sk)
            )
        )
        return response.get('Items', [])
    except Exception as e:
        print(f"Error querying by date range: {e}", file=sys.stderr)
        return []


def query_papers_by_keyword(table, keyword, limit=20):
    """
    (Query 5) Papers containing keyword.
    Uses: GSI-3 (KeywordIndex) PK query.
    """
    try:
        response = table.query(
            # (P-Req A) Access Pattern 5: GSI3PK = KEYWORD#...
            IndexName='KeywordIndex',
            KeyConditionExpression=Key('GSI3PK').eq(f'KEYWORD#{keyword.lower()}'),
            ScanIndexForward=False,  # Sort by date
            Limit=limit
        )
        return response.get('Items', [])
    except Exception as e:
        print(f"Error querying by keyword: {e}", file=sys.stderr)
        return []


def main():
    # (P-Req C) Use argparse and subparsers for the 5 commands
    parser = argparse.ArgumentParser(description="Query ArXiv papers from DynamoDB.")
    parser.add_argument("--table", default="arxiv-papers", help="DynamoDB table name")
    parser.add_argument("--region", default="us-west-2", help="AWS region")

    subparsers = parser.add_subparsers(dest="command", required=True, help="Query type")

    # (P-Req C) Query 1: recent
    recent_parser = subparsers.add_parser("recent", help="Get recent papers by category")
    recent_parser.add_argument("category", help="Paper category (e.g., cs.LG)")
    recent_parser.add_argument("--limit", type=int, default=20, help="Number of papers to return")

    # (P-Req C) Query 2: author
    author_parser = subparsers.add_parser("author", help="Get papers by author name")
    author_parser.add_argument("author_name", help="Author's name (e.g., 'Author One')")

    # (P-Req C) Query 3: get
    get_parser = subparsers.add_parser("get", help="Get a specific paper by ArXiv ID")
    get_parser.add_argument("arxiv_id", help="ArXiv ID (e.g., 2301.12345)")

    # (P-Req C) Query 4: daterange
    range_parser = subparsers.add_parser("daterange", help="Get papers in a category within a date range")
    range_parser.add_argument("category", help="Paper category (e.g., cs.LG)")
    range_parser.add_argument("start_date", help="Start date (YYYY-MM-DD)")
    range_parser.add_argument("end_date", help="End date (YYYY-MM-DD)")

    # (P-Req C) Query 5: keyword
    keyword_parser = subparsers.add_parser("keyword", help="Get recent papers by keyword")
    keyword_parser.add_argument("keyword", help="Keyword to search")
    keyword_parser.add_argument("--limit", type=int, default=20, help="Number of papers to return")

    args = parser.parse_args()

    dynamodb = get_dynamodb_resource(args.region)
    table = dynamodb.Table(args.table)

    start_time = time.time()
    results = []
    params = vars(args).copy()

    try:
        if args.command == "recent":
            results = query_recent_in_category(table, args.category, args.limit)

        elif args.command == "author":
            results = query_papers_by_author(table, args.author_name)

        elif args.command == "get":
            result = get_paper_by_id(table, args.arxiv_id)
            results = [result] if result else []  # Standardize as a list

        elif args.command == "daterange":
            results = query_papers_in_date_range(table, args.category, args.start_date, args.end_date)

        elif args.command == "keyword":
            results = query_papers_by_keyword(table, args.keyword, args.limit)

    except Exception as e:
        print(f"An unexpected error occurred: {e}", file=sys.stderr)

    exec_time_ms = (time.time() - start_time) * 1000

    # Clean up params for output
    params.pop('table', None)
    params.pop('region', None)
    params.pop('command', None)

    format_output(args.command, params, results, exec_time_ms)


if __name__ == "__main__":
    main()

