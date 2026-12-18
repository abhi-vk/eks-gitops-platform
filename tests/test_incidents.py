import io


def test_create_incident_opens_with_timeline(incident):
    assert incident["status"] == "open"
    assert incident["source"] == "manual"
    assert incident["updates"][0]["message"] == "Incident opened as P1 in prod"


def test_create_incident_validates_input(client):
    response = client.post("/api/v1/incidents", json={"title": "x", "severity": "P9"})
    assert response.status_code == 400
    assert "error" in response.get_json()


def test_list_and_filter_incidents(client, incident):
    client.post("/api/v1/incidents", json={
        "title": "CronJob failed", "severity": "P3", "service": "cleanup",
        "environment": "dev", "created_by": "oncall",
    })
    assert len(client.get("/api/v1/incidents").get_json()) == 2
    p1_only = client.get("/api/v1/incidents?severity=P1").get_json()
    assert [i["id"] for i in p1_only] == [incident["id"]]
    assert client.get("/api/v1/incidents?status=bogus").status_code == 400


def test_missing_incident_returns_404(client):
    assert client.get("/api/v1/incidents/999").status_code == 404


def test_status_change_is_recorded(client, incident):
    response = client.patch(f"/api/v1/incidents/{incident['id']}",
                            json={"status": "investigating", "author": "oncall"})
    body = response.get_json()
    assert response.status_code == 200
    assert body["status"] == "investigating"
    assert body["updates"][-1]["message"] == "Status changed open → investigating"


def test_resolve_requires_root_cause(client, incident):
    url = f"/api/v1/incidents/{incident['id']}"
    assert client.patch(url, json={"status": "resolved", "author": "oncall"}).status_code == 400

    response = client.patch(url, json={"status": "resolved", "author": "oncall",
                                       "root_cause": "Missing env var in new release"})
    body = response.get_json()
    assert response.status_code == 200
    assert body["status"] == "resolved"
    assert body["resolved_at"] is not None


def test_add_timeline_update(client, incident):
    response = client.post(f"/api/v1/incidents/{incident['id']}/updates",
                           json={"message": "Restarted pod", "author": "oncall"})
    assert response.status_code == 201
    detail = client.get(f"/api/v1/incidents/{incident['id']}").get_json()
    assert detail["updates"][-1]["message"] == "Restarted pod"


def test_attachment_upload_and_download(client, incident):
    response = client.post(
        f"/api/v1/incidents/{incident['id']}/attachments",
        data={"file": (io.BytesIO(b"ERROR: connection refused"), "app.log"),
              "uploaded_by": "oncall"},
        content_type="multipart/form-data",
    )
    assert response.status_code == 201
    attachment = response.get_json()
    assert attachment["filename"] == "app.log"

    download = client.get(attachment["download_url"])
    assert download.status_code == 200
    assert download.data == b"ERROR: connection refused"


def test_attachment_too_large_is_rejected(app, client, incident):
    app.config["MAX_CONTENT_LENGTH"] = 1024
    response = client.post(
        f"/api/v1/incidents/{incident['id']}/attachments",
        data={"file": (io.BytesIO(b"x" * 5000), "big.log")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 413


def test_attachments_disabled_locally_without_object_storage(app, client, incident):
    app.extensions["storage"].enabled = False
    response = client.post(
        f"/api/v1/incidents/{incident['id']}/attachments",
        data={"file": (io.BytesIO(b"log"), "app.log")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 503
    assert "docker compose" in response.get_json()["error"]


def test_edit_details_of_manual_incident(client, incident):
    response = client.patch(f"/api/v1/incidents/{incident['id']}", json={
        "title": "incident-api pods crash-looping in prod",
        "service": "incident-api",   # unchanged, so not listed as edited
        "author": "oncall",
    })
    body = response.get_json()
    assert response.status_code == 200
    assert body["title"] == "incident-api pods crash-looping in prod"
    assert body["updates"][-1]["message"] == "Edited details: title"


def test_alert_created_incident_details_cannot_be_edited(client):
    created = client.post("/api/v1/incidents", json={
        "title": "PodCrashLooping", "severity": "P2", "service": "incident-api",
        "environment": "prod", "created_by": "alertmanager", "source": "alertmanager",
    }).get_json()
    url = f"/api/v1/incidents/{created['id']}"
    assert client.patch(url, json={"title": "changed", "author": "x"}).status_code == 403
    # Status changes are still allowed: people work alert-created incidents too.
    assert client.patch(url, json={"status": "investigating", "author": "x"}).status_code == 200


def test_cancel_requires_reason(client, incident):
    url = f"/api/v1/incidents/{incident['id']}"
    response = client.patch(url, json={"status": "cancelled", "author": "oncall"})
    assert response.status_code == 400
    assert "cancel_reason" in response.get_json()["error"]


def test_cancel_with_reason_keeps_the_record(client, incident):
    url = f"/api/v1/incidents/{incident['id']}"
    response = client.patch(url, json={"status": "cancelled", "author": "oncall",
                                       "cancel_reason": "Duplicate of #4"})
    body = response.get_json()
    assert response.status_code == 200
    assert body["status"] == "cancelled"
    assert body["cancel_reason"] == "Duplicate of #4"
    messages = [u["message"] for u in body["updates"]]
    assert "Status changed open → cancelled" in messages
    assert "Cancel reason: Duplicate of #4" in messages
    # Never deleted: still listed, and filterable.
    cancelled = client.get("/api/v1/incidents?status=cancelled").get_json()
    assert [i["id"] for i in cancelled] == [incident["id"]]
    # Cancelled by mistake? It can be reopened.
    assert client.patch(url, json={"status": "open", "author": "oncall"}).status_code == 200
