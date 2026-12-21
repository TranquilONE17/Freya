"""Offline memory estimates for Studio. No worker access or dispatch."""

def _int(value, low=1, high=2**63 - 1):
    return type(value) is int and low <= value <= high


def preview(model_mib, buffers_mib, free_mib, *, reserve_mib=2048, clips=1):
    """Explicit inputs only. A local estimate cannot authorize a peer or model."""
    if not (_int(model_mib) and _int(buffers_mib) and _int(free_mib, 0)
            and _int(reserve_mib, 0) and _int(clips, 1, 64)):
        raise ValueError("Use whole MiB and a clip count from 1 to 64.")
    required = model_mib + buffers_mib + reserve_mib
    delta = free_mib - required
    status = (f"{delta:,} MiB spare" if delta >= 0 else f"{-delta:,} MiB short")
    text = (f"Local estimate from your figures. One GPU needs {required:,} MiB "
            f"including buffers and reserve. With {free_mib:,} MiB free, {status}.")
    if clips > 1:
        text += f" The {clips} clips can be planned separately. Each must fit its own device."
    if delta < 0:
        text += " Splitting one model requires a compatible partition backend and separate grants."
    return text + " No device was contacted or reserved."
