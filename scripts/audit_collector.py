#!/usr/bin/env python3
"""
PikVaidya AI — Automated Empirical Audit Collector
=================================================
Gathers exact, ground-truth technical evidence from the repository
to support the comprehensive technical report and audit documentation.
"""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

# Add project root and backend to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_ROOT = PROJECT_ROOT / "backend"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault(
    "SECRET_KEY",
    "audit-secret-key-that-is-at-least-32-characters-long-valid!",
)
os.environ.setdefault("ENVIRONMENT", "testing")

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
BUFFER_SUFFIXES = ("running_mean", "running_var", "num_batches_tracked")
DOCS_ROUTE_PATHS = {
    "/openapi.json",
    "/api/v1/openapi.json",
    "/docs",
    "/docs/oauth2-redirect",
    "/redoc",
}


def _load_json(path: Optional[Path]) -> Optional[Any]:
    """Loads a UTF-8 JSON file, returning None if absent or unreadable."""
    if path is None or not path.is_file():
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _extract_num_classes(class_data: Any) -> int:
    """Extracts class count from supported class mapping schemas."""
    if isinstance(class_data, dict):
        if isinstance(class_data.get("num_classes"), int):
            return class_data["num_classes"]
        if isinstance(class_data.get("class_to_idx"), dict):
            return len(class_data["class_to_idx"])
        if isinstance(class_data.get("idx_to_class"), dict):
            return len(class_data["idx_to_class"])
        return len(class_data)
    if isinstance(class_data, list):
        return len(class_data)
    return 0


def _resolve_artifact(filename: str, search_dirs: Sequence[Path]) -> Optional[Path]:
    """Returns the first existing file matching filename across prioritized directories."""
    for directory in search_dirs:
        candidate = directory / filename
        if candidate.is_file():
            return candidate
    return None


def _find_checkpoint(search_dirs: Sequence[Path]) -> Optional[Path]:
    """Locates the primary PyTorch checkpoint in prioritized artifact directories."""
    for candidate_name in ("best_model.pth", "crop_detector.pth"):
        found = _resolve_artifact(candidate_name, search_dirs)
        if found is not None:
            return found
    for directory in search_dirs:
        pth_files = sorted(p for p in directory.glob("*.pth") if p.is_file())
        if pth_files:
            return pth_files[0]
    return None


def _inspect_checkpoint(pth_file: Path, torch_mod: Any) -> Dict[str, Any]:
    """Extracts parameter/buffer counts and training metadata from a PyTorch checkpoint."""
    if torch_mod is None:
        return {"load_error": "torch is not installed"}

    info: Dict[str, Any] = {}
    try:
        ckpt = torch_mod.load(pth_file, map_location="cpu", weights_only=False)
        if isinstance(ckpt, dict):
            state_dict = (
                ckpt.get("model_state_dict")
                or ckpt.get("state_dict")
                or ckpt
            )
            if isinstance(state_dict, dict):
                param_count = 0
                buffer_count = 0
                for key, tensor in state_dict.items():
                    if not hasattr(tensor, "numel"):
                        continue
                    if str(key).endswith(BUFFER_SUFFIXES):
                        buffer_count += tensor.numel()
                    else:
                        param_count += tensor.numel()
                info["param_count"] = param_count
                info["buffer_count"] = buffer_count
                info["total_state_dict_elements"] = param_count + buffer_count

            if "metrics" in ckpt:
                info["checkpoint_metrics"] = ckpt["metrics"]
            if "epoch" in ckpt:
                info["checkpoint_epoch"] = ckpt["epoch"]
            if "temperature" in ckpt:
                info["checkpoint_temperature"] = ckpt["temperature"]
            if "class_mapping" in ckpt:
                info["checkpoint_classes"] = ckpt["class_mapping"]
        elif hasattr(ckpt, "parameters"):
            param_count = sum(p.numel() for p in ckpt.parameters())
            buffer_count = (
                sum(b.numel() for b in ckpt.buffers())
                if hasattr(ckpt, "buffers")
                else 0
            )
            info["param_count"] = param_count
            info["buffer_count"] = buffer_count
            info["total_state_dict_elements"] = param_count + buffer_count
    except Exception as exc:
        info["load_error"] = str(exc)

    return info


