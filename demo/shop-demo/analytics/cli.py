from analytics.sales_report import SalesReport


def main():
    report = SalesReport([{"price": 100, "quantity": 2}])
    print(report.summary())


if __name__ == "__main__":
    main()
