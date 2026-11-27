"""
PikVaidya AI — Model Monitoring & Curated Dataset Export Service (Section 14)
=============================================================================
Computes prediction quality and expert agreement telemetry strictly from
`ExpertReview` + `Diagnosis` records, and exports curated training-ready
datasets containing ONLY `CONFIRMED` and `CORRECTED` expert reviews.

Data Governance Invariant:
- Unverified `FarmerFeedback` is STRICTLY SEGREGATED and NEVER mixed into
  approved training exports or expert ground-truth accuracy metrics.
"""

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.models.diagnosis import Diagnosis
from app.models.expert_review import ExpertReview, ReviewStatus
from app.models.farmer_feedback import FarmerFeedback


LOW_CONFIDENCE_THRESHOLD = 0.75


class LearningMonitoringService:
    """Aggregates expert-verified model monitoring metrics and curated dataset exports."""

    def get_monitoring_metrics(self, db: Session) -> Dict[str, Any]:
        """
        Computes model monitoring metrics from ExpertReview joined with Diagnosis:
        total_reviews, confirmed_count, corrected_count, agreement_rate,
        confusion_pairs, low_confidence_rate, and crop_breakdown.
        """
        rows: List[Tuple[ExpertReview, Optional[Diagnosis]]] = (
            db.query(ExpertReview, Diagnosis)
            .outerjoin(Diagnosis, ExpertReview.diagnosis_id == Diagnosis.id)
            .all()
        )

        total_reviews = len(rows)
        confirmed_count = 0
        corrected_count = 0
        pending_count = 0
        rejected_count = 0

        conf_scored_total = 0
        low_conf_count = 0

        confusion_counter: Dict[Tuple[str, str, str], int] = defaultdict(int)
        crop_stats: Dict[str, Dict[str, Any]] = defaultdict(
            lambda: {"total": 0, "confirmed": 0, "corrected": 0, "pending": 0, "agreement_rate": 0.0}
        )

        for review, diagnosis in rows:
            crop_key = (
                (diagnosis.crop_name if diagnosis and diagnosis.crop_name else "unknown")
                .strip()
                .lower()
            )
            crop_stats[crop_key]["total"] += 1

            if review.original_confidence is not None:
                conf_scored_total += 1
                if float(review.original_confidence) < LOW_CONFIDENCE_THRESHOLD:
                    low_conf_count += 1

            if review.status == ReviewStatus.CONFIRMED:
                confirmed_count += 1
                crop_stats[crop_key]["confirmed"] += 1
            elif review.status == ReviewStatus.CORRECTED:
                corrected_count += 1
                crop_stats[crop_key]["corrected"] += 1
                predicted_lbl = review.original_disease_en or "Unknown"
                expert_lbl = review.corrected_disease_en or "Unspecified_Correction"
                confusion_counter[(crop_key, predicted_lbl, expert_lbl)] += 1
            elif review.status in (ReviewStatus.PENDING, ReviewStatus.UNDER_REVIEW):
                pending_count += 1
                crop_stats[crop_key]["pending"] += 1
            elif review.status == ReviewStatus.REJECTED:
                rejected_count += 1

        evaluated_count = confirmed_count + corrected_count
        agreement_rate = (
            round(confirmed_count / evaluated_count, 4) if evaluated_count > 0 else 0.0
        )
        low_confidence_rate = (
            round(low_conf_count / conf_scored_total, 4) if conf_scored_total > 0 else 0.0
        )

        confusion_pairs = [
            {
                "crop_name": crop_name,
                "predicted_label": predicted_lbl,
                "expert_label": expert_lbl,
                "count": count,
            }
            for (crop_name, predicted_lbl, expert_lbl), count in sorted(
                confusion_counter.items(),
                key=lambda item: (-item[1], item[0][0], item[0][1]),
            )
        ]

        crop_breakdown: Dict[str, Dict[str, Any]] = {}
        for crop_key, stats in sorted(crop_stats.items()):
            crop_eval = stats["confirmed"] + stats["corrected"]
            stats["agreement_rate"] = (
                round(stats["confirmed"] / crop_eval, 4) if crop_eval > 0 else 0.0
            )
            crop_breakdown[crop_key] = stats

        # Read-only count of segregated unverified farmer feedback (never mixed into training metrics)
        farmer_feedback_count = db.query(FarmerFeedback).count()

        return {
            "total_reviews": total_reviews,
            "evaluated_reviews": evaluated_count,
            "pending_reviews": pending_count,
            "rejected_reviews": rejected_count,
            "confirmed_count": confirmed_count,
            "corrected_count": corrected_count,
            "agreement_rate": agreement_rate,
            "confusion_pairs": confusion_pairs,
            "low_confidence_threshold": LOW_CONFIDENCE_THRESHOLD,
            "low_confidence_rate": low_confidence_rate,
            "crop_breakdown": crop_breakdown,
            "farmer_feedback_segregation": {
                "unverified_feedback_count": farmer_feedback_count,
                "training_eligible": False,
                "notice": (
                    "Farmer feedback is stored strictly in segregated farmer_feedback table and "
                    "excluded from model accuracy metrics and curated training exports."
                ),
            },
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    def export_approved_dataset(
        self,
        db: Session,
        crop_name: Optional[str] = None,
        limit: int = 500,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """
        Exports curated, expert-verified records (`CONFIRMED` or `CORRECTED` only).
        Strictly excludes `PENDING`, `UNDER_REVIEW`, `REJECTED`, and all unverified `FarmerFeedback`.
        """
        query = (
            db.query(ExpertReview, Diagnosis)
            .join(Diagnosis, ExpertReview.diagnosis_id == Diagnosis.id)
            .filter(
                ExpertReview.status.in_([ReviewStatus.CONFIRMED, ReviewStatus.CORRECTED])
            )
        )
        if crop_name:
            query = query.filter(Diagnosis.crop_name.ilike(crop_name.strip()))

        all_matching = query.order_by(ExpertReview.id.asc()).all()
        total_approved = len(all_matching)
        confirmed_total = sum(1 for rev, _ in all_matching if rev.status == ReviewStatus.CONFIRMED)
        corrected_total = sum(1 for rev, _ in all_matching if rev.status == ReviewStatus.CORRECTED)

        paginated = all_matching[offset : offset + limit]

        records: List[Dict[str, Any]] = []
        for review, diagnosis in paginated:
            is_confirmed = review.status == ReviewStatus.CONFIRMED
            approved_label = (
                review.original_disease_en
                if is_confirmed
                else (review.corrected_disease_en or review.original_disease_en)
            )
            approved_label_mr = (
                diagnosis.disease_name_mr
                if is_confirmed
                else (review.corrected_disease_mr or diagnosis.disease_name_mr)
            )
            records.append(
                {
                    "review_id": review.id,
                    "diagnosis_id": diagnosis.id,
                    "crop_name": (diagnosis.crop_name or "").strip().lower(),
                    "image_path": diagnosis.image_path,
                    "image_hash": diagnosis.image_hash,
                    "predicted_label": review.original_disease_en,
                    "predicted_confidence": review.original_confidence,
                    "approved_label": approved_label,
                    "approved_label_mr": approved_label_mr,
                    "pathogen_type": review.pathogen_type or diagnosis.pathogen_type,
                    "review_status": review.status.value,
                    "expert_id": review.expert_id,
                    "reviewed_at": review.reviewed_at.isoformat() if review.reviewed_at else None,
                    "provenance": "expert_verified",
                }
            )

        return {
            "dataset_version": "pikvaidya-expert-curated-v1",
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "excludes_unverified_farmer_feedback": True,
            "allowed_statuses": [ReviewStatus.CONFIRMED.value, ReviewStatus.CORRECTED.value],
            "total_approved_records": total_approved,
            "confirmed_count": confirmed_total,
            "corrected_count": corrected_total,
            "returned_count": len(records),
            "records": records,
        }


learning_service = LearningMonitoringService()