def _inspect_onnx(arch_dir: Path) -> Dict[str, Any]:
    """Collects ONNX, external weights (.onnx.data), and INT8 ONNX artifact metadata."""
    onnx_file = arch_dir / "model.onnx"
    onnx_data_file = arch_dir / "model.onnx.data"
    onnx_int8_file = arch_dir / "model_int8.onnx"

    onnx_graph_size = onnx_file.stat().st_size if onnx_file.is_file() else 0
    onnx_data_size = onnx_data_file.stat().st_size if onnx_data_file.is_file() else 0
    onnx_int8_size = onnx_int8_file.stat().st_size if onnx_int8_file.is_file() else 0

    return {
        "onnx_exists": onnx_file.is_file(),
        "onnx_size_bytes": onnx_graph_size + onnx_data_size,
        "onnx_data_size_bytes": onnx_data_size,
        "onnx_int8_exists": onnx_int8_file.is_file(),
        "onnx_int8_size_bytes": onnx_int8_size,
    }


def _audit_model_dir(
    crop_name: str,
    arch_name: str,
    arch_dir: Path,
    torch_mod: Any,
) -> Optional[Dict[str, Any]]:
    """Audits a single model directory, prioritizing pipeline_trained/ checkpoints."""
    if not any(arch_dir.iterdir()):
        return None

    pipeline_dir = arch_dir / "pipeline_trained"
    search_dirs: Tuple[Path, ...] = (
        (pipeline_dir, arch_dir) if pipeline_dir.is_dir() else (arch_dir,)
    )

    pth_file = _find_checkpoint(search_dirs)
    primary_path = pth_file.parent if pth_file is not None else search_dirs[0]

    class_map_file = _resolve_artifact("class_mapping.json", search_dirs)
    test_metrics_file = (
        _resolve_artifact("test_metrics.json", search_dirs)
        or _resolve_artifact("detector_metrics.json", search_dirs)
    )
    calib_file = _resolve_artifact("calibration_metrics.json", search_dirs)
    cm_file = _resolve_artifact("confusion_matrix.csv", search_dirs)
    train_cfg_file = _resolve_artifact("training_config.json", search_dirs)
    train_hist_file = _resolve_artifact("training_history.json", search_dirs)
    cfg_file = _resolve_artifact("config.json", search_dirs)

    classes_data = _load_json(class_map_file)
    test_metrics = _load_json(test_metrics_file)
    calibration_metrics = _load_json(calib_file)

    # Avoid duplicating calibration block when both test_metrics.json and
    # calibration_metrics.json contain it.
    if isinstance(test_metrics, dict) and "calibration" in test_metrics:
        test_metrics = dict(test_metrics)
        embedded_calib = test_metrics.pop("calibration")
        if calibration_metrics is None:
            calibration_metrics = embedded_calib

    onnx_info = _inspect_onnx(arch_dir)

    entry: Dict[str, Any] = {
        "crop": crop_name,
        "architecture": arch_name,
        "path": str(primary_path.relative_to(PROJECT_ROOT)),
        "pth_exists": pth_file is not None,
        "pth_size_bytes": pth_file.stat().st_size if pth_file is not None else 0,
        **onnx_info,
        "confusion_matrix_exists": cm_file is not None,
        "test_metrics": test_metrics,
        "calibration_metrics": calibration_metrics,
        "training_config": _load_json(train_cfg_file),
        "training_history": _load_json(train_hist_file),
        "config": _load_json(cfg_file),
        "classes": classes_data,
        "num_classes": _extract_num_classes(classes_data),
        "param_count": 0,
        "buffer_count": 0,
        "total_state_dict_elements": 0,
    }

    if pth_file is not None:
        ckpt_info = _inspect_checkpoint(pth_file, torch_mod)
        for key in (
            "param_count",
            "buffer_count",
            "total_state_dict_elements",
            "checkpoint_epoch",
            "checkpoint_temperature",
            "load_error",
        ):
            if key in ckpt_info:
                entry[key] = ckpt_info[key]

        if not entry["test_metrics"] and "checkpoint_metrics" in ckpt_info:
            entry["test_metrics"] = ckpt_info["checkpoint_metrics"]
        if entry["classes"] is None and "checkpoint_classes" in ckpt_info:
            entry["classes"] = ckpt_info["checkpoint_classes"]
            entry["num_classes"] = _extract_num_classes(entry["classes"])

    return entry


