from ui.web import WebUI


def test_settings_page_contains_provider_manager(sample_config):
    client = WebUI(sample_config, port=5678).app.test_client()

    response = client.get("/settings")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert 'id="model-providers"' in body
    assert 'id="model-registry"' in body
    assert 'id="provider-form"' in body
    assert 'id="model-form"' in body
    assert 'test-model-btn' in body


def test_settings_page_avoids_nested_forms(sample_config):
    client = WebUI(sample_config, port=5678).app.test_client()

    response = client.get("/settings")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert '<form id="provider-form"' not in body
    assert '<form id="model-form"' not in body
    assert '<div id="provider-form"' in body
    assert '<div id="model-form"' in body
