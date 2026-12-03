import pytest
from django.contrib.auth.models import User
from django.core.cache import cache
from rest_framework.test import APIClient

from base.models import Messages, Room, TopicFollow, Topics


@pytest.fixture(autouse=True)
def clear_cache():
    """Keep throttle history and cached summaries isolated per test."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    return User.objects.create_user(
        username='sara_ux', email='sara@example.com', password='pass1234'
    )


@pytest.fixture
def other_user(db):
    return User.objects.create_user(
        username='markus_js', email='markus@example.com', password='pass1234'
    )


@pytest.fixture
def topic(db):
    return Topics.objects.create(name='Django')


@pytest.fixture
def room(db, user, topic):
    return Room.objects.create(
        host=user,
        topic=topic,
        name='Django fundamentals',
        description='A room to learn Django.',
    )


@pytest.fixture
def message(db, user, room):
    return Messages.objects.create(user=user, room=room, body='How do migrations work?')


@pytest.fixture
def auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def other_auth_client(other_user):
    client = APIClient()
    client.force_authenticate(user=other_user)
    return client
