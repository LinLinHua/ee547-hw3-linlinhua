# EE 547 - Homework 3

## Author
* **Name:** Lin-Lin Hua
* **Email:** linlinhu@usc.edu

## How to Run
Instructions follow the assignment specifications.

### Problem 1: Metro Transit (PostgreSQL)
1.  Navigate to the `problem1/` directory:
    ```bash
    cd problem1
    ```
2.  Ensure Docker Desktop is running.
3.  Make scripts executable (one-time setup):
    ```bash
    chmod +x *.sh
    ```
4.  Run the full test script:
    ```bash
    ./test.sh
    ```
This script will clean up old volumes, build all containers, load the data, run all 10 queries, and shut down.

### Problem 2: ArXiv Papers (DynamoDB)
This problem requires valid AWS credentials configured locally and an active EC2 instance.

1.  **Configure Local AWS CLI:**
    ```bash
    aws configure
    ```
    (Use an IAM User with `AmazonDynamoDBFullAccess` and set the default region to `us-west-2`).

2.  **Create & Load Table:**
    Place `papers.json` (from HW1) in the `problem2/` directory. Then run:
    ```bash
    python load_data.py papers.json arxiv-papers --region us-west-2
    ```

3.  **Deploy to EC2:**
    (This assumes you have launched an EC2 instance, attached the correct IAM Role, and configured the Security Group for ports 22 and 8080).
    ```bash
    ./deploy.sh [problem2/ee547-hw3-key.pem] [18.215.180.175]
    ```

4.  **Test the Live API:**
    ```bash
    curl "http://[18.215.180.175]:8080/papers/recent?category=cs.LG"
    ```

## AWS Region
* **AWS region used for Problem 2:** `us-west-2` (Oregon)
* This is hardcoded in all Python scripts (`load_data.py`, `query_papers.py`, `api_server.py`) for consistency between the local loading process and the EC2 API server.

## Key Design Decisions & Trade-offs

* **Problem 1 (PostgreSQL):** I chose to use **Natural Keys** (e.g., `line_name`, `stop_name`) as primary keys instead of surrogate `SERIAL` keys.
    * **Trade-off:** This made data loading from the CSVs *much simpler* as it didn't require mapping names to IDs. However, it forced me to add special logic (using a temp table and `DISTINCT ON`) to handle duplicates found in `stops.csv`, which made the loading script slightly more complex.

* **Problem 2 (DynamoDB):** I implemented a **"fan-out" denormalization strategy**, storing multiple item types (Category, Author, Keyword, Paper) for a single paper.
    * **Trade-off:** This creates **significantly higher storage costs and write complexity** (one paper becomes 15+ items). In exchange, we get **extremely fast, low-cost, single-digit-millisecond reads** for all 5 required access patterns, which is the primary goal of a high-performance API.