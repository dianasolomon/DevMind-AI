package com.devmind.backend.dto;

import jakarta.validation.constraints.AssertTrue;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;

/**
 * Request body for change impact analysis.
 *
 * Either entityId (an exact choice from GET /entities) or question
 * ("What could be affected if I modify calculateTotal()?") is required.
 */
public class ImpactRequest {

    private String entityId;
    private String question;

    /** How many dependency steps to follow. 1 = direct dependents only. */
    @Min(1)
    @Max(8)
    private int maxDepth = 4;

    public ImpactRequest() {}

    @AssertTrue(message = "entityId or question is required")
    public boolean isTargetGiven() {
        return (entityId != null && !entityId.isBlank()) || (question != null && !question.isBlank());
    }

    public String getEntityId() { return entityId; }
    public void setEntityId(String entityId) { this.entityId = entityId; }
    public String getQuestion() { return question; }
    public void setQuestion(String question) { this.question = question; }
    public int getMaxDepth() { return maxDepth; }
    public void setMaxDepth(int maxDepth) { this.maxDepth = maxDepth; }
}
