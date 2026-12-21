import hashlib
import inspect
import json
import threading
import uuid
from contextlib import closing
from contextvars import ContextVar, Token
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from freya.core.capabilities.capability import (
    CapabilityStatus,
)
from freya.core.policy.engine import (
    PolicyDecision,
)


@dataclass(frozen=True)
class Principal:
    """
    Who an invocation is performed for. Core decides this when it
    builds the broker; callers of invoke() cannot supply or change it.
    """

    actor: str
    client: str
    domain: str


# Until authenticated sessions exist, everything the CLI does is
# attributed to the single local owner.
LOCAL_OWNER = Principal(
    actor="local-owner",
    client="cli",
    domain="local",
)


@dataclass
class BrokerResult:
    """
    Result of asking the broker to invoke a capability.

    outcome is one of: succeeded, failed-known, unknown-outcome,
    denied, unavailable, or streaming. When it is streaming, result
    is an iterator and the final outcome is written to the audit log
    once that iterator finishes, fails, or is closed.
    """

    success: bool
    capability_name: str
    operation_id: str
    outcome: str
    provider: Optional[str] = None
    result: Any = None
    error: Optional[str] = None


def _arguments_digest(args, kwargs) -> str:
    canonical = json.dumps(
        [list(args), kwargs],
        sort_keys=True,
        default=repr,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class _DispatchDenied(PermissionError):
    """A previously admitted invocation lost its authority."""


@dataclass(frozen=True, slots=True)
class DispatchIdentity:
    """A receipt for correlation, not a permit to invoke another action."""

    operation_id: str
    principal: Principal
    name: str
    policy_revision: int
    grant_epoch: int


@dataclass(slots=True)
class _ActiveDispatch:
    broker: "CapabilityBroker"
    identity: DispatchIdentity
    revalidate: Callable[[], None]
    token: Token


# Keep the actual frame off context copies. A token is valid only in the
# exact context where it was issued, even on the same thread.
_HANDLER = threading.local()
_CURRENT_DISPATCH = ContextVar("freya_dispatch", default=None)


class CapabilityBroker:
    """
    The single path for invoking a capability.

    Each invocation is, in order: authorized by policy (deny by
    default), checked for availability, recorded in the audit log,
    revalidated, executed, and has its outcome recorded. If policy cannot be read
    or the pre-execution audit record cannot be written, the
    capability is not executed.
    """

    def __init__(
        self,
        registry,
        policy,
        audit,
        principal: Principal = LOCAL_OWNER,
    ):
        self._registry = registry
        self._policy = policy
        self._audit = audit
        self._principal = principal

    def exists(self, name: str) -> bool:
        return self._registry.exists(name)

    def active_local_dispatch(self, name):
        """Only for in-process, synchronous local-owner capability handlers."""
        try:
            return self.current_dispatch(name).principal == LOCAL_OWNER
        except PermissionError:
            return False

    def current_dispatch(self, name: str) -> DispatchIdentity:
        """Return this synchronous handler's current audited identity."""
        frame = getattr(_HANDLER, "active", None)
        if frame is None or frame.broker is not self or frame.identity.name != name:
            raise PermissionError("No matching synchronous dispatch.")
        try:
            _CURRENT_DISPATCH.reset(frame.token)
        except (RuntimeError, ValueError):
            raise PermissionError("Not the dispatch context.") from None
        frame.token = _CURRENT_DISPATCH.set(True)
        frame.revalidate()
        return frame.identity

    def invoke(
        self,
        name: str,
        *args,
        **kwargs,
    ) -> BrokerResult:
        operation_id = uuid.uuid4().hex
        bound = self._principal
        principal = Principal(bound.actor, bound.client, bound.domain)

        capability = self._registry.get(name)
        capability_name = (
            capability.name
            if capability is not None
            else name.strip().lower()
        )
        provider = (
            capability.provider
            if capability is not None
            else None
        )
        handler = capability.handler if capability is not None else None

        def result(outcome, error=None, value=None):
            return BrokerResult(
                success=outcome in ("succeeded", "streaming"),
                capability_name=capability_name,
                operation_id=operation_id,
                outcome=outcome,
                provider=provider,
                result=value,
                error=error,
            )

        if capability is None:
            decision = PolicyDecision(
                allow=False,
                reason="Capability is not registered.",
            )
        else:
            try:
                decision = self._policy.decide(
                    principal.actor,
                    capability_name,
                )
            except Exception:
                decision = PolicyDecision(
                    allow=False,
                    reason="Policy state is unavailable.",
                )

        event = {
            "operation_id": operation_id,
            "actor": principal.actor,
            "client": principal.client,
            "domain": principal.domain,
            "capability": capability_name,
            "provider": provider,
            "decision": "allow" if decision.allow else "deny",
            "decision_reason": decision.reason,
            "policy_revision": decision.revision,
            "grant_epoch": decision.grant_epoch,
            "arguments_digest": _arguments_digest(args, kwargs),
        }

        if not decision.allow:
            self._record_quietly(
                event,
                kind="decision",
                outcome="denied",
            )
            return result(
                "denied",
                error=f"Not authorized: {decision.reason}",
            )

        status = self._registry.get_status(capability_name)

        if status != CapabilityStatus.AVAILABLE:
            error = (
                "Capability is not available. "
                f"Current status: {status.value if status else 'unregistered'}"
            )
            self._record_quietly(
                event,
                kind="decision",
                outcome="unavailable",
                error_summary=error,
            )
            return result("unavailable", error=error)

        try:
            self._audit.record(kind="dispatch", **event)
        except Exception:
            return result(
                "denied",
                error="Not performed because the audit log is unavailable.",
            )

        def revalidate(*, full=False):
            # A durable dispatch can take long enough for an owner to revoke
            # access. Never reuse that record for a changed policy or payload.
            # Streams check the cheap revision fence on every resume and yield.
            try:
                if (
                    self._registry.get(capability_name) is not capability
                    or capability.handler is not handler
                    or capability.provider != provider
                    or not self._registry.is_available(capability_name)
                ):
                    raise _DispatchDenied("Capability changed after dispatch.")
                if full:
                    if _arguments_digest(args, kwargs) != event["arguments_digest"]:
                        raise _DispatchDenied("Arguments changed after dispatch.")
                    current = self._policy.decide(event["actor"], capability_name)
                    if current != decision or not current.allow:
                        raise _DispatchDenied("Authorization changed after dispatch.")
                # decide() reads policy state and rules separately. Fence both
                # reads against the original audited version, including regrant.
                version = (decision.revision, decision.grant_epoch)
                if None in version or self._policy.state() != version:
                    raise _DispatchDenied("Policy changed after dispatch.")
                if decision.expires_at is not None:
                    expiry = datetime.fromisoformat(decision.expires_at)
                    if expiry <= datetime.now(timezone.utc):
                        raise _DispatchDenied("Authorization expired.")
                if self._principal is not bound or self._principal != principal:
                    raise _DispatchDenied("Principal changed after dispatch.")
            except _DispatchDenied:
                raise
            except Exception:
                raise _DispatchDenied("Authorization could not be confirmed.") from None

        try:
            revalidate(full=True)
        except _DispatchDenied as exc:
            self._record_quietly(
                dict(event, decision="deny", decision_reason=str(exc)),
                kind="outcome",
                outcome="denied",
                error_summary=str(exc),
            )
            return result("denied", error=str(exc))

        identity = DispatchIdentity(
            operation_id, principal, capability_name,
            decision.revision, decision.grant_epoch,
        )
        previous = getattr(_HANDLER, "active", None)
        frame = _ActiveDispatch(self, identity, revalidate, _CURRENT_DISPATCH.set(True))
        _HANDLER.active = frame
        try:
            execution = self._registry.execute(capability_name, *args, **kwargs)
        finally:
            _HANDLER.active = previous
            _CURRENT_DISPATCH.reset(frame.token)

        # A destructive action that raised may still have had an effect.
        failure = (
            "unknown-outcome"
            if capability.destructive
            else "failed-known"
        )

        if execution.success and inspect.isgenerator(
            execution.result
        ):
            # The work happens as the caller consumes the stream, so
            # the outcome is recorded when the stream ends.
            return result(
                "streaming",
                value=self._audited_stream(
                    execution.result,
                    event,
                    failure,
                    revalidate,
                ),
            )

        outcome = "succeeded" if execution.success else failure

        # If this write fails, the operation is closed out as
        # unknown-outcome when the audit log next starts.
        self._record_quietly(
            event,
            kind="outcome",
            outcome=outcome,
            error_summary=execution.error,
        )

        return result(
            outcome,
            error=execution.error,
            value=execution.result,
        )

    def _audited_stream(self, stream, event, failure, revalidate):
        outcome = failure
        error = "Stream closed before completion."
        started = False

        try:
            with closing(stream):
                while True:
                    revalidate(full=not started)
                    started = True
                    try:
                        chunk = next(stream)
                    except StopIteration:
                        break
                    # A provider may block while producing the next chunk.
                    revalidate()
                    yield chunk
            outcome, error = "succeeded", None
        except _DispatchDenied as exc:
            error = str(exc)
            event = dict(event, decision="deny", decision_reason=error)
            if not started or failure != "unknown-outcome":
                outcome = "denied"
            raise
        except Exception as exc:
            error = str(exc)
            raise
        finally:
            self._record_quietly(
                event,
                kind="outcome",
                outcome=outcome,
                error_summary=error,
            )

    def _record_quietly(self, event, **fields):
        try:
            self._audit.record(**event, **fields)
        except Exception:
            pass
