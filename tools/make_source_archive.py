#!/usr/bin/env python3
"""Build a self-contained source archive that includes the third-party archives.

After PRs #113 and #114 moved SUNDIALS, CMinpack, LAPACK/BLAS and the MSL C
sources out of git, GitHub's automatic source archive needs network access to
configure CMake. This script packages the git tree at HEAD together with the
exact third-party archives named in ThirdParty/CMakeLists.txt under
``third-party-archives/``, verified by SHA-256, so a release can be built
offline:

    tar -xzf jmodelica-<version>-source.tar.gz
    cd jmodelica-<version>
    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \\
          -DJMODELICA_ARCHIVES=$PWD/third-party-archives

Usage:
    python tools/make_source_archive.py --version 2.17.0
    python tools/make_source_archive.py --version 0-dev --archives-dir /path/to/cache
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MIRROR_RE = re.compile(r'set\(\s*JMODELICA_MIRROR\s+"([^"]+)"')
FETCH_RE = re.compile(r"jm_fetch\(\s*([A-Za-z0-9_.-]+)(.*?)\)", re.DOTALL)


@dataclass(frozen=True)
class ArchiveSpec:
    name: str
    filename: str
    sha256: str
    url: str


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_mirror(fetch_cmake: Path) -> str:
    text = fetch_cmake.read_text(encoding="utf-8")
    match = MIRROR_RE.search(text)
    if match is None:
        raise ValueError(f"JMODELICA_MIRROR not found in {fetch_cmake}")
    return match.group(1).rstrip("/")


def parse_third_party_archives(cmake_lists: Path) -> list[ArchiveSpec]:
    text = cmake_lists.read_text(encoding="utf-8")
    specs: list[ArchiveSpec] = []
    for match in FETCH_RE.finditer(text):
        name, body = match.group(1), match.group(2)
        file_m = re.search(r"\bFILE\s+\"?([^\s\")]+)\"?", body)
        sha_m = re.search(r"\bSHA256\s+([0-9a-fA-F]{64})\b", body)
        url_m = re.search(r"\bURL\s+\"?([^\s\")]+)\"?", body)
        if not (file_m and sha_m and url_m):
            raise ValueError(f"Incomplete jm_fetch({name}) entry in {cmake_lists}")
        specs.append(
            ArchiveSpec(
                name=name,
                filename=file_m.group(1),
                sha256=sha_m.group(1).lower(),
                url=url_m.group(1),
            )
        )
    if not specs:
        raise ValueError(f"No jm_fetch(...) entries found in {cmake_lists}")
    return specs


def verify_hash(path: Path, expected: str, source: str) -> None:
    actual = sha256_file(path)
    if actual != expected:
        raise ValueError(
            f"Wrong SHA-256 for {source}: expected {expected}, got {actual}"
        )


def resolve_archive(
    spec: ArchiveSpec,
    dest_dir: Path,
    *,
    mirror: str,
    archives_dir: Path | None = None,
) -> Path:
    if archives_dir is not None:
        candidate = archives_dir / spec.filename
        if candidate.is_file():
            verify_hash(candidate, spec.sha256, str(candidate))
            return candidate

    target = dest_dir / spec.filename
    if target.is_file():
        verify_hash(target, spec.sha256, str(target))
        return target

    errors: list[str] = []
    part = dest_dir / f"{spec.filename}.part"
    for source in (f"{mirror}/{spec.filename}", spec.url):
        try:
            with urllib.request.urlopen(source, timeout=120) as response, part.open("wb") as out:
                shutil.copyfileobj(response, out)
            verify_hash(part, spec.sha256, source)
            part.replace(target)
            return target
        except (urllib.error.URLError, OSError, ValueError) as exc:
            part.unlink(missing_ok=True)
            errors.append(f"  {source}: {exc}")

    raise RuntimeError(
        f"Cannot fetch {spec.filename} (SHA-256 {spec.sha256}):\n" + "\n".join(errors)
    )


def build_source_archive(
    root: Path,
    version: str,
    output_dir: Path,
    *,
    ref: str = "HEAD",
    archives_dir: Path | None = None,
) -> Path:
    mirror = parse_mirror(root / "ThirdParty/Fetch.cmake")
    specs = parse_third_party_archives(root / "ThirdParty/CMakeLists.txt")

    prefix = f"jmodelica-{version}"
    output_dir.mkdir(parents=True, exist_ok=True)
    archive_path = output_dir / f"{prefix}-source.tar.gz"

    with tempfile.TemporaryDirectory(prefix="jm-src-archive-") as tmp_str:
        tmp = Path(tmp_str)
        cache_dir = tmp / "downloads"
        cache_dir.mkdir()

        resolved: list[tuple[ArchiveSpec, Path]] = []
        for spec in specs:
            resolved.append(
                (spec, resolve_archive(spec, cache_dir, mirror=mirror, archives_dir=archives_dir))
            )

        base_tar = tmp / "repo.tar"
        subprocess.run(
            [
                "git",
                "-C",
                str(root),
                "archive",
                "--format=tar",
                f"--prefix={prefix}/",
                "-o",
                str(base_tar),
                ref,
            ],
            check=True,
        )

        # Append the verified third-party archives and their checksum manifest.
        with tarfile.open(base_tar, "a") as tar:
            checksum_lines: list[str] = []
            for spec, file_path in sorted(resolved, key=lambda item: item[0].filename):
                info = tarfile.TarInfo(name=f"{prefix}/third-party-archives/{spec.filename}")
                info.size = file_path.stat().st_size
                info.mode = 0o644
                info.mtime = 0
                with file_path.open("rb") as handle:
                    tar.addfile(info, handle)
                checksum_lines.append(f"{spec.sha256}  {spec.filename}\n")

            manifest = "".join(checksum_lines).encode("utf-8")
            manifest_info = tarfile.TarInfo(name=f"{prefix}/third-party-archives/SHA256SUMS")
            manifest_info.size = len(manifest)
            manifest_info.mode = 0o644
            manifest_info.mtime = 0
            tar.addfile(manifest_info, io.BytesIO(manifest))

        with (
            base_tar.open("rb") as src,
            archive_path.open("wb") as raw_out,
            gzip.GzipFile(filename="", mode="wb", fileobj=raw_out, compresslevel=9, mtime=0) as gz,
        ):
            shutil.copyfileobj(src, gz)

    digest = sha256_file(archive_path)
    (output_dir / f"{archive_path.name}.sha256").write_text(
        f"{digest}  {archive_path.name}\n", encoding="utf-8"
    )
    return archive_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", required=True, help="version string (e.g. 2.17.0)")
    parser.add_argument("--output", type=Path, default=Path("dist"), help="output directory")
    parser.add_argument("--ref", default="HEAD", help="git ref to archive (default: HEAD)")
    parser.add_argument(
        "--archives-dir",
        type=Path,
        default=None,
        help="optional directory containing cached third-party archives",
    )
    args = parser.parse_args(argv)

    path = build_source_archive(
        ROOT,
        args.version,
        args.output,
        ref=args.ref,
        archives_dir=args.archives_dir,
    )
    print(f"{path}  {path.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
