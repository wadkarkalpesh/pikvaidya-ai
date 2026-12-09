"""
PikVaidya AI — Farm Cost & Profitability Intelligence Service (Section 11)
==========================================================================
Computes crop production cost breakdowns across all 12 standardized expense
categories, exact gross revenue / net profit / break-even metrics, strict
provenance tagging (farmer_entered / market_reference / model_estimated),
yield sensitivity tiers, and alternative agronomic scenario comparisons.
"""

from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.models.farm_economics import ALL_EXPENSE_CATEGORIES, ExpenseCategory, FarmExpense
from app.schemas.yield_economics import (
    ProfitabilityRequest,
    ProfitabilityResponse,
    ProvenanceTag,
    ProvenanceValue,
    ScenarioComparison,
    YieldEstimateRequest,
    YieldScenarioResult,
)
from app.services.yield_service import yield_service


# Maharashtra reference per-acre cost structure across all 12 categories (INR/acre)
REFERENCE_COST_PER_ACRE: Dict[str, Dict[str, float]] = {
    "sugarcane": {
        "land_preparation": 6500.0,
        "seeds_planting_materials": 9500.0,
        "fertilizers": 12000.0,
        "crop_protection": 4500.0,
        "irrigation": 4000.0,
        "electricity_fuel": 3500.0,
        "labour": 14000.0,
        "machinery": 3500.0,
        "harvesting": 6000.0,
        "transportation": 2500.0,
        "storage": 500.0,
        "other_costs": 1500.0,
    },
    "tomato": {
        "land_preparation": 4500.0,
        "seeds_planting_materials": 7500.0,
        "fertilizers": 9500.0,
        "crop_protection": 8000.0,
        "irrigation": 3000.0,
        "electricity_fuel": 2500.0,
        "labour": 11500.0,
        "machinery": 2000.0,
        "harvesting": 4000.0,
        "transportation": 2000.0,
        "storage": 500.0,
        "other_costs": 1000.0,
    },
    "onion": {
        "land_preparation": 4000.0,
        "seeds_planting_materials": 5500.0,
        "fertilizers": 7000.0,
        "crop_protection": 5000.0,
        "irrigation": 2500.0,
        "electricity_fuel": 2000.0,
        "labour": 9500.0,
        "machinery": 1500.0,
        "harvesting": 3000.0,
        "transportation": 1500.0,
        "storage": 1000.0,
        "other_costs": 1000.0,
    },
    "soybean": {
        "land_preparation": 2500.0,
        "seeds_planting_materials": 3200.0,
        "fertilizers": 2800.0,
        "crop_protection": 2200.0,
        "irrigation": 800.0,
        "electricity_fuel": 600.0,
        "labour": 4500.0,
        "machinery": 1800.0,
        "harvesting": 2500.0,
        "transportation": 900.0,
        "storage": 400.0,
        "other_costs": 600.0,
    },
}

# Maharashtra APMC / mill-gate reference farmgate selling prices (INR / tonne)
REFERENCE_MARKET_PRICES: Dict[str, Dict[str, Any]] = {
    "sugarcane": {
        "price_per_tonne": 3150.0,
        "low": 2900.0,
        "high": 3400.0,
        "note": "Maharashtra FRP / sugar mill gate reference (~INR 3,150/tonne).",
    },
    "tomato": {
        "price_per_tonne": 14000.0,
        "low": 8000.0,
        "high": 22000.0,
        "note": "Maharashtra APMC seasonal farmgate benchmark (~INR 14/kg = INR 14,000/tonne).",
    },
    "onion": {
        "price_per_tonne": 16000.0,
        "low": 10000.0,
        "high": 25000.0,
        "note": "Lasalgaon / Pune APMC seasonal benchmark (~INR 16/kg = INR 16,000/tonne).",
    },
    "soybean": {
        "price_per_tonne": 48920.0,
        "low": 42000.0,
        "high": 54000.0,
        "note": "Reference MSP / APMC benchmark (~INR 4,892/quintal = INR 48,920/tonne).",
    },
}

