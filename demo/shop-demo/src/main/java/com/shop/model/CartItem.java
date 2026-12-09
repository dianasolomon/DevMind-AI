package com.shop.model;

public class CartItem {
    private final String name;
    private final double unitPrice;
    private final int quantity;

    public CartItem(String name, double unitPrice, int quantity) {
        this.name = name;
        this.unitPrice = unitPrice;
        this.quantity = quantity;
    }

    public double lineTotal() {
        return unitPrice * quantity;
    }

    public String label() {
        return name + " x" + quantity;
    }
}
