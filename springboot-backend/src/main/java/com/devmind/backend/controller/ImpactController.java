package com.devmind.backend.controller;

import com.devmind.backend.dto.ImpactRequest;
import com.devmind.backend.model.Project;
import com.devmind.backend.repository.ProjectRepository;
import com.devmind.backend.service.FastApiClient;
import jakarta.validation.Valid;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.Map;
import java.util.function.Supplier;

/**
 * REST controller for code change impact analysis.
 *
 * GET  /api/projects/{projectId}/entities?q=calc  – find functions and classes by name
 * GET  /api/projects/{projectId}/graph            – the whole dependency graph
 * POST /api/projects/{projectId}/impact           – what could be affected by changing one
 */
@RestController
@RequestMapping("/api/projects")
public class ImpactController {

    private static final Logger log = LoggerFactory.getLogger(ImpactController.class);

    private final ProjectRepository projectRepository;
    private final FastApiClient fastApiClient;

    public ImpactController(ProjectRepository projectRepository, FastApiClient fastApiClient) {
        this.projectRepository = projectRepository;
        this.fastApiClient = fastApiClient;
    }

    @GetMapping("/{projectId}/entities")
    public ResponseEntity<?> searchEntities(
            @PathVariable("projectId") String projectId,
            @RequestParam(name = "q", defaultValue = "") String query) {
        return whenReady(projectId, () -> fastApiClient.searchEntities(projectId, query));
    }

    @GetMapping("/{projectId}/graph")
    public ResponseEntity<?> getGraph(@PathVariable("projectId") String projectId) {
        return whenReady(projectId, () -> fastApiClient.getGraph(projectId));
    }

    @PostMapping("/{projectId}/impact")
    public ResponseEntity<?> analyzeImpact(
            @PathVariable("projectId") String projectId,
            @Valid @RequestBody ImpactRequest request) {
        return whenReady(projectId, () -> fastApiClient.analyzeImpact(
                projectId, request.getEntityId(), request.getQuestion(), request.getMaxDepth()));
    }

    /** Runs the call if the project exists and is indexed, otherwise returns the matching error. */
    private ResponseEntity<?> whenReady(String projectId, Supplier<Object> call) {
        Project project = projectRepository.findByProjectId(projectId).orElse(null);
        if (project == null) {
            return ResponseEntity.status(HttpStatus.NOT_FOUND)
                    .body(Map.of("error", "Project not found: " + projectId));
        }
        if (!"READY".equals(project.getStatus())) {
            return ResponseEntity.status(HttpStatus.CONFLICT)
                    .body(Map.of(
                            "error", "Project is not indexed yet (status: " + project.getStatus() + ")",
                            "currentStatus", project.getStatus()));
        }
        try {
            return ResponseEntity.ok(call.get());
        } catch (FastApiClient.FastApiException e) {
            log.error("Impact analysis failed for project {}: {}", projectId, e.getMessage());
            return ResponseEntity.status(HttpStatus.BAD_GATEWAY)
                    .body(Map.of("error", "AI service unavailable", "detail", e.getMessage()));
        }
    }
}
