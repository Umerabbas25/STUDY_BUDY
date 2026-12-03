from django.contrib import messages as flash
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.db.models import Count, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache

from .cache_utils import HOME_STATS_KEY, HOME_TOPICS_KEY, invalidate_home_cache
from .forms import OTHER_TOPIC, RoomForm
from .models import Follow, Messages, Room, TopicFollow, Topics


# ── Auth ──────────────────────────────────────────────────────
def loginPage(request):
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip().lower()
        password = request.POST.get('password', '')

        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect('home')

        flash.error(request, 'Invalid username or password. Please try again.')

    return render(request, 'base/login_register.html', {'page': 'login'})


def logoutUser(request):
    logout(request)
    return redirect('home')


def registerPage(request):
    if request.user.is_authenticated:
        return redirect('home')

    form = UserCreationForm()

    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.username = user.username.lower()
            user.save()
            login(request, user)
            return redirect('home')
        flash.error(request, 'Please fix the errors below and try again.')

    return render(request, 'base/login_register.html', {'form': form, 'page': 'register'})


# ── Home feed ─────────────────────────────────────────────────
def home(request):
    q = request.GET.get('q', '').strip()

    rooms = Room.objects.select_related('host', 'topic').annotate(
        member_count=Count('messages__user', distinct=True),
        message_count=Count('messages', distinct=True),
    )
    if q:
        rooms = rooms.filter(
            Q(name__icontains=q)
            | Q(topic__name__icontains=q)
            | Q(description__icontains=q)
            | Q(host__username__icontains=q)
        )
    rooms = rooms.order_by('-created')

    topics = cache.get(HOME_TOPICS_KEY)
    if topics is None:
        topics = list(
            Topics.objects.annotate(room_count=Count('room')).order_by('name')
        )
        cache.set(HOME_TOPICS_KEY, topics, 120)

    stats = cache.get(HOME_STATS_KEY)
    if stats is None:
        stats = {
            'total_rooms': Room.objects.count(),
            'total_users': User.objects.count(),
        }
        cache.set(HOME_STATS_KEY, stats, 120)

    room_messages = (
        Messages.objects.select_related('user', 'room')
        .filter(room__in=rooms)
        .order_by('-created')[:5]
    )

    top_hosts = (
        User.objects.annotate(
            room_count=Count('room', distinct=True),
            follower_count=Count('followers', distinct=True),
        )
        .filter(room_count__gt=0)
        .order_by('-room_count', '-follower_count', 'username')[:4]
    )

    followed_topic_ids = []
    if request.user.is_authenticated:
        followed_topic_ids = list(
            TopicFollow.objects.filter(user=request.user).values_list('topic_id', flat=True)
        )

    context = {
        'rooms': rooms,
        'topics': topics,
        'room_count': rooms.count(),
        'room_messages': room_messages,
        'top_hosts': top_hosts,
        'followed_topic_ids': followed_topic_ids,
        'active_query': q,
        'total_rooms': stats['total_rooms'],
        'total_users': stats['total_users'],
    }
    return render(request, 'base/home.html', context)


# ── Rooms ─────────────────────────────────────────────────────
def room(request, pk):
    current_room = get_object_or_404(
        Room.objects.select_related('host', 'topic'), id=pk
    )

    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect('login')

        body = request.POST.get('body', '').strip()
        reply_to_id = request.POST.get('reply_to')

        if body:
            reply_to_obj = None
            if reply_to_id:
                reply_to_obj = Messages.objects.filter(id=reply_to_id, room=current_room).first()

            Messages.objects.create(
                user=request.user,
                room=current_room,
                body=body,
                reply_to=reply_to_obj,
            )
        return redirect('room', pk=current_room.id)

    room_messages = (
        current_room.messages_set.filter(reply_to=None)
        .select_related('user')
        .prefetch_related('replies__user')
    )
    participants = (
        User.objects.filter(messages__room=current_room).distinct().order_by('username')
    )

    context = {
        'room': current_room,
        'room_messages': room_messages,
        'participants': participants,
        'message_count': current_room.messages_set.count(),
    }
    return render(request, 'base/room.html', context)


@login_required(login_url='login')
def createRoom(request):
    form = RoomForm()

    if request.method == 'POST':
        form = RoomForm(request.POST)
        if form.is_valid():
            new_room = form.save(commit=False)
            new_room.host = request.user
            new_room.save()
            invalidate_home_cache()
            return redirect('room', pk=new_room.id)

    return render(request, 'base/room_form.html', {
        'form': form,
        'other_topic_value': OTHER_TOPIC,
    })


