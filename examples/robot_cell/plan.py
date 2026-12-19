from __future__ import annotations

import math

from .contracts import Plan

JOINTS = 6


def checked_plan(poses) -> Plan:
    if isinstance(poses, (str, bytes)) or not hasattr(poses, "__iter__"):
        raise ValueError("План должен быть последовательностью поз")
    plan = []
    for pose in poses:
        if isinstance(pose, (str, bytes)) or not hasattr(pose, "__iter__"):
            raise ValueError("Поза должна быть последовательностью чисел")
        values = tuple(pose)
        if len(values) != JOINTS:
            raise ValueError("Поза должна содержать шесть суставов")
        for v in values:
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise ValueError("Положения суставов должны быть конечными числами")
        plan.append(tuple(float(v) for v in values))
    if not plan:
        raise ValueError("План пуст")
    return tuple(plan)
