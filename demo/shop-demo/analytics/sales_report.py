from .revenue import calculate_revenue


class SalesReport:
    def __init__(self, orders):
        self.orders = orders

    def summary(self):
        return f"Revenue: {calculate_revenue(self.orders)}"
