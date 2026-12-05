"""
PikVaidya AI — Proactive Farm Intelligence & Advisory Service
============================================================
Evaluates a farmer's saved farms, active crop cycles, recent diagnoses, and
location-consented weather forecasts to generate personalized, preference-gated
reminders and weather-risk advisories in English, Marathi, or Hindi.
"""

from datetime import date, datetime, timedelta, timezone
import logging
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.conversation import FarmerMemory
from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis, DiagnosisSeverity
from app.models.farm import Farm
from app.models.notification import Notification, NotificationPreference, NotificationSeverity, NotificationType
from app.models.user import User
from app.services.weather.locations import resolve_location
from app.services.weather_service import weather_service

logger = logging.getLogger(__name__)


def get_or_create_preferences(db: Session, user_id: int) -> NotificationPreference:
    prefs = db.query(NotificationPreference).filter(NotificationPreference.user_id == user_id).first()
    if prefs is None:
        prefs = NotificationPreference(
            user_id=user_id,
            weather_alerts_enabled=True,
            crop_reminders_enabled=True,
            follow_up_reminders_enabled=True,
            advisory_updates_enabled=True,
        )
        db.add(prefs)
        db.commit()
        db.refresh(prefs)
    return prefs


def _already_notified_today(db: Session, user_id: int, title: str) -> bool:
    since = datetime.now(timezone.utc) - timedelta(hours=20)
    return (
        db.query(Notification.id)
        .filter(
            Notification.user_id == user_id,
            Notification.title == title,
            Notification.created_at >= since,
        )
        .first()
        is not None
    )


