"""Offline tests for ingest-data, process-data and app-read.

Google Cloud clients are replaced by fakes, so these run without credentials:

    pip install fastapi httpx pydantic pytest tzdata
    pytest tests
"""

import base64
import importlib.util
import json
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]

# Records shaped exactly like the app's uploads (see cozie-apple WatchSurveyInteractor
# and HealthKitInteractor): time "yyyy-MM-dd'T'HH:mm:ss.SSSZ", tags, fields.
WATCH_SURVEY = {
    "time": "2026-12-10T14:02:51.578+0800",
    "measurement": "test_study",
    "tags": {"id_onesignal": "abc", "id_participant": "P01", "id_password": "pw1"},
    "fields": {"ws_survey_count": 3, "ws_timestamp_start": "2026-12-10T14:02:30.000+0800",
               "q_thermal_preference": "No change"},
}
HEALTH_BATCH = [
    {"time": "2026-12-10T14:00:00.000+0800", "measurement": "test_study",
     "tags": {"id_onesignal": "abc", "id_participant": "P01", "id_password": "pw1"},
     "fields": {"transmit_trigger": "app_launch", "ts_heart_rate": 72.0}},
    {"time": "2026-12-10T14:05:00.000+0800", "measurement": "test_study",
     "tags": {"id_onesignal": "abc", "id_participant": "P01", "id_password": "pw1"},
     "fields": {"transmit_trigger": "app_launch", "ts_heart_rate": 75.0}},
]


# ---------------------------------------------------------------- fakes
class FakeFuture:
    def result(self, timeout=None):
        return "msg-id"


class FakePublisher:
    published = []

    def topic_path(self, project, topic):
        return f"projects/{project}/topics/{topic}"

    def publish(self, topic, data):
        FakePublisher.published.append(json.loads(data))
        return FakeFuture()


class FakeBQClient:
    project = "test-project"
    inserted = []
    fail_insert = False
    query_rows = []

    def insert_rows_json(self, table, rows, row_ids=None):
        if FakeBQClient.fail_insert:
            return [{"index": 0, "errors": ["boom"]}]
        FakeBQClient.inserted.append((table, rows, row_ids))
        return []

    def query(self, sql, job_config=None):
        FakeBQClient.last_query = (sql, job_config)
        rows = FakeBQClient.query_rows
        return types.SimpleNamespace(result=lambda: iter(rows))


def install_fakes():
    google = sys.modules.setdefault("google", types.ModuleType("google"))
    cloud = types.ModuleType("google.cloud")
    pubsub = types.ModuleType("google.cloud.pubsub_v1")
    pubsub.PublisherClient = FakePublisher
    bq = types.ModuleType("google.cloud.bigquery")
    bq.Client = FakeBQClient
    bq.QueryJobConfig = lambda **kw: kw
    bq.ScalarQueryParameter = lambda name, typ, value: (name, typ, value)
    cloud.pubsub_v1 = pubsub
    cloud.bigquery = bq
    google.cloud = cloud
    sys.modules["google.cloud"] = cloud
    sys.modules["google.cloud.pubsub_v1"] = pubsub
    sys.modules["google.cloud.bigquery"] = bq