def audit_models() -> Dict[str, Any]:
    """Audits model checkpoints, ONNX exports, metrics, and class mappings."""
    print("=== AUDITING MODEL CHECKPOINTS & METRICS ===")
    models_dir = PROJECT_ROOT / "models"
    if not models_dir.exists():
        print("Models directory not found.")
        return {}

    try:
        import torch  # type: ignore[import-not-found]
    except ImportError:
        torch = None
        print("[WARN] PyTorch not available; skipping .pth state_dict inspection.")

    models_data: Dict[str, Any] = {}

    for item in sorted(models_dir.iterdir()):
        if not item.is_dir():
            continue

        crop_name = item.name
        sub_dirs = [d for d in sorted(item.iterdir()) if d.is_dir()]

        # Flat model directory (e.g. models/crop_detector/)
        if not sub_dirs:
            entry = _audit_model_dir(crop_name, crop_name, item, torch)
            if entry is not None:
                models_data[crop_name] = {crop_name: entry}
                print(
                    f"[{crop_name.upper()}] Params: {entry['param_count']:,} "
                    f"(Buffers: {entry['buffer_count']:,}) | "
                    f"PTH: {entry['pth_size_bytes'] / 1e6:.2f} MB | "
                    f"Classes: {entry['num_classes']}"
                )
            continue

        crop_entries: Dict[str, Any] = {}
        for arch_dir in sub_dirs:
            arch_name = arch_dir.name
            entry = _audit_model_dir(crop_name, arch_name, arch_dir, torch)
            if entry is None:
                continue
            crop_entries[arch_name] = entry
            print(
                f"[{crop_name.upper()} - {arch_name}] Params: {entry['param_count']:,} "
                f"(Buffers: {entry['buffer_count']:,}) | "
                f"PTH: {entry['pth_size_bytes'] / 1e6:.2f} MB | "
                f"ONNX: {entry['onnx_exists']} (INT8: {entry['onnx_int8_exists']}) | "
                f"Classes: {entry['num_classes']}"
            )

        if crop_entries:
            models_data[crop_name] = crop_entries

    root_onnx = [
        {
            "filename": p.name,
            "path": str(p.relative_to(PROJECT_ROOT)),
            "size_bytes": p.stat().st_size,
        }
        for p in sorted(models_dir.glob("*.onnx"))
        if p.is_file()
    ]
    if root_onnx:
        models_data["root_onnx_files"] = root_onnx
        print(f"Root-level ONNX artifacts: {len(root_onnx)}")

    return models_data


@contextmanager
def _preserve_document_register() -> Iterator[None]:
    """Snapshots data/knowledge_base/document_register.json across app.main import."""
    reg_path = PROJECT_ROOT / "data" / "knowledge_base" / "document_register.json"
    existed = reg_path.is_file()
    original_bytes = reg_path.read_bytes() if existed else None
    try:
        yield
    finally:
        if existed and original_bytes is not None:
            if not reg_path.exists() or reg_path.read_bytes() != original_bytes:
                reg_path.write_bytes(original_bytes)
        elif not existed and reg_path.exists():
            reg_path.unlink()


def _import_fastapi_app() -> Any:
    """Imports the FastAPI app from PROJECT_ROOT without leaving document_register.json dirty."""
    prev_cwd = os.getcwd()
    os.chdir(PROJECT_ROOT)
    try:
        with _preserve_document_register():
            from app.main import app  # type: ignore[import-not-found]
            return app
    finally:
        os.chdir(prev_cwd)


