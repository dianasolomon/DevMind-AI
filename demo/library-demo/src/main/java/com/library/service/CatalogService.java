package com.library.service;

import com.library.model.Book;
import java.util.ArrayList;
import java.util.List;

public class CatalogService {
    private final List<Book> books = new ArrayList<>();

    public void addBook(Book book) {
        books.add(book);
    }

    public List<Book> searchByTitle(String text) {
        List<Book> found = new ArrayList<>();
        for (Book book : books) {
            if (book.getTitle().toLowerCase().contains(text.toLowerCase())) {
                found.add(book);
            }
        }
        return found;
    }
}
