"""Make one Cozie setup link (and QR code) per participant.

Opening the link on the participant's iPhone (or scanning the QR code with the
camera) configures the App Store Cozie app: your backend URLs and keys, their
participant ID and password, the experiment ID, the watch survey and reminders.

    python deploy/make_setup_links.py local/study.json

Copy deploy/study.example.json to local/study.json and edit it first.
Writes local/setup/participants.csv and local/setup/index.html (a printable
sheet with QR codes if the ``qrcode`` package is installed).
Participant passwords are kept in participants.csv and reused on later runs,
so re-running never changes an existing participant's link credentials.

The links contain the app's write and read keys. Hand each participant only
their own link; never share the download key.
"""

import base64
import csv
import html
import json
import secrets
import shutil
import string
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "local" / "setup"
GCLOUD = (shutil.which("gcloud")
          or r"C:\Program Files (x86)\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd")
BUILT_IN_TITLES = {"Thermal (short)", "Thermal (long)", "Demo", "Noise and privacy",
                   "Movement", "Privacy", "Infection Risk"}
PASSWORD_CHARS = string.ascii_letters + string.digits  # app allows more; keep URL-safe


def service_url(name: str, project: str, region: str) -> str:
    out = subprocess.run(
        [GCLOUD, "run", "services", "describe", name, f"--region={region}",
         f"--project={project}", "--format=value(status.url)"],
        capture_output=True, text=True, check=True,
    )
    return out.stdout.strip()


def participant_ids(study: dict) -> list:
    if study.get("participants"):
        return list(study["participants"])
    n = int(study.get("participant_count", 0))
    prefix = study.get("participant_prefix", "P")
    return [f"{prefix}{i:02d}" for i in range(1, n + 1)]


def main() -> None:
    study_path = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "local" / "study.json")
    study = json.loads(study_path.read_text(encoding="utf-8"))
    keys = json.loads((ROOT / "local" / "keys.json").read_text(encoding="utf-8"))
    project = study.get("project", "citysyntax-research1")
    region = study.get("region", "asia-southeast1")

    write_url = study.get("api_write_url") or service_url("cozie-ingest", project, region)
    read_url = study.get("api_read_url") or service_url("cozie-app-read", project, region)
    survey = study.get("watch_survey", "watch_survey_thermal_short.json")
    survey_url = survey if survey.startswith("http") else f"{read_url}/surveys/{survey}"
    title = study.get("watch_survey_title", "Thermal short (study)")
    # The app swaps in its own GitHub copy when the title matches a built-in survey,
    # which would bypass survey_url; refuse those titles.
    if title in BUILT_IN_TITLES:
        sys.exit(f"watch_survey_title {title!r} is a built-in Cozie title; pick another so your survey URL is used")

    OUT.mkdir(parents=True, exist_ok=True)
    csv_path = OUT / "participants.csv"
    passwords = {}
    if csv_path.exists():
        with csv_path.open(encoding="utf-8") as f:
            passwords = {r["id_participant"]: r["id_password"] for r in csv.DictReader(f)}

    rows = []
    for pid in participant_ids(study):
        password = passwords.get(pid) or "".join(secrets.choice(PASSWORD_CHARS) for _ in range(16))
        config = {
            "id_participant": pid,
            "id_experiment": study["experiment_id"],
            "id_password": password,
            "wss_title": title,
            "wss_goal": int(study.get("wss_goal", 100)),
            "wss_time_out": int(study.get("wss_time_out", 55)),
            "wss_reminder_enabled": bool(study.get("wss_reminder_enabled", True)),
            "wss_reminder_interval": int(study.get("wss_reminder_interval", 60)),
            "wss_participation_days": study.get("wss_participation_days", "Mo,Tu,We,Th,Fr"),
            "wss_participation_time_start": study.get("wss_participation_time_start", "09:00"),
            "wss_participation_time_end": study.get("wss_participation_time_end", "18:00"),
            "pss_reminder_enabled": bool(study.get("pss_reminder_enabled", False)),
            "pss_reminder_days": study.get("pss_reminder_days", ""),
            "pss_reminder_time": study.get("pss_reminder_time", ""),
            "api_read_url": read_url,
            "api_read_key": keys["read"],
            "api_write_url": write_url,
            "api_write_key": keys["ingest"],
            "api_watch_survey_url": survey_url,
            "api_phone_survey_url": study.get("phone_survey_url", ""),
        }
        for optional in ("cutoff_time", "distance_filter"):
            if study.get(optional) is not None:
                config[optional] = float(study[optional])
        b64 = base64.b64encode(json.dumps(config, separators=(",", ":")).encode()).decode()
        link = f"cozie://param?data={quote(b64, safe='')}"
        rows.append({"id_participant": pid, "id_password": password, "link": link})

    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id_participant", "id_password", "link"])
        w.writeheader()
        w.writerows(rows)

    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        qrcode = None

    cards = []
    for r in rows:
        qr = ""
        if qrcode:
            img = qrcode.make(r["link"], image_factory=qrcode.image.svg.SvgPathImage, box_size=8)
            qr = img.to_string(encoding="unicode")
        cards.append(
            f'<section><h2>{html.escape(r["id_participant"])}</h2>{qr}'
            f'<p>Scan with the iPhone camera after installing Cozie from the App Store, '
            f'or open this link on the phone:</p><code>{html.escape(r["link"])}</code></section>'
        )
    (OUT / "index.html").write_text(
        "<!DOCTYPE html><meta charset='utf-8'><title>Cozie setup - "
        + html.escape(study["experiment_id"])
        + "</title><style>body{font:14px system-ui;margin:2em}section{page-break-inside:avoid;"
        "border-bottom:1px solid #ccc;padding:1em 0}svg{width:320px;height:320px}"
        "code{word-break:break-all;font-size:9px;color:#555}</style>"
        + "".join(cards),
        encoding="utf-8",
    )
    print(f"{len(rows)} participants -> {csv_path} and {OUT / 'index.html'}")
    print(f"write URL: {write_url}\nread URL:  {read_url}\nsurvey:    {survey_url}")


if __name__ == "__main__":
    main()
