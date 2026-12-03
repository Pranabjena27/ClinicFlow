"""
Sliding-Window Login Attempt Rate Limiter (Brute-Force Defense)
Rule 2.1: Maximum 5 failed attempts per 15-minute window per IP / account identifier.
"""

from collections import defaultdict
from datetime import datetime, timezone, timedelta
import threading
from typing import Dict, List, Tuple


class SlidingWindowRateLimiter:
    """
    Thread-safe in-memory sliding-window rate limiter for tracking failed login attempts.
    """

    def __init__(self, max_attempts: int = 5, window_seconds: int = 900):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        # key -> list of UTC timestamps of failed attempts
        self._attempts: Dict[str, List[datetime]] = defaultdict(list)
        self._lock = threading.Lock()

    def record_failure(self, key: str) -> int:
        """
        Records a failed attempt for the given key and returns the current count
        of failed attempts within the active sliding window.
        """
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(seconds=self.window_seconds)

        with self._lock:
            # Periodic bounded cleanup when cache grows large
            if len(self._attempts) > 5000:
                stale_keys = [
                    k for k, vals in self._attempts.items()
                    if not any(ts > cutoff for ts in vals)
                ]
                for stale_k in stale_keys:
                    del self._attempts[stale_k]

            # Clean expired timestamps
            valid_attempts = [ts for ts in self._attempts[key] if ts > cutoff]
            valid_attempts.append(now)
            self._attempts[key] = valid_attempts
            return len(valid_attempts)

    def is_locked(self, key: str) -> Tuple[bool, int]:
        """
        Checks whether the key is currently locked out.
        Returns (is_locked: bool, retry_after_seconds: int).
        """
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(seconds=self.window_seconds)

        with self._lock:
            valid_attempts = [ts for ts in self._attempts[key] if ts > cutoff]
            self._attempts[key] = valid_attempts

            if len(valid_attempts) >= self.max_attempts:
                # Oldest attempt in the window determines when the lock will expire
                oldest_in_window = valid_attempts[0]
                lockout_end = oldest_in_window + timedelta(seconds=self.window_seconds)
                remaining_seconds = max(1, int((lockout_end - now).total_seconds()))
                return True, remaining_seconds

            return False, 0

    def reset(self, key: str) -> None:
        """
        Resets failed attempts upon successful authentication.
        """
        with self._lock:
            if key in self._attempts:
                del self._attempts[key]


# Global rate limiter instances for auth endpoints
login_rate_limiter = SlidingWindowRateLimiter(max_attempts=5, window_seconds=900)
ip_rate_limiter = SlidingWindowRateLimiter(max_attempts=20, window_seconds=900)
reset_rate_limiter = SlidingWindowRateLimiter(max_attempts=5, window_seconds=900)

