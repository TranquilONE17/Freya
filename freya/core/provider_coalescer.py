"""Disposable provider-side fragment grouping experiment, not Core middleware.

One instance per authorized response, one serial event loop. The provider
transport MUST deliver timer/heartbeat polls even when there is no text,
and perform its normal cancellation on any exception. A blocking iterator
cannot meet the delay contract without a cancellable polling transport.
Do not move, remove or replace any Core authorization, ledger, version or
receipt checks. The caller must validate each yielded group independently.
"""
import math


class StreamDenied(PermissionError):
    pass


class ProviderCoalescer:
    def __init__(self, *, valid, clock, max_pending_bytes=256, max_delay=0.025):
        if not (callable(valid) and callable(clock) and
                type(max_pending_bytes) is int and 4 <= max_pending_bytes <= 4096 and
                type(max_delay) in (int, float) and math.isfinite(max_delay)
                and 0 < max_delay <= 0.1):
            raise ValueError("Invalid fragment grouping limits.")
        self._valid, self._clock = valid, clock
        self._limit, self._delay = max_pending_bytes, max_delay
        self._pending = []
        self._size = 0
        self._since = self._last = None
        self._started = self._closed = self._busy = False

    @property
    def pending_bytes(self):
        return self._size

    @property
    def flush_deadline(self):
        """Absolute time for the next timer poll, in the supplied clock's units."""
        return None if self._since is None else self._since + self._delay

    def cancel(self):
        self._closed = True
        self._pending.clear()
        self._size = 0
        self._since = None

    def _allowed(self):
        if self._closed or self._valid() is not True or self._closed:
            raise StreamDenied("Provider response no longer authorized.")

    def _now(self):
        now = self._clock()
        if not (type(now) in (int,float) and math.isfinite(now) and
                (self._last is None or now >= self._last)):
            raise StreamDenied("Invalid stream clock.")
        self._last = now
        return now

    def _flush(self, result):
        if self._pending:
            result.append("".join(self._pending))
            self._pending.clear()
            self._size = 0
            self._since = None

    def _event(self, kind, fragment=None, received_at=None):
        if self._busy or self._closed:
            self.cancel()
            raise StreamDenied("Provider stream not available.")
        self._busy = True
        try:
            self._allowed()
            now = self._now()
            result = []
            if self._since is not None and now >= self.flush_deadline:
                self._flush(result)
            if kind == "push":
                if type(fragment) is not str or not fragment:
                    raise StreamDenied("Invalid provider fragment.")
                if received_at is None:
                    received_at = now
                elif not (type(received_at) in (float, int) and math.isfinite(received_at)
                          and received_at <= now):
                    raise StreamDenied("Invalid provider timestamp.")
                size = len(fragment.encode("utf-8"))
                if not self._started or size >= self._limit:
                    self._flush(result)
                    result.append(fragment)
                else:
                    if self._size + size > self._limit:
                        self._flush(result)
                    if not self._pending or received_at < self._since:
                        self._since = received_at
                    self._pending.append(fragment)
                    self._size += size
                    if self._size == self._limit or now >= self.flush_deadline:
                        self._flush(result)
                self._started = True
            elif kind == "finish":
                self._flush(result)
            self._allowed()
            if kind == "finish":
                self.cancel()
            return tuple(result)
        except BaseException:
            self.cancel()
            raise
        finally:
            self._busy = False

    def push(self, fragment, *, received_at=None):
        """Use the transport's local arrival time to include time spent queued."""
        return self._event("push", fragment, received_at)

    def tick(self):
        """Caller polls on the transport timer (including during a stall)."""
        return self._event("tick")

    def finish(self):
        """Flush only after normal provider completion."""
        return self._event("finish")
