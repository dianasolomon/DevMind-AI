package com.shop.report;

import java.util.List;

/**
 * Looks similar to PriceCalculator.calculateTotal but does not depend on it.
 * Text similarity would match it; the dependency graph correctly leaves it out.
 */
public class TaxReport {
    public double calculateTotalTax(List<Double> amounts) {
        double total = 0;
        for (double amount : amounts) {
            total += amount * 0.18;
        }
        return total;
    }
}
