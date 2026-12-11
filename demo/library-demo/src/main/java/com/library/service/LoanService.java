package com.library.service;

import com.library.fines.FineCalculator;
import com.library.model.Book;
import com.library.model.Loan;
import com.library.model.Member;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;

public class LoanService {
    private static final int LOAN_DAYS = 14;

    private final FineCalculator fineCalculator;
    private final NotificationService notifications;
    private final List<Loan> loans = new ArrayList<>();

    public LoanService(FineCalculator fineCalculator, NotificationService notifications) {
        this.fineCalculator = fineCalculator;
        this.notifications = notifications;
    }

    public Loan borrow(Book book, Member member, LocalDate today) {
        Loan loan = new Loan(book, member, today.plusDays(LOAN_DAYS));
        loans.add(loan);
        return loan;
    }

    public double returnBook(Loan loan, LocalDate today) {
        loan.markReturned(today);
        double fine = fineCalculator.calculateFine(loan, today);
        notifications.sendReturnReceipt(loan.getMember(), loan.getBook().getTitle(), fine);
        return fine;
    }

    public void remindOverdue(LocalDate today) {
        for (Loan loan : loans) {
            if (!loan.isReturned() && loan.daysOverdue(today) > 0) {
                notifications.sendOverdueReminder(loan.getMember(), fineCalculator.calculateFine(loan, today));
            }
        }
    }

    public List<Loan> loansOf(Member member) {
        List<Loan> result = new ArrayList<>();
        for (Loan loan : loans) {
            if (loan.getMember() == member) {
                result.add(loan);
            }
        }
        return result;
    }
}
