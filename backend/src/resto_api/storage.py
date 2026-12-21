import boto3
from botocore.config import Config

from resto_api.config import settings

# Client S3 partagé — même principe que redis_client dans cache.py
s3_client = boto3.client(
    "s3",
    endpoint_url=settings.s3_url,
    aws_access_key_id="test",
    aws_secret_access_key="test",
    config=Config(signature_version="s3v4"),
)

BUCKET = settings.s3_bucket

def upload_file(key: str, data: bytes, content_type: str) -> str:
    """Upload un fichier dans S3, retourne la clé."""
    s3_client.put_object(
        Bucket=BUCKET,
        Key=key,
        Body=data,
        ContentType=content_type,
    )
    return key


def get_file(key: str) -> tuple[bytes, str]:
    """Récupère un fichier depuis S3 — retourne (contenu, content_type)."""
    response = s3_client.get_object(Bucket=BUCKET, Key=key)
    content_type = response["ContentType"]
    data = response["Body"].read()
    return data, content_type


def delete_file(key: str) -> None:
    """Supprime un fichier de S3."""
    s3_client.delete_object(Bucket=BUCKET, Key=key)
