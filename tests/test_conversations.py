"""Tests for conversation search and export functionality."""


def test_search_finds_by_title(client):
    client.post("/api/conversations", json={"title": "Order inquiry", "messages": "Customer: where is my order?"})
    client.post("/api/conversations", json={"title": "Refund request", "messages": "Customer: I want a refund."})
    res = client.get("/api/conversations/search?q=order")
    assert res.status_code == 200
    body = res.json()
    assert len(body) == 1
    assert body[0]["title"] == "Order inquiry"


def test_search_finds_by_message_content(client):
    client.post("/api/conversations", json={"title": "Untitled", "messages": "Customer: my laptop is broken"})
    client.post("/api/conversations", json={"title": "Other", "messages": "Customer: thanks"})
    res = client.get("/api/conversations/search?q=laptop")
    assert res.status_code == 200
    body = res.json()
    assert len(body) == 1
    assert body[0]["title"] == "Untitled"


def test_search_empty_query_returns_all(client):
    client.post("/api/conversations", json={"title": "A", "messages": "x"})
    client.post("/api/conversations", json={"title": "B", "messages": "y"})
    res = client.get("/api/conversations/search")
    assert res.status_code == 200
    assert len(res.json()) == 2


def test_search_no_match_returns_empty(client):
    client.post("/api/conversations", json={"title": "A", "messages": "x"})
    res = client.get("/api/conversations/search?q=zzzz")
    assert res.status_code == 200
    assert res.json() == []


def test_export_conversation(client):
    created = client.post(
        "/api/conversations",
        json={
            "title": "Export me",
            "customer_label": "Alice",
            "tone": "Warm",
            "messages": "Customer: hi",
            "suggestions": ["Hello Alice!", "Hi there!"],
        },
    ).json()
    cid = created["id"]
    res = client.get(f"/api/conversations/{cid}/export")
    assert res.status_code == 200
    body = res.json()
    assert body["title"] == "Export me"
    assert body["customer_label"] == "Alice"
    assert body["tone"] == "Warm"
    assert body["messages"] == "Customer: hi"
    assert body["suggestions"] == ["Hello Alice!", "Hi there!"]
    assert "created_at" in body


def test_export_nonexistent_404(client):
    res = client.get("/api/conversations/99999/export")
    assert res.status_code == 404


def test_clear_all_conversations(client):
    client.post("/api/conversations", json={"title": "A"})
    client.post("/api/conversations", json={"title": "B"})
    res = client.delete("/api/conversations")
    assert res.status_code == 200
    assert res.json()["deleted"] == 2
    assert client.get("/api/conversations").json() == []