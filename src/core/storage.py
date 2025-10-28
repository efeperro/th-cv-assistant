"""Storage backends for generated CV assets."""

from __future__ import annotations

import io
from abc import ABC, abstractmethod
from pathlib import Path
from typing import BinaryIO, Optional

import boto3


class StorageBackend(ABC):
    """Abstract storage contract."""

    @abstractmethod
    def save_bytes(self, path: str, data: bytes) -> None: ...

    @abstractmethod
    def save_text(self, path: str, text: str, encoding: str = "utf-8") -> None: ...

    @abstractmethod
    def exists(self, path: str) -> bool: ...

    @abstractmethod
    def open(self, path: str, mode: str = "rb"): ...


class LocalStorage(StorageBackend):
    """Store files on the local filesystem."""

    def __init__(self, root_path: Path):
        self.root_path = Path(root_path)
        self.root_path.mkdir(parents=True, exist_ok=True)

    def _full_path(self, path: str) -> Path:
        return self.root_path / path

    def save_bytes(self, path: str, data: bytes) -> None:
        full_path = self._full_path(path)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_bytes(data)

    def save_text(
        self, path: str, text: str, encoding: str = "utf-8"
    ) -> None:
        self.save_bytes(path, text.encode(encoding))

    def exists(self, path: str) -> bool:
        return self._full_path(path).exists()

    def open(self, path: str, mode: str = "rb"):
        full_path = self._full_path(path)
        return full_path.open(mode)


class S3Storage(StorageBackend):
    """Store files in S3 using boto3."""

    def __init__(
        self,
        bucket: str,
        prefix: str,
        boto3_client: Optional[boto3.client] = None,
    ):
        self.bucket = bucket
        self.prefix = prefix.rstrip("/") + "/"
        self.client = boto3_client or boto3.client("s3")

    def _key(self, path: str) -> str:
        return f"{self.prefix}{path}".lstrip("/")

    def save_bytes(self, path: str, data: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=self._key(path), Body=data)

    def save_text(
        self, path: str, text: str, encoding: str = "utf-8"
    ) -> None:
        self.save_bytes(path, text.encode(encoding))

    def exists(self, path: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=self._key(path))
            return True
        except self.client.exceptions.NoSuchKey:
            return False
        except self.client.exceptions.ClientError as exc:
            if exc.response["ResponseMetadata"]["HTTPStatusCode"] == 404:
                return False
            raise

    def open(self, path: str, mode: str = "rb") -> BinaryIO:
        if "r" not in mode:
            raise NotImplementedError("S3Storage solo soporta modo lectura.")
        response = self.client.get_object(
            Bucket=self.bucket, Key=self._key(path)
        )
        return io.BytesIO(response["Body"].read())


def create_storage(backend: str, **kwargs) -> StorageBackend:
    if backend == "local":
        return LocalStorage(kwargs["root_path"])
    if backend == "s3":
        return S3Storage(
            bucket=kwargs["bucket"],
            prefix=kwargs["prefix"],
            boto3_client=kwargs.get("client"),
        )
    raise ValueError(f"Backend de almacenamiento no soportado: {backend}")
