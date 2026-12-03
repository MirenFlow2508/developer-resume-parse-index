"""Parse a developer resume and index its returned fields for search."""

from __future__ import annotations

import json
import os
import time
import base64
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"Infrai request rejected: {code}")
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class ResumeDocument:
    document: bytes
    collection: str
    vector: list[float]


@dataclass(frozen=True)
class ParsedResume:
    fields: dict[str, Any]
    indexed: bool


class InfraiClient:
    def __init__(self, key: str, base_url: str = "https://api.infrai.cc"):
        self.key = key
        self.base_url = base_url.rstrip("/")

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        request = Request(
            self.base_url + path,
            data=json.dumps(body).encode("utf-8"),
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
            method="POST",
        )
        for attempt in range(3):
            try:
                with urlopen(request, timeout=30) as response:
                    status = response.status
                    raw = response.read()
            except HTTPError as error:
                status = error.code
                raw = error.read()
            except URLError as error:
                if attempt == 2:
                    raise RuntimeError(f"transport error: {error.reason}") from error
                time.sleep(2**attempt)
                continue
            envelope = json.loads(raw.decode("utf-8"))
            if not envelope.get("ok"):
                detail = envelope.get("error", {})
                code = detail.get("code", "REQUEST_REJECTED")
                if status == 429 and attempt < 2:
                    time.sleep(2**attempt)
                    continue
                raise InfraiError(code, detail, status)
            return envelope.get("data", {})
        raise RuntimeError("request retry budget exhausted")

    def parse(self, document: bytes) -> dict[str, Any]:
        if not document:
            raise ValueError("document must not be empty")
        return self._post("/v1/pdf/parse", {
            "pdf": base64.b64encode(document).decode("ascii"),
        })

    def index(self, collection: str, vector: list[float], fields: dict[str, Any]) -> None:
        self._post("/v1/vector/upsert", {
            "collection": collection,
            "vectors": [{"id": "resume-1", "values": vector, "metadata": fields}],
        })


def parse_and_index(item: ResumeDocument, client: InfraiClient) -> ParsedResume:
    fields = client.parse(item.document)
    client.index(item.collection, item.vector, fields)
    return ParsedResume(fields=fields, indexed=True)


def main() -> None:
    key = os.environ.get("INFRAI_API_KEY")
    if not key:
        raise SystemExit("Set INFRAI_API_KEY before running the example")
    collection = os.environ.get("RESUME_COLLECTION")
    if not collection:
        raise SystemExit("Set RESUME_COLLECTION to an existing vector collection before running the example")
    path = os.environ.get("RESUME_PATH", "resume.pdf")
    item = ResumeDocument(open(path, "rb").read(), collection, [0.1, 0.2, 0.3])
    result = parse_and_index(item, InfraiClient(key))
    print(json.dumps({"fields": result.fields, "indexed": result.indexed}, indent=2))


if __name__ == "__main__":
    main()
