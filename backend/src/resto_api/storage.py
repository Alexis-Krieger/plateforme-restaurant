"""Stockage de fichiers dans S3 / MinIO (Phase 12).

S3 = stockage objet (fichiers identifiés par une clé, pas un chemin de système de fichiers).
MinIO = implémentation S3 locale pour le développement (même API, pas besoin d'AWS).

Le client boto3 est créé une seule fois (module-level). Les credentials "test/test" sont celles
de MinIO en dev — en production, on utiliserait un rôle IAM ou des secrets OpenBao (Phase 13).
signature_version="s3v4" = protocole de signature requis par MinIO.
"""

import boto3
from botocore.config import Config

from resto_api.config import settings

# Client S3 partagé — connexion persistante vers MinIO/S3
s3_client = boto3.client(
    "s3",
    endpoint_url=settings.s3_url,
    aws_access_key_id="test",
    aws_secret_access_key="test",
    config=Config(signature_version="s3v4"),
)

BUCKET = settings.s3_bucket


def upload_file(key: str, data: bytes, content_type: str) -> str:
    """Upload un fichier dans S3, retourne la clé.

    key = identifiant unique du fichier (ex: "menu/1/2/photo.jpg")
    put_object est idempotent : re-upload écrase l'ancien fichier
    """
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
