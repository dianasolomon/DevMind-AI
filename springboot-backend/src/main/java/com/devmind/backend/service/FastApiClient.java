package com.devmind.backend.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.*;
import org.springframework.stereotype.Service;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.util.DefaultUriBuilderFactory;

import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Supplier;

/**
 * HTTP client that communicates with the FastAPI AI/RAG service (localhost:8000).
 *
 * FastAPI endpoints called:
 *   POST   /index                   – parses the code, builds its dependency graph and vectors
 *   POST   /query                   – sends a question, gets an AI answer back
 *   POST   /impact                  – what could be affected by changing a function
 *   GET    /projects/{id}/entities  – searches functions and classes by name
 *   GET    /projects/{id}/graph     – the whole dependency graph
 *   DELETE /projects/{id}           – removes a project's graph and vectors
 */
@Service
public class FastApiClient {

    private static final Logger log = LoggerFactory.getLogger(FastApiClient.class);

    private final RestTemplate restTemplate;

    @Value("${fastapi.base-url:http://localhost:8000}")
    private String fastApiBaseUrl;

    public FastApiClient() {
        this.restTemplate = new RestTemplate();
        // Encode characters such as & and + inside URL variables.
        this.restTemplate.setUriTemplateHandler(new DefaultUriBuilderFactory());
    }

    // -----------------------------------------------------------------------
    // Indexing
    // -----------------------------------------------------------------------

    /**
     * Tells FastAPI to index the code files in the given project directory.
     *
     * @param projectId     UUID of the project
     * @param projectPath   absolute path to the extracted project files
     * @throws FastApiException if FastAPI returns an error or is unreachable
     */
    public void triggerIndexing(String projectId, String projectPath) {
        String url = fastApiBaseUrl + "/index";
        Map<String, String> body = Map.of(
                "project_id", projectId,
                "project_path", projectPath
        );

        log.info("Calling FastAPI /index for project {}", projectId);
        Map<?, ?> result = call("/index", () -> restTemplate.postForObject(url, buildJsonRequest(body), Map.class));
        log.info("Project {} indexed: {} entities, {} dependencies, {} vectors, warnings: {}", projectId,
                result.get("entities"), result.get("dependencies"), result.get("indexed"), result.get("warnings"));
    }

    /** Removes everything FastAPI stored for a project. */
    public void deleteIndex(String projectId) {
        call("DELETE /projects", () -> {
            restTemplate.delete(fastApiBaseUrl + "/projects/{id}", projectId);
            return projectId;
        });
    }

    // -----------------------------------------------------------------------
    // Change impact analysis
    // -----------------------------------------------------------------------

    /** Finds functions, methods and classes whose name or file contains the query. */
    public Object searchEntities(String projectId, String query) {
        return call("/entities", () -> restTemplate.getForObject(
                fastApiBaseUrl + "/projects/{id}/entities?q={q}", List.class, projectId, query));
    }

    /** The project's whole dependency graph: its nodes and edges. */
    public Object getGraph(String projectId) {
        return call("/graph", () -> restTemplate.getForObject(
                fastApiBaseUrl + "/projects/{id}/graph", Map.class, projectId));
    }

    /**
     * Asks what could be affected by changing an entity.
     *
     * @param entityId exact entity, or null to let FastAPI find it from the question
     * @param question the developer's question, may be null when entityId is given
     * @return the analysis as returned by FastAPI (see impact_analyzer.py)
     */
    public Object analyzeImpact(String projectId, String entityId, String question, int maxDepth) {
        Map<String, Object> body = new HashMap<>();
        body.put("project_id", projectId);
        body.put("entity_id", entityId);
        body.put("question", question == null ? "" : question);
        body.put("max_depth", maxDepth);

        log.info("Calling FastAPI /impact for project {}: entity={}, question={}", projectId, entityId, question);
        return call("/impact", () -> restTemplate.postForObject(
                fastApiBaseUrl + "/impact", buildJsonRequest(body), Map.class));
    }

    // -----------------------------------------------------------------------
    // Chat / Query
    // -----------------------------------------------------------------------

    /**
     * Sends a natural-language question to FastAPI and returns the AI's answer.
     *
     * @param projectId UUID of the project
     * @param question  the developer's question
     * @return the AI-generated answer and the code it is based on
     * @throws FastApiException if FastAPI returns an error or is unreachable
     */
    public Answer askQuestion(String projectId, String question) {
        String url = fastApiBaseUrl + "/query";
        Map<String, String> body = Map.of(
                "project_id", projectId,
                "question", question
        );

        log.info("Calling FastAPI /query for project {} with question: {}", projectId, question);
        Map<?, ?> result = call("/query", () -> restTemplate.postForObject(url, buildJsonRequest(body), Map.class));
        Object answer = result.get("answer");
        return new Answer(
                answer != null ? answer.toString() : "No answer returned from AI service.",
                formatSources(result.get("sources")));
    }

    /** An answer with its sources, each formatted as "path:startLine-endLine". */
    public record Answer(String text, List<String> sources) {}

    private static List<String> formatSources(Object sources) {
        if (!(sources instanceof List<?> list)) {
            return List.of();
        }
        return list.stream()
                .filter(Map.class::isInstance)
                .map(s -> (Map<?, ?>) s)
                .map(s -> s.get("file_path") + ":" + s.get("start_line") + "-" + s.get("end_line"))
                .toList();
    }

    // -----------------------------------------------------------------------
    // Private helpers
    // -----------------------------------------------------------------------

    /** Runs an HTTP call and turns every way it can fail into a FastApiException. */
    private <T> T call(String endpoint, Supplier<T> request) {
        try {
            T result = request.get();
            if (result == null) {
                throw new FastApiException("FastAPI " + endpoint + " returned an empty response");
            }
            return result;
        } catch (ResourceAccessException e) {
            throw new FastApiException("FastAPI service is unreachable at " + fastApiBaseUrl + ". " +
                    "Ensure the FastAPI server is running.", e);
        } catch (RestClientResponseException e) {
            throw new FastApiException("FastAPI " + endpoint + " returned status " +
                    e.getStatusCode().value() + ": " + e.getResponseBodyAsString(), e);
        } catch (RestClientException e) {
            throw new FastApiException("FastAPI " + endpoint + " failed: " + e.getMessage(), e);
        }
    }

    private <T> HttpEntity<T> buildJsonRequest(T body) {
        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        return new HttpEntity<>(body, headers);
    }

    // -----------------------------------------------------------------------
    // Custom exception
    // -----------------------------------------------------------------------

    public static class FastApiException extends RuntimeException {
        public FastApiException(String message) {
            super(message);
        }
        public FastApiException(String message, Throwable cause) {
            super(message, cause);
        }
    }
}
