from unittest.mock import patch

import pytest
from rest_framework.throttling import SimpleRateThrottle

from base.tasks import AIProviderError

pytestmark = pytest.mark.django_db


def _poll(client, enqueue_response):
    assert enqueue_response.status_code == 202
    status_url = enqueue_response.json()['status_url']
    return client.get(status_url)


def test_ai_endpoints_require_authentication(api_client, room, message):
    assert api_client.post(f'/api/rooms/{room.id}/summarize/').status_code in (401, 403)
    assert api_client.post(
        f'/api/messages/{message.id}/suggest-reply/'
    ).status_code in (401, 403)
    assert api_client.post(
        '/api/ai-chat/', {'query': 'Hello'}, format='json'
    ).status_code in (401, 403)


def test_summary_enqueues_and_completes(auth_client, room, message):
    with patch('base.tasks._complete', return_value='• Migrations build the schema.'):
        enqueued = auth_client.post(f'/api/rooms/{room.id}/summarize/')
        polled = _poll(auth_client, enqueued)

    assert enqueued.json()['status'] == 'queued'
    data = polled.json()
    assert data['status'] == 'SUCCESS'
    assert data['ready'] is True
    assert 'Migrations' in data['result']['summary']


def test_summary_is_served_from_cache_on_second_request(auth_client, room, message):
    with patch('base.tasks._complete', return_value='• Cached summary') as complete:
        auth_client.post(f'/api/rooms/{room.id}/summarize/')
        cached = auth_client.post(f'/api/rooms/{room.id}/summarize/')

    assert complete.call_count == 1
    assert cached.status_code == 200
    body = cached.json()
    assert body['cached'] is True
    assert body['result']['summary'] == '• Cached summary'


def test_summary_without_messages_returns_immediately(auth_client, room):
    response = auth_client.post(f'/api/rooms/{room.id}/summarize/')

    assert response.status_code == 200
    data = response.json()
    assert data['status'] == 'SUCCESS'
    assert data['result']['message_count'] == 0


def test_summary_missing_room_returns_404(auth_client):
    response = auth_client.post('/api/rooms/999999/summarize/')

    assert response.status_code == 404


def test_task_status_is_scoped_to_owner(auth_client, other_auth_client, room, message):
    with patch('base.tasks._complete', return_value='• Summary'):
        enqueued = auth_client.post(f'/api/rooms/{room.id}/summarize/')

    status_url = enqueued.json()['status_url']
    assert other_auth_client.get(status_url).status_code == 404


def test_unknown_task_id_returns_404(auth_client):
    response = auth_client.get('/api/tasks/00000000-0000-0000-0000-000000000000/')

    assert response.status_code == 404


def test_task_polling_is_not_limited_by_the_ai_scope(
    auth_client, room, message, settings
):
    rates = {
        **settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'],
        'ai': '1/hour',
        'task': '10000/hour',
    }
    with patch.object(SimpleRateThrottle, 'THROTTLE_RATES', rates), patch(
        'base.tasks._complete', return_value='• Summary'
    ):
        enqueued = auth_client.post(f'/api/rooms/{room.id}/summarize/')
        url = enqueued.json()['status_url']
        statuses = [auth_client.get(url).status_code for _ in range(6)]

    assert statuses == [200] * 6


def test_smart_reply_enqueues_and_completes(auth_client, message):
    with patch('base.tasks._complete', return_value='["Nice point", "Tell me more", "Agreed"]'):
        enqueued = auth_client.post(f'/api/messages/{message.id}/suggest-reply/')
        polled = _poll(auth_client, enqueued)

    data = polled.json()
    assert data['status'] == 'SUCCESS'
    assert data['result']['suggestions'] == ['Nice point', 'Tell me more', 'Agreed']


def test_ai_chat_enqueues_and_completes(auth_client):
    with patch('base.tasks._complete', return_value='Use class-based views.'):
        enqueued = auth_client.post(
            '/api/ai-chat/',
            {'query': 'How should I structure views?', 'room_name': 'Django room'},
            format='json',
        )
        polled = _poll(auth_client, enqueued)

    assert polled.json()['result']['response'] == 'Use class-based views.'


def test_ai_chat_validates_query(auth_client):
    response = auth_client.post('/api/ai-chat/', {}, format='json')

    assert response.status_code == 400


def test_failed_task_reports_friendly_error(auth_client, room, message):
    error = AIProviderError(
        'The AI provider rejected the configured API key (401). '
        'Update GROQ_API_KEY in the environment and try again.'
    )
    with patch('base.tasks._complete', side_effect=error):
        enqueued = auth_client.post(f'/api/rooms/{room.id}/summarize/')
        polled = _poll(auth_client, enqueued)

    data = polled.json()
    assert data['status'] == 'FAILURE'
    assert data['ready'] is True
    assert 'API key' in data['error']
