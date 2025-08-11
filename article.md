Of course. Here is a markdown script for an article on building a metrics API for anomaly detection using FastAPI, Python, and Neo4j.

-----

# Real-Time Anomaly Detection: A Guide with FastAPI and Neo4j

In monitoring system health, spotting an anomaly the moment it happens is critical. A sudden CPU spike or memory leak can signal trouble, and a fast response can prevent a major outage. This guide shows you how to build a high-performance API with FastAPI to ingest server metrics and use Neo4j's graph power to detect anomalies in real-time.

-----

### \#\# Why Neo4j for Time-Series Data? 📈

While there are many time-series databases, Neo4j's graph structure provides a unique and powerful way to model this data. We can represent metrics as a **chronological linked list**, where each new reading is a node connected to the previous one. This model is extremely fast for both writing new data and querying over a specific time window—the two essential operations for our anomaly detection algorithm.

Our schema is simple:

  * **Nodes**: `Server`, `Metric`, and `MetricReading`.
  * **Relationships**: `(Server)-[:MONITORS]->(Metric)`, and `(PreviousReading)-[:NEXT]->(CurrentReading)`. A special `[:LATEST_READING]` relationship always points to the newest data point for instant access.

-----

### \#\# Building the API with FastAPI 🚀

We'll use **FastAPI** to build our API. It's a modern, high-performance Python web framework that uses standard type hints to give you automatic data validation, interactive documentation, and great editor support.

**1. Installation**

First, install the necessary libraries.

```bash
pip install fastapi "uvicorn[standard]" neo4j
```

**2. The API Code (`app.py`)**

The following code sets up a FastAPI application with a single endpoint, `/metric`. This endpoint receives a metric, stores it in Neo4j, and immediately runs our anomaly detection check.

```python
from fastapi import FastAPI, HTTPException
from neo4j import GraphDatabase
from pydantic import BaseModel

# --- Pydantic model for request data validation ---
class MetricData(BaseModel):
    server_id: str
    metric_name: str
    value: float

# --- FastAPI App Initialization ---
app = FastAPI(
    title="Real-time Metrics Anomaly Detection API",
    description="An API to ingest server metrics and check for anomalies using Neo4j."
)

# --- Neo4j Connection ---
# Replace with your Neo4j credentials
URI = "bolt://localhost:7687"
AUTH = ("neo4j", "your_password")
driver = GraphDatabase.driver(URI, auth=AUTH)
driver.verify_connectivity()

# --- Database Interaction Logic ---
def add_metric_to_db(tx, server_id, metric_name, value):
    """Cypher query to add a new metric reading."""
    query = """
    WITH $server_id AS serverId, $metric_name AS metricName, $value AS metricValue, timestamp() AS now
    MERGE (s:Server {id: serverId})
    MERGE (m:Metric {name: metricName})<-[:MONITORS]-(s)
    WITH s, m, metricValue, now
    OPTIONAL MATCH (m)-[r:LATEST_READING]->(oldReading:MetricReading)
    DELETE r
    CREATE (newReading:MetricReading {value: metricValue, timestamp: now})
    CREATE (m)-[:LATEST_READING]->(newReading)
    WITH oldReading, newReading
    WHERE oldReading IS NOT NULL
    CREATE (oldReading)-[:NEXT]->(newReading)
    RETURN newReading.timestamp
    """
    result = tx.run(query, server_id=server_id, metric_name=metric_name, value=value)
    return result.single()[0]

def check_anomaly_in_db(tx, server_id, metric_name):
    """Cypher query to check the latest reading against a time window."""
    query = """
    WITH $server_id AS serverId, $metric_name AS metricName, 600 AS timeWindowSeconds, 3.0 AS sigmaThreshold
    MATCH (s:Server {id: serverId})-[:MONITORS]->(m:Metric {name: metricName})-[:LATEST_READING]->(latestReading)
    WITH latestReading, timeWindowSeconds, sigmaThreshold, (latestReading.timestamp - timeWindowSeconds) AS windowStart
    MATCH (latestReading)<-[:NEXT*0..]-(reading:MetricReading)
    WHERE reading.timestamp >= windowStart
    WITH latestReading, sigmaThreshold, avg(reading.value) AS mean, stdev(reading.value) AS stdDev
    RETURN
      latestReading.value AS value,
      round(mean, 2) AS windowMean,
      round(stdDev, 2) AS windowStdDev,
      (abs(latestReading.value - mean) > (sigmaThreshold * stdDev)) AS isAnomaly
    """
    result = tx.run(query, server_id=server_id, metric_name=metric_name)
    return result.single()

# --- API Endpoint ---
@app.post("/metric")
async def process_metric(metric: MetricData):
    """
    Receives a metric, stores it, and checks if it's an anomaly.
    """
    try:
        with driver.session() as session:
            # 1. Add the new metric to the database
            session.write_transaction(
                add_metric_to_db, metric.server_id, metric.metric_name, metric.value
            )
            # 2. Check the newly added metric for anomaly
            anomaly_result = session.read_transaction(
                check_anomaly_in_db, metric.server_id, metric.metric_name
            )

        if not anomaly_result:
             raise HTTPException(status_code=404, detail="Could not process anomaly check. No data?")

        return {
            "status": "success",
            "server_id": metric.server_id,
            "metric_name": metric.metric_name,
            "anomaly_check": {
                "current_value": anomaly_result["value"],
                "window_mean": anomaly_result["windowMean"],
                "window_std_dev": anomaly_result["windowStdDev"],
                "is_anomaly": anomaly_result["isAnomaly"]
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# To run the app, save the code as `app.py` and run:
# uvicorn app:app --reload
```

-----

### \#\# How It Works ⚙️

1.  **Run the API Server**: In your terminal, run the command `uvicorn app:app --reload`.
2.  **Send Data**: Use any tool (like `curl` or a Python script) to `POST` JSON data to `http://127.0.0.1:8000/metric`.
3.  **Real-Time Response**: The API instantly adds the metric to Neo4j and runs the anomaly detection query. The JSON response tells you immediately if the new data point is considered an anomaly.

A `true` value for `is_anomaly` is your signal to trigger an alert, create a ticket, or kick off any other automated workflow.

By combining the speed of FastAPI with the analytical power of Neo4j, you can build a highly effective and scalable system for keeping a close watch on your critical infrastructure.