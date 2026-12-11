from datetime import date

from analytics.monthly_report import MonthlyReport


def main():
    report = MonthlyReport([("Clean Code", date(2026, 1, 1), 2.0), ("Refactoring", date(2026, 2, 1), 1.5)])
    today = date(2026, 1, 20)
    print("Overdue:", report.overdue_titles(today))
    print("Expected fines:", report.expected_fines(today))


if __name__ == "__main__":
    main()
