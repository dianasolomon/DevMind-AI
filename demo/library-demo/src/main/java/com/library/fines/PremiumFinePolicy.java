package com.library.fines;

import com.library.model.Loan;
import java.time.LocalDate;

/** Premium members pay half the standard fine, capped at 50. */
public class PremiumFinePolicy extends StandardFinePolicy {
    private static final double CAP = 50.0;

    @Override
    public double fineFor(Loan loan, LocalDate today) {
        double half = super.fineFor(loan, today) / 2;
        return Math.min(half, CAP);
    }
}
