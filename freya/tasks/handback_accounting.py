"""Read-only classification after a local worker handback.

The native observer must validate exact reservation, task/attempt/dispatch,
worker/lease, audit, original handle evidence and the capacity ledger in its
read-only transaction. The latest head and retained exit/resolution digests
must be independently held outside that inspected/restored material. This
contract never changes a ledger, makes resources available, repeats a
dispatch or infers success from exit, timeout or missing evidence. Incomplete
or inconsistent evidence must stay quarantined.
"""
from dataclasses import asdict,dataclass
from freya.tasks.linux_handback import (
    WorkerBinding,ExitReceipt,HandbackDenied,_require,_hex,_int,_digest,
)


@dataclass(frozen=True,slots=True,repr=False)
class ChargeObservation:
    generation: int
    binding: str
    reservation: str
    resources: tuple[int,int,int,int]
    dispatch_count: int
    outcome: str
    closed: bool
    exit_digest: str | None
    resolution: str | None

    def head(self):
        _require(type(self) is ChargeObservation and _int(self.generation,1)
                 and _hex(self.binding) and _hex(self.reservation)
                 and type(self.resources) is tuple and len(self.resources)==4
                 and all(_int(x) for x in self.resources) and any(self.resources)
                 and type(self.dispatch_count) is int and self.dispatch_count==1
                 and type(self.outcome) is str and self.outcome in
                 ("pending","unknown-outcome","succeeded","failed-known","denied")
                 and type(self.closed) is bool and (self.exit_digest is None or _hex(self.exit_digest))
                 and (self.resolution is None or _hex(self.resolution)))
        return self.generation,_digest("accounting",asdict(self))


@dataclass(frozen=True,slots=True)
class ChargeAssessment:
    status: str
    resources: tuple[int,int,int,int]
    # This is evidence only. Never a release, retry or dispatch permission.
    exit_verified: bool
    resolution_verified: bool


def inspect_charge(binding,receipt,*,observe,latest,retained_exit,retained_resolution,live):
    """Compare exact observations under native read-only locks.

    latest returns an independently retained exact generation+digest.
    retained_exit/retained_resolution return exact digests or None; the trusted
    caller must validate their provenance, not hash the inspected snapshot.
    observe(binding) must itself verify actual reservation/ledger/audit and
    hold native read locks until context exit. live revalidates original grant.
    """
    try:
        _require(type(binding) is WorkerBinding and all(callable(x) for x in
                 (observe,latest,retained_exit,retained_resolution,live)))
        bound=binding.digest()
        exit_pin=None
        if receipt is not None:
            _require(type(receipt) is ExitReceipt and receipt.binding==bound)
            exit_pin=receipt.digest()
        def current():
            _require(live() is True and binding.digest()==bound)
            head=latest()
            exit_value=retained_exit()
            resolved=retained_resolution()
            _require(type(head) is tuple and len(head)==2 and _int(head[0],1) and _hex(head[1])
                     and (exit_value is None or _hex(exit_value))
                     and (resolved is None or _hex(resolved))
                     and exit_value==exit_pin and
                     (receipt is None or receipt.digest()==exit_pin))
            _require(live() is True)
            return head,resolved
        initial,resolution=current()
        with observe(binding) as record:
            _require(type(record) is ChargeObservation and record.head()==initial
                     and record.binding==bound and record.resources==binding.resources
                     and record.exit_digest==exit_pin)
            _require(current()==(initial,resolution))
            # A disk-only claim cannot establish independent resolution.
            known=(record.outcome in ("succeeded","failed-known","denied")
                   and resolution is not None and record.resolution==resolution)
            if record.closed:
                status="verified-closure-observed" if exit_pin is not None and known else "inconsistent-closed"
            else:
                status="exit-observed-charge-held" if exit_pin is not None else "exit-unverified-charge-held"
            assessment=ChargeAssessment(status,binding.resources,exit_pin is not None,known)
            _require(current()==(initial,resolution) and record.head()==initial)
        _require(current()==(initial,resolution) and record.head()==initial)
        return assessment
    except Exception:
        raise HandbackDenied("Independent handback evidence unavailable.") from None