def load(service):
    install_fakes()
    spec = importlib.util.spec_from_file_location(f"{service}_main", ROOT / service / "main.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(autouse=True)
def reset():
    FakePublisher.published.clear()
    FakeBQClient.inserted.clear()
    FakeBQClient.fail_insert = False
    FakeBQClient.query_rows = []


# ---------------------------------------------------------------- ingest
@pytest.fixture
def ingest(monkeypatch):
    monkeypatch.setenv("INGEST_API_KEYS", "k1, k2")
    return TestClient(load("ingest-data").app)


def test_ingest_requires_key(ingest):
    assert ingest.post("/ingest", json=WATCH_SURVEY).status_code == 401
    assert ingest.post("/ingest", json=WATCH_SURVEY, headers={"x-api-key": "bad"}).status_code == 401
    assert FakePublisher.published == []


def test_ingest_refuses_when_unconfigured(monkeypatch):
    monkeypatch.delenv("INGEST_API_KEYS", raising=False)
    c = TestClient(load("ingest-data").app)
    assert c.post("/", json=WATCH_SURVEY, headers={"x-api-key": "k1"}).status_code == 503


def test_ingest_single_and_batch(ingest):
    r = ingest.post("/", json=WATCH_SURVEY, headers={"x-api-key": "k2"})
    assert r.status_code == 200 and r.json()["count"] == 1
    r = ingest.post("/ingest", json=HEALTH_BATCH, headers={"x-api-key": "k1"})
    assert r.status_code == 200 and r.json()["count"] == 2
    assert len(FakePublisher.published) == 3
    msg = FakePublisher.published[0]
    assert msg["fields"]["q_thermal_preference"] == "No change"
    assert msg["tags"]["id_onesignal"] == "abc"
    assert "received_at" in msg


def test_ingest_missing_onesignal_and_extra_tags_ok(ingest):
    rec = json.loads(json.dumps(WATCH_SURVEY))
    del rec["tags"]["id_onesignal"]
    rec["tags"]["id_extra"] = "x"
    r = ingest.post("/", json=rec, headers={"x-api-key": "k1"})
    assert r.status_code == 200
    assert FakePublisher.published[0]["tags"]["id_extra"] == "x"


def test_ingest_empty_body_is_accepted(ingest):
    r = ingest.post("/", content=b"", headers={"x-api-key": "k1"})
    assert r.status_code == 200 and r.json()["count"] == 0


def test_ingest_rejects_malformed(ingest):
    assert ingest.post("/", content=b"{not json", headers={"x-api-key": "k1"}).status_code == 400
    assert ingest.post("/", json={"time": "x"}, headers={"x-api-key": "k1"}).status_code == 422


# ---------------------------------------------------------------- process
@pytest.fixture
def process():
    return TestClient(load("process-data").app)


def push(client, record, message_id="m1"):
    data = base64.b64encode(json.dumps(record).encode()).decode()
    return client.post("/", json={"message": {"data": data, "messageId": message_id}})


def test_process_stores_rows_with_ids(process):
    rec = dict(WATCH_SURVEY, received_at="2026-12-10T06:03:00+00:00")
    r = push(process, rec)
    assert r.status_code == 200
    table, rows, row_ids = FakeBQClient.inserted[0]
    assert table == "test-project.survey_data.surveys"
    assert rows[0]["time"] == "2026-12-10T14:02:51.578000+08:00"
    assert rows[0]["time_raw"] is None
    assert rows[0]["experiment_id"] == "test_study" and rows[0]["participant_id"] == "P01"
    assert json.loads(rows[0]["fields"])["ws_survey_count"] == 3
    assert row_ids == ["m1-0"]


def test_process_batch(process):
    assert push(process, HEALTH_BATCH, "m2").status_code == 200
    _, rows, row_ids = FakeBQClient.inserted[0]
    assert len(rows) == 2 and row_ids == ["m2-0", "m2-1"]


@pytest.mark.parametrize("ts,expected", [
    ("2026-12-10T14:02:51+0800", "2026-12-10T14:02:51+08:00"),
    ("2026-12-10T06:02:51.5Z", "2026-12-10T06:02:51.500000+00:00"),
    ("2026-12-10T14:02:51.578+08:00", "2026-12-10T14:02:51.578000+08:00"),
])
def test_process_time_variants(process, ts, expected):
    push(process, dict(WATCH_SURVEY, time=ts))
    assert FakeBQClient.inserted[0][1][0]["time"] == expected


def test_process_unreadable_time_kept_raw(process):
    rec = dict(WATCH_SURVEY, time="10/12/2026 2:02 PM", received_at="2026-12-10T06:03:00+00:00")
    assert push(process, rec).status_code == 200
    row = FakeBQClient.inserted[0][1][0]
    assert row["time"] == "2026-12-10T06:03:00+00:00" and row["time_raw"] == "10/12/2026 2:02 PM"


def test_process_malformed_is_acked_not_retried(process):
    assert push(process, {"time": "x", "fields": {}}).status_code == 200
    assert process.post("/", json={"nope": 1}).status_code == 200
    assert process.post("/", json={"message": {"data": "!!notbase64"}}).status_code == 200
    assert FakeBQClient.inserted == []


def test_process_bigquery_failure_is_retried(process):
    FakeBQClient.fail_insert = True
    assert push(process, WATCH_SURVEY).status_code == 500


# ---------------------------------------------------------------- app-read
@pytest.fixture
def reader(monkeypatch):
    monkeypatch.setenv("READ_API_KEYS", "r1")
    return TestClient(load("app-read").app)


PARAMS = {"id_participant": "P01", "id_experiment": "test_study", "id_password": "pw1"}


def test_read_requires_key(reader):
    assert reader.get("/", params=PARAMS).status_code == 401


def test_read_list_format(reader):
    FakeBQClient.query_rows = [{
        "n_ws": 5, "n_ws_distinct": 4,
        "last_ws": datetime(2026, 12, 10, 6, 2, tzinfo=timezone.utc),
        "last_upload": datetime(2026, 12, 10, 6, 5, tzinfo=timezone.utc),
    }]
    r = reader.get("/", params=PARAMS, headers={"x-api-key": "r1"})
    assert r.status_code == 200
    body = r.json()
    assert [x["label"] for x in body][:3] == ["Valid Survey Count", "Invalid Survey Count", "Last Watch Survey"]
    assert body[0]["data"] == "4" and body[1]["data"] == "1"
    assert body[2]["data"] == "10.12.2026 - 14:02"  # Singapore time
    sql, cfg = FakeBQClient.last_query
    assert ("password", "STRING", "pw1") in cfg["query_parameters"]


def test_read_legacy_request_format(reader):
    FakeBQClient.query_rows = [{"n_ws": 0, "n_ws_distinct": 0, "last_ws": None, "last_upload": None}]
    req = '["ws_survey_count_valid", "ws_survey_count_invalid", "ws_timestamp_survey_last"]'
    r = reader.get("/", params=dict(PARAMS, request=req), headers={"x-api-key": "r1"})
    assert r.json() == {"ws_survey_count_valid": "0", "ws_survey_count_invalid": "0",
                        "ws_timestamp_survey_last": "-"}


def test_read_needs_ids(reader):
    assert reader.get("/", headers={"x-api-key": "r1"}).status_code == 400


def test_survey_files_served_without_key(reader):
    r = reader.get("/surveys/watch_survey_thermal_short.json")
    assert r.status_code == 200 and r.json()["survey_id"] == "thermal_short"
    assert reader.get("/surveys/nope.json").status_code == 404
    assert reader.get("/surveys/..%2Fmain.py").status_code == 404
