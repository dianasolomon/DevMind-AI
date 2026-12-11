package com.library.fines;

import com.library.model.Loan;
import java.time.LocalDate;
import java.util.List;

public class FineCalculator {
    private final FinePolicy standard = new StandardFinePolicy();
    private final FinePolicy premium = new PremiumFinePolicy();

    public double calculateFine(Loan loan, LocalDate today) {
        FinePolicy policy = loan.getMember().isPremium() ? premium : standard;
        return roundToCents(policy.fineFor(loan, today));
    }

    public double totalFines(List<Loan> loans, LocalDate today) {
        double total = 0;
        for (Loan loan : loans) {
            total += calculateFine(loan, today);
        }
        return roundToCents(total);
    }

    private double roundToCents(double amount) {
        return Math.round(amount * 100) / 100.0;
    }
}
