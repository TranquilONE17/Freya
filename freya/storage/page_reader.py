"""Read-only, bounded replica and cache exercise for synthetic data.

The caller owns the task, live policy, resource reservation, trusted source
adapters and independent latest plan witness. A capability must verify its
own immutable ordered workload and all those bindings in current/live.
A source may report ReplicaUnavailable only after an inert read has ended
with no pending effect. Adapters must enforce I/O and process time limits.
The synchronous reader can reject late replies but cannot preempt a callback.
There is no dispatch, network, release, mutation of storage or delivery here.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
from hashlib import sha256
import json
import re
from secrets import token_hex
from time import monotonic_ns

_MAX_BYTES = 4 * 1024 * 1024
_MAX_PAGES = 1024
_MAX_READS = 1024
_MAX_CACHE = 1024 * 1024
_MAX_TRANSFER = 16 * 1024 * 1024


class ReadDenied(PermissionError):
    """Withhold the complete read and defer to existing authority."""


class ReplicaUnavailable(Exception):
    """Trusted adapter confirms this source is unavailable and quiescent."""


def _need(condition):
    if not condition:
        raise ReadDenied("Page evidence unavailable.")


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _hex(value, size=64):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{%d}" % size, value) is not None


def _digest(domain, obj):
    encoded = json.dumps(obj, separators=(",", ":"), allow_nan=False).encode("ascii")
    return sha256(b"freya.pages.v1/" + domain + b"\0" + encoded).hexdigest()


def _layout(size, page_size):
    _need(_integer(size, 1, _MAX_BYTES) and _integer(page_size, 512, 65536)
          and page_size & (page_size-1) == 0)
    count = (size + page_size-1) // page_size
    _need(count <= _MAX_PAGES)
    return count


@dataclass(frozen=True, slots=True)
class PagePlan:
    generation: int
    size: int
    page_size: int
    pages: tuple[str, ...]
    replicas: tuple[str, ...]
    cache_bytes: int
    timeout_ms: int

    def identity(self):
        _need(type(self) is PagePlan and _integer(self.generation, 1, 2**63-1)
              and type(self.pages) is tuple and len(self.pages) == _layout(self.size, self.page_size)
              and all(_hex(h) for h in self.pages)
              and type(self.replicas) is tuple and 1 <= len(self.replicas) <= 4
              and all(_hex(r, 32) for r in self.replicas)
              and len(set(self.replicas)) == len(self.replicas)
              and _integer(self.cache_bytes, 0, _MAX_CACHE)
              and _integer(self.timeout_ms, 1, 30000))
        return _digest(b"plan", (self.generation, self.size, self.page_size, self.pages,
                                 self.replicas, self.cache_bytes, self.timeout_ms))


def make_plan(data, *, generation, page_size, replicas, cache_bytes, timeout_ms):
    """Use trusted fixture bytes before the trial, never an unverified replica."""
    _need(type(data) is bytes)
    _layout(len(data), page_size)
    pages = tuple(sha256(data[i:i+page_size]).hexdigest()
                  for i in range(0, len(data), page_size))
    plan = PagePlan(generation, len(data), page_size, pages, replicas, cache_bytes, timeout_ms)
    plan.identity()
    return plan


@dataclass(frozen=True, slots=True)
class PageRequest:
    run: str
    sequence: int
    plan: str
    generation: int
    replica: str
    index: int
    timeout_ms: int

    def binding(self):
        _need(type(self) is PageRequest and _hex(self.run, 32) and _hex(self.plan)
              and _hex(self.replica, 32) and _integer(self.sequence, 1, _MAX_READS+3)
              and _integer(self.generation, 1, 2**63-1)
              and _integer(self.index, 0, _MAX_PAGES-1)
              and _integer(self.timeout_ms, 1, 30000))
        return (self.run, self.sequence, self.plan, self.generation,
                self.replica, self.index, self.timeout_ms)


@dataclass(frozen=True, slots=True)
class PageReply:
    request: PageRequest
    data: bytes = field(repr=False)


@dataclass(frozen=True, slots=True)
class PageReport:
    plan: str
    workload: str
    run: str
    digest: str
    bytes_read: int
    source_bytes: int
    attempts: int
    failovers: int
    cache_hits: int
    peak_cache_bytes: int
    elapsed_ns: int


def _workload(plan, pin, indexes):
    _need(type(indexes) is tuple and 1 <= len(indexes) <= _MAX_READS
          and all(_integer(i, 0, len(plan.pages)-1) for i in indexes))
    total = sum(min(plan.page_size, plan.size-i*plan.page_size) for i in indexes)
    _need(total <= _MAX_TRANSFER)
    return _digest(b"workload", (pin, indexes)), total


def workload_identity(plan, indexes):
    """Allow the host to pin the exact ordered request before admission."""
    _need(type(plan) is PagePlan)
    return _workload(plan, plan.identity(), indexes)[0]


def read_pages(plan, indexes, *, fetch, current, live, expected_workload):
    """Return only a digest and counts after complete verification.

    current() must check the retained authority including its generation
    and return the pinned plan digest. live() must check the live scope,
    admitted workload, capacity and any latched revocation. The host retains
    expected_workload separately before accepting caller-supplied indexes. Callbacks
    are trusted host code. No data or intermediate results are streamed.
    """
    try:
        return _read(plan, indexes, fetch, current, live, expected_workload)
    except Exception:
        raise ReadDenied("Page evidence unavailable.") from None


def _read(plan, indexes, fetch, current, live, expected_workload):
    started = monotonic_ns()
    _need(type(plan) is PagePlan and all(callable(fn) for fn in (fetch, current, live)))
    pin = plan.identity()
    workload, total = _workload(plan, pin, indexes)
    _need(_hex(expected_workload) and expected_workload == workload)
    # Private snapshot prevents later callback changes to a supplied record
    # from changing page identity, route order or the cache/deadline limits.
    spec = PagePlan(plan.generation, plan.size, plan.page_size, plan.pages,
                    plan.replicas, plan.cache_bytes, plan.timeout_ms)
    _need(spec.identity() == pin)
    deadline = started + spec.timeout_ms * 1_000_000
    previous = started

    def check():
        nonlocal previous
        _need(live() is True)
        observed = current()
        _need(_hex(observed) and observed == pin and live() is True and plan == spec
              and type(plan.generation) is int and type(plan.cache_bytes) is int
              and type(plan.timeout_ms) is int and type(plan.size) is int)
        now = monotonic_ns()
        _need(previous <= now < deadline)
        previous = now
        return now

    run = token_hex(16)
    cache = OrderedDict()
    resident = peak = hits = attempts = route = transferred = 0
    result = sha256()
    for index in indexes:
        now = check()
        if index in cache:
            body = cache[index]
            cache.move_to_end(index)
            hits += 1
        else:
            size = min(spec.page_size, spec.size-index*spec.page_size)
            while True:
                # Round down so the host adapter cannot extend the deadline.
                remaining = (deadline-now) // 1_000_000
                _need(remaining > 0 and route < len(spec.replicas))
                attempts += 1
                req = PageRequest(run, attempts, pin, spec.generation,
                                  spec.replicas[route], index, remaining)
                binding = req.binding()
                try:
                    reply = fetch(req)
                except ReplicaUnavailable as fault:
                    _need(type(fault) is ReplicaUnavailable and req.binding() == binding)
                    route += 1
                    now = check()
                    continue
                _need(type(reply) is PageReply and type(reply.request) is PageRequest
                      and req.binding() == binding and reply.request.binding() == binding)
                body = reply.data
                _need(type(body) is bytes and len(body) == size
                      and sha256(body).hexdigest() == spec.pages[index])
                check()
                transferred += len(body)
                break
            if size <= spec.cache_bytes:
                while resident+size > spec.cache_bytes:
                    resident -= len(cache.popitem(last=False)[1])
                cache[index] = body
                resident += size
                peak = max(peak, resident)
        result.update(body)
    final_digest = result.hexdigest()
    _need(plan.identity() == pin)
    finished = check()
    return PageReport(pin, workload, run, final_digest, total, transferred,
                      attempts, route, hits, peak, finished-started)