def _collect_api_routes(
    routes: Iterable[Any],
    prefix: str = "",
    parent_tags: Optional[List[Any]] = None,
    parent_include_in_schema: bool = True,
) -> List[Dict[str, Any]]:
    """Recursively collects APIRoute records from app.routes and _IncludedRouter wrappers."""
    from fastapi.routing import APIRoute

    base_tags = list(parent_tags or [])
    collected: List[Dict[str, Any]] = []

    for route in routes:
        if isinstance(route, APIRoute):
            full_path = f"{prefix}{route.path}" or "/"
            if full_path in DOCS_ROUTE_PATHS:
                continue
            merged_tags = list(dict.fromkeys([*base_tags, *(route.tags or [])]))
            include_in_schema = bool(
                parent_include_in_schema and getattr(route, "include_in_schema", True)
            )
            collected.append(
                {
                    "path": full_path,
                    "name": route.name,
                    "methods": sorted(route.methods) if route.methods else [],
                    "tags": merged_tags,
                    "summary": route.summary or "",
                    "include_in_schema": include_in_schema,
                }
            )
        elif hasattr(route, "original_router") and hasattr(route, "include_context"):
            ctx = route.include_context
            sub_prefix = f"{prefix}{getattr(ctx, 'prefix', '') or ''}"
            sub_tags = list(
                dict.fromkeys([*base_tags, *(getattr(ctx, "tags", None) or [])])
            )
            sub_include = bool(
                parent_include_in_schema and getattr(ctx, "include_in_schema", True)
            )
            collected.extend(
                _collect_api_routes(
                    route.original_router.routes,
                    prefix=sub_prefix,
                    parent_tags=sub_tags,
                    parent_include_in_schema=sub_include,
                )
            )
        elif hasattr(route, "routes"):
            sub_prefix = f"{prefix}{getattr(route, 'prefix', '') or ''}"
            sub_tags = list(
                dict.fromkeys([*base_tags, *(getattr(route, "tags", None) or [])])
            )
            sub_include = bool(
                parent_include_in_schema and getattr(route, "include_in_schema", True)
            )
            collected.extend(
                _collect_api_routes(
                    route.routes,
                    prefix=sub_prefix,
                    parent_tags=sub_tags,
                    parent_include_in_schema=sub_include,
                )
            )

    return collected


def _collect_mounts(app: Any) -> List[Dict[str, str]]:
    """Collects Starlette Mount routes attached to the FastAPI application."""
    from starlette.routing import Mount

    return [
        {
            "path": route.path,
            "name": route.name or "",
            "type": "Mount",
        }
        for route in app.routes
        if isinstance(route, Mount)
    ]


def audit_routes() -> List[Dict[str, Any]]:
    """Audits all FastAPI APIRoutes and verifies OpenAPI schema coverage."""
    print("\n=== AUDITING BACKEND API ROUTES ===")
    app = _import_fastapi_app()
    routes = _collect_api_routes(app.routes)
    mounts = _collect_mounts(app)

    openapi_paths = set(app.openapi().get("paths", {}).keys())
    schema_route_paths = {r["path"] for r in routes if r["include_in_schema"]}
    missing_from_collector = sorted(openapi_paths - schema_route_paths)
    extra_in_collector = sorted(schema_route_paths - openapi_paths)

    print(
        f"Total verified FastAPI APIRoutes: {len(routes)} "
        f"(OpenAPI paths: {len(openapi_paths)}, Mounts: {len(mounts)})"
    )
    if missing_from_collector or extra_in_collector:
        print(
            f"[WARN] OpenAPI mismatch — missing: {missing_from_collector}, "
            f"extra: {extra_in_collector}"
        )

    for r in routes:
        schema_flag = "" if r["include_in_schema"] else " [hidden]"
        print(
            f"  {','.join(r['methods']):<10} {r['path']:<48} "
            f"[{','.join(r['tags'])}]{schema_flag}"
        )
    for m in mounts:
        print(f"  {'MOUNT':<10} {m['path']:<48} [{m['name']}]")

    return routes


def audit_mounts() -> List[Dict[str, str]]:
    """Returns mounted static/sub-application paths from the FastAPI app."""
    app = _import_fastapi_app()
    return _collect_mounts(app)


def audit_db_models() -> List[str]:
    """Audits all SQLAlchemy ORM tables registered via app.models."""
    print("\n=== AUDITING DATABASE MODELS ===")
    import app.models  # noqa: F401
    from app.db.base import Base  # type: ignore[import-not-found]

    tables = [table.name for table in Base.metadata.sorted_tables]
    print(f"Total database tables in metadata ({len(tables)}): {tables}")
    return tables


