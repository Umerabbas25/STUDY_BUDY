import pytest

from base.models import Follow, Messages, Room, TopicFollow, Topics

pytestmark = pytest.mark.django_db


def test_topic_str(topic):
    assert str(topic) == 'Django'


def test_room_str(room):
    assert str(room) == 'Django fundamentals'


def test_message_str(message):
    assert str(message) == 'How do migrations work?'


def test_messages_are_ordered_by_created(message, other_user):
    second = Messages.objects.create(
        user=other_user, room=message.room, body='Later message'
    )

    assert list(message.room.messages_set.all()) == [message, second]


def test_follow_str(user, other_user):
    follow = Follow.objects.create(follower=user, following=other_user)

    assert str(follow) == 'sara_ux follows markus_js'


def test_topic_follow_str(user, topic):
    follow = TopicFollow.objects.create(user=user, topic=topic)

    assert str(follow) == 'sara_ux follows Django'


def test_follow_is_unique(user, other_user):
    Follow.objects.create(follower=user, following=other_user)

    with pytest.raises(Exception):
        Follow.objects.create(follower=user, following=other_user)


def test_deleting_room_cascades_messages(message):
    room_id = message.room_id
    message.room.delete()

    assert not Room.objects.filter(pk=room_id).exists()
    assert Messages.objects.count() == 0


def test_topic_delete_sets_room_topic_null(topic, room):
    topic.delete()
    room.refresh_from_db()

    assert room.topic is None
