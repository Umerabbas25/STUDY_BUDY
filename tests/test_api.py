from unittest.mock import patch

import pytest
from django.conf import settings as dj_settings
from rest_framework.throttling import SimpleRateThrottle

from base.models import Follow, Messages, Room, TopicFollow

pytestmark = pytest.mark.django_db


# ── Pagination ─────────────────────────────────────────────────
def test_room_list_is_paginated(api_client, user, topic):
    for index in range(12):
        Room.objects.create(host=user, topic=topic, name=f'Room {index}')

    response = api_client.get('/api/rooms/')

    assert response.status_code == 200
    data = response.json()
    assert data['count'] == 12
    assert data['num_pages'] == 2
    assert data['page'] == 1
    assert data['page_size'] == 10
    assert len(data['results']) == 10
    assert data['next'] is not None


def test_page_size_query_param(api_client, user, topic):
    for index in range(3):
        Room.objects.create(host=user, topic=topic, name=f'Room {index}')

    data = api_client.get('/api/rooms/?page_size=2').json()

    assert data['page_size'] == 2
    assert len(data['results']) == 2
    assert data['num_pages'] == 2


def test_page_size_is_capped(api_client, room):
    data = api_client.get('/api/rooms/?page_size=1000').json()

    assert data['page_size'] == 100


# ── Room permissions ───────────────────────────────────────────
def test_room_create_requires_authentication(api_client, topic):
    response = api_client.post(
        '/api/rooms/',
        {'name': 'Anonymous room', 'topic_id': topic.id},
        format='json',
    )

    assert response.status_code in (401, 403)


def test_room_create_assigns_request_user(auth_client, user, topic):
    response = auth_client.post(
        '/api/rooms/',
        {'name': 'New room', 'description': 'Hi', 'topic_id': topic.id},
        format='json',
    )

    assert response.status_code == 201
    created = Room.objects.get(name='New room')
    assert created.host == user


def test_only_host_can_update_room(auth_client, other_auth_client, room):
    denied = other_auth_client.patch(
        f'/api/rooms/{room.id}/', {'name': 'Hijacked'}, format='json'
    )
    allowed = auth_client.patch(
        f'/api/rooms/{room.id}/', {'name': 'Updated'}, format='json'
    )

    assert denied.status_code == 403
    assert allowed.status_code == 200
    room.refresh_from_db()
    assert room.name == 'Updated'


def test_only_host_can_delete_room(auth_client, other_auth_client, room):
    denied = other_auth_client.delete(f'/api/rooms/{room.id}/')
    allowed = auth_client.delete(f'/api/rooms/{room.id}/')

    assert denied.status_code == 403
    assert allowed.status_code == 204
    assert not Room.objects.filter(pk=room.id).exists()


# ── Messages ───────────────────────────────────────────────────
def test_message_create_assigns_request_user(auth_client, user, room):
    response = auth_client.post(
        '/api/messages/',
        {'room': room.id, 'body': 'Hello everyone'},
        format='json',
    )

    assert response.status_code == 201
    created = Messages.objects.get(body='Hello everyone')
    assert created.user == user


def test_only_owner_can_delete_message(auth_client, other_auth_client, message):
    denied = other_auth_client.delete(f'/api/messages/{message.id}/')
    allowed = auth_client.delete(f'/api/messages/{message.id}/')

    assert denied.status_code == 403
    assert allowed.status_code == 204


def test_message_replies_action(api_client, message, other_user):
    reply = Messages.objects.create(
        user=other_user, room=message.room, body='Great question', reply_to=message
    )

    data = api_client.get(f'/api/messages/{message.id}/replies/').json()

    assert [item['id'] for item in data] == [reply.id]


def test_room_messages_are_threaded(api_client, message, other_user):
    Messages.objects.create(
        user=other_user, room=message.room, body='Top level'
    )
    Messages.objects.create(
        user=other_user, room=message.room, body='A reply', reply_to=message
    )

    data = api_client.get(f'/api/rooms/{message.room.id}/messages/').json()

    top_level_bodies = {item['body'] for item in data}
    assert 'Top level' in top_level_bodies
    assert 'A reply' not in top_level_bodies


# ── Follows ────────────────────────────────────────────────────
def test_topic_follow_toggles(auth_client, topic):
    first = auth_client.post(f'/api/topics/{topic.id}/follow/')
    second = auth_client.post(f'/api/topics/{topic.id}/follow/')

    assert first.status_code == 201
    assert first.json()['status'] == 'followed'
    assert second.status_code == 200
    assert second.json()['status'] == 'unfollowed'
    assert TopicFollow.objects.count() == 0


def test_user_follow_toggles(auth_client, user, other_user):
    response = auth_client.post(f'/api/users/{other_user.id}/follow/')
    again = auth_client.post(f'/api/users/{other_user.id}/follow/')

    assert response.status_code == 201
    assert response.json()['status'] == 'followed'
    assert again.json()['status'] == 'unfollowed'
    assert Follow.objects.count() == 0


def test_user_cannot_follow_self(auth_client, user):
    response = auth_client.post(f'/api/users/{user.id}/follow/')

    assert response.status_code == 400


def test_user_can_unfollow_with_delete(auth_client, user, other_user):
    Follow.objects.create(follower=user, following=other_user)

    response = auth_client.delete(f'/api/users/{other_user.id}/follow/')

    assert response.status_code == 200
    assert response.json()['status'] == 'unfollowed'
    assert Follow.objects.count() == 0


# ── Search ─────────────────────────────────────────────────────
def test_search_returns_all_entity_types(api_client, room, topic):
    data = api_client.get('/api/search/?q=django').json()

    assert set(data) == {'rooms', 'topics', 'users'}
    assert data['rooms'][0]['id'] == room.id
    assert data['topics'][0]['id'] == topic.id


# ── Auth ───────────────────────────────────────────────────────
def test_register_lowercases_username(api_client):
    response = api_client.post(
        '/api/register/',
        {'username': 'NewUser', 'email': 'new@example.com', 'password': 'secret123'},
        format='json',
    )

    assert response.status_code == 201
    assert response.json()['username'] == 'newuser'


def test_jwt_token_obtain(api_client, user):
    response = api_client.post(
        '/api/token/',
        {'username': user.username, 'password': 'pass1234'},
        format='json',
    )

    assert response.status_code == 200
    assert 'access' in response.json()
    assert 'refresh' in response.json()


def test_me_endpoint_returns_authenticated_user(auth_client, user):
    response = auth_client.get('/api/users/me/')

    assert response.status_code == 200
    assert response.json()['username'] == user.username


# ── Throttling ─────────────────────────────────────────────────
def test_ai_endpoint_is_throttled(auth_client, room, message):
    rates = {
        **dj_settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'],
        'ai': '2/hour',
    }

    with patch.object(SimpleRateThrottle, 'THROTTLE_RATES', rates), patch(
        'base.ai_views.summarize_room.delay'
    ) as delay:
        delay.return_value.id = 'fake-task'
        url = f'/api/rooms/{room.id}/summarize/'
        statuses = [auth_client.post(url).status_code for _ in range(3)]

    assert statuses[0] == 202
    assert statuses[1] == 202
    assert statuses[2] == 429
