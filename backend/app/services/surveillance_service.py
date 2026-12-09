"""
PikVaidya AI — District Agricultural Intelligence, Disease Surveillance & Early Warning Engine
=============================================================================================
Provides privacy-preserving (k-anonymity) geospatial aggregation, 4-tier case verification
classification, spike/trend detection, and duplicate-suppressed early-warning alerts.
"""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis
from app.models.expert_review import ExpertReview, ReviewStatus
from app.models.farm import Farm
from app.models.conversation import FarmerMemory
from app.models.surveillance_alert import (
    SurveillanceAlert,
    AlertType,
    AlertSeverity,
    AlertStatus,
)
from app.services.weather.locations import INDIA_DISTRICTS


DEFAULT_K_ANONYMITY = 3
NO_REPORTS_DISCLAIMER = (
    "Absence of disease reports in a district or taluka does not prove the area is disease-free; "
    "it may reflect limited reporting coverage."
)


def _nearest_district_name(lat: float, lon: float) -> str:
    best_name = "Unspecified"
    best_dist = float("inf")
    for key, coords in INDIA_DISTRICTS.items():
        d_lat = coords.get("latitude") if isinstance(coords, dict) else coords[0]
        d_lon = coords.get("longitude") if isinstance(coords, dict) else coords[1]
        dist_sq = (lat - d_lat) ** 2 + (lon - d_lon) ** 2
        if dist_sq < best_dist:
            best_dist = dist_sq
            best_name = key.title()
    return best_name


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