def _scan_directory(directory: Path) -> Dict[str, Any]:
    """Scans a directory in one pass for images, CSV manifests, and JSON files."""
    image_count = 0
    manifests: List[str] = []
    json_files: List[str] = []

    if directory.exists():
        for path in directory.rglob("*"):
            if not path.is_file():
                continue
            suffix = path.suffix.lower()
            if suffix in IMAGE_EXTENSIONS:
                image_count += 1
            elif suffix == ".csv":
                manifests.append(str(path.relative_to(PROJECT_ROOT)))
            elif suffix == ".json":
                json_files.append(str(path.relative_to(PROJECT_ROOT)))

    manifests.sort()
    json_files.sort()
    return {
        "manifests": manifests,
        "json_files": json_files,
        "image_file_count": image_count,
    }


def _collect_top_level_files(directory: Path) -> List[Dict[str, Any]]:
    """Lists regular files directly inside directory with relative paths and sizes."""
    if not directory.exists():
        return []
    return [
        {
            "path": str(path.relative_to(PROJECT_ROOT)),
            "size_bytes": path.stat().st_size,
        }
        for path in sorted(directory.iterdir())
        if path.is_file()
    ]


def audit_datasets() -> Dict[str, Any]:
    """Audits processed datasets, report artifacts, onion_dataset, and raw data."""
    print("\n=== AUDITING DATASET MANIFESTS & STORAGE ===")
    datasets_info: Dict[str, Any] = {}

    proc_dir = PROJECT_ROOT / "datasets" / "processed"
    if proc_dir.exists():
        for crop_dir in sorted(proc_dir.iterdir()):
            if crop_dir.is_dir():
                info = _scan_directory(crop_dir)
                datasets_info[crop_dir.name] = info
                print(
                    f"Processed [{crop_dir.name}] | Images: {info['image_file_count']} "
                    f"| Manifests: {len(info['manifests'])}"
                )
        top_files = _collect_top_level_files(proc_dir)
        if top_files:
            datasets_info["processed_files"] = top_files
            print(f"Processed top-level files: {len(top_files)}")

    reports_dir = PROJECT_ROOT / "datasets" / "reports"
    if reports_dir.exists():
        reports_info = _scan_directory(reports_dir)
        datasets_info["reports"] = reports_info
        print(
            f"Reports | Images: {reports_info['image_file_count']} "
            f"| CSVs: {len(reports_info['manifests'])} "
            f"| JSONs: {len(reports_info['json_files'])}"
        )

    onion_dir = PROJECT_ROOT / "onion_dataset"
    if onion_dir.exists():
        subdirs = {
            sub.name: _scan_directory(sub)
            for sub in sorted(onion_dir.iterdir())
            if sub.is_dir()
        }
        total_onion_imgs = sum(v["image_file_count"] for v in subdirs.values())
        datasets_info["onion_dataset"] = {
            "image_file_count": total_onion_imgs,
            "subdirectories": subdirs,
        }
        print(f"onion_dataset | Total images: {total_onion_imgs} | Subdirs: {len(subdirs)}")

    raw_dir = PROJECT_ROOT / "data" / "raw"
    if raw_dir.exists():
        raw_subdirs = {
            sub.name: _scan_directory(sub)
            for sub in sorted(raw_dir.iterdir())
            if sub.is_dir()
        }
        raw_top_files = _collect_top_level_files(raw_dir)
        total_raw_imgs = sum(v["image_file_count"] for v in raw_subdirs.values())
        datasets_info["raw_data"] = {
            "image_file_count": total_raw_imgs,
            "subdirectories": raw_subdirs,
            "top_level_files": raw_top_files,
        }
        print(
            f"data/raw | Total images: {total_raw_imgs} "
            f"| Subdirs: {len(raw_subdirs)} | Top-level files: {len(raw_top_files)}"
        )

    return datasets_info


def main() -> None:
    """Runs all empirical repository audits and writes scripts/audit_evidence_dump.json."""
    models_data = audit_models()
    routes_data = audit_routes()
    mounts_data = audit_mounts()
    db_tables = audit_db_models()
    datasets_data = audit_datasets()

    output = {
        "models": models_data,
        "routes": routes_data,
        "mounts": mounts_data,
        "database_tables": db_tables,
        "datasets": datasets_data,
    }

    out_file = PROJECT_ROOT / "scripts" / "audit_evidence_dump.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(
            output,
            f,
            indent=2,
            ensure_ascii=False,
            default=lambda o: o.item() if hasattr(o, "item") else str(o),
        )
    print(f"\n[SUCCESS] Audit evidence saved to {out_file}")


if __name__ == "__main__":
    main()
