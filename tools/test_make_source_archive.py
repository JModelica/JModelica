"""Tests for tools/make_source_archive.py."""

from __future__ import annotations

import hashlib
import subprocess
import tarfile
from pathlib import Path

import pytest

from make_source_archive import (
    ROOT,
    ArchiveSpec,
    build_source_archive,
    parse_mirror,
    parse_third_party_archives,
    resolve_archive,
    sha256_file,
)


def test_parse_real_cmake_files() -> None:
    mirror = parse_mirror(ROOT / "ThirdParty/Fetch.cmake")
    assert mirror.startswith("https://github.com/JModelica/third-party-archives/")

    specs = parse_third_party_archives(ROOT / "ThirdParty/CMakeLists.txt")
    filenames = {spec.filename for spec in specs}
    assert filenames == {
        "sundials-2.7.0.tar.gz",
        "cminpack-1.3.2.tar.gz",
        "lapack-3.1.1.tgz",
        "ModelicaStandardLibrary_v4.1.0.zip",
    }
    for spec in specs:
        assert len(spec.sha256) == 64
        assert spec.url.startswith("https://")


def test_resolve_archive_rejects_bad_sha256(tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "foo.tar.gz").write_bytes(b"corrupted")
    spec = ArchiveSpec(
        name="foo",
        filename="foo.tar.gz",
        sha256="0" * 64,
        url="https://example.invalid/foo.tar.gz",
    )
    with pytest.raises(ValueError, match="Wrong SHA-256"):
        resolve_archive(spec, tmp_path / "dl", mirror="https://example.invalid", archives_dir=cache)


def test_build_source_archive_offline(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "ThirdParty").mkdir(parents=True)

    payload = b"fake third-party tarball bytes"
    digest = hashlib.sha256(payload).hexdigest()

    (repo / "ThirdParty/Fetch.cmake").write_text(
        'set(JMODELICA_MIRROR "https://example.invalid/mirror" CACHE STRING "")\n',
        encoding="utf-8",
    )
    (repo / "ThirdParty/CMakeLists.txt").write_text(
        f"""
jm_fetch(demo
    FILE demo-1.0.tar.gz
    SHA256 {digest}
    URL https://example.invalid/demo-1.0.tar.gz)
""",
        encoding="utf-8",
    )
    (repo / "README.md").write_text("hello\n", encoding="utf-8")

    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True)

    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "demo-1.0.tar.gz").write_bytes(payload)

    out_dir = tmp_path / "dist"
    archive = build_source_archive(repo, "9.9.9", out_dir, archives_dir=cache)

    assert archive == out_dir / "jmodelica-9.9.9-source.tar.gz"
    sha_file = out_dir / "jmodelica-9.9.9-source.tar.gz.sha256"
    assert sha_file.read_text(encoding="utf-8") == f"{sha256_file(archive)}  {archive.name}\n"

    with tarfile.open(archive, "r:gz") as tar:
        names = set(tar.getnames())
        assert "jmodelica-9.9.9/README.md" in names
        assert "jmodelica-9.9.9/third-party-archives/demo-1.0.tar.gz" in names
        assert "jmodelica-9.9.9/third-party-archives/SHA256SUMS" in names
        extracted_payload = tar.extractfile("jmodelica-9.9.9/third-party-archives/demo-1.0.tar.gz")
        assert extracted_payload is not None
        assert extracted_payload.read() == payload
        extracted_sums = tar.extractfile("jmodelica-9.9.9/third-party-archives/SHA256SUMS")
        assert extracted_sums is not None
        assert extracted_sums.read().decode("utf-8") == f"{digest}  demo-1.0.tar.gz\n"
