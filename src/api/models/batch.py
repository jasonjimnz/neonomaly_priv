from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime
from enum import Enum

class BatchProcessStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

class BatchProcessCreate(BaseModel):
    service_id: str
    description: Optional[str] = None

class BatchProcessResponse(BaseModel):
    id: str
    service_id: str
    file_key: str
    status: BatchProcessStatus
    created_at: datetime
    updated_at: datetime
    description: Optional[str] = None
    error_message: Optional[str] = None
    
    class Config:
        from_attributes = True

class BatchProcessUpdate(BaseModel):
    status: Optional[BatchProcessStatus] = None
    error_message: Optional[str] = None

class BatchFileUploadResponse(BaseModel):
    batch_id: str
    file_key: str
    file_url: str