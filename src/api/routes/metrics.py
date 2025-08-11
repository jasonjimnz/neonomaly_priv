from fastapi import APIRouter, Depends, HTTPException, status
from typing import Any, List
from datetime import datetime
import uuid

from src.api.models.service import (
    MetricCreate, MetricResponse, MetricReading, 
    AnomalyDetectionRequest, AnomalyDetectionResponse
)
from src.api.deps import get_current_active_user
from src.db.neo4j import db

router = APIRouter(prefix="/metrics", tags=["metrics"])

@router.post("", response_model=MetricResponse, status_code=status.HTTP_201_CREATED)
async def create_metric(
    metric_in: MetricCreate,
    current_user: dict = Depends(get_current_active_user)
) -> Any:
    """
    Create a new metric for a service.
    
    Creates a new metric type to monitor for a specific service owned by the authenticated user.
    
    Parameters:
    - **metric_in**: Metric information including name, description, and service_id
    - **current_user**: Authenticated user (automatically injected from token)
    
    Returns:
    - Created metric information including ID
    
    Raises:
    - 400: Metric with this name already exists for this service
    - 401: Not authenticated
    - 404: Service not found or not owned by the user
    - 500: Failed to create metric
    """
    # Check if service exists and belongs to the user
    query = """
    MATCH (u:User {id: $user_id})-[:OWNS]->(s:Service {id: $service_id})
    RETURN s
    """
    
    result = db.execute_read_query(query, {
        "user_id": current_user["id"],
        "service_id": metric_in.service_id
    })
    
    if not result or not result[0].get("s"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found or you don't have access to it",
        )
    
    # Check if metric with this name already exists for the service
    query = """
    MATCH (s:Service {id: $service_id})-[:MONITORS]->(m:Metric {name: $name})
    RETURN m
    """
    
    result = db.execute_read_query(query, {
        "service_id": metric_in.service_id,
        "name": metric_in.name
    })
    
    if result and result[0].get("m"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Metric with this name already exists for this service",
        )
    
    # Create new metric
    metric_id = str(uuid.uuid4())
    
    query = """
    MATCH (s:Service {id: $service_id})
    CREATE (m:Metric {
        id: $id,
        name: $name,
        description: $description
    })<-[:MONITORS]-(s)
    RETURN m
    """
    
    params = {
        "service_id": metric_in.service_id,
        "id": metric_id,
        "name": metric_in.name,
        "description": metric_in.description or ""
    }
    
    result = db.execute_write_query(query, params)
    
    if not result or not result[0].get("m"):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create metric",
        )
    
    metric = result[0]["m"]
    return MetricResponse(
        id=metric["id"],
        name=metric["name"],
        description=metric["description"],
        service_id=metric_in.service_id
    )

@router.get("/service/{service_id}", response_model=List[MetricResponse])
async def list_metrics(
    service_id: str,
    current_user: dict = Depends(get_current_active_user)
) -> Any:
    """
    List all metrics for a service.
    
    Retrieves all metrics configured for a specific service owned by the authenticated user.
    
    Parameters:
    - **service_id**: The unique identifier of the service
    - **current_user**: Authenticated user (automatically injected from token)
    
    Returns:
    - List of metrics with their latest readings (if available)
    
    Raises:
    - 401: Not authenticated
    - 404: Service not found or not owned by the user
    """
    # Check if service exists and belongs to the user
    query = """
    MATCH (u:User {id: $user_id})-[:OWNS]->(s:Service {id: $service_id})
    RETURN s
    """
    
    result = db.execute_read_query(query, {
        "user_id": current_user["id"],
        "service_id": service_id
    })
    
    if not result or not result[0].get("s"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found or you don't have access to it",
        )
    
    # Get all metrics for the service
    query = """
    MATCH (s:Service {id: $service_id})-[:MONITORS]->(m:Metric)
    OPTIONAL MATCH (m)-[:LATEST_READING]->(r:MetricReading)
    RETURN m, r
    """
    
    result = db.execute_read_query(query, {"service_id": service_id})
    
    metrics = []
    for item in result:
        metric = item["m"]
        reading = item.get("r")
        
        latest_reading = None
        if reading:
            latest_reading = {
                "id": reading.get("id", str(uuid.uuid4())),
                "value": reading["value"],
                "timestamp": datetime.fromtimestamp(reading["timestamp"] / 1000)  # Convert from milliseconds
            }
        
        metrics.append(MetricResponse(
            id=metric["id"],
            name=metric["name"],
            description=metric.get("description", ""),
            service_id=service_id,
            latest_reading=latest_reading
        ))
    
    return metrics

