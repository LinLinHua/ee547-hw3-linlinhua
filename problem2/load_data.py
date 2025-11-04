import boto3
from boto3.dynamodb.conditions import Key
import sys
import argparse
import json
import re
import time
from collections import Counter
from decimal import Decimal  # Use Decimal for JSON floats

# (P-Req B) Stopwords list provided in the assignment
STOPWORDS = {
    'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
    'of', 'with', 'by', 'from', 'up', 'about', 'into', 'through', 'during',
    'is', 'are', 'was', 'were', 'be', 'been', 'being', 'have', 'has', 'had',
    'do', 'does', 'did', 'will', 'would', 'could', 'should', 'may', 'might',
    'can', 'this', 'that', 'these', 'those', 'we', 'our', 'use', 'using',
    'based', 'approach', 'method', 'paper', 'propose', 'proposed', 'show'
}


def get_dynamodb_client(region):
    """
    Initializes the Boto3 DynamoDB client.
    (P-Req) Use only boto3
    """
    try:
        return boto3.client('dynamodb', region_name=region)
    except Exception as e:
        print(f"Error creating DynamoDB client: {e}", file=sys.stderr)
        sys.exit(1)


def extract_keywords(abstract):
    """
    (P-Req B) Extracts keywords from the abstract.
    - Lowercase
    - Alphanumeric only (min 3 chars)
    - Remove stopwords
    - Return top 10 most frequent
    """
    words = re.findall(r'\b[a-z]{3,}\b', abstract.lower())
    filtered_words = [word for word in words if word not in STOPWORDS]
    # Get top 10 most common
    top_10_keywords = [word for word, count in Counter(filtered_words).most_common(10)]
    return top_10_keywords


def create_arxiv_table(client, table_name):
    """
    (P-Req B) Creates the DynamoDB table and GSIs.
    (P-Req A) This is our Schema Design
    """
    print(f"Creating DynamoDB table: {table_name}")
    try:
        # (P-Req A) Main Table Partition Key (PK) and Sort Key (SK)
        client.create_table(
            TableName=table_name,
            KeySchema=[
                {'AttributeName': 'PK', 'KeyType': 'HASH'},  # Partition Key
                {'AttributeName': 'SK', 'KeyType': 'RANGE'}  # Sort Key
            ],
            AttributeDefinitions=[
                {'AttributeName': 'PK', 'AttributeType': 'S'},
                {'AttributeName': 'SK', 'AttributeType': 'S'},
                {'AttributeName': 'GSI1PK', 'AttributeType': 'S'},
                {'AttributeName': 'GSI1SK', 'AttributeType': 'S'},
                {'AttributeName': 'GSI2PK', 'AttributeType': 'S'},
                {'AttributeName': 'GSI2SK', 'AttributeType': 'S'},
                {'AttributeName': 'GSI3PK', 'AttributeType': 'S'},
                {'AttributeName': 'GSI3SK', 'AttributeType': 'S'}
            ],
            # (P-Req A) Create 3 GSIs to support all 5 access patterns
            GlobalSecondaryIndexes=[
                {
                    # (P-Req A) GSI-1: For Query 2 (By Author)
                    'IndexName': 'AuthorIndex',
                    'KeySchema': [
                        {'AttributeName': 'GSI1PK', 'KeyType': 'HASH'},  # GSI1PK = AUTHOR#{author_name}
                        {'AttributeName': 'GSI1SK', 'KeyType': 'RANGE'}  # GSI1SK = {date}#{id}
                    ],
                    'Projection': {'ProjectionType': 'INCLUDE',
                                   'NonKeyAttributes': ['arxiv_id', 'title', 'published_date']},
                    'ProvisionedThroughput': {'ReadCapacityUnits': 5, 'WriteCapacityUnits': 5}
                },
                {
                    # (P-Req A) GSI-2: For Query 3 (By ArXiv ID)
                    'IndexName': 'PaperIdIndex',
                    'KeySchema': [
                        {'AttributeName': 'GSI2PK', 'KeyType': 'HASH'},  # GSI2PK = PAPER#{id}
                        {'AttributeName': 'GSI2SK', 'KeyType': 'RANGE'}  # GSI2SK = PAPER#{id}
                    ],
                    'Projection': {'ProjectionType': 'ALL'},  # Get full paper details
                    'ProvisionedThroughput': {'ReadCapacityUnits': 5, 'WriteCapacityUnits': 5}
                },
                {
                    # (P-Req A) GSI-3: For Query 5 (By Keyword)
                    'IndexName': 'KeywordIndex',
                    'KeySchema': [
                        {'AttributeName': 'GSI3PK', 'KeyType': 'HASH'},  # GSI3PK = KEYWORD#{kw}
                        {'AttributeName': 'GSI3SK', 'KeyType': 'RANGE'}  # GSI3SK = {date}#{id}
                    ],
                    'Projection': {'ProjectionType': 'INCLUDE',
                                   'NonKeyAttributes': ['arxiv_id', 'title', 'published_date']},
                    'ProvisionedThroughput': {'ReadCapacityUnits': 5, 'WriteCapacityUnits': 5}
                }
            ],
            ProvisionedThroughput={'ReadCapacityUnits': 5, 'WriteCapacityUnits': 5}
        )
        # Wait for the table to be created
        print("Waiting for table to become active...")
        client.get_waiter('table_exists').wait(TableName=table_name)
        print("Table created successfully.")
    except client.exceptions.ResourceInUseException:
        print(f"Table '{table_name}' already exists. Skipping creation.")
    except Exception as e:
        print(f"Error creating table: {e}", file=sys.stderr)
        sys.exit(1)


