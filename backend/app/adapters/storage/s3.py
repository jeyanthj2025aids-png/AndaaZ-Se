"""S3 and Cloudflare R2-compatible object storage adapter using boto3."""

from contextlib import contextmanager
from pathlib import Path
import tempfile
from typing import Any, Iterator

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings, StorageBackend
from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger(__name__)

_NOT_FOUND_CODES = {"404", "NoSuchKey", "NotFound"}


class S3StorageAdapter:
    """Object storage adapter supporting Cloudflare R2 and AWS S3."""

    def __init__(
        self,
        *,
        settings: Settings,
        client: Any | None = None,
    ) -> None:
        self.settings = settings
        self._client = client

    @staticmethod
    def _normalize_key(storage_key: str, *, allow_trailing_slash: bool = False) -> str:
        normalized = storage_key.replace("\\", "/").lstrip("/")
        if not allow_trailing_slash:
            normalized = normalized.rstrip("/")
        if not normalized or ".." in Path(normalized).parts:
            raise AppError(
                "Invalid storage key.",
                code="invalid_storage_key",
                status_code=400,
            )
        return normalized

    def _validate_configuration(self) -> str:
        bucket = (self.settings.s3_bucket_name or "").strip()
        if not bucket:
            raise AppError(
                "S3_BUCKET_NAME must be configured for R2/S3 object storage.",
                code="storage_configuration_error",
                status_code=503,
            )

        if self._client is not None:
            return bucket

        is_r2 = (
            self.settings.storage_backend == StorageBackend.R2
            or bool(self.settings.s3_endpoint_url)
        )
        if is_r2:
            if (
                not self.settings.s3_endpoint_url
                or not self.settings.effective_s3_access_key_id
                or not self.settings.effective_s3_secret_access_key
            ):
                raise AppError(
                    "Cloudflare R2 requires S3_ENDPOINT_URL, S3_ACCESS_KEY_ID, "
                    "S3_SECRET_ACCESS_KEY, and S3_BUCKET_NAME.",
                    code="storage_configuration_error",
                    status_code=503,
                )
        return bucket

    def _get_client(self) -> tuple[Any, str]:
        bucket = self._validate_configuration()
        if self._client is not None:
            return self._client, bucket

        client_kwargs: dict[str, Any] = {
            "config": BotoConfig(signature_version="s3v4"),
        }
        if self.settings.s3_endpoint_url:
            client_kwargs["endpoint_url"] = self.settings.s3_endpoint_url
        region = (
            self.settings.aws_region
            or ("auto" if self.settings.s3_endpoint_url else None)
        )
        if region:
            client_kwargs["region_name"] = region
        if (
            self.settings.effective_s3_access_key_id
            and self.settings.effective_s3_secret_access_key
        ):
            client_kwargs["aws_access_key_id"] = (
                self.settings.effective_s3_access_key_id
            )
            client_kwargs["aws_secret_access_key"] = (
                self.settings.effective_s3_secret_access_key
            )

        self._client = boto3.client("s3", **client_kwargs)
        return self._client, bucket

    @staticmethod
    def _is_not_found_error(exc: ClientError) -> bool:
        response = getattr(exc, "response", {}) or {}
        err_code = str(response.get("Error", {}).get("Code", ""))
        http_status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        return err_code in _NOT_FOUND_CODES or http_status == 404

    def put_file(self, storage_key: str, source_path: Path, content_type: str) -> None:
        """Upload a local file to Cloudflare R2 / S3 object storage."""
        key = self._normalize_key(storage_key)
        client, bucket = self._get_client()
        extra_args = {"ContentType": content_type} if content_type else None
        try:
            client.upload_file(
                str(source_path),
                bucket,
                key,
                ExtraArgs=extra_args,
            )
            logger.info("Uploaded object to bucket=%s key=%s", bucket, key)
        except (ClientError, BotoCoreError, OSError) as exc:
            logger.error("Failed to upload object key=%s to R2/S3: %s", key, exc)
            raise AppError(
                "Failed to upload media file to object storage.",
                code="storage_upload_error",
                status_code=502,
            ) from exc

    @contextmanager
    def open_local_file(self, storage_key: str) -> Iterator[Path]:
        """Download object to a temporary local file and delete it safely on exit."""
        key = self._normalize_key(storage_key)
        client, bucket = self._get_client()
        suffix = Path(key).suffix or ".bin"
        temp_path: Path | None = None

        try:
            with tempfile.NamedTemporaryFile(
                prefix="andaaz_obj_",
                suffix=suffix,
                delete=False,
            ) as tmp:
                temp_path = Path(tmp.name)

            client.download_file(bucket, key, str(temp_path))
            yield temp_path
        except ClientError as exc:
            if self._is_not_found_error(exc):
                raise AppError(
                    "Stored media file was not found.",
                    code="stored_video_not_found",
                    status_code=404,
                ) from exc
            logger.error("Failed to download object key=%s from R2/S3: %s", key, exc)
            raise AppError(
                "Failed to download media file from object storage.",
                code="storage_download_error",
                status_code=502,
            ) from exc
        except (BotoCoreError, OSError) as exc:
            logger.error("Failed to download object key=%s from R2/S3: %s", key, exc)
            raise AppError(
                "Failed to download media file from object storage.",
                code="storage_download_error",
                status_code=502,
            ) from exc
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

    def exists(self, storage_key: str) -> bool:
        """Return True when the object exists in R2/S3; map unexpected failures clearly."""
        key = self._normalize_key(storage_key)
        client, bucket = self._get_client()
        try:
            client.head_object(Bucket=bucket, Key=key)
            return True
        except ClientError as exc:
            if self._is_not_found_error(exc):
                return False
            logger.error("Failed checking existence for key=%s in R2/S3: %s", key, exc)
            raise AppError(
                "Failed to verify object existence in storage.",
                code="storage_error",
                status_code=502,
            ) from exc
        except BotoCoreError as exc:
            logger.error("Failed checking existence for key=%s in R2/S3: %s", key, exc)
            raise AppError(
                "Failed to verify object existence in storage.",
                code="storage_error",
                status_code=502,
            ) from exc

    def check_readiness(self) -> None:
        """Probe R2/S3 bucket accessibility without leaking credentials or internal details."""
        client, bucket = self._get_client()
        try:
            client.head_bucket(Bucket=bucket)
        except (ClientError, BotoCoreError) as exc:
            logger.warning("R2/S3 readiness probe failed: %s", exc.__class__.__name__)
            raise AppError(
                "Object storage is unavailable.",
                code="storage_unavailable",
                status_code=503,
            ) from exc

    def delete(self, storage_key: str) -> None:
        """Delete a single object from R2/S3 object storage."""
        key = self._normalize_key(storage_key)
        client, bucket = self._get_client()
        try:
            client.delete_object(Bucket=bucket, Key=key)
            logger.info("Deleted object from bucket=%s key=%s", bucket, key)
        except ClientError as exc:
            if self._is_not_found_error(exc):
                return
            logger.error("Failed to delete object key=%s from R2/S3: %s", key, exc)
            raise AppError(
                "Failed to delete media file from object storage.",
                code="storage_delete_error",
                status_code=502,
            ) from exc
        except BotoCoreError as exc:
            logger.error("Failed to delete object key=%s from R2/S3: %s", key, exc)
            raise AppError(
                "Failed to delete media file from object storage.",
                code="storage_delete_error",
                status_code=502,
            ) from exc

    def delete_prefix(self, prefix: str) -> None:
        """Delete all objects matching prefix using paginated batch deletion."""
        clean_prefix = self._normalize_key(prefix, allow_trailing_slash=True)
        client, bucket = self._get_client()
        continuation_token: str | None = None
        deleted_count = 0

        try:
            while True:
                list_kwargs: dict[str, Any] = {
                    "Bucket": bucket,
                    "Prefix": clean_prefix,
                }
                if continuation_token:
                    list_kwargs["ContinuationToken"] = continuation_token

                resp = client.list_objects_v2(**list_kwargs)
                contents = resp.get("Contents") or []
                keys_to_delete = [
                    {"Key": item["Key"]}
                    for item in contents
                    if isinstance(item, dict) and item.get("Key")
                ]

                for start in range(0, len(keys_to_delete), 1000):
                    batch = keys_to_delete[start : start + 1000]
                    del_resp = client.delete_objects(
                        Bucket=bucket,
                        Delete={"Objects": batch, "Quiet": False},
                    )
                    errors = del_resp.get("Errors") or []
                    if errors:
                        logger.error(
                            "Partial object deletion errors for prefix=%s: %s",
                            clean_prefix,
                            errors,
                        )
                        raise AppError(
                            "Failed to delete all processed media objects from storage.",
                            code="storage_delete_error",
                            status_code=502,
                        )
                    deleted_count += len(batch)

                if not resp.get("IsTruncated"):
                    break
                continuation_token = resp.get("NextContinuationToken")
                if not continuation_token:
                    break

            logger.info(
                "Deleted %d objects under prefix=%s in bucket=%s",
                deleted_count,
                clean_prefix,
                bucket,
            )
        except AppError:
            raise
        except (ClientError, BotoCoreError) as exc:
            logger.error(
                "Failed deleting prefix=%s from R2/S3: %s",
                clean_prefix,
                exc,
            )
            raise AppError(
                "Failed to delete processed media objects from storage.",
                code="storage_delete_error",
                status_code=502,
            ) from exc
