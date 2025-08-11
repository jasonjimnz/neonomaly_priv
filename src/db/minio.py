import boto3
from botocore.client import Config
from src.core.config import settings
from typing import BinaryIO, Optional

class MinioClient:
    def __init__(self):
        self._client = None

    def connect(self):
        if self._client is None:
            self._client = boto3.client(
                's3',
                endpoint_url=f"http://{settings.MINIO_ENDPOINT}",
                aws_access_key_id=settings.MINIO_ACCESS_KEY,
                aws_secret_access_key=settings.MINIO_SECRET_KEY,
                config=Config(signature_version='s3v4'),
                region_name='us-east-1',  # This is required but not used by MinIO
                use_ssl=settings.MINIO_SECURE
            )
            # Ensure bucket exists
            self._ensure_bucket_exists()
        return self._client

    def _ensure_bucket_exists(self):
        """Create the bucket if it doesn't exist."""
        client = self.connect()
        try:
            client.head_bucket(Bucket=settings.MINIO_BUCKET_NAME)
        except:
            client.create_bucket(Bucket=settings.MINIO_BUCKET_NAME)

    def upload_file(self, file_obj: BinaryIO, object_name: str, content_type: Optional[str] = None) -> str:
        """Upload a file to MinIO and return its URL."""
        client = self.connect()
        extra_args = {}
        if content_type:
            extra_args['ContentType'] = content_type
        
        client.upload_fileobj(
            file_obj,
            settings.MINIO_BUCKET_NAME,
            object_name,
            ExtraArgs=extra_args
        )
        
        return object_name

    def get_file_url(self, object_name: str, expires_in: int = 3600) -> str:
        """Generate a presigned URL for the object."""
        client = self.connect()
        url = client.generate_presigned_url(
            'get_object',
            Params={
                'Bucket': settings.MINIO_BUCKET_NAME,
                'Key': object_name
            },
            ExpiresIn=expires_in
        )
        return url

    def delete_file(self, object_name: str) -> bool:
        """Delete a file from MinIO."""
        client = self.connect()
        try:
            client.delete_object(
                Bucket=settings.MINIO_BUCKET_NAME,
                Key=object_name
            )
            return True
        except:
            return False

# Create a singleton instance
minio_client = MinioClient()