"""Logique AEB rejouée sur une série de TTC mesurés (même principe que le simulateur : latence capteur + délai d'actuation)."""
from __future__ import annotations

from collections.abc import Callable


def run_controller(times: list[float], ttcs: list[float | None], threshold: float, latency: float, act_delay: float,
                   warn_factor: float = 1.6, confirm: int = 1,
                   targets: list[int | None] | None = None,
                   triggers: dict[float, int] | None = None,
                   defer: Callable[[float, int], bool] | None = None) -> tuple[list[str], float | None]:
    """Retourne l'état à chaque instant (clear / warning / braking) et l'instant de la première demande de freinage."""
    states: list[str] = []
    cmd_t: float | None = None
    first_cmd: float | None = None
    clear_since: float | None = None
    below = 0  # mesures dangereuses consécutives
    next_sample = 0
    seen = None
    for t in times:
        # Consume each delayed reading once, including any between output frames.
        while next_sample < len(times) and times[next_sample] <= t - latency + 1e-9:
            if targets is not None and next_sample and targets[next_sample] != targets[next_sample - 1]:
                below = 0
            seen = ttcs[next_sample]
            below = below + 1 if seen is not None and seen < threshold else 0
            next_sample += 1
        if cmd_t is None and below >= confirm and not (defer and defer(t, next_sample - 1)):
            cmd_t = t
            if triggers is not None:
                triggers[t] = next_sample - 1  # index of the last delayed reading used
            first_cmd = first_cmd if first_cmd is not None else t
        if cmd_t is not None:  # le danger est passé si la cible disparaît ou si le TTC remonte nettement
            if seen is None or seen > threshold * 1.5:
                clear_since = t if clear_since is None else clear_since
                if t - clear_since > 1.0:
                    cmd_t, clear_since = None, None
            else:
                clear_since = None
        if cmd_t is not None and t >= cmd_t + act_delay:
            states.append("braking")
        elif cmd_t is not None or (seen is not None and seen < threshold * warn_factor):
            states.append("warning")
        else:
            states.append("clear")
    return states, first_cmd
