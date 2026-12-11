from datetime import date


def overdue_days(due: date, today: date) -> int:
    """Whole days a loan is past its due date."""
    return max(0, (today - due).days)


def fine_for(due: date, today: date, daily_rate: float) -> float:
    return round(overdue_days(due, today) * daily_rate, 2)