def batch_write_items(client, table_name, items):
    """
    (P-Req B) Uses batch_write_item for efficient loading.
    """
    batch_size = 25  # DynamoDB max batch size
    for i in range(0, len(items), batch_size):
        batch = items[i:i + batch_size]
        request_items = {
            table_name: [{'PutRequest': {'Item': item}} for item in batch]
        }
        try:
            response = client.batch_write_item(RequestItems=request_items)
            # (P-Req B) Handle unprocessed items (simplified retry)
            while 'UnprocessedItems' in response and response['UnprocessedItems']:
                print(f"Retrying {len(response['UnprocessedItems'])} unprocessed items...")
                time.sleep(2)
                response = client.batch_write_item(RequestItems=response['UnprocessedItems'])
        except Exception as e:
            print(f"Error during batch write: {e}", file=sys.stderr)
            print(f"Failed batch: {json.dumps(batch, indent=2)}", file=sys.stderr)


def load_papers(json_path):
    """
    (P-Req B) Loads papers from the HW#1 JSON file output.
    """
    print(f"Loading papers from {json_path}...")
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            # Load JSON, converting floats to Decimal for DynamoDB
            return json.load(f, parse_float=Decimal)
    except FileNotFoundError:
        print(f"Error: {json_path} not found.", file=sys.stderr)
        sys.exit(1)
    except json.JSONDecodeError:
        print(f"Error: Could not decode JSON from {json_path}.", file=sys.stderr)
        sys.exit(1)


