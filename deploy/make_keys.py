"""Create local/keys.json with fresh random API keys (keeps an existing file).

- ingest: the app's write key (goes into every participant's setup link)
- read:   the app's read key (also in the setup link)
- download: the researcher key for the /download endpoint; never give it to participants

The write and read keys end up on participants' phones, so treat them as
"stops strangers", not as secrets. The download key is the real secret.
"""

import json
import secrets
import sys
from pathlib import Path

path = Path(__file__).resolve().parents[1] / "local" / "keys.json"
if path.exists() and "--force" not in sys.argv:
    print(f"{path} already exists; pass --force to replace it")
    sys.exit(0)

path.parent.mkdir(exist_ok=True)
download = secrets.token_urlsafe(32)
keys = {
    "ingest": secrets.token_urlsafe(24),
    "read": secrets.token_urlsafe(24),
    "download": download,
    "download_json": json.dumps(
        {"keys": [{"name": "study-owner", "key": download, "experiment_ids": ["*"]}]}
    ),
}
path.write_text(json.dumps(keys, indent=2), encoding="utf-8")
print(f"Wrote {path}")
