# (Part D: Docker Setup)
# Use the official Python 3.11 slim image
FROM python:3.11-slim

# Set the working directory inside the container
WORKDIR /app

# (Part D) Install postgresql-client, which is needed by psycopg2
RUN apt-get update && apt-get install -y postgresql-client && rm -rf /var/lib/apt/lists/*

# Copy the requirements file first to cache the pip install step
COPY requirements.txt .

# (Part D) Install the required Python package
RUN pip install -r requirements.txt

# --- Add ---
COPY . .
# ---------------------

# (Part D) Define a default command (though run.sh will override this)
CMD ["python", "load_data.py", "--host", "db", "--user", "transit", "--password", "transit123", "--datadir", "/app/data"]