def prepare_dynamodb_items(papers):
    """
    (P-Req B) Denormalizes (fans-out) paper data into multiple
    DynamoDB items based on our schema design.
    """
    print("Extracting keywords and denormalizing items...")
    items_to_write = []
    # (P-Req B) Used for reporting stats
    item_count_stats = {'category': 0, 'author': 0, 'paper_id': 0, 'keyword': 0}

    for paper in papers:
        # Skip papers with missing core data
        if 'arxiv_id' not in paper or 'published' not in paper:
            continue

        arxiv_id = paper['arxiv_id']
        published_full = paper['published']  # Full ISO timestamp
        published_date = published_full.split('T')[0]  # Just YYYY-MM-DD

        # (P-Req A) Create a "full" paper item for direct lookups
        full_paper_data = {
            'arxiv_id': {'S': arxiv_id},
            'title': {'S': paper.get('title', 'N/A')},
            'authors': {'L': [{'S': author} for author in paper.get('authors', [])]},
            'abstract': {'S': paper.get('abstract', '')},
            'published_full': {'S': published_full},
            'categories_list': {'L': [{'S': cat} for cat in paper.get('categories', [])]}
        }

        # (P-Req A) Create a "lite" paper item for GSI projections (to save cost)
        lite_paper_data = {
            'arxiv_id': {'S': arxiv_id},
            'title': {'S': paper.get('title', 'N/A')},
            'published_date': {'S': published_date},
        }

        # --- (P-Req B) Denormalization: Create 4 item types ---

        # 1. Category Item (for Query 1 & 4)
        for category in paper.get('categories', []):
            item = {
                'PK': {'S': f"CATEGORY#{category}"},
                'SK': {'S': f"{published_date}#{arxiv_id}"},  # Composite key
                **full_paper_data  # Store full data
            }
            items_to_write.append(item)
            item_count_stats['category'] += 1

        # 2. Author Item (for Query 2)
        for author in paper.get('authors', []):
            item = {
                'PK': {'S': f"AUTHOR_ITEM#{author}#{arxiv_id}"},  # Unique PK
                'SK': {'S': "PAPER"},
                'GSI1PK': {'S': f"AUTHOR#{author}"},
                'GSI1SK': {'S': f"{published_date}#{arxiv_id}"},  # Sort by date
                **lite_paper_data  # Store lite data
            }
            items_to_write.append(item)
            item_count_stats['author'] += 1

        # 3. Paper ID Item (for Query 3)
        id_item = {
            'PK': {'S': f"PAPER_ITEM#{arxiv_id}"},  # Unique PK
            'SK': {'S': "PAPER"},
            'GSI2PK': {'S': f"PAPER#{arxiv_id}"},
            'GSI2SK': {'S': f"PAPER#{arxiv_id}"},
            **full_paper_data  # Store full data
        }
        items_to_write.append(id_item)
        item_count_stats['paper_id'] += 1

        # 4. Keyword Item (for Query 5)
        keywords = extract_keywords(paper.get('abstract', ''))
        for keyword in keywords:
            item = {
                'PK': {'S': f"KEYWORD_ITEM#{keyword}#{arxiv_id}"},  # Unique PK
                'SK': {'S': "PAPER"},
                'GSI3PK': {'S': f"KEYWORD#{keyword}"},
                'GSI3SK': {'S': f"{published_date}#{arxiv_id}"},  # Sort by date
                **lite_paper_data  # Store lite data
            }
            items_to_write.append(item)
            item_count_stats['keyword'] += 1

    return items_to_write, item_count_stats


def main():
    # (P-Req B) Setup command-line arguments
    parser = argparse.ArgumentParser(description="Load ArXiv papers into DynamoDB.")
    parser.add_argument("papers_json_path", help="Path to the papers.json file (from HW1)")
    parser.add_argument("table_name", help="Name of the DynamoDB table to create/use")
    parser.add_argument("--region", default="us-west-2", help="AWS region (default: us-west-2)")
    args = parser.parse_args()

    client = get_dynamodb_client(args.region)

    # 1. Create table and GSIs
    create_arxiv_table(client, args.table_name)

    # 2. Load papers from JSON
    papers = load_papers(args.papers_json_path)
    if not papers:
        print("No papers found to load.")
        return

    num_papers = len(papers)

    # 3. Denormalize items
    items, stats = prepare_dynamodb_items(papers)
    num_items = len(items)

    # 4. Batch write to DynamoDB
    print(f"Writing {num_items} items to DynamoDB in batches...")
    batch_write_items(client, args.table_name, items)

    # 5. (P-Req B) Report statistics
    denormalization_factor = num_items / num_papers if num_papers > 0 else 0
    print("\n--- Data Loading Complete ---")
    print(f"Loaded {num_papers} papers")
    print(f"Created {num_items} DynamoDB items (denormalized)")
    print(f"Denormalization factor: {denormalization_factor:.1f}x")
    print("\nStorage breakdown:")
    print(f"  - Category items: {stats['category']} ({stats['category'] / num_papers:.1f} per paper avg)")
    print(f"  - Author items:   {stats['author']} ({stats['author'] / num_papers:.1f} per paper avg)")
    print(f"  - Keyword items:  {stats['keyword']} ({stats['keyword'] / num_papers:.1f} per paper avg)")
    print(f"  - Paper ID items: {stats['paper_id']} ({stats['paper_id'] / num_papers:.1f} per paper)")


if __name__ == "__main__":
    main()

