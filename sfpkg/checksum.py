"""Checksum utilities for .sfpkg integrity verification."""

import hashlib


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def checksum_entry(path: str, content: bytes) -> dict:
    return {"path": path, "sha256": sha256_bytes(content)}