PROFITABILITY_DISCLAIMER: Dict[str, str] = {
    "en": (
        "Profitability & Financial Disclaimer: Revenue, net profit, break-even price, and scenario comparisons "
        "are planning estimates derived from your entered expenses, agronomic yield ranges, and APMC/FRP "
        "market references. Market prices and harvest yields fluctuate significantly; financial returns are NEVER guaranteed."
    ),
    "mr": (
        "नफा आणि आर्थिक अंदाज अस्वीकरण: दिलेले उत्पन्न, निव्वळ नफा, ब्रेक-ईव्हन दर आणि पर्यायी तुलना ही केवळ "
        "तुमचा खर्च, अंदाजित उत्पादन श्रेणी आणि बाजारभावाच्या संदर्भावर आधारित नियोजन आकडेवारी आहे. "
        "बाजारभाव व उत्पादन बदलू शकतात; कोणत्याही नफ्याची हमी दिली जात नाही."
    ),
    "hi": (
        "लाभ एवं वित्तीय अनुमान अस्वीकरण: राजस्व, शुद्ध लाभ, ब्रेक-ईवन मूल्य और परिदृश्य तुलना आपके द्वारा दर्ज खर्च, "
        "अनुमानित उपज सीमा और मंडी संदर्भ कीमतों पर आधारित नियोजन आकलन हैं। "
        "मंडी भाव और उपज में उतार-चढ़ाव होता रहता है; किसी भी लाभ की गारंटी नहीं दी जाती है।"
    ),
}


