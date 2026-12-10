"""Тести перевірки еквівалентності поведінки до та після рефакторингу."""

import unittest

import after_refactoring as after
import before_refactoring as before


class TestRefactoringEquivalence(unittest.TestCase):
    """Порівнює результати роботи початкових і оновлених класів."""

    def test_remove_parameter(self) -> None:
        old_sender = before.NotificationSender("System")
        new_sender = after.NotificationSender("System")

        old_res = old_sender.send_notification("student@nure.ua", "  Готово  ", 0, "")
        new_res = new_sender.send_notification("student@nure.ua", "  Готово  ")

        self.assertEqual(old_res, new_res)
        self.assertEqual(old_sender.sent_messages, new_sender.sent_messages)

    def test_hide_method(self) -> None:
        old_fmt = before.ScheduleFormatter()
        new_fmt = after.ScheduleFormatter()

        self.assertEqual(
            old_fmt.format_entry("  Практичне   заняття  ", 10, 30, 95),
            new_fmt.format_entry("  Практичне   заняття  ", 10, 30, 95),
        )

    def test_consolidate_conditional_fragments(self) -> None:
        old_proc = before.ActionProcessor()
        new_proc = after.ActionProcessor()

        for role, action in [("admin", "publish"), ("editor", "edit"), ("guest", "delete")]:
            self.assertEqual(
                old_proc.process_action(role, action),
                new_proc.process_action(role, action),
            )

        self.assertEqual(old_proc.history, new_proc.history)
        self.assertEqual(old_proc.processed_count, new_proc.processed_count)


if __name__ == "__main__":
    unittest.main()