async def generate_proactive_advisories(
    db: Session,
    user: User,
) -> List[Notification]:
    """Generates preference-gated weather, crop-stage, and follow-up reminders for one farmer."""
    prefs = get_or_create_preferences(db, user.id)
    lang = user.preferred_language if user.preferred_language in ("en", "mr", "hi") else "en"
    created: List[Notification] = []

    farms = db.query(Farm).filter(Farm.user_id == user.id).all()
    memory = db.query(FarmerMemory).filter(FarmerMemory.user_id == user.id).first()
    location_consented = bool(memory.location_consent) if memory is not None else True

    # 1. Crop Reminders (active crop cycles across all farmer's farms)
    if prefs.crop_reminders_enabled and farms:
        today = date.today()
        farm_ids = [f.id for f in farms]
        active_cycles = (
            db.query(CropCycle)
            .filter(CropCycle.farm_id.in_(farm_ids), CropCycle.status == "active")
            .all()
        )
        farm_map = {f.id: f for f in farms}
        for cycle in active_cycles:
            farm_name = farm_map[cycle.farm_id].name if cycle.farm_id in farm_map else "Farm"
            if cycle.expected_harvest_date and 0 <= (cycle.expected_harvest_date - today).days <= 14:
                days_left = (cycle.expected_harvest_date - today).days
                title = {
                    "en": f"Harvest Window Soon: {cycle.crop.title()} ({farm_name})",
                    "mr": f"काढणीची वेळ जवळ आली: {cycle.crop} ({farm_name})",
                    "hi": f"कटाई का समय निकट: {cycle.crop} ({farm_name})",
                }[lang]
                msg = {
                    "en": f"Your {cycle.crop} on {farm_name} is expected to be ready in {days_left} day(s). Stop chemical sprays according to PHI wait periods and plan harvesting.",
                    "mr": f"{farm_name} वरील तुमच्या {cycle.crop} पिकाची काढणी सुमारे {days_left} दिवसांत अपेक्षित आहे. औषध फवारणीचा कालावधी (PHI) तपासून काढणीचे नियोजन करा.",
                    "hi": f"{farm_name} पर आपकी {cycle.crop} फसल लगभग {days_left} दिन में कटाई के लिए तैयार हो सकती है। दवा प्रतीक्षा अवधि (PHI) जांचकर कटाई की योजना बनाएं।",
                }[lang]
            else:
                stage_txt = cycle.growth_stage or ("active stage" if lang == "en" else ("वाढीची अवस्था" if lang == "mr" else "बढ़वार अवस्था"))
                title = {
                    "en": f"Crop Check Reminder: {cycle.crop.title()} ({farm_name})",
                    "mr": f"पीक पाहणी आठवण: {cycle.crop} ({farm_name})",
                    "hi": f"फसल जांच अनुस्मारक: {cycle.crop} ({farm_name})",
                }[lang]
                msg = {
                    "en": f"Inspect your {cycle.crop} ({stage_txt}) on {farm_name} for new leaf spots, pests, and soil moisture.",
                    "mr": f"{farm_name} वरील {cycle.crop} ({stage_txt}) पिकाची पाने, कीड आणि ओलाव्यासाठी पाहणी करा.",
                    "hi": f"{farm_name} पर अपनी {cycle.crop} ({stage_txt}) फसल की पत्तियों, कीट और नमी की जांच करें।",
                }[lang]

            if not _already_notified_today(db, user.id, title):
                n = Notification(
                    user_id=user.id,
                    title=title,
                    message=msg,
                    notification_type=NotificationType.CROP_RISK,
                    severity=NotificationSeverity.INFO,
                )
                db.add(n)
                created.append(n)

    # 2. Follow-Up Inspection Reminders for prior non-healthy diagnoses
    if prefs.follow_up_reminders_enabled:
        recent_diags = (
            db.query(Diagnosis)
            .filter(
                Diagnosis.user_id == user.id,
                Diagnosis.health_trend == "not_evaluated",
                Diagnosis.severity != DiagnosisSeverity.HEALTHY,
            )
            .order_by(Diagnosis.created_at.desc())
            .limit(3)
            .all()
        )
        for diag in recent_diags:
            d_label = diag.disease_name_mr if lang == "mr" and diag.disease_name_mr else (diag.disease_name_en or diag.crop_name)
            title = {
                "en": f"Follow-up Check Needed: {diag.crop_name.title()}",
                "mr": f"पुढील तपासणी आठवण: {diag.crop_name}",
                "hi": f"दोबारा जांच की जरूरत: {diag.crop_name}",
            }[lang]
            msg = {
                "en": f"Please inspect your {diag.crop_name} ({d_label}) and record whether the condition is improving, unchanged, or worsening.",
                "mr": f"कृपया तुमच्या {diag.crop_name} ({d_label}) पिकाची पुन्हा पाहणी करा आणि स्थिती सुधारते आहे का ते नोंदवा.",
                "hi": f"कृपया अपनी {diag.crop_name} ({d_label}) फसल की फिर से जांच करें और दर्ज करें कि स्थिति सुधर रही है या नहीं।",
            }[lang]
            if not _already_notified_today(db, user.id, title):
                n = Notification(
                    user_id=user.id,
                    title=title,
                    message=msg,
                    notification_type=NotificationType.DIAGNOSIS_UPDATE,
                    severity=NotificationSeverity.INFO,
                    related_diagnosis_id=diag.id,
                )
                db.add(n)
                created.append(n)

    # 3. Weather-Based Advisory (Strictly consent-gated & distinguished from confirmed disease)
    if prefs.weather_alerts_enabled and location_consented:
        lat, lon, loc_label = None, None, None
        for f in farms:
            if f.latitude is not None and f.longitude is not None:
                lat, lon, loc_label = f.latitude, f.longitude, f.name
                break
        if lat is None and memory and memory.district:
            loc = resolve_location(memory.district)
            if loc:
                lat, lon, loc_label = loc["latitude"], loc["longitude"], loc["name"]

        if lat is not None and lon is not None:
            try:
                w = await weather_service.get_current_weather(latitude=lat, longitude=lon)
                if w is not None:
                    rain_risk = getattr(w, "precipitation_probability_6h", 0) or 0
                    temp_c = getattr(w, "temperature_c", 28) or 28
                    rh = getattr(w, "relative_humidity_pct", 60) or 60
                    if rain_risk >= 60 or rh >= 82 or temp_c >= 39:
                        title = {
                            "en": f"Weather Risk Advisory: {loc_label or 'Your Farm'}",
                            "mr": f"हवामान धोका सूचना: {loc_label or 'तुमचे शेत'}",
                            "hi": f"मौसम जोखिम सलाह: {loc_label or 'आपका खेत'}",
                        }[lang]
                        msg = {
                            "en": (
                                f"Weather risk only (not a confirmed disease): Temp {temp_c}°C, Humidity {rh}%, Rain chance {rain_risk}%. "
                                "Avoid spraying before rain or in extreme heat, and check drainage and leaves after wet weather."
                            ),
                            "mr": (
                                f"हा केवळ हवामानाचा धोका आहे (पिकाचा रोग नाही): तापमान {temp_c}°C, आर्द्रता {rh}%, पावसाची शक्यता {rain_risk}%. "
                                "पावसापूर्वी किंवा कडक उन्हात फवारणी टाळा आणि निचरा तपासा."
                            ),
                            "hi": (
                                f"यह केवल मौसम का जोखिम है (पुष्ट रोग नहीं): तापमान {temp_c}°C, नमी {rh}%, बारिश की संभावना {rain_risk}%। "
                                "बारिश से पहले या तेज गर्मी में छिड़काव टालें और जल निकासी जांचें।"
                            ),
                        }[lang]
                        if not _already_notified_today(db, user.id, title):
                            n = Notification(
                                user_id=user.id,
                                title=title,
                                message=msg,
                                notification_type=NotificationType.WEATHER_ALERT,
                                severity=NotificationSeverity.WARNING,
                            )
                            db.add(n)
                            created.append(n)
            except Exception as exc:
                logger.warning("Proactive weather advisory skipped: %s", exc)

    if created:
        db.commit()
        for item in created:
            db.refresh(item)
    return created
