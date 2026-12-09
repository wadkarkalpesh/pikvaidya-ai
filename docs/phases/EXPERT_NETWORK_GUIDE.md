# PikVaidya AI — Expert Network Guide

## Expert Consultation & Knowledge Governance
- **Diagnosis Consultations:** Farmers request reviews via `POST /api/v1/experts/request-review`; authorized `EXPERT`/`ADMIN` users inspect images and submit verified diagnoses via `POST /api/v1/experts/reviews/{id}/submit`, with immutable `AuditLog` tracking and in-app `Notification` dispatch.
- **Controlled Knowledge Exchange:** `KnowledgeContribution` (`backend/app/models/knowledge_contribution.py`) requires `EXPERT`/`ADMIN` submission (`POST /api/v1/ecosystem/knowledge/submit` → `PENDING_REVIEW`) and explicit `ADMIN` approval (`POST /api/v1/ecosystem/knowledge/{id}/approve` → `APPROVED`) before becoming visible on `GET /api/v1/ecosystem/knowledge`.
