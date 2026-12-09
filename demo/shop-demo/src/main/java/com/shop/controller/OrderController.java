package com.shop.controller;

import com.shop.model.CartItem;
import com.shop.service.CheckoutService;
import com.shop.service.NotificationService;
import java.util.List;

public class OrderController {
    private final CheckoutService checkoutService;
    private final NotificationService notifications;

    public OrderController(CheckoutService checkoutService, NotificationService notifications) {
        this.checkoutService = checkoutService;
        this.notifications = notifications;
    }

    public String placeOrder(List<CartItem> items) {
        return checkoutService.checkout(items) ? "CONFIRMED" : "PAYMENT_FAILED";
    }

    public void resendInvoice(String customer, List<CartItem> items) {
        notifications.emailInvoice(customer, items);
    }

    public String health() {
        return "OK";
    }
}
