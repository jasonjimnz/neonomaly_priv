from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from typing import Any, List
from datetime import datetime
import uuid
import io

from src.api.models.batch import (
    BatchProcessCreate, BatchProcessResponse, BatchProcessStatus,
    BatchFileUploadResponse
)
from src.api.deps import get_current_active_user
from src.db.neo4j import db
from src.db.minio import minio_client

router = APIRouter(prefix="/batch", tags=["batch"])

@router.post("/upload", response_model=BatchFileUploadResponse)
async def upload_batch_file(
    service_id: str = Form(...),
    description: str = Form(None),
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_active_user)
) -> Any:
    """
    Upload a file for batch processing.
    
    Uploads a file to MinIO storage and creates a batch process record for later processing.
    
    Parameters:
    - **service_id**: The unique identifier of the service (form field)
    - **description**: Optional description of the batch process (form field)
    - **file**: The file to upload (multipart/form-data)
    - **current_user**: Authenticated user (automatically injected from token)
    
    Returns:
    - Batch process information including batch_id, file_key, and a presigned URL to access the file
    
    Raises:
    - 401: Not authenticated
    - 404: Service not found or not owned by the user
    - 500: Failed to create batch process record or upload file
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
    
    # Create batch process record in Neo4j
    batch_id = str(uuid.uuid4())
    file_key = f"{service_id}/{batch_id}/{file.filename}"
    
    query = """
    MATCH (s:Service {id: $service_id})
    CREATE (b:BatchProcess {
        id: $id,
        file_key: $file_key,
        status: $status,
        description: $description,
        created_at: $created_at,
        updated_at: $created_at
    })<-[:HAS_BATCH]-(s)
    RETURN b
    """
    
    now = datetime.utcnow().isoformat()
    
    params = {
        "service_id": service_id,
        "id": batch_id,
        "file_key": file_key,
        "status": BatchProcessStatus.PENDING.value,
        "description": description or "",
        "created_at": now
    }
    
    result = db.execute_write_query(query, params)
    
    if not result or not result[0].get("b"):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create batch process record",
        )
    
    # Upload file to MinIO
    file_content = await file.read()
    content_type = file.content_type
    
    try:
        minio_client.upload_file(
            io.BytesIO(file_content),
            file_key,
            content_type
        )
    except Exception as e:
        # If upload fails, delete the batch process record
        db.execute_write_query(
            "MATCH (b:BatchProcess {id: $id}) DETACH DELETE b",
            {"id": batch_id}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to upload file: {str(e)}",
        )
    
    # Get presigned URL for the file
    file_url = minio_client.get_file_url(file_key)
    
    return BatchFileUploadResponse(
        batch_id=batch_id,
        file_key=file_key,
        file_url=file_url
    )

@router.get("/service/{service_id}", response_model=List[BatchProcessResponse])
async def list_batch_processes(
    service_id: str,
    current_user: dict = Depends(get_current_active_user)
) -> Any:
    """
    List all batch processes for a service.
    
    Retrieves all batch processes for a specific service owned by the authenticated user, ordered by creation date.
    
    Parameters:
    - **service_id**: The unique identifier of the service
    - **current_user**: Authenticated user (automatically injected from token)
    
    Returns:
    - List of batch processes with their status and metadata
    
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
    
    # Get all batch processes for the service
    query = """
    MATCH (s:Service {id: $service_id})-[:HAS_BATCH]->(b:BatchProcess)
    RETURN b
    ORDER BY b.created_at DESC
    """
    
    result = db.execute_read_query(query, {"service_id": service_id})
    
    batch_processes = []
    for item in result:
        batch = item["b"]
        batch_processes.append(BatchProcessResponse(
            id=batch["id"],
            service_id=service_id,
            file_key=batch["file_key"],
            status=BatchProcessStatus(batch["status"]),
            created_at=datetime.fromisoformat(batch["created_at"]),
            updated_at=datetime.fromisoformat(batch["updated_at"]),
            description=batch.get("description", ""),
            error_message=batch.get("error_message")
        ))
    
    return batch_processes

@router.get("/{batch_id}", response_model=BatchProcessResponse)
async def get_batch_process(
    batch_id: str,
    current_user: dict = Depends(get_current_active_user)
) -> Any:
    """
    Get a specific batch process by ID.
    
    Retrieves detailed information about a specific batch process owned by the authenticated user.
    
    Parameters:
    - **batch_id**: The unique identifier of the batch process
    - **current_user**: Authenticated user (automatically injected from token)
    
    Returns:
    - Batch process information including status, file details, and timestamps
    
    Raises:
    - 401: Not authenticated
    - 404: Batch process not found or not owned by the user
    """
    query = """
    MATCH (u:User {id: $user_id})-[:OWNS]->(s:Service)-[:HAS_BATCH]->(b:BatchProcess {id: $batch_id})
    RETURN b, s.id AS service_id
    """
    
    result = db.execute_read_query(query, {
        "user_id": current_user["id"],
        "batch_id": batch_id
    })
    
    if not result or not result[0].get("b"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Batch process not found or you don't have access to it",
        )
    
    batch = result[0]["b"]
    service_id = result[0]["service_id"]
    
    # Get presigned URL for the file
    file_url = minio_client.get_file_url(batch["file_key"])
    
    return BatchProcessResponse(
        id=batch["id"],
        service_id=service_id,
        file_key=batch["file_key"],
        status=BatchProcessStatus(batch["status"]),
        created_at=datetime.fromisoformat(batch["created_at"]),
        updated_at=datetime.fromisoformat(batch["updated_at"]),
        description=batch.get("description", ""),
        error_message=batch.get("error_message")
    )