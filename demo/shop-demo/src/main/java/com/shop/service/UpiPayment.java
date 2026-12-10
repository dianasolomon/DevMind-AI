package com.shop.service;

public class UpiPayment implements PaymentGateway {
    @Override
    public boolean charge(double amount) {
        return amount > 0 && amount < 200000;
    }
}
