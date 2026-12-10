package com.shop.pricing;

import com.shop.model.CartItem;
import java.util.List;

public class PriceCalculatorTest {
    public void addsTaxToTheSubtotal() {
        PriceCalculator calculator = new PriceCalculator();
        double total = calculator.calculateTotal(List.of(new CartItem("Pen", 100, 1)));
        assert total == 118.0;
    }
}
