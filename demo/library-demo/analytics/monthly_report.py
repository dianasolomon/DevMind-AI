from datetime import date

from analytics.overdue import fine_for, overdue_days


class MonthlyReport:
    def __init__(self, loans):
        self.loans = loans  # list of (title, due_date, daily_rate)

    def overdue_titles(self, today: date):
        return [title for title, due, _ in self.loans if overdue_days(due, today) > 0]

    def expected_fines(self, today: date) -> float:
        return round(sum(fine_for(due, today, rate) for _, due, rate in self.loans), 2)
