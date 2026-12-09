package com.shop.service;

import com.shop.model.CartItem;
import com.shop.pricing.PriceCalculator;
import java.util.List;

public class CheckoutService {
    private final PriceCalculator calculator;
    private final PaymentGateway gateway;

    public CheckoutService(PriceCalculator calculator, PaymentGateway gateway) {
        this.calculator = calculator;
        this.gateway = gateway;
    }

    public boolean checkout(List<CartItem> items) {
        double total = calculator.calculateTotal(items);
        return gateway.charge(total);
    }
}
