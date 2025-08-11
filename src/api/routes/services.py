from fastapi import APIRouter, Depends, HTTPException, status
from typing import Any, List
from datetime import datetime
import uuid

from src.api.models.service import ServiceCreate, ServiceResponse
from src.api.deps import get_current_active_user
from src.db.neo4j import db

router = APIRouter(prefix="/services", tags=["services"])

@router.post("", response_model=ServiceResponse, status_code=status.HTTP_201_CREATED)
async def create_service(
    service_in: ServiceCreate,
    current_user: dict = Depends(get_current_active_user)
) -> Any:
    """
    Create a new service.
    
    Creates a new service owned by the authenticated user.
    
    Parameters:
    - **service_in**: Service information including name and optional description
    - **current_user**: Authenticated user (automatically injected from token)
    
    Returns:
    - Created service information including ID and creation timestamp
    
    Raises:
    - 401: Not authenticated
    - 500: Failed to create service
    """
    service_id = str(uuid.uuid4())
    
    query = """
    MATCH (u:User {id: $user_id})
    CREATE (s:Service {
        id: $id,
        name: $name,
        description: $description,
        created_at: $created_at
    })<-[:OWNS]-(u)
    RETURN s
    """
    
    params = {
        "user_id": current_user["id"],
        "id": service_id,
        "name": service_in.name,
        "description": service_in.description or "",
        "created_at": datetime.utcnow().isoformat()
    }
    
    result = db.execute_write_query(query, params)
    
    if not result or not result[0].get("s"):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create service",
        )
    
    service = result[0]["s"]
    return ServiceResponse(
        id=service["id"],
        name=service["name"],
        description=service["description"],
        created_at=datetime.fromisoformat(service["created_at"]),
        owner_id=current_user["id"]
    )

@router.get("", response_model=List[ServiceResponse])
async def list_services(
    current_user: dict = Depends(get_current_active_user)
) -> Any:
    """
    List all services owned by the current user.
    
    Retrieves all services that belong to the authenticated user, ordered by creation date.
    
    Parameters:
    - **current_user**: Authenticated user (automatically injected from token)
    
    Returns:
    - List of services owned by the user
    
    Raises:
    - 401: Not authenticated
    """
    query = """
    MATCH (u:User {id: $user_id})-[:OWNS]->(s:Service)
    RETURN s
    ORDER BY s.created_at DESC
    """
    
    result = db.execute_read_query(query, {"user_id": current_user["id"]})
    
    services = []
    for item in result:
        service = item["s"]
        services.append(ServiceResponse(
            id=service["id"],
            name=service["name"],
            description=service.get("description", ""),
            created_at=datetime.fromisoformat(service["created_at"]),
            owner_id=current_user["id"]
        ))
    
    return services

@router.get("/{service_id}", response_model=ServiceResponse)
async def get_service(
    service_id: str,
    current_user: dict = Depends(get_current_active_user)
) -> Any:
    """
    Get a specific service by ID.
    
    Retrieves detailed information about a specific service owned by the authenticated user.
    
    Parameters:
    - **service_id**: The unique identifier of the service to retrieve
    - **current_user**: Authenticated user (automatically injected from token)
    
    Returns:
    - Service information including name, description, and creation timestamp
    
    Raises:
    - 401: Not authenticated
    - 404: Service not found or not owned by the user
    """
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
            detail="Service not found",
        )
    
    service = result[0]["s"]
    return ServiceResponse(
        id=service["id"],
        name=service["name"],
        description=service.get("description", ""),
        created_at=datetime.fromisoformat(service["created_at"]),
        owner_id=current_user["id"]
    )