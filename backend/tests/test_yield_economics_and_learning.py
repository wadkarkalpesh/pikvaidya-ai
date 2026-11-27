"""
PikVaidya AI — Unit & Integration Tests:
1. Crop Production & Yield Intelligence (yield_service)
2. Farm Cost & Profitability Intelligence (economics_service & economics routes)
3. Farmer Feedback, Model Monitoring & Curated Dataset Export (learning_service & experts routes)
"""

from datetime import date
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.routes import economics as economics_routes
from app.core.security import create_access_token, get_password_hash
from app.db.base import Base
from app.db.session import get_db
from app.models.audit_log import AuditLog
from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis, DiagnosisStatus
from app.models.expert_review import ExpertReview, ReviewStatus
from app.models.farm import Farm
from app.models.farm_economics import ALL_EXPENSE_CATEGORIES, ExpenseCategory, FarmExpense
from app.models.farmer_feedback import FarmerFeedback, TreatmentOutcome
from app.models.user import User, UserRole
from app.schemas.yield_economics import (
    InlineExpenseItem,
    ProfitabilityRequest,
    YieldEstimateRequest,
)
from app.services.economics_service import economics_service
from app.services.yield_service import yield_service


# ---------------------------------------------------------------------------
# Local fixtures for isolated economics router + expert/admin tests
# ---------------------------------------------------------------------------

@pytest.fixture
def economics_client(db: Session) -> TestClient:
    """Mounts economics.router on an isolated test FastAPI app without editing routes/__init__.py."""
    Base.metadata.create_all(bind=db.get_bind())
    test_app = FastAPI()
    test_app.include_router(economics_routes.router, prefix="/api/v1")

    def override_get_db():
        try:
            yield db
        finally:
            pass

    test_app.dependency_overrides[get_db] = override_get_db
    with TestClient(test_app) as c:
        yield c


