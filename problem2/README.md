# Problem 2: README - Analysis and Documentation

This document answers the analysis questions for Problem 2, as required by Part F.

## 1. Schema Design Decisions

### Why did you choose your partition key structure?

Our schema uses a **"fan-out" strategy** with a generic primary key (`PK`, `SK`). We don't have one single item per paper. Instead, we create multiple item types, each with a different `PK` structure, to serve a specific query.

* **`PK: CATEGORY#{category_name}`:** This groups all papers for a specific category (e.g., `CATEGORY#cs.LG`) together. Combined with an `SK` of `PUBLISHED#{timestamp}#{paper_id}`, this *perfectly* serves **Access Pattern 1 (Recent papers by category)** and **Pattern 4 (Papers by date range)** by using a simple `KeyConditionExpression` query.

* **`PK: PAPER#{arxiv_id}`:** This item acts as the "main" record. It allows for fast retrieval of a single paper's details by its ID, satisfying **Access Pattern 3 (Get paper by ID)**.

* **GSIs for other patterns:** For authors and keywords, a `PK` on the main table is inefficient. Therefore, we created separate Global Secondary Indexes (GSIs) to handle them.

### How many GSIs did you create and why?

We created **three GSIs** to support the remaining access patterns:

1.  **`AuthorIndex (GSI1)`:**
    * **Purpose:** Serves **Access Pattern 2 (Find papers by author)**.
    * **Structure:** `GSI1PK = AUTHOR#{author_name}`.
    * **Why:** This allows a fast query to find all items (papers) associated with a single author, no matter what category they are in.

2.  **`PaperIdIndex (GSI2)`:**
    * **Purpose:** Serves **Access Pattern 3 (Get paper by ID)**.
    * **Structure:** `GSI2PK = PAPER#{arxiv_id}`.
    * **Why:** This GSI *inverts* the main table's PK/SK. It provides a way to look up a paper's *main item* (the `CATEGORY#...` item) using only its ID. This is a common and efficient DynamoDB lookup pattern.

3.  **`KeywordIndex (GSI3)`:**
    * **Purpose:** Serves **Access Pattern 5 (Search by keyword)**.
    * **Structure:** `GSI3PK = KEYWORD#{keyword}`.
    * **Why:** This is the most powerful denormalization. It allows us to instantly find all papers related to a keyword (e.g., "transformer") without performing an expensive and slow `Scan` on the entire table.

### What denormalization trade-offs did you make?

* **Write Cost vs. Read Speed:** We made a trade-off to accept **higher write costs** for **extremely fast read speeds**. When loading one paper, we don't just write one item; we write multiple (one for the paper, one for each author, one for each category, one for each keyword). This uses more storage and write capacity (`WCU`).
* **Data Consistency:** This schema is **not** strongly consistent. If a paper's title is updated, we would have to find and update *every single item* related to that paper (the `CATEGORY` item, all `AUTHOR` items, all `KEYWORD` items). This is complex and slow. We are prioritizing fast, read-heavy API queries over easy updates.
* **Storage Overhead:** We are storing the same data (title, authors, abstract) multiple times, which increases storage costs.

## 2. Denormalization Analysis

Based on the `load_data.py` output for 10 sample papers:

* **Total Papers Loaded:** 10
* **Total DynamoDB Items Created:** 150
* **Average number of DynamoDB items per paper:** 15.0 (150 items / 10 papers)

### Storage multiplication factor

The storage multiplication factor is **15.0x**.

### Which access patterns caused the most duplication?

The **Keyword (GSI3)** pattern caused the most duplication by far.
* Category items: 2.0 per paper
* Author items: 2.0 per paper
* Paper ID items: 1.0 per paper
* **Keyword items: 10.0 per paper**

This makes sense, as we store 10 keywords for *every* category a paper belongs to.

## 3. Query Limitations

### What queries are NOT efficiently supported?

* **Aggregations (e.g., "Count total papers by author"):** My query `query_papers_by_author` *fetches all paper items* first, and then Python has to do `len(results)`. This is very inefficient for "count-only" queries. It reads all the data just to count it.
* **Global Sorting (e.g., "Most cited papers globally"):** Our schema has no global "Top Papers" key. To find the most cited paper, we would have to `Scan` the entire `PAPER#...` GSI and sort the results in our application, which is slow and expensive.
* **Ad-hoc Joins (e.g., "Find authors who published in 'cs.LG' *and* 'cs.AI'"):** This would require fetching all authors for `cs.LG`, fetching all authors for `cs.AI`, and then finding the intersection in our Python code. This is a client-side join, which is much slower than a SQL `JOIN`.

### Why are these difficult in DynamoDB?

DynamoDB is not a relational database. It is a key-value store optimized for massive scale. Its power comes from fast lookups on a *known* Partition Key (`PK`).

* **Aggregations** are difficult because DynamoDB is designed to retrieve items, not compute aggregates across them. This must be done on the client side or by using a separate service (like DynamoDB Streams + Lambda) to maintain separate "counter" items.
* **Joins** are difficult because the concept of a "join" doesn't exist. Our "fan-out" schema is a way of pre-computing the "join" at *write time* to make *read time* fast. We can't perform joins we didn't plan for in our schema.

## 4. When to Use DynamoDB vs. PostgreSQL

### When would you choose DynamoDB?

Based on this exercise, I would choose DynamoDB for:
1.  **Massive Scale:** When I need to serve millions of users with single-digit millisecond latency (e.g., a "related articles" widget on a huge website).
2.  **Known Access Patterns:** When I know *exactly* what 5-10 queries my application will *ever* need to run.
3.  **Read-Heavy Workloads:** When the application will be read 1000x more often than it is written (like this ArXiv API).
4.  **Schema Flexibility:** If my paper items might have different attributes in the future, DynamoDB's "schemaless" design is very flexible.

### What are the key trade-offs?

* **PostgreSQL (Problem 1):**
    * **Pro:** Extremely flexible. Can run any ad-hoc query (JOINs, aggregations) I can think of.
    * **Con:** Harder to scale to millions of requests per second.
* **DynamoDB (Problem 2):**
    * **Pro:** Infinitely scalable and incredibly fast *for the queries it was designed for*.
    * **Con:** Inflexible. If a new query is needed ("find papers by 2 authors"), I might have to add a new GSI or rebuild the whole table. All analytics and ad-hoc queries are very difficult.

## 5. EC2 Deployment

* **EC2 Instance Public IP:**
    * `18.215.180.175` 
* **IAM Role ARN:**
    * arn:aws:iam::112241424533:role/EC2-Arxiv-Role
* **Challenges Encountered:**
    1.  **Security Group (Port 22):** The initial `deploy.sh` failed with `Operation timed out` because the EC2 Security Group was not configured to allow inbound SSH on port 22.
    2.  **Security Group (Port 8080):** The `curl` command failed with `Operation timed out` until the Security Group was also updated to allow inbound TCP traffic on port 8080.
    3.  **Python Imports:** The server crashed with `NameError: 'argparse' is not defined` because the `import argparse` statement was missing from `api_server.py`.
    4.  **Resource Not Found:** The server returned a 500 error (`ResourceNotFoundException`) because `load_data.py` had not been run yet, so the `arxiv-papers` table did not exist. This was fixed by running the load script from the local machine.