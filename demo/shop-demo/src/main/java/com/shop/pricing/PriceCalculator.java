package com.shop.pricing;

import com.shop.model.CartItem;
import java.util.List;

public class PriceCalculator {
    private static final double TAX_RATE = 0.18;

    /** Total payable for the cart, including tax. */
    public double calculateTotal(List<CartItem> items) {
        double subtotal = 0;
        for (CartItem item : items) {
            subtotal += item.lineTotal();
        }
        return addTax(subtotal);
    }

    private double addTax(double amount) {
        return amount * (1 + TAX_RATE);
    }
}
