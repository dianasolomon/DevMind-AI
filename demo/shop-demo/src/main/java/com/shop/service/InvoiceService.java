package com.shop.service;

import com.shop.model.CartItem;
import com.shop.pricing.PriceCalculator;
import java.util.List;

public class InvoiceService {
    private final PriceCalculator calculator = new PriceCalculator();

    public String generateInvoice(String customer, List<CartItem> items) {
        StringBuilder text = new StringBuilder("Invoice for " + customer + "\n");
        items.forEach(item -> text.append(item.label()).append("\n"));
        text.append("Total: ").append(calculator.calculateTotal(items));
        return text.toString();
    }
}
