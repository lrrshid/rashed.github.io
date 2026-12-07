"""Download a Docker image from Docker Hub WITHOUT Docker, as a file `docker load` accepts on the offline VM.

Used by scripts/update_kit.ps1 for the offline kit (cpc-kit/): this PC has internet but no Docker Desktop, the VM has
Docker but no internet. The result is the classic `docker save` layout (manifest.json, the image config, one
<id>/layer.tar per layer, kept gzip-compressed), the same layout as the Asset Availability kit's
python-3.12.10-slim-bookworm.tar, which has loaded on the VM.

    .venv\\Scripts\\python.exe -I scripts\\fetch_image.py nginx:1.27.3-alpine cpc-kit\\nginx-1.27.3-alpine.tar
    .venv\\Scripts\\python.exe -I scripts\\fetch_image.py nginx:1.27.3-alpine out.tar --platform linux/arm64

Every download is checked: each compressed layer against the digest in the registry's manifest, and each unpacked layer
against the image config's diff_ids (what `docker load` checks too), so a damaged or altered download is refused.
Only the Python standard library is used. Anonymous Docker Hub access (public images only).
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.request

REGISTRY = "https://registry-1.docker.io"
AUTH = "https://auth.docker.io/token?service=registry.docker.io&scope=repository:{repo}:pull"
INDEX_TYPES = ("application/vnd.docker.distribution.manifest.list.v2+json", "application/vnd.oci.image.index.v1+json")
MANIFEST_TYPES = ("application/vnd.docker.distribution.manifest.v2+json", "application/vnd.oci.image.manifest.v1+json")
CHUNK = 1024 * 1024


def fail(text: str) -> None:
    print(f"ERROR: {text}", file=sys.stderr)
    sys.exit(1)


def parse_reference(ref: str) -> tuple[str, str]:
    """nginx:1.27.3-alpine -> ("library/nginx", "1.27.3-alpine"). A digest or another registry is not supported."""
    if "@" in ref or ref.count("/") > 1 or ("/" in ref and "." in ref.split("/")[0]):
        fail(f"{ref!r}: give a Docker Hub image as name:tag (for example nginx:1.27.3-alpine).")
    name, _, tag = ref.partition(":")
    if not tag:
        fail(f"{ref!r}: give an exact tag (name:tag), never 'latest' implicitly.")
    return (name if "/" in name else f"library/{name}"), tag


def token(repo: str) -> str:
    with urllib.request.urlopen(AUTH.format(repo=repo), timeout=30) as response:
        return json.load(response)["token"]


def get(url: str, auth: str, accept: tuple[str, ...] = ()) -> urllib.request.addinfourl:
    headers = {"Authorization": f"Bearer {auth}"}
    if accept:
        headers["Accept"] = ", ".join(accept)
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120)


def manifest_for(repo: str, tag: str, auth: str, platform: str) -> dict:
    """The image manifest for one platform (linux/amd64 unless told otherwise)."""
    with get(f"{REGISTRY}/v2/{repo}/manifests/{tag}", auth, INDEX_TYPES + MANIFEST_TYPES) as response:
        kind = response.headers.get("Content-Type", "").split(";")[0]
        body = json.load(response)
    if kind in MANIFEST_TYPES:
        return body                                     # a single-platform image
    if kind not in INDEX_TYPES:
        fail(f"Unexpected manifest type {kind!r} for {repo}:{tag}.")
    os_name, _, arch = platform.partition("/")
    arch, _, variant = arch.partition("/")
    for entry in body["manifests"]:
        p = entry.get("platform", {})
        if p.get("os") == os_name and p.get("architecture") == arch and (not variant or p.get("variant") == variant):
            with get(f"{REGISTRY}/v2/{repo}/manifests/{entry['digest']}", auth, MANIFEST_TYPES) as response:
                data = response.read()
            if "sha256:" + hashlib.sha256(data).hexdigest() != entry["digest"]:
                fail("The platform manifest does not match its digest.")
            return json.loads(data)
    fail(f"{repo}:{tag} has no {platform} image.")


def download_blob(repo: str, digest: str, auth: str, target: str, attempts: int = 3) -> None:
    """Download one blob to `target`, refusing it unless its SHA-256 is `digest`. Docker Hub redirects blobs to its
    download network, which now and then fails a name lookup or a connection: tried up to `attempts` times."""
    algo, _, expected = digest.partition(":")
    if algo != "sha256":
        fail(f"Unsupported digest {digest!r}.")
    for attempt in range(1, attempts + 1):
        sha = hashlib.sha256()
        try:
            with get(f"{REGISTRY}/v2/{repo}/blobs/{digest}", auth) as response, open(target, "wb") as out:
                while chunk := response.read(CHUNK):
                    sha.update(chunk)
                    out.write(chunk)
        except OSError as exc:                          # URLError, timeouts and resets are all OSError
            if attempt == attempts:
                fail(f"Could not download {digest[:19]}... after {attempts} tries: {exc}")
            print(f"    retrying ({exc})", flush=True)
            time.sleep(3 * attempt)
            continue
        if sha.hexdigest() == expected:
            return
        if attempt == attempts:
            fail(f"Download of {digest} is damaged (checksum differs) after {attempts} tries.")
        print("    checksum differs, retrying", flush=True)


def unpacked_digest(blob: str, media_type: str) -> str:
    """The sha256 hex of the layer's unpacked tar (its diff_id). The layer stays compressed in the output: `docker
    load` unpacks gzip layers itself and checks the same diff_ids (the kit's python image is stored the same way)."""
    sha = hashlib.sha256()
    if "zstd" in media_type or "tar" not in media_type:
        fail(f"Unsupported layer type {media_type!r}.")
    with open(blob, "rb") as raw:                    # gzip (the usual) or, rarely, an uncompressed tar
        gz = raw.read(2) == b"\x1f\x8b"
    with (gzip.open(blob, "rb") if gz else open(blob, "rb")) as src:
        while chunk := src.read(CHUNK):
            sha.update(chunk)
    return sha.hexdigest()


def add_file(archive: tarfile.TarFile, name: str, path: str | None = None, data: bytes | None = None) -> None:
    info = tarfile.TarInfo(name)
    info.mtime = 0
    info.mode = 0o644
    if data is not None:
        info.size = len(data)
        archive.addfile(info, io.BytesIO(data))
    else:
        info.size = os.path.getsize(path)
        with open(path, "rb") as f:
            archive.addfile(info, f)


def add_dir(archive: tarfile.TarFile, name: str) -> None:
    info = tarfile.TarInfo(name)
    info.type = tarfile.DIRTYPE
    info.mode = 0o755
    info.mtime = 0
    archive.addfile(info)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("image", help="Docker Hub image with an exact tag, e.g. nginx:1.27.3-alpine")
    parser.add_argument("output", help="the .tar file to write (docker load -i <file> on the VM)")
    parser.add_argument("--platform", default="linux/amd64", help="the VM's platform (default linux/amd64)")
    args = parser.parse_args()

    repo, tag = parse_reference(args.image)
    auth = token(repo)
    manifest = manifest_for(repo, tag, auth, args.platform)
    work = tempfile.mkdtemp(prefix="fetch-image-")
    try:
        config_digest = manifest["config"]["digest"]
        config_path = os.path.join(work, "config.json")
        download_blob(repo, config_digest, auth, config_path)
        with open(config_path, "rb") as f:
            config = json.load(f)
        if f"{config.get('os')}/{config.get('architecture')}" != "/".join(args.platform.split("/")[:2]):
            fail(f"The image is {config.get('os')}/{config.get('architecture')}, not {args.platform}.")
        diff_ids = config["rootfs"]["diff_ids"]
        if len(diff_ids) != len(manifest["layers"]):
            fail("The image config and its manifest disagree on the number of layers.")

        layers = []
        for number, (layer, diff_id) in enumerate(zip(manifest["layers"], diff_ids), start=1):
            size_mb = layer.get("size", 0) / CHUNK
            print(f"  layer {number}/{len(diff_ids)} ({size_mb:.1f} MB) {layer['digest'][:19]}...", flush=True)
            blob = os.path.join(work, f"{number}.blob")
            download_blob(repo, layer["digest"], auth, blob)
            if "sha256:" + unpacked_digest(blob, layer["mediaType"]) != diff_id:
                fail(f"Layer {number} unpacks to different content than the image config says.")
            layers.append((layer["digest"].split(":", 1)[1], blob))

        config_name = config_digest.split(":", 1)[1] + ".json"
        repo_tag = f"{repo.removeprefix('library/')}:{tag}"
        index = [{"Config": config_name, "RepoTags": [repo_tag],
                  "Layers": [f"{layer_id}/layer.tar" for layer_id, _ in layers]}]
        partial = args.output + ".partial"
        with tarfile.open(partial, "w", format=tarfile.USTAR_FORMAT) as archive:
            for layer_id, plain in layers:
                add_dir(archive, f"{layer_id}/")
                add_file(archive, f"{layer_id}/layer.tar", path=plain)
            add_file(archive, config_name, path=config_path)
            add_file(archive, "manifest.json", data=json.dumps(index).encode())
        os.replace(partial, args.output)
        print(f"Saved {repo_tag} ({args.platform}) to {args.output} "
              f"({os.path.getsize(args.output) / CHUNK:.0f} MB). On the VM: docker load -i {os.path.basename(args.output)}")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
