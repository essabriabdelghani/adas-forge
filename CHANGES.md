# ADAS-Forge: update steps 5 to 8

Extract this zip over your `adas-forge` project and accept replacing the files.
Your `.env`, `docker-compose.yml` and `node_modules` are not touched.

New files: backend/app/judge/{param_extractor,verification,adversary}.py, backend/app/graph/gate.py,
backend/app/export/*, backend/tests/{test_verification,test_export}.py,
frontend/src/components/{MermaidPreview,VerificationPanel,RiskMapPanel,TraceView,ExportPanel}.tsx

Replaced files: see the list in the zip. No new dependency (Python or npm).

Then: cd backend && python -m pytest -q   (27 tests expected)
      docker compose up -d --build
Optional: HITL_MIN_ASIL=D in backend/.env to see automatic approval.
