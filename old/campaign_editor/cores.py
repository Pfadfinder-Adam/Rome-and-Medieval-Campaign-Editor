# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""Independent pieces of long work (the deep Check's rehearsal, one faction each) spread over the computer's cores,
each in a process of its own; the results come back in the pieces' order, exactly as one after another would give
them. Where no process can be started (a locked-down computer, a broken pool), the pieces run one after another here,
without a word."""

import os

MOST = 6                        # processes at most: each reads the whole mod into its own memory


def workers_for(n_jobs):
    """How many processes for n_jobs pieces: one per core, at most MOST, never more than the pieces."""
    return max(1, min(n_jobs, os.cpu_count() or 1, MOST))


def run_all(fn, jobs, workers=None, before=None):
    """[fn(*job) for job in jobs], in the jobs' order. fn: a module-level function (it goes to another process by
    name); its arguments and result plain data. before(i): called as piece i is started (one core) or waited for
    (several) - the progress line. workers: how many processes (None: workers_for); 1 runs them here."""
    jobs = list(jobs)
    n = workers_for(len(jobs)) if workers is None else max(1, min(workers, len(jobs)))
    if n > 1:
        try:
            return _in_processes(fn, jobs, n, before)
        except Exception:                       # no pool here (or it broke): the same work, one after another
            pass
    out = []
    for i, job in enumerate(jobs):
        if before:
            before(i)
        out.append(fn(*job))
    return out


def _in_processes(fn, jobs, n, before):
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor
    # 'spawn' everywhere: a fresh process (a fork of the window's process would carry its threads' locks)
    with ProcessPoolExecutor(n, mp_context=multiprocessing.get_context("spawn")) as ex:
        futures = [ex.submit(fn, *job) for job in jobs]
        out = []
        for i, fut in enumerate(futures):
            if before:
                before(i)
            out.append(fut.result())
        return out
