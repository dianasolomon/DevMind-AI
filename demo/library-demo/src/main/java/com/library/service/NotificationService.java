package com.library.service;

import com.library.model.Member;

public class NotificationService {
    public void sendOverdueReminder(Member member, double fine) {
        send(member.getEmail(), "Your loan is overdue. Current fine: " + fine);
    }

    public void sendReturnReceipt(Member member, String title, double fine) {
        send(member.getEmail(), "Returned \"" + title + "\". Fine charged: " + fine);
    }

    private void send(String email, String message) {
        System.out.println("To " + email + ": " + message);
    }
}