class FarmEconomicsService:
    """Computes farm cost accounting, break-even thresholds, and scenario comparisons."""

    @staticmethod
    def _aggregate_provenance(tags: List[ProvenanceTag]) -> ProvenanceTag:
        unique = set(tags)
        if not unique:
            return "farmer_entered"
        if unique == {"farmer_entered"}:
            return "farmer_entered"
        if unique == {"market_reference"}:
            return "market_reference"
        return "model_estimated"

    def _collect_expenses(
        self,
        request: ProfitabilityRequest,
        crop: str,
        user_id: Optional[int],
        db: Optional[Session],
    ) -> Tuple[Dict[str, Dict[str, Any]], float, ProvenanceTag, List[str]]:
        """Collects saved DB expenses + inline expenses across all 12 categories."""
        category_totals: Dict[str, float] = {cat: 0.0 for cat in ALL_EXPENSE_CATEGORIES}
        category_sources: Dict[str, List[ProvenanceTag]] = {cat: [] for cat in ALL_EXPENSE_CATEGORIES}
        all_sources: List[ProvenanceTag] = []
        notes: List[str] = []

        saved_count = 0
        if db is not None and user_id is not None and request.include_saved_expenses:
            query = db.query(FarmExpense).filter(FarmExpense.user_id == user_id)
            if request.crop_cycle_id is not None:
                query = query.filter(FarmExpense.crop_cycle_id == request.crop_cycle_id)
            else:
                query = query.filter(FarmExpense.crop_name.ilike(crop))
            if request.farm_id is not None:
                query = query.filter(FarmExpense.farm_id == request.farm_id)

            for row in query.all():
                cat_val = row.category.value if isinstance(row.category, ExpenseCategory) else str(row.category)
                if cat_val not in category_totals:
                    cat_val = ExpenseCategory.OTHER_COSTS.value
                category_totals[cat_val] += float(row.amount_inr)
                src: ProvenanceTag = (
                    row.source_type
                    if row.source_type in ("farmer_entered", "market_reference", "model_estimated")
                    else "farmer_entered"
                )
                category_sources[cat_val].append(src)
                all_sources.append(src)
                saved_count += 1

        if saved_count > 0:
            notes.append(f"Loaded {saved_count} saved farmer expense record(s) from database.")

        for item in request.inline_expenses:
            cat_val = item.category.value if isinstance(item.category, ExpenseCategory) else str(item.category)
            category_totals[cat_val] += float(item.amount_inr)
            category_sources[cat_val].append(item.source_type)
            all_sources.append(item.source_type)

        if request.inline_expenses:
            notes.append(f"Included {len(request.inline_expenses)} ad-hoc inline expense item(s).")

        total_cost = round(sum(category_totals.values()), 2)

        # Fallback to model-estimated Maharashtra baseline if no expenses were provided
        if total_cost == 0.0 and saved_count == 0 and not request.inline_expenses and request.use_reference_cost_if_empty:
            ref_table = REFERENCE_COST_PER_ACRE[crop]
            for cat_val in ALL_EXPENSE_CATEGORIES:
                amt = round(ref_table[cat_val] * request.area_acres, 2)
                category_totals[cat_val] = amt
                category_sources[cat_val] = ["model_estimated"]
                all_sources.append("model_estimated")
            total_cost = round(sum(category_totals.values()), 2)
            notes.append(
                f"No farmer expenses entered; applied Maharashtra model-estimated baseline cost for {request.area_acres:.2f} acre(s)."
            )

        agg_provenance = self._aggregate_provenance(all_sources)

        breakdown: Dict[str, Dict[str, Any]] = {}
        for cat_val in ALL_EXPENSE_CATEGORIES:
            amt = round(category_totals[cat_val], 2)
            share = round((amt / total_cost) * 100.0, 2) if total_cost > 0 else 0.0
            cat_src = self._aggregate_provenance(category_sources[cat_val]) if category_sources[cat_val] else agg_provenance
            breakdown[cat_val] = {
                "amount_inr": amt,
                "share_pct": share,
                "source_type": cat_src,
            }

        return breakdown, total_cost, agg_provenance, notes

    def analyze_profitability(
        self,
        request: ProfitabilityRequest,
        user_id: Optional[int] = None,
        db: Optional[Session] = None,
    ) -> ProfitabilityResponse:
        crop = yield_service.normalize_crop(request.crop_name)
        area = float(request.area_acres)

        # 1. Collect expenses & compute total_production_cost = sum(expenses)
        breakdown, total_production_cost, cost_provenance, cost_notes = self._collect_expenses(
            request, crop, user_id, db
        )

        # 2. Determine yield & sale quantity
        yield_est = yield_service.estimate_yield(
            YieldEstimateRequest(
                crop_name=crop,
                area_acres=area,
                variety=request.variety,
                soil_type=request.soil_type,
                irrigation_method=request.irrigation_method,
                disease_present=request.disease_present,
                disease_severity=request.disease_severity,
                weather_stress=request.weather_stress,
                preferred_language=request.preferred_language,
            )
        )

        if request.sale_quantity_tonnes is not None:
            sale_qty = round(float(request.sale_quantity_tonnes), 2)
            qty_provenance: ProvenanceTag = "farmer_entered"
            qty_min = round(sale_qty * 0.85, 2)
            qty_max = round(sale_qty * 1.15, 2)
            qty_note = "Farmer-entered total sale quantity."
        elif request.expected_yield_tonnes_per_acre is not None:
            y_acre = float(request.expected_yield_tonnes_per_acre)
            sale_qty = round(y_acre * area, 2)
            qty_provenance = "farmer_entered"
            qty_min = round(sale_qty * 0.85, 2)
            qty_max = round(sale_qty * 1.15, 2)
            qty_note = f"Computed from farmer-entered yield ({y_acre:.2f} tonnes/acre * {area:.2f} acres)."
        else:
            sale_qty = yield_est.total_expected_yield_expected
            qty_min = yield_est.total_expected_yield_min
            qty_max = yield_est.total_expected_yield_max
            qty_provenance = "model_estimated"
            qty_note = "Estimated from Maharashtra crop yield model across soil, irrigation, disease, and weather inputs."

        # 3. Determine selling price & provenance
        ref_price_info = REFERENCE_MARKET_PRICES[crop]
        if request.selling_price_per_tonne_inr is not None:
            selling_price = round(float(request.selling_price_per_tonne_inr), 2)
            price_provenance: ProvenanceTag = "farmer_entered"
            price_note = "Farmer-entered expected selling price."
        else:
            selling_price = float(ref_price_info["price_per_tonne"])
            price_provenance = "market_reference"
            price_note = ref_price_info["note"]

        # 4. Exact financial formulas
        gross_revenue = round(sale_qty * selling_price, 2)
        net_profit = round(gross_revenue - total_production_cost, 2)
        cost_per_acre = round(total_production_cost / area, 2)
        cost_per_unit = round(total_production_cost / sale_qty, 2) if sale_qty > 0 else 0.0
        break_even_selling_price = round(total_production_cost / sale_qty, 2) if sale_qty > 0 else 0.0

        rev_provenance = self._aggregate_provenance([qty_provenance, price_provenance])
        profit_provenance = self._aggregate_provenance([cost_provenance, rev_provenance])
        unit_cost_provenance = self._aggregate_provenance([cost_provenance, qty_provenance])

        # Revenue & profit ranges across yield bounds
        rev_min = round(qty_min * selling_price, 2)
        rev_max = round(qty_max * selling_price, 2)
        profit_min = round(rev_min - total_production_cost, 2)
        profit_max = round(rev_max - total_production_cost, 2)

        if net_profit > 0:
            profit_status = "PROFIT"
        elif net_profit < 0:
            profit_status = "LOSS"
        else:
            profit_status = "BREAK_EVEN"

        # 5. Yield sensitivity scenarios (conservative / baseline / optimistic)
        yield_scenarios = [
            YieldScenarioResult(
                tier="conservative",
                yield_tonnes_per_acre=round(qty_min / area, 2),
                sale_quantity_tonnes=qty_min,
                gross_revenue_inr=rev_min,
                net_profit_inr=profit_min,
                source_type=qty_provenance,
            ),
            YieldScenarioResult(
                tier="baseline",
                yield_tonnes_per_acre=round(sale_qty / area, 2),
                sale_quantity_tonnes=sale_qty,
                gross_revenue_inr=gross_revenue,
                net_profit_inr=net_profit,
                source_type=qty_provenance,
            ),
            YieldScenarioResult(
                tier="optimistic",
                yield_tonnes_per_acre=round(qty_max / area, 2),
                sale_quantity_tonnes=qty_max,
                gross_revenue_inr=rev_max,
                net_profit_inr=profit_max,
                source_type=qty_provenance,
            ),
        ]

        # 6. Alternative Scenario Comparisons
        scenario_comparisons = self._build_scenario_comparisons(
            crop=crop,
            area=area,
            current_cost=total_production_cost,
            breakdown=breakdown,
            current_qty=sale_qty,
            selling_price=selling_price,
            cost_provenance=cost_provenance,
            qty_provenance=qty_provenance,
            price_provenance=price_provenance,
            irrigation_method=request.irrigation_method or "drip",
        )

        assumptions = list(cost_notes)
        assumptions.extend([
            f"Sale quantity ({sale_qty:.2f} tonnes): {qty_note}",
            f"Selling price (INR {selling_price:,.2f}/tonne): {price_note}",
            "Exact formulas applied: gross_revenue = sale_quantity * selling_price; net_profit = gross_revenue - total_production_cost; break_even_selling_price = total_production_cost / sale_quantity.",
            "Alternative scenarios adjust input categories and expected yield via standard Maharashtra agronomic elasticities (model_estimated).",
        ])

        return ProfitabilityResponse(
            crop_name=crop,
            area_acres=area,
            preferred_language=request.preferred_language,
            total_production_cost=ProvenanceValue(
                value=total_production_cost,
                unit="INR",
                source_type=cost_provenance,
                note="Sum of production expenses across all 12 standardized categories.",
            ),
            cost_breakdown_by_category=breakdown,
            sale_quantity=ProvenanceValue(
                value=sale_qty,
                unit="tonnes",
                source_type=qty_provenance,
                note=qty_note,
            ),
            selling_price=ProvenanceValue(
                value=selling_price,
                unit="INR/tonne",
                source_type=price_provenance,
                note=price_note,
            ),
            gross_revenue=ProvenanceValue(
                value=gross_revenue,
                unit="INR",
                source_type=rev_provenance,
                note="gross_revenue = sale_quantity * selling_price",
            ),
            net_profit=ProvenanceValue(
                value=net_profit,
                unit="INR",
                source_type=profit_provenance,
                note="net_profit = gross_revenue - total_production_cost",
            ),
            cost_per_acre=ProvenanceValue(
                value=cost_per_acre,
                unit="INR/acre",
                source_type=cost_provenance,
                note="total_production_cost / area_acres",
            ),
            cost_per_unit=ProvenanceValue(
                value=cost_per_unit,
                unit="INR/tonne",
                source_type=unit_cost_provenance,
                note="total_production_cost / sale_quantity",
            ),
            break_even_selling_price=ProvenanceValue(
                value=break_even_selling_price,
                unit="INR/tonne",
                source_type=unit_cost_provenance,
                note="Minimum selling price per tonne needed to cover total_production_cost.",
            ),
            expected_revenue_range={
                "min_inr": rev_min,
                "expected_inr": gross_revenue,
                "max_inr": rev_max,
                "source_type": rev_provenance,
            },
            estimated_profit_or_loss={
                "min_inr": profit_min,
                "expected_inr": net_profit,
                "max_inr": profit_max,
                "status": profit_status,
                "source_type": profit_provenance,
            },
            yield_scenarios=yield_scenarios,
            scenario_comparisons=scenario_comparisons,
            assumptions=assumptions,
            non_guarantee_disclaimer=PROFITABILITY_DISCLAIMER,
        )

    def _build_scenario_comparisons(
        self,
        crop: str,
        area: float,
        current_cost: float,
        breakdown: Dict[str, Dict[str, Any]],
        current_qty: float,
        selling_price: float,
        cost_provenance: ProvenanceTag,
        qty_provenance: ProvenanceTag,
        price_provenance: ProvenanceTag,
        irrigation_method: str,
    ) -> List[ScenarioComparison]:
        def _make_scenario(
            name: str,
            label: Dict[str, str],
            cost: float,
            qty: float,
            c_prov: ProvenanceTag,
            y_prov: ProvenanceTag,
            assumptions: List[str],
        ) -> ScenarioComparison:
            cost_r = round(max(0.0, cost), 2)
            qty_r = round(max(0.0, qty), 2)
            rev = round(qty_r * selling_price, 2)
            profit = round(rev - cost_r, 2)
            be = round(cost_r / qty_r, 2) if qty_r > 0 else 0.0
            roi = round((profit / cost_r) * 100.0, 2) if cost_r > 0 else 0.0
            return ScenarioComparison(
                scenario_name=name,
                label=label,
                total_cost_inr=cost_r,
                expected_yield_tonnes=qty_r,
                selling_price_per_tonne_inr=selling_price,
                gross_revenue_inr=rev,
                net_profit_inr=profit,
                break_even_selling_price_inr=be,
                roi_percent=roi,
                cost_provenance=c_prov,
                yield_provenance=y_prov,
                price_provenance=price_provenance,
                assumptions=assumptions,
            )

        # 1. Current Plan
        current = _make_scenario(
            name="current_plan",
            label={
                "en": "Current Plan",
                "mr": "सध्याचे नियोजन",
                "hi": "वर्तमान योजना",
            },
            cost=current_cost,
            qty=current_qty,
            c_prov=cost_provenance,
            y_prov=qty_provenance,
            assumptions=["Baseline plan using current entered/estimated costs and yield."],
        )

        # 2. Lower-Cost Alternative (shared machinery, preventative scouting, labour efficiency)
        machinery_cost = breakdown["machinery"]["amount_inr"]
        labour_cost = breakdown["labour"]["amount_inr"]
        protection_cost = breakdown["crop_protection"]["amount_inr"]
        other_cost = breakdown["other_costs"]["amount_inr"]
        cost_savings_low = (
            0.20 * machinery_cost
            + 0.12 * labour_cost
            + 0.10 * protection_cost
            + 0.25 * other_cost
        )
        # Fallback modest 8% reduction if farmer only entered a single lumped category
        if cost_savings_low < current_cost * 0.05 and current_cost > 0:
            cost_savings_low = current_cost * 0.08
        low_cost_total = current_cost - cost_savings_low
        low_cost_qty = current_qty * 0.98
        lower_cost = _make_scenario(
            name="lower_cost_alternative",
            label={
                "en": "Lower-Cost Alternative",
                "mr": "कमी खर्चाचा पर्याय",
                "hi": "कम लागत वाला विकल्प",
            },
            cost=low_cost_total,
            qty=low_cost_qty,
            c_prov="model_estimated",
            y_prov="model_estimated",
            assumptions=[
                "Reduces machinery (CHCs/shared implements), labour scheduling waste, and reactive spray costs.",
                "Applies a conservative -2% yield buffer for lean input execution.",
            ],
        )

        # 3. Optimized Fertilizer Strategy (soil-test split dosing & fertigation efficiency)
        fert_cost = breakdown["fertilizers"]["amount_inr"]
        if fert_cost > 0:
            fert_delta = -0.15 * fert_cost
        else:
            fert_delta = -0.03 * current_cost
        opt_fert_cost = current_cost + fert_delta
        opt_fert_qty = current_qty * 1.05
        optimized_fert = _make_scenario(
            name="optimized_fertilizer_strategy",
            label={
                "en": "Optimized Fertilizer Strategy",
                "mr": "संतुलित खत व्यवस्थापन पर्याय",
                "hi": "संतुलित उर्वरक रणनीति",
            },
            cost=opt_fert_cost,
            qty=opt_fert_qty,
            c_prov="model_estimated",
            y_prov="model_estimated",
            assumptions=[
                "Soil-test calibrated NPK + micronutrient split dosing cuts ~15% fertilizer wastage.",
                "Balanced nutrition improves marketable yield recovery by ~5%.",
            ],
        )

        # 4. Drip Irrigation Alternative
        irr_clean = irrigation_method.strip().lower()
        irr_cost = breakdown["irrigation"]["amount_inr"]
        elec_cost = breakdown["electricity_fuel"]["amount_inr"]
        if "drip" in irr_clean:
            # Already using drip: model drip maintenance + fertigation tuning vs baseline
            drip_cost = current_cost - (0.10 * irr_cost + 0.10 * elec_cost)
            drip_qty = current_qty * 1.03
            drip_assumptions = [
                "Already on drip: fine-tuning irrigation scheduling saves ~10% water/pumping cost.",
                "Uniform root-zone moisture supports +3% yield stability.",
            ]
        else:
            # Switching from flood/furrow/rainfed to drip: annualized lateral/maintenance capex vs yield & water savings
            annualized_drip_addon = 4500.0 * area
            drip_savings = 0.25 * elec_cost + 0.15 * labour_cost
            drip_cost = current_cost + annualized_drip_addon - drip_savings
            drip_qty = current_qty * 1.12
            drip_assumptions = [
                f"Transitioning from {irrigation_method} to drip adds ~INR 4,500/acre annualized drip setup (net of subsidy).",
                "Reduces pumping electricity & weeding labour while boosting marketable yield ~12%.",
            ]
        drip_alt = _make_scenario(
            name="drip_irrigation_alternative",
            label={
                "en": "Drip Irrigation Alternative",
                "mr": "ठिबक सिंचन पर्याय",
                "hi": "ड्रिप सिंचाई विकल्प",
            },
            cost=drip_cost,
            qty=drip_qty,
            c_prov="model_estimated",
            y_prov="model_estimated",
            assumptions=drip_assumptions,
        )

        return [current, lower_cost, optimized_fert, drip_alt]


economics_service = FarmEconomicsService()
