"""Stockage objet S3 (MinIO en local, Scaleway Object Storage fr-par en production).

Client, vérification d'accès au bucket, dépôt, lecture, liste et suppression d'objets
(logo M1, PDF M6, audios M2 et leur purge M8).
Le bucket est privé : aucun objet n'est exposé par URL, l'API relit et sert les octets.

boto3 est synchrone : tout appel réseau passe par ``asyncio.to_thread`` pour ne
jamais bloquer la boucle d'événements (cf. DEC-008). Le client boto3 est
thread-safe et réutilisé (un seul par processus).
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime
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


async def deposer_objet(cle: str, contenu: bytes, type_mime: str) -> None:
    """Écrit l'objet ``cle`` (PutObject). Lève ``StorageError`` en cas d'échec."""
    client = get_s3_client()
    try:
        await asyncio.to_thread(
            client.put_object, Bucket=nom_bucket(), Key=cle, Body=contenu, ContentType=type_mime
        )
    except (ClientError, BotoCoreError) as exc:
        raise StorageError(f"Dépôt S3 impossible : {cle}") from exc


async def lire_objet(cle: str) -> bytes:
    """Relit l'objet ``cle`` en entier (GetObject). Lève ``StorageError`` en cas d'échec."""
    client = get_s3_client()

    def _lire() -> bytes:
        return client.get_object(Bucket=nom_bucket(), Key=cle)["Body"].read()

    try:
        return await asyncio.to_thread(_lire)
    except (ClientError, BotoCoreError) as exc:
        raise StorageError(f"Lecture S3 impossible : {cle}") from exc


async def supprimer_objet(cle: str) -> None:
    """Supprime l'objet ``cle`` (DeleteObject). Idempotent : un objet déjà absent n'est pas
    une erreur. Lève ``StorageError`` si le stockage refuse ou ne répond pas."""
    client = get_s3_client()
    try:
        await asyncio.to_thread(client.delete_object, Bucket=nom_bucket(), Key=cle)
    except (ClientError, BotoCoreError) as exc:
        raise StorageError(f"Suppression S3 impossible : {cle}") from exc


@dataclass(frozen=True, slots=True)
class ObjetStocke:
    cle: str
    modifie_le: datetime


async def lister_objets(prefixe: str) -> list[ObjetStocke]:
    """Objets sous ``prefixe`` (ListObjectsV2, toutes les pages). Lève ``StorageError``."""
    client = get_s3_client()

    def _lister() -> list[ObjetStocke]:
        objets: list[ObjetStocke] = []
        pages = client.get_paginator("list_objects_v2").paginate(
            Bucket=nom_bucket(), Prefix=prefixe
        )
        for page in pages:
            objets.extend(
                ObjetStocke(o["Key"], o["LastModified"])
                for o in page.get("Contents", [])
                if "Key" in o and "LastModified" in o
            )
        return objets

    try:
        return await asyncio.to_thread(_lister)
    except (ClientError, BotoCoreError) as exc:
        raise StorageError(f"Liste S3 impossible : {prefixe}") from exc
