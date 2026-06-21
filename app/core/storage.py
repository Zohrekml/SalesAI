import uuid

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings

_client = None


def _get_client():
    global _client
    if _client is None:
        if not settings.arvan_access_key or not settings.arvan_secret_key:
            raise RuntimeError(
                "اطلاعات اتصال به Arvan Object Storage تنظیم نشده است "
                "(ARVAN_ACCESS_KEY / ARVAN_SECRET_KEY در .env)"
            )
        _client = boto3.client(
            "s3",
            endpoint_url=settings.arvan_endpoint_url,
            aws_access_key_id=settings.arvan_access_key,
            aws_secret_access_key=settings.arvan_secret_key,
            region_name=settings.arvan_region,
        )
    return _client


def upload_image(shop_id: int, extension: str, content: bytes, content_type: str) -> str:
    key = f"uploads/{shop_id}/{uuid.uuid4().hex}{extension}"
    try:
        _get_client().put_object(
            Bucket=settings.arvan_bucket_name,
            Key=key,
            Body=content,
            ContentType=content_type,
            ACL="public-read",
        )
    except (BotoCoreError, ClientError) as exc:
        raise RuntimeError(f"آپلود تصویر به فضای ابری ناموفق بود: {exc}") from exc

    return f"https://{settings.arvan_bucket_name}.s3.{settings.arvan_region}.arvanstorage.ir/{key}"
