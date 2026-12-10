package com.shop.service;

public interface PaymentGateway {
    boolean charge(double amount);
}
