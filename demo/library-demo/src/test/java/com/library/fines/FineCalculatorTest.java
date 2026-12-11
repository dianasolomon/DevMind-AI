package com.library.fines;

import com.library.model.Book;
import com.library.model.Loan;
import com.library.model.Member;
import java.time.LocalDate;

public class FineCalculatorTest {
    public void premiumMembersPayHalf() {
        Book book = new Book("978-0", "Clean Code", "R. Martin", 2.0);
        Member member = new Member("m1", "Asha", "asha@example.com", true);
        Loan loan = new Loan(book, member, LocalDate.of(2026, 1, 1));
        double fine = new FineCalculator().calculateFine(loan, LocalDate.of(2026, 1, 11));
        if (fine != 10.0) {
            throw new AssertionError("expected 10.0 but was " + fine);
        }
    }
}