@login_required(login_url='login')
def updateRoom(request, pk):
    current_room = get_object_or_404(Room, id=pk)

    if request.user != current_room.host:
        return HttpResponse('You are not allowed here!!', status=403)

    form = RoomForm(instance=current_room)

    if request.method == 'POST':
        form = RoomForm(request.POST, instance=current_room)
        if form.is_valid():
            form.save()
            invalidate_home_cache()
            return redirect('room', pk=current_room.id)

    context = {
        'form': form,
        'room': current_room,
        'other_topic_value': OTHER_TOPIC,
    }
    return render(request, 'base/room_form.html', context)


@login_required(login_url='login')
def deleteRoom(request, pk):
    current_room = get_object_or_404(Room, id=pk)

    if request.user != current_room.host:
        return HttpResponse('You are not allowed here!!', status=403)

    if request.method == 'POST':
        current_room.delete()
        invalidate_home_cache()
        return redirect('home')

    return render(request, 'base/delete.html', {'obj': current_room})


@login_required(login_url='login')
def deleteMessage(request, pk):
    msg = get_object_or_404(Messages, id=pk)

    if request.user != msg.user:
        return HttpResponse('You are not allowed here!!', status=403)

    room_id = msg.room_id

    if request.method == 'POST':
        msg.delete()
        return redirect('room', pk=room_id)

    return render(request, 'base/delete.html', {'obj': msg})


# ── Profiles ──────────────────────────────────────────────────
def userProfile(request, pk):
    profile_user = get_object_or_404(User, id=pk)

    room_annotations = {
        'member_count': Count('messages__user', distinct=True),
        'message_count': Count('messages', distinct=True),
    }

    rooms_hosted = (
        Room.objects.filter(host=profile_user)
        .select_related('topic')
        .annotate(**room_annotations)
        .order_by('-created')
    )

    joined_room_ids = Messages.objects.filter(user=profile_user).values_list('room_id', flat=True)
    rooms_joined = (
        Room.objects.filter(id__in=joined_room_ids)
        .exclude(host=profile_user)
        .select_related('host', 'topic')
        .annotate(**room_annotations)
        .order_by('-created')
    )

    posts = (
        Messages.objects.filter(user=profile_user)
        .select_related('room')
        .order_by('-created')[:10]
    )

    follower_count = profile_user.followers.count()
    following_count = profile_user.following.count()

    is_following = False
    followed_topic_ids = []
    if request.user.is_authenticated:
        is_following = Follow.objects.filter(
            follower=request.user, following=profile_user
        ).exists()
        followed_topic_ids = list(
            TopicFollow.objects.filter(user=request.user).values_list('topic_id', flat=True)
        )

    context = {
        'profile_user': profile_user,
        'rooms_hosted': rooms_hosted,
        'rooms_joined': rooms_joined,
        'posts': posts,
        'topics': Topics.objects.annotate(room_count=Count('room')).order_by('name'),
        'room_count': rooms_hosted.count(),
        'post_count': profile_user.messages_set.count(),
        'follower_count': follower_count,
        'following_count': following_count,
        'is_following': is_following,
        'followed_topic_ids': followed_topic_ids,
        'total_rooms': Room.objects.count(),
    }
    return render(request, 'base/profile.html', context)


@login_required(login_url='login')
def followUser(request, pk):
    user_to_follow = get_object_or_404(User, id=pk)

    if request.user == user_to_follow:
        return redirect('user-profile', pk=pk)

    follow_obj, created = Follow.objects.get_or_create(
        follower=request.user, following=user_to_follow
    )
    if not created:
        follow_obj.delete()

    return redirect('user-profile', pk=pk)


@login_required(login_url='login')
def followTopic(request, pk):
    topic = get_object_or_404(Topics, id=pk)

    follow_obj, created = TopicFollow.objects.get_or_create(user=request.user, topic=topic)
    if not created:
        follow_obj.delete()

    next_url = request.GET.get('next', '/')
    if not next_url.startswith('/') or next_url.startswith('//'):
        next_url = '/'
    return redirect(next_url)


# ── Operations ────────────────────────────────────────────────
@never_cache
def health(request):
    """Liveness/readiness probe used by Docker and load balancers."""
    healthy = True
    checks = {}

    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
        checks['database'] = 'ok'
    except Exception:
        checks['database'] = 'error'
        healthy = False

    try:
        cache.set('health:probe', 'ok', 10)
        checks['cache'] = 'ok' if cache.get('health:probe') == 'ok' else 'error'
        if checks['cache'] != 'ok':
            healthy = False
    except Exception:
        checks['cache'] = 'error'
        healthy = False

    return JsonResponse(
        {'status': 'ok' if healthy else 'degraded', 'checks': checks},
        status=200 if healthy else 503,
    )
