"""Opt-in Linux synthetic handback evidence adapter; not a worker launcher.

Only the trusted exclusive owner of a newly created, not-yet-reaped local
subprocess may construct this probe. The owner must serialize adoption and
reaping during pidfd_open. No arbitrary PID is accepted, no PID is reopened
after adoption and no process group or descendant is signalled. The only
worker signal is through the original retained kernel handle. The separately
launched observer inherits that handle, not a PID lookup, and reports through
a private pipe. Neither this probe nor its receipt closes a reservation,
redispatches, adopts an effect, publishes a result, or grants authority.

Linux-only, same-host monotonic times; no surviving parent-loss evidence,
physical backup proof, remote-node, resource-quota or descendant containment.
The native Windows observer and existing Core/task/capacity authorities are
unchanged. This adapter is for disposable synthetic processes only until
native integration and security/containment acceptance.
"""
from dataclasses import asdict,dataclass
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import secrets
import select
import signal
import subprocess
import sys
import threading
import time

VERSION="freya.linux-handback.v1"
_MAX_LINE=1024


class HandbackDenied(PermissionError):
    pass


def _require(ok):
    if not ok:
        raise HandbackDenied("Independent handback evidence unavailable.")


def _hex(value,n=64):
    return type(value) is str and re.fullmatch("[0-9a-f]{%d}" % n,value) is not None


def _int(value,minimum=0):
    return type(value) is int and minimum<=value<2**63


