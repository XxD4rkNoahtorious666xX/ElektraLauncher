"""Read-only local process and E-Link status."""
import os

def canonical_path(path):
    return os.path.normcase(os.path.realpath(os.fspath(path)))

def active_program_ids(paths, processes):
    """Match executable paths, not only filenames."""
    lookup = {}
    for ident, path in paths.items():
        if path:
            lookup.setdefault(canonical_path(path), set()).add(ident)
    active = set()
    for path in processes:
        if path:
            active.update(lookup.get(canonical_path(path), ()))
    return active

def discover_running(paths):
    import psutil
    # Unreadable processes are intentionally not claimed to be active.
    return active_program_ids(paths, (
        p.info.get("exe") for p in psutil.process_iter(["exe"], ad_value=None)
    ))
