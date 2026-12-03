from unittest.mock import MagicMock, patch

import pytest

from base.tasks import (
    AIProviderError,
    _complete,
    _friendly_error,
    _parse_suggestions,
    ai_chat,
    suggest_replies,
    summarize_room,
    summary_cache_key,
)
from django.core.cache import cache

pytestmark = pytest.mark.django_db


def _completion(content: str, finish_reason: str = 'stop'):
    choice = MagicMock()
    choice.message.content = content
    choice.finish_reason = finish_reason
    completion = MagicMock()
    completion.choices = [choice]
    return completion


# ── Provider wrapper ───────────────────────────────────────────
def test_complete_retries_an_empty_response():
    client = MagicMock()
    client.chat.completions.create.side_effect = [
        _completion('', 'length'),
        _completion('OK'),
    ]

    with patch('base.tasks._client', return_value=client):
        assert _complete('prompt') == 'OK'

    assert client.chat.completions.create.call_count == 2


def test_complete_raises_after_repeated_empty_responses():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion('', 'length')

    with patch('base.tasks._client', return_value=client):
        with pytest.raises(AIProviderError, match='empty response'):
            _complete('prompt')

    assert client.chat.completions.create.call_count == 2


# ── Room summaries ─────────────────────────────────────────────
def test_summarize_room_returns_and_caches_summary(room, message):
    with patch('base.tasks._complete', return_value='• Key point') as complete:
        result = summarize_room.run(room.id)

    complete.assert_called_once()
    assert result['summary'] == '• Key point'
    assert result['message_count'] == 1
    assert 'generated_at' in result
    assert cache.get(summary_cache_key(room.id, message.id))['summary'] == '• Key point'


def test_summarize_empty_room_skips_provider(room):
    with patch('base.tasks._complete') as complete:
        result = summarize_room.run(room.id)

    complete.assert_not_called()
    assert result['message_count'] == 0
    assert 'No messages' in result['summary']


def test_summarize_missing_room_raises():
    with pytest.raises(AIProviderError):
        summarize_room.run(999999)


def test_summarize_includes_full_transcript(room, message, other_user):
    from base.models import Messages

    Messages.objects.create(user=other_user, room=room, body='Second message')

    with patch('base.tasks._complete', return_value='• Summary') as complete:
        summarize_room.run(room.id)

    prompt = complete.call_args.args[0]
    assert 'How do migrations work?' in prompt
    assert 'Second message' in prompt
    assert room.name in prompt


# ── Smart replies ──────────────────────────────────────────────
def test_suggest_replies_parses_json(message):
    with patch('base.tasks._complete', return_value='["A", "B", "C"]'):
        result = suggest_replies.run(message.id)

    assert result['suggestions'] == ['A', 'B', 'C']
    assert result['message_id'] == message.id


def test_suggest_replies_uses_a_reasoning_safe_token_budget(message):
    with patch('base.tasks._complete', return_value='["A"]') as complete:
        suggest_replies.run(message.id)

    assert complete.call_args.kwargs['max_tokens'] == 500


def test_suggest_replies_strips_code_fence(message):
    fenced = '```json\n["First", "Second", "Third"]\n```'

    with patch('base.tasks._complete', return_value=fenced):
        result = suggest_replies.run(message.id)

    assert result['suggestions'][0] == 'First'


def test_suggest_replies_extracts_array_from_prose(message):
    prose = 'Here you go: ["One", "Two", "Three"] — hope that helps!'

    with patch('base.tasks._complete', return_value=prose):
        result = suggest_replies.run(message.id)

    assert result['suggestions'] == ['One', 'Two', 'Three']


def test_suggest_replies_rejects_garbage(message):
    with patch('base.tasks._complete', return_value='I cannot help with that.'):
        with pytest.raises(AIProviderError):
            suggest_replies.run(message.id)


def test_parse_suggestions_limits_to_three():
    assert _parse_suggestions('["1","2","3","4"]') == ['1', '2', '3']


def test_suggest_replies_missing_message_raises():
    with pytest.raises(AIProviderError):
        suggest_replies.run(999999)


# ── Chat ───────────────────────────────────────────────────────
def test_ai_chat_returns_answer():
    with patch('base.tasks._complete', return_value='Use `makemigrations`.') as complete:
        result = ai_chat.run('How do I change a model?', 'Django room', 'Django')

    assert result['response'] == 'Use `makemigrations`.'
    prompt = complete.call_args.args[0]
    assert 'How do I change a model?' in prompt
    assert 'Django room' in prompt


def test_ai_chat_rejects_blank_query():
    with pytest.raises(AIProviderError):
        ai_chat.run('   ')


# ── Provider configuration / errors ────────────────────────────
def test_friendly_error_for_invalid_key():
    message = _friendly_error(Exception("Error code: 401 - {'error': 'Invalid API Key'}"))

    assert 'API key' in message
    assert '401' in message


def test_friendly_error_for_unavailable_model():
    message = _friendly_error(
        Exception("Error code: 404 - model_not_found: model does not exist")
    )

    assert 'GROQ_MODEL' in message


def test_friendly_error_for_rate_limit():
    assert 'rate-limiting' in _friendly_error(Exception('429 rate limit reached'))


def test_friendly_error_truncates_unknown_errors():
    message = _friendly_error(Exception('x' * 500))

    assert len(message) <= 280


def test_missing_api_key_raises(settings):
    settings.GROQ_API_KEY = ''

    with pytest.raises(AIProviderError):
        ai_chat.run('Question')
