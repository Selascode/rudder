"""Stockage objet S3 (MinIO en local, Scaleway Object Storage fr-par en production).

Volontairement minimal au stade du socle : création du client et vérification
d'accès au bucket. Aucune opération d'upload/download avant M1 (logo) et M6 (PDF).

boto3 est synchrone : tout appel réseau passe par ``asyncio.to_thread`` pour ne
jamais bloquer la boucle d'événements (cf. DEC-008). Le client boto3 est
thread-safe et réutilisé (un seul par processus).
"""

import asyncio
from functools import lru_cache
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import MissingSettingError, get_settings

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client


class StorageError(RuntimeError):
    """Bucket S3 injoignable, inexistant ou inaccessible avec les identifiants fournis."""


def _requis(nom: str, valeur: str | None) -> str:
    if not valeur:
        raise MissingSettingError(f"{nom} n'est pas défini : stockage S3 indisponible.")
    return valeur


def nom_bucket() -> str:
    return _requis("S3_BUCKET_NAME", get_settings().S3_BUCKET_NAME)


@lru_cache
def get_s3_client() -> "S3Client":
    s = get_settings()
    access_key = s.S3_ACCESS_KEY.get_secret_value() if s.S3_ACCESS_KEY else None
    secret_key = s.S3_SECRET_KEY.get_secret_value() if s.S3_SECRET_KEY else None
    return boto3.client(
        "s3",
        endpoint_url=_requis("S3_ENDPOINT_URL", s.S3_ENDPOINT_URL),
        region_name=s.S3_REGION,
        aws_access_key_id=_requis("S3_ACCESS_KEY", access_key),
        aws_secret_access_key=_requis("S3_SECRET_KEY", secret_key),
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},  # requis par MinIO, accepté par Scaleway
            connect_timeout=3,
            read_timeout=5,
            retries={"max_attempts": 2, "mode": "standard"},
        ),
    )


async def verifier_bucket() -> None:
    """Vérifie que le bucket configuré existe et est accessible (HeadBucket).

    Lève ``StorageError`` sinon, ``MissingSettingError`` si la configuration manque.
    """
    bucket = nom_bucket()
    client = get_s3_client()
    try:
        await asyncio.to_thread(client.head_bucket, Bucket=bucket)
    except (ClientError, BotoCoreError) as exc:
        raise StorageError(f"Bucket S3 « {bucket} » inaccessible") from exc
