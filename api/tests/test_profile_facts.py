def test_profile_facts_round_trip_and_upsert(client):
    assert client.get("/profile-facts").json() == []

    created = client.put(
        "/profile-facts/work_authorization",
        json={"label": "Work authorization", "value": "US citizen"},
    )
    assert created.status_code == 200
    assert created.json()["value"] == "US citizen"

    updated = client.put(
        "/profile-facts/work_authorization",
        json={"label": "Work authorization", "value": "US citizen, no sponsorship needed"},
    )
    assert updated.json()["value"] == "US citizen, no sponsorship needed"

    listed = client.get("/profile-facts").json()
    assert len(listed) == 1
    assert listed[0]["key"] == "work_authorization"

    assert client.delete("/profile-facts/work_authorization").status_code == 204
    assert client.get("/profile-facts").json() == []


def test_a_blank_profile_value_is_rejected(client):
    response = client.put(
        "/profile-facts/salary", json={"label": "Salary", "value": "   "}
    )
    assert response.status_code == 422


def test_deleting_an_unknown_key_is_a_404(client):
    assert client.delete("/profile-facts/nope").status_code == 404


def test_a_blank_profile_label_is_rejected(client):
    response = client.put(
        "/profile-facts/salary", json={"label": "   ", "value": "120000"}
    )
    assert response.status_code == 422


def test_profile_facts_strip_inputs_and_list_in_stable_label_key_order(client):
    client.put(
        "/profile-facts/zeta",
        json={"label": "  Same label ", "value": " value z "},
    )
    client.put(
        "/profile-facts/alpha",
        json={"label": "Same label", "value": " value a "},
    )

    listed = client.get("/profile-facts").json()
    assert [(fact["key"], fact["label"], fact["value"]) for fact in listed] == [
        ("alpha", "Same label", "value a"),
        ("zeta", "Same label", "value z"),
    ]


def test_profile_fact_update_refreshes_updated_at_and_returns_an_empty_204_body(client):
    created = client.put(
        "/profile-facts/portfolio",
        json={"label": "Portfolio", "value": "https://example.com/one"},
    ).json()
    updated = client.put(
        "/profile-facts/portfolio",
        json={"label": "Portfolio", "value": "https://example.com/two"},
    ).json()

    assert updated["updated_at"] >= created["updated_at"]
    deleted = client.delete("/profile-facts/portfolio")
    assert deleted.status_code == 204
    assert deleted.content == b""
