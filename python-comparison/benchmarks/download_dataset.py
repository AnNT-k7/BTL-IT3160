from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "cb_ctt"
RAW_DIR = DATA_DIR / "raw"
BKS_DIR = DATA_DIR / "bks"
VAL_DIR = DATA_DIR / "validator"

GITHUB_API = "https://api.github.com"
TIMEOUT = 30


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _get_json(url: str) -> Any:
    resp = requests.get(url, timeout=TIMEOUT, headers={"Accept": "application/vnd.github+json"})
    resp.raise_for_status()
    return resp.json()


def _download_bytes(url: str) -> bytes:
    resp = requests.get(url, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.content


def _walk_github_dir(repo: str, path: str) -> list[dict[str, Any]]:
    items = _get_json(f"{GITHUB_API}/repos/{repo}/contents/{path}")
    results: list[dict[str, Any]] = []
    if isinstance(items, dict):
        items = [items]
    for item in items:
        if item["type"] == "file":
            results.append(item)
        elif item["type"] == "dir":
            results.extend(_walk_github_dir(repo, item["path"]))
    return results


def download_all() -> dict[str, Any]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    BKS_DIR.mkdir(parents=True, exist_ok=True)
    VAL_DIR.mkdir(parents=True, exist_ok=True)

    manifest: dict[str, Any] = {
        "repo_instances": [],
        "raw_files": [],
        "bks_files": [],
        "validator_files": [],
        "bks_reference": {},
    }

    # 1. Inspect iolab-uniud/cb-ctt instances/
    cb_ctt_files = _walk_github_dir("iolab-uniud/cb-ctt", "instances")
    manifest["repo_instances"] = [f["path"] for f in cb_ctt_files]
    print(f"Found {len(cb_ctt_files)} files in iolab-uniud/cb-ctt/instances")

    downloaded_names: set[str] = set()
    for item in cb_ctt_files:
        name = item["name"]
        # Download comp01..comp21 and toy/test instances
        if name.startswith("comp") or name.startswith("toy"):
            data = _download_bytes(item["download_url"])
            dest = RAW_DIR / name
            dest.write_bytes(data)
            downloaded_names.add(dest.stem)
            manifest["raw_files"].append(
                {
                    "name": name,
                    "repo_path": item["path"],
                    "url": item["download_url"],
                    "sha256": _sha256(data),
                    "bytes": len(data),
                }
            )

    # Fallback if comp11, comp15, or toy are not in iolab-uniud/cb-ctt: fetch from banbara/teaspoon
    needed_from_teaspoon = {
        f"comp{i:02d}" for i in range(1, 22) if f"comp{i:02d}" not in downloaded_names
    }
    if "toy" not in downloaded_names:
        needed_from_teaspoon.add("toy")

    if needed_from_teaspoon:
        try:
            teaspoon_bench = _walk_github_dir("banbara/teaspoon", "bench")
            for item in teaspoon_bench:
                stem = Path(item["name"]).stem
                if stem in needed_from_teaspoon and item["name"].endswith((".ectt", ".ctt")):
                    data = _download_bytes(item["download_url"])
                    dest = RAW_DIR / item["name"]
                    dest.write_bytes(data)
                    downloaded_names.add(stem)
                    manifest["raw_files"].append(
                        {
                            "name": item["name"],
                            "repo_path": f"banbara/teaspoon/{item['path']}",
                            "url": item["download_url"],
                            "sha256": _sha256(data),
                            "bytes": len(data),
                        }
                    )
        except Exception as exc:
            print(f"Warning: could not fetch missing instances from banbara/teaspoon: {exc}")

    # 2. Fetch official Udine validator.cc from banbara/teaspoon
    try:
        val_data = _download_bytes(
            "https://raw.githubusercontent.com/banbara/teaspoon/master/bin/validator.cc"
        )
        (VAL_DIR / "validator.cc").write_bytes(val_data)
        manifest["validator_files"].append(
            {
                "name": "validator.cc",
                "url": "https://raw.githubusercontent.com/banbara/teaspoon/master/bin/validator.cc",
                "sha256": _sha256(val_data),
            }
        )
        print("Downloaded official validator.cc")
    except Exception as exc:
        print(f"Warning: could not download validator.cc: {exc}")

    # 3. Inspect iolab-uniud/cb-ctt top-level and other repos for BKS .sol files and BKS table
    try:
        root_items = _get_json(f"{GITHUB_API}/repos/iolab-uniud/cb-ctt/contents")
        manifest["cb_ctt_root"] = [it["path"] for it in root_items]
        for it in root_items:
            if it["name"].lower().startswith("readme") or it["name"].endswith((".json", ".csv", ".txt", ".md")):
                if it["type"] == "file" and it.get("download_url"):
                    data = _download_bytes(it["download_url"])
                    (DATA_DIR / f"upstream_{it['name']}").write_bytes(data)
    except Exception as exc:
        print(f"Warning inspecting cb-ctt root: {exc}")

    # Fetch .sol files from Docheinstein/itc2007-cct for external validator & oracle checks
    for repo in ("iolab-uniud/cb-ctt", "banbara/teaspoon", "Docheinstein/itc2007-cct"):
        try:
            tree = _get_json(f"{GITHUB_API}/repos/{repo}/git/trees/HEAD?recursive=1")
            for entry in tree.get("tree", []):
                p = entry["path"]
                if p.endswith(".sol") and ("comp" in p or "toy" in p):
                    raw_url = f"https://raw.githubusercontent.com/{repo}/HEAD/{p}"
                    data = _download_bytes(raw_url)
                    out_name = Path(p).name.replace(".ctt.sol", ".sol")
                    dest = BKS_DIR / out_name
                    dest.write_bytes(data)
                    manifest["bks_files"].append(
                        {"name": out_name, "source": f"{repo}/{p}", "url": raw_url, "sha256": _sha256(data)}
                    )
        except Exception as exc:
            print(f"Warning scanning {repo} tree for .sol: {exc}")

    # Also query OptHub CB-CTT public API/pages if reachable
    try:
        opthub_resp = requests.get("https://opthub.uniud.it/problem/cb-ctt", timeout=TIMEOUT)
        if opthub_resp.ok:
            (DATA_DIR / "opthub_cb_ctt.html").write_text(opthub_resp.text, encoding="utf-8")
            print("Saved OptHub CB-CTT page for official BKS extraction")
    except Exception as exc:
        print(f"Note: OptHub page fetch skipped ({exc})")

    (DATA_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(
        f"Downloaded {len(manifest['raw_files'])} instances, "
        f"{len(manifest['bks_files'])} .sol files, "
        f"{len(manifest['validator_files'])} validator files"
    )
    return manifest


if __name__ == "__main__":
    download_all()
