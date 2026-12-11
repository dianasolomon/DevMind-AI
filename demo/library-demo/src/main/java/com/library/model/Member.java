package com.library.model;

public class Member {
    private final String memberId;
    private final String name;
    private final String email;
    private final boolean premium;

    public Member(String memberId, String name, String email, boolean premium) {
        this.memberId = memberId;
        this.name = name;
        this.email = email;
        this.premium = premium;
    }

    public String getMemberId() { return memberId; }
    public String getName() { return name; }
    public String getEmail() { return email; }
    public boolean isPremium() { return premium; }
}