def _wire(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")


def _digest(domain,value):
    return sha256(("freya-linux-handback:"+domain+"\0").encode("ascii")+_wire(value)).hexdigest()


@dataclass(frozen=True,slots=True,repr=False)
class WorkerBinding:
    task: str
    attempt: str
    dispatch: str
    worker: str
    lease: str
    generation: int
    resources: tuple[int,int,int,int]

    def digest(self):
        _require(type(self) is WorkerBinding and
                 all(_hex(x,32) for x in (self.task,self.attempt,self.dispatch,self.worker,self.lease))
                 and _int(self.generation,1) and type(self.resources) is tuple
                 and len(self.resources)==4 and all(_int(x) for x in self.resources)
                 and any(self.resources))
        return _digest("binding",asdict(self))


@dataclass(frozen=True,slots=True,repr=False)
class ExitReceipt:
    binding: str
    nonce: str
    fd_device: int
    fd_inode: int
    owner_pid: int
    returncode: int
    ready_ns: int
    exit_ns: int
    pulse_sequence: int | None
    pulse_ns: int | None
    proof: str

    def digest(self):
        _require(type(self) is ExitReceipt and _hex(self.binding) and _hex(self.nonce,32)
                 and _int(self.fd_device) and _int(self.fd_inode,1) and _int(self.owner_pid,1)
                 and type(self.returncode) is int and _int(self.ready_ns,1)
                 and _int(self.exit_ns,1) and self.ready_ns<=self.exit_ns
                 and _hex(self.proof))
        _require((self.pulse_sequence is None and self.pulse_ns is None) or
                 (_int(self.pulse_sequence,1) and _int(self.pulse_ns,1)))
        return _digest("exit",asdict(self))

    @property
    def observed_stop_ns(self):
        # A process already exited before a veto is not an interruption trial.
        if self.pulse_ns is None or self.exit_ns<self.pulse_ns:
            return None
        return self.exit_ns-self.pulse_ns


def _fd_identity(fd):
    info=os.fstat(fd)
    _require(_int(info.st_dev) and _int(info.st_ino,1))
    return info.st_dev,info.st_ino


def _message(event,binding,nonce,identity,stamp):
    return dict(version=VERSION,event=event,binding=binding,nonce=nonce,
                device=identity[0],inode=identity[1],stamp_ns=stamp)


def _observe(fd,binding,nonce):
    """Fixed helper with one inherited pidfd and a fresh private stdout."""
    _require(sys.platform=="linux" and _hex(binding) and _hex(nonce,32))
    os.set_inheritable(fd,False)
    identity=_fd_identity(fd)
    # Signal 0 checks the descriptor is a signalable pidfd; never changes state.
    signal.pidfd_send_signal(fd,0)
    def send(event):
        sys.stdout.buffer.write(_wire(_message(event,binding,nonce,identity,time.monotonic_ns()))+b"\n")
        sys.stdout.buffer.flush()
    send("ready")
    poller=select.poll()
    poller.register(fd,select.POLLIN)
    # Pipe evidence cannot survive loss of the parent; a bounded helper
    # lifetime avoids an indefinite observer if a collector disappears.
    # Timeout emits no exit statement and therefore cannot release a charge.
    events=poller.poll(10000)
    _require(len(events)==1 and events[0][0]==fd and events[0][1]&select.POLLIN
             and not events[0][1]&(select.POLLERR|select.POLLNVAL)
             and _fd_identity(fd)==identity)
    send("exit")


def _seconds(value,maximum):
    _require(type(value) in (float,int) and math.isfinite(value) and 0<value<=maximum)
    nanos=int(value*1_000_000_000)
    _require(nanos>0)
    return nanos


class LinuxHandback:
    """Retain one original handle and one observer; never drain worker output.

    The native execution owner still owns its pipes and ledger. It must not
    transfer the retained process object or expose this class to requesters.
    No fallback to os.kill/PID lookup. close() cleans only the observer and
    pidfd, never the worker. A failed or timed-out probe leaves uncertainty.
    """
    def __init__(self,process,binding,*,ready_timeout=2.0,stop_budget=1.0):
        _require(sys.platform=="linux" and hasattr(os,"pidfd_open") and
                 hasattr(signal,"pidfd_send_signal") and type(process) is subprocess.Popen
                 and type(binding) is WorkerBinding)
        self._process=process
        self._binding=binding.digest()
        self._nonce=secrets.token_hex(16)
        self._budget=_seconds(stop_budget,5)
        ready_budget=_seconds(ready_timeout,5)
        self._state=threading.Lock()
        self._collect=threading.Lock()
        self._fd=None
        self._observer=None
        self._closed=False
        self._fault=False
        self._buffer=b""
        self._seq=0
        self._pulse=None
        self._used=False
        self._reviewed=False
        self._receipt=None
        self._receipt_digest=None
        try:
            # Exclusive launcher contract: no other waiter may reap this child
            # until its pidfd has been opened. Reject already finished children.
            _require(type(process.pid) is int and process.pid>0 and process.poll() is None)
            self._pid=process.pid
            self._fd=os.pidfd_open(self._pid,0)
            os.set_inheritable(self._fd,False)
            signal.pidfd_send_signal(self._fd,0)
            _require(process.pid==self._pid and process.poll() is None)
            self._identity=_fd_identity(self._fd)
            start=time.monotonic_ns()
            # Exact fixed helper; isolated Python, minimal environment, no
            # worker pipes or arbitrary arguments inherited. No network.
            self._observer=subprocess.Popen(
                [sys.executable,"-I","-S","-B",str(Path(__file__).resolve()),"--observe",
                 str(self._fd),self._binding,self._nonce],stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env={},
                close_fds=True,pass_fds=(self._fd,))
            os.set_blocking(self._observer.stdout.fileno(),False)
            self._ready,self._ready_line=self._read("ready",start+ready_budget)
            _require(start<=self._ready<=time.monotonic_ns())
        except BaseException as exc:
            self.close()
            if isinstance(exc,Exception):
                raise HandbackDenied("Independent handback evidence unavailable.") from None
            raise

    def _end(self,deadline):
        with self._state:
            _require(not self._closed and not self._fault)
            if self._pulse is not None:
                deadline=min(deadline,self._pulse[1]+self._budget)
        _require(time.monotonic_ns()<deadline)
        return deadline

    def _read(self,event,deadline):
        fd=self._observer.stdout.fileno()
        while b"\n" not in self._buffer:
            end=self._end(deadline)
            # Keep the signal path independent of the blocking collector and
            # recheck a newly latched priority deadline at short intervals.
            remaining=min((end-time.monotonic_ns())/1e9,.02)
            if remaining<=0:
                continue
            readable,_,_=select.select([fd],[],[],remaining)
            if readable:
                block=os.read(fd,_MAX_LINE+1)
                _require(block and len(self._buffer)+len(block)<=2*_MAX_LINE)
                self._buffer+=block
        raw,self._buffer=self._buffer.split(b"\n",1)
        _require(0<len(raw)<=_MAX_LINE)
        value=json.loads(raw.decode("ascii"))
        _require(type(value) is dict and set(value)=={"version","event","binding","nonce",
                                                     "device","inode","stamp_ns"})
        stamp=value["stamp_ns"]
        _require(_int(stamp,1) and _wire(value)==raw and
                 raw==_wire(_message(event,self._binding,self._nonce,self._identity,stamp)))
        self._end(deadline)
        return stamp,raw+b"\n"

    def priority(self,sequence,active):
        """One-way veto of this exact binding; False never revives it.

        The trusted caller supplies monotonically increasing event sequence.
        A malformed/stale sequence is denied, not interpreted as resume.
        Any non-literal False value on a fresh sequence latches a veto.
        """
        with self._state:
            _require(not self._closed and _int(sequence,1) and sequence>self._seq)
            self._seq=sequence
            if active is False or self._pulse is not None:
                return
            self._pulse=(sequence,time.monotonic_ns())
            try:
                signal.pidfd_send_signal(self._fd,signal.SIGKILL)
            except ProcessLookupError:
                # The original handle may already have exited; the receipt,
                # not this exception, establishes exit.
                pass
            except Exception:
                self._fault=True
                raise HandbackDenied("Independent handback evidence unavailable.") from None

    def collect(self,*,timeout=3.0):
        """Require helper exit event + helper success + original owner wait."""
        _require(self._collect.acquire(blocking=False))
        try:
            with self._state:
                _require(not self._used and not self._closed)
                self._used=True
            deadline=time.monotonic_ns()+_seconds(timeout,5)
            stamp,line=self._read("exit",deadline)
            _require(self._ready<=stamp<=time.monotonic_ns())
            helper=self._observer.wait(timeout=max(0,(self._end(deadline)-time.monotonic_ns())/1e9))
            _require(helper==0 and not self._buffer and os.read(self._observer.stdout.fileno(),1)==b"")
            code=self._process.wait(timeout=max(0,(self._end(deadline)-time.monotonic_ns())/1e9))
            self._end(deadline)
            with self._state:
                _require(not self._closed and not self._fault and type(code) is int
                         and self._process.pid==self._pid and _fd_identity(self._fd)==self._identity)
                pulse=self._pulse
                if pulse is not None:
                    _require(stamp<=pulse[1]+self._budget and time.monotonic_ns()<=pulse[1]+self._budget)
                proof=sha256(self._ready_line+line).hexdigest()
                receipt=ExitReceipt(self._binding,self._nonce,*self._identity,self._pid,code,
                                    self._ready,stamp,*(pulse or (None,None)),proof)
                self._receipt_digest=receipt.digest()
                self._receipt=receipt
                return receipt
        except Exception:
            raise HandbackDenied("Independent handback evidence unavailable.") from None
        finally:
            self._collect.release()

    def review_result(self,receipt,output,expected,*,live,verify):
        """Read-only digest observation, not an authorized delivery.

        Actual Core must independently verify task, audit, grants, result and
        generation immediately before delivery. A later priority pulse still
        invalidates this attempt; do not cache/reuse this observation.
        """
        try:
            with self._state:
                _require(not self._reviewed and not self._closed)
                self._reviewed=True
                _require(receipt is self._receipt and type(receipt) is ExitReceipt
                         and self._pulse is None and not self._fault and receipt.returncode==0
                         and type(output) is bytes and len(output)<=65536 and _hex(expected)
                         and callable(live) and callable(verify))
                actual=sha256(output).hexdigest()
                _require(receipt.digest()==self._receipt_digest and actual==expected)
            _require(live() is True and verify(receipt,actual) is True and live() is True)
            with self._state:
                _require(not self._closed and self._pulse is None and not self._fault
                         and receipt is self._receipt and receipt.digest()==self._receipt_digest)
                return actual
        except Exception:
            raise HandbackDenied("Independent handback evidence unavailable.") from None

    def close(self):
        with self._collect:
            with self._state:
                self._closed=True
                fd,self._fd=self._fd,None
                observer,self._observer=self._observer,None
            try:
                if observer is not None:
                    try:
                        # The observer is the fixed helper created above, never
                        # a caller-provided process or the worker itself.
                        if observer.poll() is None:
                            observer.kill()
                        observer.wait(timeout=2)
                    finally:
                        observer.stdout.close()
            finally:
                if fd is not None:
                    os.close(fd)

    def __enter__(self):
        return self

    def __exit__(self,*exc):
        self.close()


if __name__=="__main__":
    try:
        _require(len(sys.argv)==5 and sys.argv[1]=="--observe")
        _observe(int(sys.argv[2]),sys.argv[3],sys.argv[4])
    except BaseException:
        sys.exit(1)
