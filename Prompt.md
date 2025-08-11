### \#\# Schema Design ⚙️

The most efficient way to model time-series data like server metrics in Neo4j is 
to use a linked-list structure. This allows for fast writes and easy traversal across 
a specific time window.

**Nodes:**

  * `Server`: Represents a specific server you're monitoring.
      * `id`: A unique identifier for the server (e.g., 'web-server-01').
  * `Metric`: Represents a type of metric for a server.
      * `name`: The name of the metric (e.g., 'cpu\_usage', 'memory\_gb').
  * `MetricReading`: Represents a single data point at a specific time.
      * `timestamp`: The Unix epoch timestamp (in seconds or milliseconds) of the reading.
      * `value`: The numeric value of the metric at that time.

**Relationships:**

  * `[:MONITORS]`: Connects a `Server` node to a `Metric` node.
  * `[:LATEST_READING]`: A crucial relationship that always points from a `Metric` node to its 
      most recent `MetricReading` node. This enables constant-time access to the latest data point.
  * `[:NEXT]`: Connects one `MetricReading` to the next one in chronological order, forming the linked list.

This schema looks like this:
`(Server)-[:MONITORS]->(Metric)-[:LATEST_READING]->(Latest_Reading)<-[:NEXT]-(Previous_Reading)<-[:NEXT]-...`

-----

### \#\# Adding Metric Data (Cypher) 📈

This Cypher query is designed to be run every time you have a new metric reading. It's an "upsert" 
operation: it creates the server and metric if they don't exist and then adds the new reading to the 
head of the linked list.

The query performs these steps in a single, atomic transaction:

1.  Finds (or creates) the `Server` and `Metric` nodes.
2.  Finds the current latest reading (if it exists).
3.  Creates the `newReading` node.
4.  Points the old latest reading's `:NEXT` relationship to the `newReading`.
5.  Updates the `Metric`'s `:LATEST_READING` to point to the `newReading`.

<!-- end list -->

```cypher
// Parameters for the new metric reading
WITH 'web-server-01' AS serverId, 'cpu_usage' AS metricName, 98.5 AS metricValue, timestamp() AS now

// 1. Find or create the Server and the specific Metric for it
MERGE (s:Server {id: serverId})
MERGE (m:Metric {name: metricName})<-[:MONITORS]-(s)

// 2. Lock down the metric node and get its current latest reading (if any)
WITH s, m, metricValue, now
OPTIONAL MATCH (m)-[r:LATEST_READING]->(oldReading:MetricReading)

// 3. Delete the old :LATEST_READING relationship immediately
DELETE r

// 4. Create the new reading node
CREATE (newReading:MetricReading {value: metricValue, timestamp: now})

// 5. Connect the Metric to the new reading
CREATE (m)-[:LATEST_READING]->(newReading)

// 6. If there was an old reading, link it to the new one
WITH oldReading, newReading
WHERE oldReading IS NOT NULL
CREATE (oldReading)-[:NEXT]->(newReading)

RETURN newReading.timestamp AS ingestedTimestamp;
```

-----

### \#\# Anomaly Detection Logic 🚨

The most common approach for anomaly detection in a time window is to use a statistical method 
based on the **mean ($\\mu$) and standard deviation ($\\sigma$)**. The logic is simple: a data 
point is considered an anomaly if it falls too far from the average of its neighbors. A common 
threshold is **3 standard deviations** (the "3-Sigma Rule").

**Algorithm:**

1.  Identify the latest data point for a given metric.
2.  Collect all data points for that metric within a defined time window (e.g., the last 10 minutes) 
 preceding the latest point.
3.  Calculate the mean ($\\mu$) and standard deviation ($\\sigma$) of the values of those points.
4.  Check if the latest data point's value is outside the range of `$\mu \pm (threshold \times \sigma)$`.
5.  If it is, flag it as an anomaly.

Here is the Cypher query to perform this check. It identifies the latest reading and determines if it's an 
anomaly based on the preceding 10 minutes of data.

```cypher
// Parameters for the check
WITH 'web-server-01' AS serverId, 'cpu_usage' AS metricName, 600 AS timeWindowSeconds, 3.0 AS sigmaThreshold

// 1. Find the latest reading for the specified metric
MATCH (s:Server {id: serverId})-[:MONITORS]->(m:Metric {name: metricName})-[:LATEST_READING]->(latestReading)

// 2. Define the start time for our window
WITH s, m, latestReading, timeWindowSeconds, sigmaThreshold, (latestReading.timestamp - timeWindowSeconds) AS windowStartTimestamp

// 3. Traverse backwards through the linked list to find all readings within the window
MATCH (latestReading)<-[:NEXT*0..]-(reading:MetricReading) // *0.. includes the latest reading itself in the stats
WHERE reading.timestamp >= windowStartTimestamp

// 4. Calculate the mean and standard deviation for the window
WITH latestReading, sigmaThreshold, avg(reading.value) AS mean, stdev(reading.value) AS stdDev

// 5. Check if the latest value is an anomaly and return the results
WITH latestReading, mean, stdDev,
     (abs(latestReading.value - mean) > (sigmaThreshold * stdDev)) AS isAnomaly

// (Optional) If it's an anomaly, you can label the node for easy querying later
// SET latestReading:Anomaly

RETURN
  latestReading.timestamp AS timestamp,
  latestReading.value AS value,
  round(mean, 2) AS windowMean,
  round(stdDev, 2) AS windowStdDev,
  isAnomaly;
```

You can run this query periodically or immediately after ingesting a new data point to check for 
anomalies in real-time. If `isAnomaly` returns `true`, you can then trigger an alert, create a 
separate `:Anomaly` node, or take other automated actions.