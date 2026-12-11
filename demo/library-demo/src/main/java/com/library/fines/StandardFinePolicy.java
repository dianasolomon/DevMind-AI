package com.library.fines;

import com.library.model.Loan;
import java.time.LocalDate;

public class StandardFinePolicy implements FinePolicy {
    @Override
    public double fineFor(Loan loan, LocalDate today) {
        return loan.daysOverdue(today) * loan.getBook().getDailyFine();
    }
}
