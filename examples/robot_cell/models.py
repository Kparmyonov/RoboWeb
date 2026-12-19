from datetime import datetime, timedelta
from sys import float_info

from roboweb.orm import BooleanField, FloatField, IntegerField, JSONField, Model, StringField


class Pose(Model):
    __tablename__ = "poses"

    name = StringField(strip=True, min_length=1, max_length=60)
    joints = JSONField()

    def validate(self):
        if not isinstance(self.joints, list) or len(self.joints) != 6:
            raise ValueError("Для позы нужны шесть углов")
        for angle in self.joints:
            if type(angle) not in (int, float) or not -float_info.max <= angle <= float_info.max:
                raise ValueError("Угол должен быть конечным числом")


class Scenario(Model):
    __tablename__ = "scenarios"

    name = StringField(strip=True, min_length=1, max_length=60)
    pose_ids = JSONField()

    def validate(self):
        if not isinstance(self.pose_ids, list) or not self.pose_ids:
            raise ValueError("В сценарии нужна хотя бы одна поза")
        for pose_id in self.pose_ids:
            Pose.id.validate(pose_id)


class Episode(Model):
    __tablename__ = "episodes"

    at = StringField()
    success = BooleanField()
    duration = FloatField(min_value=0)
    safety_events = IntegerField(min_value=0)

    def validate(self):
        timestamp = datetime.fromisoformat(self.at)
        if timestamp.utcoffset() != timedelta(0):
            raise ValueError("Время завершения цикла должно быть в UTC")
        self.at = timestamp.isoformat().replace("+00:00", "Z")
