package com.shop.service;

import com.shop.model.CartItem;
import java.util.List;

public class NotificationService {
    private final InvoiceService invoices;

    public NotificationService(InvoiceService invoices) {
        this.invoices = invoices;
    }

    public void emailInvoice(String customer, List<CartItem> items) {
        send(customer, invoices.generateInvoice(customer, items));
    }

    private void send(String to, String body) {
        System.out.println("To: " + to + "\n" + body);
    }
}
