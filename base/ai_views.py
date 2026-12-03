"""AI endpoints.

These views never call the LLM provider directly. They enqueue a Celery task
and return ``202 Accepted`` with a task id; clients poll the task status
endpoint until the job finishes.
"""

from celery.result import AsyncResult
from django.core.cache import cache
from django.shortcuts import get_object_or_404
from django.urls import reverse
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from studybud.celery import app as celery_app

from .models import Messages, Room
from .tasks import ai_chat, suggest_replies, summarize_room, summary_cache_key

TASK_OWNER_TTL = 60 * 60


class TaskEnqueuedSerializer(serializers.Serializer):
    task_id = serializers.CharField()
    status = serializers.CharField()
    status_url = serializers.CharField()
    poll_after_ms = serializers.IntegerField()


class TaskStatusSerializer(serializers.Serializer):
    task_id = serializers.CharField()
    status = serializers.CharField()
    ready = serializers.BooleanField()
    result = serializers.JSONField(required=False)
    error = serializers.CharField(required=False, allow_blank=True)


class AIChatRequestSerializer(serializers.Serializer):
    query = serializers.CharField(max_length=1000)
    room_name = serializers.CharField(max_length=200, required=False, default='General Study')
    topic_name = serializers.CharField(max_length=200, required=False, default='General')


def _enqueue(request, task, *args):
    """Queue a Celery task and remember who is allowed to read its result."""
    async_result = task.delay(*args)
    cache.set(f'task-owner:{async_result.id}', request.user.id, TASK_OWNER_TTL)
    return Response(
        {
            'task_id': async_result.id,
            'status': 'queued',
            'status_url': reverse('api-task-status', args=[async_result.id]),
            'poll_after_ms': 800,
        },
        status=status.HTTP_202_ACCEPTED,
    )


class TaskStatusView(APIView):
    """GET /api/tasks/<task_id>/ — poll an async AI job."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'task'

    @extend_schema(
        tags=['ai'],
        responses={200: TaskStatusSerializer, 404: OpenApiResponse(description='Task not found.')},
        description='Return the state and result of a previously queued AI task.',
    )
    def get(self, request, task_id):
        owner = cache.get(f'task-owner:{task_id}')
        if owner != request.user.id:
            return Response({'detail': 'Task not found.'}, status=status.HTTP_404_NOT_FOUND)

        result = AsyncResult(task_id, app=celery_app)
        payload = {
            'task_id': task_id,
            'status': result.state,
            'ready': result.ready(),
        }

        if result.successful():
            payload['result'] = result.result
        elif result.failed():
            raw = str(result.result).strip().splitlines()
            payload['error'] = (raw[0] if raw else 'The AI job failed.')[:300]

        return Response(payload)


class RoomSummaryView(APIView):
    """POST /api/rooms/<id>/summarize/ — queue a room summary.

    A cached summary is returned immediately when the conversation has not
    changed since it was generated.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'ai'

    @extend_schema(
        tags=['ai'],
        request=None,
        responses={
            200: OpenApiResponse(description='Cached summary returned immediately.'),
            202: TaskEnqueuedSerializer,
            404: OpenApiResponse(description='Room not found.'),
        },
        description='Queue (or fetch a cached) AI summary for a room discussion.',
    )
    def post(self, request, pk):
        room = get_object_or_404(Room, pk=pk)
        last_message_id = (
            room.messages_set.order_by('-id').values_list('id', flat=True).first()
        )

        if last_message_id is None:
            return Response(
                {
                    'status': 'SUCCESS',
                    'ready': True,
                    'result': {
                        'summary': 'No messages to summarize yet.',
                        'message_count': 0,
                    },
                    'cached': False,
                }
            )

        cached = cache.get(summary_cache_key(room.id, last_message_id))
        if cached:
            return Response(
                {
                    'status': 'SUCCESS',
                    'ready': True,
                    'result': cached,
                    'cached': True,
                }
            )

        return _enqueue(request, summarize_room, room.id)

    @extend_schema(exclude=True)
    def get(self, request, pk):
        return self.post(request, pk)


class SmartReplyView(APIView):
    """POST /api/messages/<id>/suggest-reply/ — queue reply suggestions."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'ai'

    @extend_schema(
        tags=['ai'],
        request=None,
        responses={202: TaskEnqueuedSerializer},
        description='Queue three AI-generated reply suggestions for a message.',
    )
    def post(self, request, pk):
        message = get_object_or_404(Messages, pk=pk)
        return _enqueue(request, suggest_replies, message.id)

    @extend_schema(exclude=True)
    def get(self, request, pk):
        return self.post(request, pk)


class AIChatView(APIView):
    """POST /api/ai-chat/ — queue a question for the study assistant."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'ai'

    @extend_schema(
        tags=['ai'],
        request=AIChatRequestSerializer,
        responses={202: TaskEnqueuedSerializer},
        description='Queue a question for the AI study assistant.',
    )
    def post(self, request):
        serializer = AIChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return _enqueue(
            request,
            ai_chat,
            data['query'],
            data.get('room_name', 'General Study'),
            data.get('topic_name', 'General'),
        )
