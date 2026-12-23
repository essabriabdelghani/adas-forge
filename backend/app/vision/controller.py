"""Logique AEB rejouée sur une série de TTC mesurés (même principe que le simulateur : latence capteur + délai d'actuation)."""
from __future__ import annotations


def run_controller(times: list[float], ttcs: list[float | None], threshold: float, latency: float, act_delay: float,
                   warn_factor: float = 1.6) -> tuple[list[str], float | None]:
    """Retourne l'état à chaque instant (clear / warning / braking) et l'instant de la première demande de freinage."""
    states: list[str] = []
    cmd_t: float | None = None
    first_cmd: float | None = None
    clear_since: float | None = None
    for t in times:
        j = None
        for k in range(len(times) - 1, -1, -1):  # dernière mesure disponible au moment t - latence
            if times[k] <= t - latency:
                j = k
                break
        seen = ttcs[j] if j is not None else None
        if cmd_t is None and seen is not None and seen < threshold:
            cmd_t = t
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
