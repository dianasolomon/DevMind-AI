package com.library.model;

import java.time.LocalDate;
import java.time.temporal.ChronoUnit;

public class Loan {
    private final Book book;
    private final Member member;
    private final LocalDate dueDate;
    private LocalDate returnedOn;

    public Loan(Book book, Member member, LocalDate dueDate) {
        this.book = book;
        this.member = member;
        this.dueDate = dueDate;
    }

    public Book getBook() { return book; }
    public Member getMember() { return member; }
    public LocalDate getDueDate() { return dueDate; }

    public void markReturned(LocalDate day) {
        this.returnedOn = day;
    }

    public boolean isReturned() {
        return returnedOn != null;
    }

    /** Whole days past the due date, counted until the book came back or until today. */
    public long daysOverdue(LocalDate today) {
        LocalDate end = returnedOn != null ? returnedOn : today;
        long days = ChronoUnit.DAYS.between(dueDate, end);
        return Math.max(0, days);
    }
}
