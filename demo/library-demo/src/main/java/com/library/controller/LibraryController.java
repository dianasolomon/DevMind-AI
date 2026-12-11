package com.library.controller;

import com.library.fines.FineCalculator;
import com.library.model.Book;
import com.library.model.Loan;
import com.library.model.Member;
import com.library.service.LoanService;
import java.time.LocalDate;

public class LibraryController {
    private final LoanService loanService;
    private final FineCalculator fineCalculator;

    public LibraryController(LoanService loanService, FineCalculator fineCalculator) {
        this.loanService = loanService;
        this.fineCalculator = fineCalculator;
    }

    public Loan borrowBook(Book book, Member member) {
        return loanService.borrow(book, member, LocalDate.now());
    }

    public String returnBook(Loan loan) {
        double fine = loanService.returnBook(loan, LocalDate.now());
        return fine > 0 ? "Returned late, fine: " + fine : "Returned on time";
    }

    public String memberStatement(Member member) {
        double owed = fineCalculator.totalFines(loanService.loansOf(member), LocalDate.now());
        return member.getName() + " owes " + owed;
    }
}
