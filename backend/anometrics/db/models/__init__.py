"""Import every model so `Base.metadata` is complete."""

from anometrics.db.models.accounts import Account, UserAccount
from anometrics.db.models.alerts import Alert, AlertEvent, Anomaly, CampaignMute, Notification
from anometrics.db.models.campaigns import Campaign
from anometrics.db.models.jobs import JobRun
from anometrics.db.models.metrics import DailyMetric
from anometrics.db.models.settings import DetectionSettings, SettingsHistory
from anometrics.db.models.users import LoginAttempt, RefreshToken, User

__all__ = [
    "Account",
    "Alert",
    "AlertEvent",
    "Anomaly",
    "CampaignMute",
    "Notification",
    "Campaign",
    "DailyMetric",
    "DetectionSettings",
    "JobRun",
    "LoginAttempt",
    "RefreshToken",
    "SettingsHistory",
    "User",
    "UserAccount",
]
