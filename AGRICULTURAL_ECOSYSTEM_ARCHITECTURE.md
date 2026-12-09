# PikVaidya AI — Agricultural Ecosystem Architecture

## Digital Agriculture Network (`/api/v1/ecosystem`)
- **Institutional, Laboratory & Service Directory:** `backend/app/services/ecosystem_directory.py` (`INSTITUTIONAL_DIRECTORY`, `LABORATORY_DIRECTORY`, `AGRI_SERVICE_DIRECTORY`). All entries carry `partnership_status` (`public_reference_directory_no_formal_mou` unless formally signed) and `last_updated`.
- **Conversational Integration:** `LLMOrchestrator.execute_ecosystem_directory_tool()` + `InlineEcosystemCard` (`frontend/src/components/InlineAssistantCards.jsx`) surface nearby labs, KVKs, and portals while reminding farmers that data is never shared without consent.
