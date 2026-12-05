"""Tunable limits for recommendations and in-app alerts.

These defaults stay in code so local and deployed environments do not need new
environment variables.
"""

ALERT_TYPES = (
    "saved_search",
    "recommendation",
    "deadline",
    "deadline_changed",
    "corrigendum",
    "stale_assessment",
    "preparation",
    "closed",
)
REMINDER_DAYS = (7, 3, 1)
CANDIDATE_LIMIT = 200
PAGE_LIMIT = 20
ALERT_BATCH = 50
ALERT_LOCK = 872211
ALERT_BEAT_SECONDS = 900
SAVED_SEARCH_LIMIT = 20
