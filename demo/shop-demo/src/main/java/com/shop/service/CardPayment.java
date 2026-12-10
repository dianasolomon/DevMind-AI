package com.shop.service;

public class CardPayment implements PaymentGateway {
    @Override
    public boolean charge(double amount) {
        return amount > 0 && amount < 100000;
    }
}
