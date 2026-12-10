"""Copy the live API keys from Secret Manager into local/keys.json.

Use this on a new machine (or as a new team member) instead of make_keys.py:
it gives you the keys the deployed services and existing participant links
already use. Needs gcloud signed in with access to the project's secrets
(roles/secretmanager.secretAccessor or project owner).

    python deploy/fetch_keys.py                      # project citysyntax-research1
    python deploy/fetch_keys.py --project OTHER_ID
"""

import argparse
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GCLOUD = (shutil.which("gcloud")
          or r"C:\Program Files (x86)\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd")


def access(secret: str, project: str) -> str:
    out = subprocess.run(
        [GCLOUD, "secrets", "versions", "access", "latest", f"--secret={secret}",
         f"--project={project}"],
        capture_output=True, text=True,
    )
    if out.returncode != 0:
        raise SystemExit(f"Could not read secret {secret}: {out.stderr.strip()}")
    return out.stdout


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default="citysyntax-research1")
    ap.add_argument("--force", action="store_true", help="overwrite an existing local/keys.json")
    args = ap.parse_args()

    path = ROOT / "local" / "keys.json"
    if path.exists() and not args.force:
        raise SystemExit(f"{path} already exists; pass --force to overwrite it")

    download_json = access("cozie-download-keys", args.project)
    owner = next(
        (k["key"] for k in json.loads(download_json)["keys"] if "*" in k.get("experiment_ids", [])),
        "",
    )
    keys = {
        "ingest": access("cozie-ingest-keys", args.project).split(",")[0].strip(),
        "read": access("cozie-read-keys", args.project).split(",")[0].strip(),
        "download": owner,
        "download_json": download_json,
    }
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(keys, indent=2), encoding="utf-8")
    print(f"Wrote {path} (keys not shown)")


if __name__ == "__main__":
    main()
