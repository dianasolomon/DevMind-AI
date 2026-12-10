"""Revenue helpers used by the sales report."""


def order_value(order):
    return order["price"] * order["quantity"]


def calculate_revenue(orders):
    return sum(order_value(order) for order in orders)