class SurveillanceService:
    """Unified district surveillance & early-warning service."""

    def aggregate_surveillance(
        self,
        db: Session,
        *,
        country: Optional[str] = None,
        state: Optional[str] = None,
        district: Optional[str] = None,
        taluka: Optional[str] = None,
        village: Optional[str] = None,
        crop: Optional[str] = None,
        growth_stage: Optional[str] = None,
        days: Optional[int] = 30,
        min_farmers: int = DEFAULT_K_ANONYMITY,
        granularity: str = "district",
    ) -> Dict[str, Any]:
        """Aggregates crop-health reports with k-anonymity & 4-tier verification separation."""
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(days=days) if days and days > 0 else None
        recent_7d_cutoff = now - timedelta(days=7)
        baseline_14d_cutoff = now - timedelta(days=14)

        farms = db.query(Farm).all()
        farm_by_id = {f.id: f for f in farms}
        user_farm: Dict[int, Farm] = {}
        for f in farms:
            if f.user_id not in user_farm:
                user_farm[f.user_id] = f

        cycles = db.query(CropCycle).all()
        cycle_by_id = {c.id: c for c in cycles}

        memories = db.query(FarmerMemory).filter(FarmerMemory.consent_granted.is_(True)).all()
        mem_district = {m.user_id: m.district.strip().title() for m in memories if m.user_id and m.district}

        reviews = db.query(ExpertReview).all()
        review_by_diag: Dict[int, ExpertReview] = {r.diagnosis_id: r for r in reviews}

        diagnoses = db.query(Diagnosis).all()

        # Bucket key: (area_label, crop_name, growth_stage_label, disease_name)
        buckets: Dict[tuple, Dict[str, Any]] = defaultdict(
            lambda: {
                "country": "IN",
                "state": "Maharashtra",
                "district": "",
                "taluka": None,
                "village": None,
                "crop": "",
                "growth_stage": "unspecified",
                "disease": "",
                "distinct_farmers": set(),
                "suspected_cases": 0,
                "ai_predicted_cases": 0,
                "expert_reviewed_cases": 0,
                "laboratory_confirmed_cases": 0,
                "recent_7d_confirmed": 0,
                "baseline_7d_confirmed": 0,
                "latest_report_at": None,
            }
        )

        tier_totals = {
            "suspected": 0,
            "ai_predicted": 0,
            "expert_reviewed": 0,
            "laboratory_confirmed": 0,
        }

        for d in diagnoses:
            created = _as_utc(d.created_at)
            if cutoff and created and created < cutoff:
                continue

            cycle = cycle_by_id.get(d.crop_cycle_id) if d.crop_cycle_id else None
            farm = farm_by_id.get(cycle.farm_id) if cycle and cycle.farm_id in farm_by_id else user_farm.get(d.user_id)

            d_country = "IN"
            d_state = "Maharashtra"
            d_dist = None
            d_taluka = None
            d_village = None
            if farm:
                d_country = (getattr(farm, "country", None) or "IN").strip().upper()
                d_state = (getattr(farm, "state", None) or "Maharashtra").strip().title()
                d_dist = (farm.district or "").strip().title() or None
                d_taluka = (farm.taluka or "").strip().title() or None
                d_village = (farm.village or "").strip().title() or None
                if not d_dist and farm.location_consent and farm.latitude is not None and farm.longitude is not None:
                    d_dist = _nearest_district_name(farm.latitude, farm.longitude)
            if not d_dist:
                d_dist = mem_district.get(d.user_id, "Unspecified")

            d_crop = (d.crop_name or (cycle.crop if cycle else None) or "unknown").strip().lower()
            d_stage = ((cycle.growth_stage if cycle else None) or "unspecified").strip().lower()
            d_disease = (d.disease_name_en or "Unknown").strip()

            if country and d_country != country.strip().upper():
                continue
            if state and d_state.lower() != state.strip().lower():
                continue
            if district and d_dist.lower() != district.strip().lower():
                continue
            if taluka and (d_taluka or "").lower() != taluka.strip().lower():
                continue
            if village and (d_village or "").lower() != village.strip().lower():
                continue
            if crop and d_crop != crop.strip().lower():
                continue
            if growth_stage and d_stage != growth_stage.strip().lower():
                continue

            if "healthy" in d_disease.lower():
                continue

            rev = review_by_diag.get(d.id)
            is_lab = bool(getattr(d, "lab_confirmed", False)) or getattr(d, "verification_tier", "") == "laboratory_confirmed"
            is_expert = bool(rev and rev.status in (ReviewStatus.CONFIRMED, ReviewStatus.CORRECTED)) or (
                getattr(d, "verification_tier", "") == "expert_reviewed"
            )

            if is_lab:
                tier = "laboratory_confirmed"
            elif is_expert:
                tier = "expert_reviewed"
                if rev and rev.corrected_disease_en:
                    d_disease = rev.corrected_disease_en
            elif (d.confidence or 0.0) >= 0.65 and getattr(d, "verification_tier", "") != "suspected":
                tier = "ai_predicted"
            else:
                tier = "suspected"

            tier_totals[tier] += 1

            area_key = d_dist
            if granularity == "taluka" and d_taluka:
                area_key = f"{d_dist}|{d_taluka}"
            elif granularity == "village" and d_village:
                area_key = f"{d_dist}|{d_taluka or ''}|{d_village}"

            b_key = (d_country, d_state, area_key, d_crop, d_stage, d_disease)
            b = buckets[b_key]
            b["country"] = d_country
            b["state"] = d_state
            b["district"] = d_dist
            b["taluka"] = d_taluka if granularity in ("taluka", "village") else None
            b["village"] = d_village if granularity == "village" else None
            b["crop"] = d_crop
            b["growth_stage"] = d_stage
            b["disease"] = d_disease
            b["distinct_farmers"].add(d.user_id)
            b[f"{tier}_cases"] += 1

            if tier in ("expert_reviewed", "laboratory_confirmed") and created:
                if created >= recent_7d_cutoff:
                    b["recent_7d_confirmed"] += 1
                elif created >= baseline_14d_cutoff:
                    b["baseline_7d_confirmed"] += 1

            if created and (b["latest_report_at"] is None or created > b["latest_report_at"]):
                b["latest_report_at"] = created

        records: List[Dict[str, Any]] = []
        suppressed_count = 0

        for b in buckets.values():
            farmer_count = len(b["distinct_farmers"])
            confirmed_total = b["expert_reviewed_cases"] + b["laboratory_confirmed_cases"]

            # Enforce k-anonymity privacy suppression on small sub-district areas
            privacy_suppressed = farmer_count < min_farmers and granularity in ("taluka", "village")
            if privacy_suppressed:
                suppressed_count += 1
                continue

            recent = b["recent_7d_confirmed"]
            baseline = b["baseline_7d_confirmed"]
            if confirmed_total == 0:
                trend = "INSUFFICIENT_DATA"
                spike_ratio = 0.0
            elif baseline == 0:
                trend = "RISING" if recent >= 3 else "STABLE"
                spike_ratio = float(recent) if recent > 0 else 1.0
            else:
                spike_ratio = round(recent / baseline, 2)
                trend = "RISING" if recent >= 3 and spike_ratio >= 1.5 else "STABLE"

            records.append(
                {
                    "country": b["country"],
                    "state": b["state"],
                    "district": b["district"],
                    "taluka": b["taluka"],
                    "village": b["village"],
                    "crop": b["crop"],
                    "growth_stage": b["growth_stage"],
                    "disease": b["disease"],
                    "distinct_farmers_suppressed_lt_k": farmer_count < min_farmers,
                    "suspected_cases": b["suspected_cases"],
                    "ai_predicted_cases": b["ai_predicted_cases"],
                    "expert_reviewed_cases": b["expert_reviewed_cases"],
                    "laboratory_confirmed_cases": b["laboratory_confirmed_cases"],
                    "confirmed_cases": confirmed_total,
                    "recent_7d_confirmed": recent,
                    "baseline_7d_confirmed": baseline,
                    "spike_ratio": spike_ratio,
                    "trend_direction": trend,
                    "outbreak_alert": confirmed_total >= 3,
                    "latest_report_at": b["latest_report_at"].isoformat() if b["latest_report_at"] else None,
                }
            )

        records.sort(key=lambda r: -(r["confirmed_cases"] * 10 + r["suspected_cases"] + r["ai_predicted_cases"]))

        return {
            "generated_at": now.isoformat(),
            "data_freshness": now.isoformat(),
            "window_days": days,
            "granularity": granularity,
            "min_farmers_threshold": min_farmers,
            "privacy_suppressed_buckets": suppressed_count,
            "verification_totals": tier_totals,
            "coverage_notice": NO_REPORTS_DISCLAIMER,
            "records": records,
        }

    def expire_stale_alerts(self, db: Session) -> int:
        now = datetime.now(timezone.utc)
        open_alerts = (
            db.query(SurveillanceAlert)
            .filter(SurveillanceAlert.status.in_([AlertStatus.PENDING_APPROVAL, AlertStatus.ACTIVE]))
            .all()
        )
        expired_count = 0
        for a in open_alerts:
            exp = _as_utc(a.expires_at)
            if exp and exp <= now:
                a.status = AlertStatus.EXPIRED
                expired_count += 1
        if expired_count:
            db.commit()
        return expired_count

    def evaluate_and_generate_alerts(
        self,
        db: Session,
        *,
        district: Optional[str] = None,
        min_confirmed: int = 3,
        ttl_hours: int = 72,
    ) -> Dict[str, Any]:
        """Generates duplicate-suppressed early-warning alerts ONLY from confirmed evidence."""
        expired_count = self.expire_stale_alerts(db)
        now = datetime.now(timezone.utc)

        summary = self.aggregate_surveillance(
            db,
            district=district,
            days=30,
            min_farmers=1,  # internal threshold check uses confirmed counts directly
            granularity="district",
        )

        created_alerts: List[SurveillanceAlert] = []
        suppressed_duplicates = 0

        for rec in summary["records"]:
            confirmed = rec["confirmed_cases"]
            if confirmed < min_confirmed:
                continue

            alert_type = AlertType.OUTBREAK_SPIKE if rec["trend_direction"] == "RISING" else AlertType.REPEATED_REPORTS
            alert_key = f"{rec['district'].lower()}:{rec['crop']}:{rec['disease'].lower()}:{alert_type.value}"

            existing = (
                db.query(SurveillanceAlert)
                .filter(
                    SurveillanceAlert.alert_key == alert_key,
                    SurveillanceAlert.status.in_([AlertStatus.PENDING_APPROVAL, AlertStatus.ACTIVE]),
                )
                .first()
            )
            if existing:
                suppressed_duplicates += 1
                continue

            severity = AlertSeverity.HIGH if confirmed >= 5 or rec["spike_ratio"] >= 2.0 else AlertSeverity.MODERATE
            alert = SurveillanceAlert(
                alert_key=alert_key,
                alert_type=alert_type,
                district=rec["district"],
                crop=rec["crop"],
                disease_name=rec["disease"],
                severity=severity,
                status=AlertStatus.PENDING_APPROVAL,
                confidence_score=round(min(0.95, 0.65 + 0.05 * confirmed), 2),
                uncertainty_note=(
                    "Based on expert-reviewed / laboratory-confirmed cases. "
                    "Field severity varies by microclimate and crop stage."
                ),
                supporting_evidence={
                    "confirmed_cases": confirmed,
                    "expert_reviewed_cases": rec["expert_reviewed_cases"],
                    "laboratory_confirmed_cases": rec["laboratory_confirmed_cases"],
                    "suspected_cases": rec["suspected_cases"],
                    "ai_predicted_cases": rec["ai_predicted_cases"],
                    "spike_ratio": rec["spike_ratio"],
                    "trend_direction": rec["trend_direction"],
                },
                recommended_precautions=[
                    f"Inspect {rec['crop']} plots for early {rec['disease']} symptoms.",
                    "Avoid unnecessary chemical sprays without verifying symptoms or consulting KVK.",
                    "Remove and safely destroy severely infected plant parts to limit spread.",
                ],
                confirmed_cases_count=confirmed,
                suspected_cases_count=rec["suspected_cases"] + rec["ai_predicted_cases"],
                requires_expert_approval=True,
                expires_at=now + timedelta(hours=ttl_hours),
            )
            db.add(alert)
            created_alerts.append(alert)

        if created_alerts:
            db.commit()
            for a in created_alerts:
                db.refresh(a)

        return {
            "evaluated_at": now.isoformat(),
            "expired_alerts": expired_count,
            "created_count": len(created_alerts),
            "suppressed_duplicates": suppressed_duplicates,
            "created_alert_ids": [a.id for a in created_alerts],
        }

    def approve_alert(self, db: Session, alert_id: int, user_id: int) -> Optional[SurveillanceAlert]:
        alert = db.query(SurveillanceAlert).filter(SurveillanceAlert.id == alert_id).first()
        if not alert:
            return None
        alert.status = AlertStatus.ACTIVE
        alert.approved_by_user_id = user_id
        alert.approved_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(alert)
        return alert

    def dismiss_false_alert(self, db: Session, alert_id: int, user_id: int, reason: str) -> Optional[SurveillanceAlert]:
        alert = db.query(SurveillanceAlert).filter(SurveillanceAlert.id == alert_id).first()
        if not alert:
            return None
        alert.status = AlertStatus.DISMISSED_FALSE_ALERT
        alert.approved_by_user_id = user_id
        alert.approved_at = datetime.now(timezone.utc)
        alert.false_alert_reason = reason
        db.commit()
        db.refresh(alert)
        return alert

    def get_alerts_summary(
        self,
        db: Session,
        *,
        district: Optional[str] = None,
        crop: Optional[str] = None,
        active_only: bool = False,
    ) -> Dict[str, Any]:
        self.expire_stale_alerts(db)
        q = db.query(SurveillanceAlert)
        if district:
            q = q.filter(SurveillanceAlert.district.ilike(district.strip()))
        if crop:
            q = q.filter(SurveillanceAlert.crop.ilike(crop.strip()))
        if active_only:
            q = q.filter(SurveillanceAlert.status == AlertStatus.ACTIVE)

        alerts = q.order_by(SurveillanceAlert.created_at.desc()).limit(100).all()
        total = len(alerts)
        false_alerts = sum(1 for a in alerts if a.status == AlertStatus.DISMISSED_FALSE_ALERT)
        false_alert_rate = round(false_alerts / total, 4) if total else 0.0

        return {
            "total": total,
            "false_alerts_count": false_alerts,
            "false_alert_rate": false_alert_rate,
            "alerts": [
                {
                    "id": a.id,
                    "alert_type": a.alert_type.value,
                    "district": a.district,
                    "taluka": a.taluka,
                    "crop": a.crop,
                    "disease_name": a.disease_name,
                    "severity": a.severity.value,
                    "status": a.status.value,
                    "confidence_score": a.confidence_score,
                    "uncertainty_note": a.uncertainty_note,
                    "supporting_evidence": a.supporting_evidence,
                    "recommended_precautions": a.recommended_precautions,
                    "confirmed_cases_count": a.confirmed_cases_count,
                    "suspected_cases_count": a.suspected_cases_count,
                    "requires_expert_approval": a.requires_expert_approval,
                    "false_alert_reason": a.false_alert_reason,
                    "expires_at": a.expires_at.isoformat() if a.expires_at else None,
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in alerts
            ],
        }


surveillance_service = SurveillanceService()
