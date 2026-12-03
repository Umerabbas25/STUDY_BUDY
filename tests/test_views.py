import pytest

from base.models import Messages, Room, Topics

pytestmark = pytest.mark.django_db


# ── Pages ──────────────────────────────────────────────────────
def test_home_page_renders(client, room):
    response = client.get('/')

    assert response.status_code == 200
    assert b'Find your next' in response.content


def test_search_filters_rooms(client, room):
    response = client.get('/?q=django')

    assert response.status_code == 200
    assert 'django' in response.content.decode().lower()
    assert response.context['active_query'] == 'django'


def test_room_detail_shows_messages(client, message):
    response = client.get(f'/room/{message.room_id}/')

    assert response.status_code == 200
    assert message.body.encode() in response.content


def test_missing_room_returns_404(client):
    assert client.get('/room/999999/').status_code == 404


def test_profile_page(client, user, room):
    response = client.get(f'/profile/{user.id}/')

    assert response.status_code == 200
    assert user.username.encode() in response.content


# ── Auth ───────────────────────────────────────────────────────
def test_login_sets_session(client, user):
    response = client.post(
        '/login/', {'username': 'sara_ux', 'password': 'pass1234'}
    )

    assert response.status_code == 302
    assert response.url == '/'
    assert client.session['_auth_user_id'] == str(user.id)


def test_login_with_bad_password_shows_error(client, user):
    response = client.post(
        '/login/', {'username': 'sara_ux', 'password': 'wrong'}
    )

    assert response.status_code == 200
    assert b'Invalid username or password' in response.content


def test_register_creates_and_logs_in_user(client, db):
    response = client.post(
        '/register/',
        {
            'username': 'NewStudent',
            'password1': 'a-strong-password-123',
            'password2': 'a-strong-password-123',
        },
    )

    assert response.status_code == 302
    assert response.url == '/'
    assert client.session.get('_auth_user_id') is not None


def test_create_room_requires_login(client):
    response = client.get('/create-room/')

    assert response.status_code == 302
    assert '/login/' in response.url


def test_create_room_posts_and_assigns_host(client, user, topic):
    client.force_login(user)

    response = client.post(
        '/create-room/',
        {'name': 'Async Django', 'topic': topic.id, 'description': 'Celery talk'},
    )

    room = Room.objects.get(name='Async Django')
    assert response.status_code == 302
    assert response.url == f'/room/{room.id}/'
    assert room.host == user


def test_create_room_form_offers_other_topic(client, user):
    client.force_login(user)

    response = client.get('/create-room/')

    assert response.status_code == 200
    assert 'Other — type a new topic' in response.content.decode()
    assert 'id_new_topic' in response.content.decode()


def test_create_room_with_custom_topic(client, user):
    client.force_login(user)

    response = client.post(
        '/create-room/',
        {
            'name': 'Rust Systems',
            'topic': 'other',
            'new_topic': 'Rust Systems Programming',
            'description': 'Ownership and lifetimes',
        },
    )

    room = Room.objects.get(name='Rust Systems')
    assert response.status_code == 302
    assert response.url == f'/room/{room.id}/'
    assert room.topic.name == 'Rust Systems Programming'
    assert Topics.objects.filter(name__iexact='Rust Systems Programming').count() == 1


def test_custom_topic_is_reused_case_insensitively(client, user, topic):
    client.force_login(user)
    existing_topics = Topics.objects.count()

    response = client.post(
        '/create-room/',
        {'name': 'More Django', 'topic': 'other', 'new_topic': topic.name.upper()},
    )

    room = Room.objects.get(name='More Django')
    assert response.status_code == 302
    assert room.topic_id == topic.id
    assert Topics.objects.count() == existing_topics


def test_create_room_rejects_topic_and_custom_topic_together(client, user, topic):
    client.force_login(user)

    response = client.post(
        '/create-room/',
        {'name': 'Both Topics', 'topic': topic.id, 'new_topic': 'Another one'},
    )

    assert response.status_code == 200
    assert 'Choose a listed topic or type a new one, not both.' in response.content.decode()
    assert not Room.objects.filter(name='Both Topics').exists()


def test_create_room_requires_a_topic_or_custom_topic(client, user):
    client.force_login(user)

    response = client.post('/create-room/', {'name': 'No Topic'})

    assert response.status_code == 200
    assert 'Choose a topic or type a new one.' in response.content.decode()
    assert not Room.objects.filter(name='No Topic').exists()


def test_room_update_is_host_only(client, other_user, room):
    client.force_login(other_user)

    response = client.get(f'/update-room/{room.id}/')

    assert response.status_code == 403


def test_room_delete_is_host_only(client, other_user, room):
    client.force_login(other_user)

    response = client.get(f'/delete-room/{room.id}/')

    assert response.status_code == 403


def test_host_can_delete_room(client, user, room):
    client.force_login(user)

    response = client.post(f'/delete-room/{room.id}/')

    assert response.status_code == 302
    assert not Room.objects.filter(pk=room.id).exists()


def test_anonymous_user_cannot_post_message(client, room):
    response = client.post(f'/room/{room.id}/', {'body': 'Hello'})

    assert response.status_code == 302
    assert Messages.objects.count() == 0


def test_authenticated_user_can_post_message(client, user, room):
    client.force_login(user)

    response = client.post(f'/room/{room.id}/', {'body': 'A new question'})

    assert response.status_code == 302
    assert Messages.objects.filter(body='A new question', user=user).exists()


# ── Health ─────────────────────────────────────────────────────
def test_health_endpoint(client):
    response = client.get('/health/')

    assert response.status_code == 200
    data = response.json()
    assert data['status'] == 'ok'
    assert data['checks'] == {'database': 'ok', 'cache': 'ok'}