@router.post("/{metric_id}/readings", status_code=status.HTTP_201_CREATED)
async def add_metric_reading(
    metric_id: str,
    reading: MetricReading,
    current_user: dict = Depends(get_current_active_user)
) -> Any:
    """
    Add a new reading for a metric.
    
    Records a new data point for a specific metric, storing it in a linked list structure for efficient time-series analysis.
    
    Parameters:
    - **metric_id**: The unique identifier of the metric
    - **reading**: The metric reading data including value and optional timestamp
    - **current_user**: Authenticated user (automatically injected from token)
    
    Returns:
    - Confirmation message
    
    Raises:
    - 401: Not authenticated
    - 404: Metric not found or not owned by the user
    - 500: Failed to add metric reading
    """
    # Check if metric exists and belongs to a service owned by the user
    query = """
    MATCH (u:User {id: $user_id})-[:OWNS]->(s:Service)-[:MONITORS]->(m:Metric {id: $metric_id})
    RETURN m, s.id AS service_id
    """
    
    result = db.execute_read_query(query, {
        "user_id": current_user["id"],
        "metric_id": metric_id
    })
    
    if not result or not result[0].get("m"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Metric not found or you don't have access to it",
        )
    
    service_id = result[0]["service_id"]
    
    # Add the new reading using the Cypher query from Prompt.md
    timestamp = int(datetime.utcnow().timestamp() * 1000)  # Convert to milliseconds
    if reading.timestamp:
        timestamp = int(reading.timestamp.timestamp() * 1000)
    
    query = """
    // 1. Find the Server and the specific Metric for it
    MATCH (s:Service {id: $service_id})-[:MONITORS]->(m:Metric {id: $metric_id})
    
    // 2. Lock down the metric node and get its current latest reading (if any)
    WITH s, m, $metric_value AS metricValue, $timestamp AS now
    OPTIONAL MATCH (m)-[r:LATEST_READING]->(oldReading:MetricReading)
    
    // 3. Delete the old :LATEST_READING relationship immediately
    DELETE r
    
    // 4. Create the new reading node
    CREATE (newReading:MetricReading {id: $reading_id, value: metricValue, timestamp: now})
    
    // 5. Connect the Metric to the new reading
    CREATE (m)-[:LATEST_READING]->(newReading)
    
    // 6. If there was an old reading, link it to the new one
    WITH oldReading, newReading
    WHERE oldReading IS NOT NULL
    CREATE (oldReading)-[:NEXT]->(newReading)
    
    RETURN newReading.timestamp AS ingestedTimestamp
    """
    
    reading_id = str(uuid.uuid4())
    
    result = db.execute_write_query(query, {
        "service_id": service_id,
        "metric_id": metric_id,
        "metric_value": reading.value,
        "timestamp": timestamp,
        "reading_id": reading_id
    })
    
    if not result:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to add metric reading",
        )
    
    return {"message": "Metric reading added successfully"}

@router.post("/anomaly-detection", response_model=AnomalyDetectionResponse)
async def detect_anomaly(
    request: AnomalyDetectionRequest,
    current_user: dict = Depends(get_current_active_user)
) -> Any:
    """
    Detect anomalies in a metric's readings.
    
    Analyzes metric readings within a specified time window to detect anomalies using statistical methods.
    Uses the 3-sigma rule (or custom threshold) to identify outliers.
    
    Parameters:
    - **request**: Anomaly detection parameters including service_id, metric_name, time_window_seconds, and sigma_threshold
    - **current_user**: Authenticated user (automatically injected from token)
    
    Returns:
    - Anomaly detection results including timestamp, value, window mean, window standard deviation, and anomaly flag
    
    Raises:
    - 401: Not authenticated
    - 404: Service not found, not owned by the user, or no data found for the metric
    """
    # Check if service exists and belongs to the user
    query = """
    MATCH (u:User {id: $user_id})-[:OWNS]->(s:Service {id: $service_id})
    RETURN s
    """
    
    result = db.execute_read_query(query, {
        "user_id": current_user["id"],
        "service_id": request.service_id
    })
    
    if not result or not result[0].get("s"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found or you don't have access to it",
        )
    
    # Run the anomaly detection query from Prompt.md
    query = """
    // 1. Find the latest reading for the specified metric
    MATCH (s:Service {id: $service_id})-[:MONITORS]->(m:Metric {name: $metric_name})-[:LATEST_READING]->(latestReading)
    
    // 2. Define the start time for our window
    WITH s, m, latestReading, $time_window_seconds AS timeWindowSeconds, $sigma_threshold AS sigmaThreshold, 
         (latestReading.timestamp - ($time_window_seconds * 1000)) AS windowStartTimestamp
    
    // 3. Traverse backwards through the linked list to find all readings within the window
    MATCH (latestReading)<-[:NEXT*0..]-(reading:MetricReading)
    WHERE reading.timestamp >= windowStartTimestamp
    
    // 4. Calculate the mean and standard deviation for the window
    WITH latestReading, sigmaThreshold, avg(reading.value) AS mean, stdev(reading.value) AS stdDev
    
    // 5. Check if the latest value is an anomaly and return the results
    WITH latestReading, mean, stdDev,
         (abs(latestReading.value - mean) > (sigmaThreshold * stdDev)) AS isAnomaly
    
    RETURN
      latestReading.timestamp AS timestamp,
      latestReading.value AS value,
      round(mean, 2) AS windowMean,
      round(stdDev, 2) AS windowStdDev,
      isAnomaly
    """
    
    result = db.execute_read_query(query, {
        "service_id": request.service_id,
        "metric_name": request.metric_name,
        "time_window_seconds": request.time_window_seconds,
        "sigma_threshold": request.sigma_threshold
    })
    
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No data found for the specified metric",
        )
    
    data = result[0]
    
    return AnomalyDetectionResponse(
        timestamp=datetime.fromtimestamp(data["timestamp"] / 1000),  # Convert from milliseconds
        value=data["value"],
        window_mean=data["windowMean"],
        window_std_dev=data["windowStdDev"],
        is_anomaly=data["isAnomaly"]
    )