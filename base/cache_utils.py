"""Small cache helpers shared by HTML and API views."""

from django.core.cache import cache

HOME_TOPICS_KEY = 'home:topics:v1'
HOME_STATS_KEY = 'home:stats:v1'


def invalidate_home_cache() -> None:
    """Drop the cached home-page aggregates after rooms change."""
    cache.delete_many([HOME_TOPICS_KEY, HOME_STATS_KEY])