@pytest.fixture
def expert_user(db: Session) -> User:
    user = User(
        name="Dr. Deshmukh",
        email="expert.deshmukh@kvk.org",
        password_hash=get_password_hash("ExpertPass123"),
        preferred_language="mr",
        role=UserRole.EXPERT,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def admin_user(db: Session) -> User:
    user = User(
        name="System Admin",
        email="sysadmin@pikvaidya.ai",
        password_hash=get_password_hash("AdminPass123"),
        preferred_language="en",
        role=UserRole.ADMIN,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def expert_headers(expert_user: User) -> dict:
    return {"Authorization": f"Bearer {create_access_token(subject=expert_user.id)}"}


@pytest.fixture
def admin_headers(admin_user: User) -> dict:
    return {"Authorization": f"Bearer {create_access_token(subject=admin_user.id)}"}


# ---------------------------------------------------------------------------
# 1. Yield Intelligence Service Tests (Section 10)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "crop,base_min,base_max",
    [
        ("sugarcane", 35.0, 55.0),
        ("tomato", 12.0, 22.0),
        ("onion", 8.0, 15.0),
    ],
)
def test_yield_service_baselines_and_multilingual_structure(crop: str, base_min: float, base_max: float):
    req = YieldEstimateRequest(
        crop_name=crop,
        area_acres=2.0,
        irrigation_method="furrow",
        preferred_language="mr",
    )
    res = yield_service.estimate_yield(req)

    assert res.crop_name == crop
    assert res.yield_unit == "tonnes/acre"
    assert res.total_yield_unit == "tonnes"
    assert 0 < res.expected_yield_min <= res.expected_yield_expected <= res.expected_yield_max
    assert res.baseline_range["min"] == base_min
    assert res.baseline_range["max"] == base_max
    assert res.total_expected_yield_expected == pytest.approx(res.expected_yield_expected * 2.0, rel=1e-3)

    # Multilingual fields in en, mr, hi
    for field in (
        res.growth_stage_guidance,
        res.harvest_guidance,
        res.uncertainty_notes,
        res.non_guarantee_disclaimer,
    ):
        assert set(field.keys()) == {"en", "mr", "hi"}
        assert all(isinstance(v, str) and len(v.strip()) > 10 for v in field.values())

    for sched in (
        res.management_schedule,
        res.irrigation_schedule,
        res.nutrient_schedule,
        res.monitoring_reminders,
    ):
        assert set(sched.keys()) == {"en", "mr", "hi"}
        assert all(isinstance(v, list) and len(v) >= 2 for v in sched.values())

    assert "never guaranteed" in res.non_guarantee_disclaimer["en"].lower()
    assert len(res.assumptions) >= 3
    assert len(res.adjustment_factors) == 5


def test_yield_service_adjusts_for_disease_weather_and_irrigation():
    healthy_drip = yield_service.estimate_yield(
        YieldEstimateRequest(
            crop_name="tomato",
            area_acres=1.0,
            variety="Abhinav",
            soil_suitability="optimal",
            irrigation_method="drip",
            disease_present=False,
            weather_stress="none",
        )
    )
    stressed_rainfed = yield_service.estimate_yield(
        YieldEstimateRequest(
            crop_name="tomato",
            area_acres=1.0,
            soil_suitability="marginal",
            irrigation_method="rainfed",
            disease_present=True,
            disease_severity="SEVERE",
            disease_name="Late_blight",
            weather_stress="severe",
        )
    )

    assert healthy_drip.expected_yield_expected > stressed_rainfed.expected_yield_expected
    assert stressed_rainfed.expected_yield_min < stressed_rainfed.expected_yield_expected
    assert any("Late_blight" in a for a in stressed_rainfed.assumptions)


def test_yield_service_rejects_unsupported_crop():
    with pytest.raises(ValueError, match="Unsupported crop"):
        yield_service.estimate_yield(YieldEstimateRequest(crop_name="wheat", area_acres=1.0))


# ---------------------------------------------------------------------------
# 2. Farm Cost & Profitability Service + API Tests (Section 11)
# ---------------------------------------------------------------------------

def test_economics_service_exact_formulas_and_provenance(db: Session, test_user: User):
    # Enter expenses across all 12 categories (1,000 INR each = 12,000 INR total)
    assert len(ALL_EXPENSE_CATEGORIES) == 12
    inline = [
        InlineExpenseItem(category=ExpenseCategory(cat), amount_inr=1000.0, source_type="farmer_entered")
        for cat in ALL_EXPENSE_CATEGORIES
    ]

    req = ProfitabilityRequest(
        crop_name="onion",
        area_acres=2.0,
        include_saved_expenses=False,
        inline_expenses=inline,
        sale_quantity_tonnes=20.0,
        selling_price_per_tonne_inr=15000.0,
    )
    res = economics_service.analyze_profitability(req, user_id=test_user.id, db=db)

    # Exact formula checks:
    # total_production_cost = 12,000
    # gross_revenue = 20 * 15,000 = 300,000
    # net_profit = 300,000 - 12,000 = 288,000
    # cost_per_acre = 12,000 / 2 = 6,000
    # cost_per_unit = 12,000 / 20 = 600
    # break_even_selling_price = 12,000 / 20 = 600
    assert res.total_production_cost.value == 12000.0
    assert res.total_production_cost.source_type == "farmer_entered"

    assert res.sale_quantity.value == 20.0
    assert res.sale_quantity.source_type == "farmer_entered"

    assert res.selling_price.value == 15000.0
    assert res.selling_price.source_type == "farmer_entered"

    assert res.gross_revenue.value == 300000.0
    assert res.net_profit.value == 288000.0
    assert res.cost_per_acre.value == 6000.0
    assert res.cost_per_unit.value == 600.0
    assert res.break_even_selling_price.value == 600.0
    assert res.estimated_profit_or_loss["status"] == "PROFIT"

    # All 12 categories present in breakdown
    assert set(res.cost_breakdown_by_category.keys()) == set(ALL_EXPENSE_CATEGORIES)

    # Yield scenarios & 4 scenario comparisons
    assert [s.tier for s in res.yield_scenarios] == ["conservative", "baseline", "optimistic"]
    assert [s.scenario_name for s in res.scenario_comparisons] == [
        "current_plan",
        "lower_cost_alternative",
        "optimized_fertilizer_strategy",
        "drip_irrigation_alternative",
    ]
    assert set(res.non_guarantee_disclaimer.keys()) == {"en", "mr", "hi"}


def test_economics_service_market_reference_and_model_estimated_provenance():
    req = ProfitabilityRequest(
        crop_name="sugarcane",
        area_acres=1.0,
        include_saved_expenses=False,
        use_reference_cost_if_empty=True,
        irrigation_method="flood",
    )
    res = economics_service.analyze_profitability(req)

    assert res.total_production_cost.source_type == "model_estimated"
    assert res.sale_quantity.source_type == "model_estimated"
    assert res.selling_price.source_type == "market_reference"
    assert res.total_production_cost.value > 0
    assert res.gross_revenue.value == pytest.approx(
        res.sale_quantity.value * res.selling_price.value, abs=0.05
    )


def test_economics_api_endpoints_crud_and_profitability(
    economics_client: TestClient,
    auth_headers: dict,
    other_auth_headers: dict,
    test_farm: Farm,
    test_crop: CropCycle,
    db: Session,
):
    # 1. Yield estimate endpoint
    y_resp = economics_client.post(
        "/api/v1/yield/estimate",
        json={"crop_name": "sugarcane", "area_acres": 2.5, "irrigation_method": "drip"},
    )
    assert y_resp.status_code == 200
    assert y_resp.json()["crop_name"] == "sugarcane"

    # Invalid crop -> 400
    bad_y = economics_client.post("/api/v1/yield/estimate", json={"crop_name": "barley", "area_acres": 1.0})
    assert bad_y.status_code == 400

    # 2. Create expenses across categories
    e1 = economics_client.post(
        "/api/v1/expenses",
        json={
            "crop_name": "Sugarcane",
            "farm_id": test_farm.id,
            "crop_cycle_id": test_crop.id,
            "category": "fertilizers",
            "amount_inr": 15000.0,
            "quantity_note": "10 bags NPK + Urea",
            "incurred_date": str(date(2026, 6, 15)),
        },
        headers=auth_headers,
    )
    assert e1.status_code == 201
    exp1_id = e1.json()["id"]
    assert e1.json()["source_type"] == "farmer_entered"

    e2 = economics_client.post(
        "/api/v1/expenses",
        json={
            "crop_name": "Sugarcane",
            "farm_id": test_farm.id,
            "crop_cycle_id": test_crop.id,
            "category": "labour",
            "amount_inr": 25000.0,
        },
        headers=auth_headers,
    )
    assert e2.status_code == 201

    # 3. List expenses (tenant isolation check)
    list_mine = economics_client.get("/api/v1/expenses", headers=auth_headers)
    assert list_mine.status_code == 200
    assert len(list_mine.json()) == 2

    list_other = economics_client.get("/api/v1/expenses", headers=other_auth_headers)
    assert list_other.status_code == 200
    assert len(list_other.json()) == 0

    # 4. Profitability combining saved DB expenses (40,000) + ad-hoc inline (10,000) = 50,000
    prof_resp = economics_client.post(
        "/api/v1/profitability/analyze",
        json={
            "crop_name": "sugarcane",
            "area_acres": 1.0,
            "crop_cycle_id": test_crop.id,
            "include_saved_expenses": True,
            "inline_expenses": [
                {"category": "harvesting", "amount_inr": 10000.0, "source_type": "farmer_entered"}
            ],
            "sale_quantity_tonnes": 50.0,
            "selling_price_per_tonne_inr": 3200.0,
        },
        headers=auth_headers,
    )
    assert prof_resp.status_code == 200
    pdata = prof_resp.json()
    assert pdata["total_production_cost"]["value"] == 50000.0
    assert pdata["gross_revenue"]["value"] == 160000.0
    assert pdata["net_profit"]["value"] == 110000.0
    assert pdata["break_even_selling_price"]["value"] == 1000.0

    # 5. Delete authorization & deletion
    del_forbidden = economics_client.delete(f"/api/v1/expenses/{exp1_id}", headers=other_auth_headers)
    assert del_forbidden.status_code == 403

    del_ok = economics_client.delete(f"/api/v1/expenses/{exp1_id}", headers=auth_headers)
    assert del_ok.status_code == 204
    assert db.query(FarmExpense).filter(FarmExpense.id == exp1_id).first() is None


# ---------------------------------------------------------------------------
# 3. Farmer Feedback, Model Monitoring & Curated Dataset Export Tests (Section 14)
# ---------------------------------------------------------------------------

def test_farmer_feedback_segregation_monitoring_and_approved_dataset_export(
    client: TestClient,
    auth_headers: dict,
    other_auth_headers: dict,
    expert_headers: dict,
    admin_headers: dict,
    test_user: User,
    expert_user: User,
    test_crop: CropCycle,
    db: Session,
):
    # Create 4 diagnoses across tomato and onion
    d1 = Diagnosis(
        user_id=test_user.id,
        crop_cycle_id=test_crop.id,
        image_path="uploads/d1.jpg",
        image_filename="d1.jpg",
        image_hash="hash_d1",
        crop_name="tomato",
        disease_name_en="Early_blight",
        disease_name_mr="करपा",
        pathogen_type="Fungal",
        confidence=0.88,
        status=DiagnosisStatus.COMPLETED,
    )
    d2 = Diagnosis(
        user_id=test_user.id,
        crop_cycle_id=test_crop.id,
        image_path="uploads/d2.jpg",
        image_filename="d2.jpg",
        image_hash="hash_d2",
        crop_name="tomato",
        disease_name_en="Early_blight",
        disease_name_mr="करपा",
        pathogen_type="Fungal",
        confidence=0.62,
        status=DiagnosisStatus.COMPLETED,
    )
    d3 = Diagnosis(
        user_id=test_user.id,
        crop_cycle_id=test_crop.id,
        image_path="uploads/d3.jpg",
        image_filename="d3.jpg",
        image_hash="hash_d3",
        crop_name="onion",
        disease_name_en="Purple_blotch",
        disease_name_mr="जांभळा करपा",
        pathogen_type="Fungal",
        confidence=0.91,
        status=DiagnosisStatus.COMPLETED,
    )
    d4 = Diagnosis(
        user_id=test_user.id,
        crop_cycle_id=test_crop.id,
        image_path="uploads/d4.jpg",
        image_filename="d4.jpg",
        image_hash="hash_d4",
        crop_name="onion",
        disease_name_en="Stemphylium_blight",
        disease_name_mr="स्टेम्फिलियम",
        pathogen_type="Fungal",
        confidence=0.55,
        status=DiagnosisStatus.COMPLETED,
    )
    db.add_all([d1, d2, d3, d4])
    db.commit()
    for d in (d1, d2, d3, d4):
        db.refresh(d)

    # Expert reviews: 2 CONFIRMED (d1, d3), 1 CORRECTED (d2), 1 PENDING (d4)
    r1 = ExpertReview(
        diagnosis_id=d1.id,
        farmer_id=test_user.id,
        expert_id=expert_user.id,
        status=ReviewStatus.CONFIRMED,
        original_disease_en="Early_blight",
        original_confidence=0.88,
        is_agreement=True,
    )
    r2 = ExpertReview(
        diagnosis_id=d2.id,
        farmer_id=test_user.id,
        expert_id=expert_user.id,
        status=ReviewStatus.CORRECTED,
        original_disease_en="Early_blight",
        original_confidence=0.62,
        is_agreement=False,
        corrected_disease_en="Late_blight",
        corrected_disease_mr="लेट ब्लाइट",
        pathogen_type="Oomycete",
    )
    r3 = ExpertReview(
        diagnosis_id=d3.id,
        farmer_id=test_user.id,
        expert_id=expert_user.id,
        status=ReviewStatus.CONFIRMED,
        original_disease_en="Purple_blotch",
        original_confidence=0.91,
        is_agreement=True,
    )
    r4 = ExpertReview(
        diagnosis_id=d4.id,
        farmer_id=test_user.id,
        status=ReviewStatus.PENDING,
        original_disease_en="Stemphylium_blight",
        original_confidence=0.55,
    )
    db.add_all([r1, r2, r3, r4])
    db.commit()

    # 1. Farmer submits feedback (even trying to spoof is_verified_by_expert=True)
    fb_resp = client.post(
        "/api/v1/experts/feedback",
        json={
            "diagnosis_id": d1.id,
            "session_id": "sess-xyz-001",
            "crop_name": "Tomato",
            "rating": 5,
            "treatment_outcome": "improved",
            "feedback_text": "Leaves recovered after recommended spray.",
            "is_verified_by_expert": True,
        },
        headers=auth_headers,
    )
    assert fb_resp.status_code == 201
    fb_data = fb_resp.json()
    assert fb_data["is_verified_by_expert"] is False
    assert fb_data["treatment_outcome"] == "improved"
    assert fb_data["crop_name"] == "tomato"

    # Third-party farmer cannot attach feedback to someone else's diagnosis -> 403
    fb_forbidden = client.post(
        "/api/v1/experts/feedback",
        json={
            "diagnosis_id": d1.id,
            "crop_name": "tomato",
            "rating": 1,
            "treatment_outcome": "worsened",
        },
        headers=other_auth_headers,
    )
    assert fb_forbidden.status_code == 403

    # Audit log created for farmer feedback
    fb_audit = db.query(AuditLog).filter(AuditLog.action == "FARMER_FEEDBACK_SUBMITTED").first()
    assert fb_audit is not None

    # 2. RBAC: Farmer blocked from monitoring & approved-dataset
    assert client.get("/api/v1/experts/monitoring", headers=auth_headers).status_code == 403
    assert client.get("/api/v1/experts/approved-dataset", headers=auth_headers).status_code == 403

    # 3. Expert views monitoring metrics
    mon_resp = client.get("/api/v1/experts/monitoring", headers=expert_headers)
    assert mon_resp.status_code == 200
    mon = mon_resp.json()
    assert mon["total_reviews"] == 4
    assert mon["evaluated_reviews"] == 3
    assert mon["confirmed_count"] == 2
    assert mon["corrected_count"] == 1
    assert mon["agreement_rate"] == pytest.approx(2 / 3, abs=1e-3)
    # 2 out of 4 reviews have original_confidence < 0.75 (0.62 and 0.55)
    assert mon["low_confidence_rate"] == 0.5
    assert len(mon["confusion_pairs"]) == 1
    assert mon["confusion_pairs"][0]["predicted_label"] == "Early_blight"
    assert mon["confusion_pairs"][0]["expert_label"] == "Late_blight"
    assert mon["crop_breakdown"]["tomato"]["confirmed"] == 1
    assert mon["crop_breakdown"]["tomato"]["corrected"] == 1
    assert mon["crop_breakdown"]["onion"]["confirmed"] == 1
    assert mon["farmer_feedback_segregation"]["unverified_feedback_count"] == 1
    assert mon["farmer_feedback_segregation"]["training_eligible"] is False

    # 4. Admin exports curated dataset (strictly CONFIRMED & CORRECTED only, excluding PENDING & FarmerFeedback)
    ds_resp = client.get("/api/v1/experts/approved-dataset", headers=admin_headers)
    assert ds_resp.status_code == 200
    ds = ds_resp.json()
    assert ds["excludes_unverified_farmer_feedback"] is True
    assert ds["total_approved_records"] == 3
    assert ds["confirmed_count"] == 2
    assert ds["corrected_count"] == 1
    assert len(ds["records"]) == 3

    statuses = {rec["review_status"] for rec in ds["records"]}
    assert statuses == {"CONFIRMED", "CORRECTED"}
    diag_ids = {rec["diagnosis_id"] for rec in ds["records"]}
    assert d4.id not in diag_ids  # PENDING review strictly excluded

    corrected_rec = next(r for r in ds["records"] if r["diagnosis_id"] == d2.id)
    assert corrected_rec["predicted_label"] == "Early_blight"
    assert corrected_rec["approved_label"] == "Late_blight"
    assert corrected_rec["provenance"] == "expert_verified"

    # Crop filter on export
    tomato_ds = client.get("/api/v1/experts/approved-dataset?crop_name=tomato", headers=expert_headers)
    assert tomato_ds.status_code == 200
    assert tomato_ds.json()["total_approved_records"] == 2
