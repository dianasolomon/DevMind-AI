package com.library.model;

public class Book {
    private final String isbn;
    private final String title;
    private final String author;
    private final double dailyFine;

    public Book(String isbn, String title, String author, double dailyFine) {
        this.isbn = isbn;
        this.title = title;
        this.author = author;
        this.dailyFine = dailyFine;
    }

    public String getIsbn() { return isbn; }
    public String getTitle() { return title; }
    public String getAuthor() { return author; }
    public double getDailyFine() { return dailyFine; }
}
