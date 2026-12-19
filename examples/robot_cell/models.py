"""RoboWeb · участник 2. Учебный шаблон."""
from __future__ import annotations


class Pose:

    def validate(self):
        # TODO(2): Унаследовать Model и объявить поля id, name, joints согласно docs/api.md.
        raise NotImplementedError

class Scenario:

    def validate(self):
        # TODO(2): Унаследовать Model и объявить поля id, name, pose_ids согласно docs/api.md.
        raise NotImplementedError

class Episode:

    def validate(self):
        # TODO(2): Унаследовать Model и объявить поля id, at, success, duration, safety_events согласно docs/api.md.
        raise NotImplementedError

