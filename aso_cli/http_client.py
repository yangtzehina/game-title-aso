"""HTTP client with disk cache, per-host rate limiting, and anti-bot circuit breaking."""

from __future__ import annotations

import hashlib
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

CAPTCHA_MARKERS = (
    "安全验证码",
    "请输入验证码",
    "滑动验证",
    "人机验证",
    "访问异常",
    "antispider",
    "verify you are human",
    "cf-challenge",
    "g-recaptcha",
    "hcaptcha",
)


@dataclass
class FetchResult:
    """Result returned by HttpClient.get_text or HttpClient.get_json."""

    ok: bool
    url: str
    status: int = 0
    text: str = ""
    data: Any = None
    error: str = ""
    blocked: bool = False
    from_cache: bool = False


def looks_like_captcha(text: str) -> bool:
    """Detect common CAPTCHA or anti-bot verification gates without bypassing them."""
    head = text[:8000].lower()
    return any(marker in head for marker in CAPTCHA_MARKERS)


class HttpClient:
    """Thread-safe HTTP client with polite per-host throttling and disk caching."""

    def __init__(
        self,
        cache_dir: Path | None = None,
        cache_ttl_seconds: int = 86400,
        min_delay: float = 0.25,
        timeout: float = 10.0,
        use_cache: bool = True,
    ) -> None:
        self.cache_dir = cache_dir
        self.cache_ttl_seconds = cache_ttl_seconds
        self.min_delay = max(0.0, min_delay)
        self.timeout = timeout
        self.use_cache = use_cache and cache_dir is not None
        if self.use_cache and self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

        self._lock = threading.Lock()
        self._host_locks: dict[str, threading.Lock] = {}
        self._last_request_at: dict[str, float] = {}
        self._blocked_hosts: set[str] = set()

    def _get_host_lock(self, host: str) -> threading.Lock:
        with self._lock:
            if host not in self._host_locks:
                self._host_locks[host] = threading.Lock()
            return self._host_locks[host]

    def _cache_path(self, url: str) -> Path | None:
        if not self.use_cache or self.cache_dir is None:
            return None
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def _read_cache(self, url: str) -> FetchResult | None:
        path = self._cache_path(url)
        if path is None or not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            ts = float(payload.get("ts", 0))
            if self.cache_ttl_seconds > 0 and (time.time() - ts) > self.cache_ttl_seconds:
                return None
            return FetchResult(
                ok=bool(payload.get("ok", False)),
                url=url,
                status=int(payload.get("status", 0)),
                text=str(payload.get("text", "")),
                data=payload.get("data"),
                error=str(payload.get("error", "")),
                blocked=bool(payload.get("blocked", False)),
                from_cache=True,
            )
        except Exception:
            return None

    def _write_cache(self, result: FetchResult) -> None:
        path = self._cache_path(result.url)
        if path is None or not result.ok:
            return
        try:
            payload = {
                "ts": time.time(),
                "url": result.url,
                "status": result.status,
                "ok": result.ok,
                "text": result.text,
                "data": result.data,
                "error": result.error,
                "blocked": result.blocked,
            }
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def is_host_blocked(self, url: str) -> bool:
        host = urllib.parse.urlparse(url).netloc
        with self._lock:
            return host in self._blocked_hosts

    def get_text(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        check_captcha: bool = False,
        retries: int = 1,
    ) -> FetchResult:
        """Fetch URL as UTF-8 text with cache, per-host throttling, and anti-bot checks."""
        cached = self._read_cache(url)
        if cached is not None:
            return cached

        host = urllib.parse.urlparse(url).netloc
        if self.is_host_blocked(url):
            return FetchResult(
                ok=False,
                url=url,
                blocked=True,
                error=f"Host {host} paused after anti-bot/CAPTCHA gate",
            )

        merged_headers = dict(DEFAULT_HEADERS)
        if headers:
            merged_headers.update(headers)

        host_lock = self._get_host_lock(host)
        last_err = ""
        for attempt in range(retries + 1):
            with host_lock:
                if host in self._blocked_hosts:
                    return FetchResult(
                        ok=False,
                        url=url,
                        blocked=True,
                        error=f"Host {host} paused after anti-bot/CAPTCHA gate",
                    )
                now = time.monotonic()
                elapsed = now - self._last_request_at.get(host, 0.0)
                if elapsed < self.min_delay:
                    time.sleep(self.min_delay - elapsed)
                self._last_request_at[host] = time.monotonic()

                req = urllib.request.Request(url, headers=merged_headers)
                try:
                    with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                        raw = resp.read()
                        text = raw.decode("utf-8", errors="replace")
                        if check_captcha and looks_like_captcha(text):
                            with self._lock:
                                self._blocked_hosts.add(host)
                            return FetchResult(
                                ok=False,
                                url=url,
                                status=resp.status,
                                blocked=True,
                                error=f"CAPTCHA/anti-bot page detected on {host}",
                            )
                        res = FetchResult(ok=True, url=url, status=resp.status, text=text)
                        self._write_cache(res)
                        return res
                except urllib.error.HTTPError as exc:
                    last_err = f"HTTP {exc.code}: {exc.reason}"
                    if exc.code in (403, 429):
                        with self._lock:
                            self._blocked_hosts.add(host)
                        return FetchResult(
                            ok=False,
                            url=url,
                            status=exc.code,
                            blocked=True,
                            error=last_err,
                        )
                    if exc.code < 500:
                        return FetchResult(ok=False, url=url, status=exc.code, error=last_err)
                except Exception as exc:
                    last_err = str(exc)

            if attempt < retries:
                time.sleep(0.4 * (attempt + 1))

        return FetchResult(ok=False, url=url, error=last_err or "Request failed")

    def get_json(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        retries: int = 1,
    ) -> FetchResult:
        """Fetch URL and parse JSON response."""
        res = self.get_text(url, headers=headers, check_captcha=False, retries=retries)
        if not res.ok:
            return res
        if res.data is not None:
            return res
        try:
            res.data = json.loads(res.text)
            self._write_cache(res)
            return res
        except Exception as exc:
            return FetchResult(
                ok=False,
                url=url,
                status=res.status,
                text=res.text[:200],
                error=f"JSON decode error: {exc}",
            )
