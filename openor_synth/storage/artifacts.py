from __future__ import annotations

from pathlib import Path

from openor_synth.hashing import sha256_bytes


class ArtifactStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def put_bytes(self, payload: bytes, suffix: str = ".bin") -> tuple[str, Path]:
        digest = sha256_bytes(payload)
        path = self.root / digest[:2] / digest / f"payload{suffix}"
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(payload)
        return digest, path
