def create(client, **fields):
    payload = {"title": "Learn Docker", **fields}
    resp = client.post("/api/tasks", json=payload)
    assert resp.status_code == 201
    return resp.get_json()


def test_list_empty(client):
    resp = client.get("/api/tasks")
    assert resp.status_code == 200
    assert resp.get_json() == []


def test_create_and_get(client):
    task = create(client, description="Write a Dockerfile")
    assert task["id"] > 0
    assert task["title"] == "Learn Docker"
    assert task["done"] is False

    resp = client.get(f"/api/tasks/{task['id']}")
    assert resp.status_code == 200
    assert resp.get_json()["description"] == "Write a Dockerfile"


def test_create_requires_title(client):
    resp = client.post("/api/tasks", json={"description": "no title"})
    assert resp.status_code == 400
    assert "title" in resp.get_json()["message"]


def test_create_rejects_non_json(client):
    resp = client.post("/api/tasks", data="hello")
    assert resp.status_code == 400


def test_update(client):
    task = create(client)
    resp = client.patch(f"/api/tasks/{task['id']}", json={"done": True})
    assert resp.status_code == 200
    assert resp.get_json()["done"] is True
    assert resp.get_json()["title"] == "Learn Docker"


def test_update_validation(client):
    task = create(client)
    resp = client.patch(f"/api/tasks/{task['id']}", json={"done": "yes"})
    assert resp.status_code == 400


def test_filter_by_done(client):
    create(client, title="A")
    create(client, title="B", done=True)
    titles = [t["title"] for t in client.get("/api/tasks?done=true").get_json()]
    assert titles == ["B"]


def test_delete(client):
    task = create(client)
    assert client.delete(f"/api/tasks/{task['id']}").status_code == 204
    assert client.get(f"/api/tasks/{task['id']}").status_code == 404


def test_not_found_is_json(client):
    resp = client.get("/api/tasks/9999")
    assert resp.status_code == 404
    assert resp.get_json()["error"] == "Not Found"
