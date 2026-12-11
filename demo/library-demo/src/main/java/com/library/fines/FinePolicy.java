package com.library.fines;

import com.library.model.Loan;
import java.time.LocalDate;

public interface FinePolicy {
    double fineFor(Loan loan, LocalDate today);
}
