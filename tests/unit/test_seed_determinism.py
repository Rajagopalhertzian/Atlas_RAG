"""Seed corpus determinism tests."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SEED_DIR = Path(__file__).parent.parent.parent / "data" / "seed"
GEN_SCRIPT = Path(__file__).parent.parent.parent / "scripts" / "gen_seed_corpus.py"


def _file_hashes():
    hashes = {}
    if not SEED_DIR.exists():
        return hashes
    for root, dirs, files in sorted(__import__("os").walk(SEED_DIR)):
        for f in sorted(files):
            if f == "manifest.json":
                continue
            path = Path(root) / f
            with open(path, "rb") as fp:
                hashes[str(path.relative_to(SEED_DIR))] = hashlib.sha256(fp.read()).hexdigest()
    return hashes


class TestSeedDeterminism:
    def test_seed_directory_exists(self):
        assert SEED_DIR.is_dir(), f"Seed dir {SEED_DIR} does not exist; run `make seed`"

    def test_manifest_exists_and_valid(self):
        manifest_file = SEED_DIR / "manifest.json"
        assert manifest_file.is_file()
        manifest = json.loads(manifest_file.read_text())
        assert "document_count" in manifest
        assert "documents" in manifest
        assert manifest["document_count"] == len(manifest["documents"])
        assert manifest["document_count"] > 0

    def test_each_document_has_meta_file(self):
        for doc in json.loads((SEED_DIR / "manifest.json").read_text())["documents"]:
            meta_file = SEED_DIR / doc["meta_file"]
            assert meta_file.is_file(), f"Missing meta file {meta_file}"
            meta = json.loads(meta_file.read_text())
            assert "tenant_id" in meta
            assert "content_hash" in meta
            assert "acl_principals" in meta
            assert "uri" in meta
            assert "title" in meta
            assert "mime" in meta

    def test_all_documents_have_content_hash(self):
        manifest = json.loads((SEED_DIR / "manifest.json").read_text())
        for doc in manifest["documents"]:
            assert doc["content_hash"], f"Missing content_hash for {doc['file']}"
            assert len(doc["content_hash"]) == 64  # SHA256 hex

    def test_deterministic_rerun(self):
        """Running the seed script twice produces identical file contents."""
        before = _file_hashes()
        assert before, "No seed files found; run `make seed` first"
        result = subprocess.run([sys.executable, str(GEN_SCRIPT)], capture_output=True, text=True)
        assert result.returncode == 0, f"Seed script failed: {result.stderr}"
        after = _file_hashes()
        assert before == after, "Seed corpus is not deterministic across runs"
        for k in before:
            if before[k] != after.get(k):
                pytest.fail(f"Changed: {k}")


class TestSeedContent:
    def test_acme_tenant_present(self):
        manifest = json.loads((SEED_DIR / "manifest.json").read_text())
        tenants = {d["tenant_id"] for d in manifest["documents"]}
        assert "acme" in tenants

    def test_documents_have_acl_principals(self):
        manifest = json.loads((SEED_DIR / "manifest.json").read_text())
        for doc in manifest["documents"]:
            assert isinstance(doc["acl_principals"], list)
            assert len(doc["acl_principals"]) > 0

    def test_content_file_matches_hash(self):
        manifest = json.loads((SEED_DIR / "manifest.json").read_text())
        import hashlib
        for doc in manifest["documents"]:
            content_file = SEED_DIR / doc["file"]
            assert content_file.is_file()
            content = content_file.read_bytes()
            actual_hash = hashlib.sha256(content).hexdigest()
            assert actual_hash == doc["content_hash"], f"Hash mismatch for {doc['file']}"
