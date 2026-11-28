import logging
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from api.core.config import settings

logger = logging.getLogger(__name__)


class StorageClient:
    """S3-compatible object storage client targeting RustFS (or MinIO via .env)."""

    def __init__(
        self,
        endpoint_url: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        bucket: str | None = None,
    ) -> None:
        self._endpoint_url = endpoint_url or settings.s3_endpoint
        self._access_key = access_key or settings.s3_access_key
        self._secret_key = secret_key or settings.s3_secret_key
        self.bucket = bucket or settings.s3_bucket
        self._client: Any | None = None

    def _get_client(self) -> Any:
        if self._client is None:
            self._client = boto3.client(
                "s3",
                endpoint_url=self._endpoint_url,
                aws_access_key_id=self._access_key,
                aws_secret_access_key=self._secret_key,
                region_name="us-east-1",
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "path"},
                ),
            )
        return self._client

    def ensure_bucket(self) -> None:
        client = self._get_client()
        try:
            client.head_bucket(Bucket=self.bucket)
            logger.info("Object storage bucket '%s' is ready.", self.bucket)
        except ClientError as exc:
            error_code = str(exc.response.get("Error", {}).get("Code", ""))
            if error_code in {"404", "NoSuchBucket", "NotFound"}:
                client.create_bucket(Bucket=self.bucket)
                logger.info("Created object storage bucket '%s'.", self.bucket)
            else:
                raise

    def put_object(self, key: str, data: bytes, content_type: str) -> None:
        self._get_client().put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    def get_object(self, key: str) -> bytes:
        response = self._get_client().get_object(Bucket=self.bucket, Key=key)
        return response["Body"].read()

    def stream_object(self, key: str) -> Any:
        response = self._get_client().get_object(Bucket=self.bucket, Key=key)
        return response["Body"]

    def delete_object(self, key: str) -> None:
        self._get_client().delete_object(Bucket=self.bucket, Key=key)

    def delete_prefix(self, prefix: str) -> int:
        client = self._get_client()
        paginator = client.get_paginator("list_objects_v2")
        deleted = 0
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            objects = [{"Key": item["Key"]} for item in page.get("Contents", [])]
            if not objects:
                continue
            client.delete_objects(Bucket=self.bucket, Delete={"Objects": objects})
            deleted += len(objects)
        return deleted


storage = StorageClient()


def ensure_bucket() -> None:
    storage.ensure_bucket()
