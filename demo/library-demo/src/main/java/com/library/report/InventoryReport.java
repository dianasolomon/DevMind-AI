package com.library.report;

import com.library.model.Book;
import java.util.List;

/** Has a similar name to FineCalculator.calculateFine but does not depend on it. */
public class InventoryReport {
    public double calculateFineRates(List<Book> books) {
        double sum = 0;
        for (Book book : books) {
            sum += book.getDailyFine();
        }
        return books.isEmpty() ? 0 : sum / books.size();
    }
}
