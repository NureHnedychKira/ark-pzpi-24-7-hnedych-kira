"""Початкові версії класів до застосування обраних методів рефакторингу."""


class NotificationSender:
    """Приклад для Remove Parameter: retry_count і legacy_tag не використовуються."""

    def __init__(self, sender_name: str) -> None:
        self._sender_name = sender_name
        self.sent_messages: list[dict[str, str]] = []

    def send_notification(
        self,
        recipient: str,
        message: str,
        retry_count: int,
        legacy_tag: str = "",
    ) -> dict[str, str]:
        cleaned = message.strip()
        if not cleaned:
            raise ValueError("Текст сповіщення не може бути порожнім.")
        payload = {
            "from": self._sender_name,
            "to": recipient.strip(),
            "body": cleaned,
        }
        self.sent_messages.append(payload)
        return payload


class ScheduleFormatter:
    """Приклад для Hide Method: допоміжні методи помилково відкриті у публічному API."""

    def format_entry(
        self,
        title: str,
        start_hour: int,
        start_minute: int,
        duration_minutes: int,
    ) -> str:
        clean_title = self.normalize_title(title)
        window = self.build_time_window(start_hour, start_minute, duration_minutes)
        duration_label = self.format_duration(duration_minutes)
        return f"{window} | {clean_title} ({duration_label})"

    def normalize_title(self, title: str) -> str:
        return " ".join(title.strip().split())

    def build_time_window(
        self,
        start_hour: int,
        start_minute: int,
        duration_minutes: int,
    ) -> str:
        total_start = start_hour * 60 + start_minute
        total_end = (total_start + duration_minutes) % (24 * 60)
        end_hour, end_minute = divmod(total_end, 60)
        return f"{start_hour:02d}:{start_minute:02d}-{end_hour:02d}:{end_minute:02d}"

    def format_duration(self, duration_minutes: int) -> str:
        hours, minutes = divmod(duration_minutes, 60)
        if hours and minutes:
            return f"{hours} год {minutes} хв"
        if hours:
            return f"{hours} год"
        return f"{minutes} хв"


class ActionProcessor:
    """Приклад для Consolidate Duplicate Conditional Fragments: дублювання у гілках."""

    def __init__(self) -> None:
        self.history: list[dict[str, str]] = []
        self.processed_count: int = 0

    def process_action(self, role: str, action: str) -> dict[str, str]:
        if role == "admin":
            status = "approved"
            priority = "high"
            record = {
                "role": role,
                "action": action,
                "status": status,
                "priority": priority,
            }
            self.history.append(record)
            self.processed_count += 1
            return record
        elif role == "editor":
            status = "queued"
            priority = "medium"
            record = {
                "role": role,
                "action": action,
                "status": status,
                "priority": priority,
            }
            self.history.append(record)
            self.processed_count += 1
            return record
        else:
            status = "denied"
            priority = "low"
            record = {
                "role": role,
                "action": action,
                "status": status,
                "priority": priority,
            }
            self.history.append(record)
            self.processed_count += 1
            return record
