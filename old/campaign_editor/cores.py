# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Independent pieces of long work (the deep Check's rehearsal, one faction each) spread over the computer's cores,
each in a process of its own; the results come back in the pieces' order, exactly as one after another would give
them. Where no process can be started (a locked-down computer, a broken pool), the pieces run one after another here,
without a word."""

import os
import threading

MOST = 6                        # processes at most: each reads the whole mod into its own memory

# the pools working now and the 'stop' given when the editor is closed: a deep Check still running then kept the
# program alive (the end of the program waits for a pool's work, queued pieces too) - now the pools are stopped and
# their processes ended, and the work's result is dropped
_live = set()
_lock = threading.Lock()
_stopped = threading.Event()


class Cancelled(Exception):
    """The work was stopped (the editor is being closed): its result is dropped."""


def cancel():
    """Stop every piece of work spread over the cores now and any started later: the pieces queued are dropped, the
    processes working are ended (run_all then raises Cancelled). Called when the editor's window is closed."""
    _stopped.set()
    with _lock:
        pools = list(_live)
    for ex in pools:
        _end(ex)


def _end(ex):
    procs = list((getattr(ex, "_processes", None) or {}).values())   # before shutdown forgets them
    try:
        ex.shutdown(wait=False, cancel_futures=True)
    except Exception:                           # noqa: BLE001 - closing: nothing to say
        pass
    for proc in procs:
        try:
            proc.terminate()
        except Exception:                       # noqa: BLE001 - already gone
            pass


def workers_for(n_jobs):
    """How many processes for n_jobs pieces: one per core, at most MOST, never more than the pieces."""
    return max(1, min(n_jobs, os.cpu_count() or 1, MOST))


def run_all(fn, jobs, workers=None, before=None):
    """[fn(*job) for job in jobs], in the jobs' order. fn: a module-level function (it goes to another process by
    name); its arguments and result plain data. before(i): called as piece i is started (one core) or waited for
    (several) - the progress line. workers: how many processes (None: workers_for); 1 runs them here."""
    if _stopped.is_set():
        raise Cancelled()
    jobs = list(jobs)
    n = workers_for(len(jobs)) if workers is None else max(1, min(workers, len(jobs)))
    if n > 1:
        try:
            return _in_processes(fn, jobs, n, before)
        except Cancelled:
            raise
        except Exception:                       # no pool here (or it broke): the same work, one after another
            if _stopped.is_set():
                raise Cancelled() from None
    out = []
    for i, job in enumerate(jobs):
        if _stopped.is_set():
            raise Cancelled()
        if before:
            before(i)
        out.append(fn(*job))
    return out


def _in_processes(fn, jobs, n, before):
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor
    # 'spawn' everywhere: a fresh process (a fork of the window's process would carry its threads' locks)
    with ProcessPoolExecutor(n, mp_context=multiprocessing.get_context("spawn")) as ex:
        with _lock:
            _live.add(ex)
        try:
            if _stopped.is_set():                       # closed while the pool was being made
                _end(ex)
                raise Cancelled()
            futures = [ex.submit(fn, *job) for job in jobs]
            out = []
            for i, fut in enumerate(futures):
                if before:
                    before(i)
                try:
                    out.append(fut.result())
                except Exception:
                    if _stopped.is_set():               # the pool was stopped: its pieces failed or were dropped
                        raise Cancelled() from None
                    raise
            return out
        finally:
            with _lock:
                _live.discard(ex)
