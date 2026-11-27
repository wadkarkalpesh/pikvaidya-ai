import hashlib
import io
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Tuple
from fastapi import HTTPException, UploadFile, status
from PIL import Image, ImageOps
from app.core.config import settings

# Guard against decompression-bomb attacks (40 megapixels max)
Image.MAX_IMAGE_PIXELS = 40_000_000

EXT_TO_PIL_FORMAT = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
}


class StorageService:
    def __init__(self, base_dir: str = settings.UPLOAD_DIR):
        self.base_dir = Path(base_dir)
        self.diagnostics_dir = self.base_dir / "diagnostics"
        self._ensure_directories()

    def _ensure_directories(self) -> None:
        self.diagnostics_dir.mkdir(parents=True, exist_ok=True)

    def validate_file_extension(self, filename: str) -> str:
        ext = Path(filename).suffix.lower()
        if ext not in settings.ALLOWED_IMAGE_EXTENSIONS:
            allowed = ", ".join(settings.ALLOWED_IMAGE_EXTENSIONS)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported file extension '{ext}'. Allowed extensions are: {allowed}",
            )
        return ext

    def validate_image_header(self, header: bytes, ext: str) -> None:
        # Check JPEG
        if header.startswith(b"\xff\xd8\xff"):
            if ext in [".jpg", ".jpeg"]:
                return
        # Check PNG
        if header.startswith(b"\x89PNG\r\n\x1a\n"):
            if ext == ".png":
                return
        # Check WebP (RIFF + WEBP)
        if header.startswith(b"RIFF") and len(header) >= 12 and header[8:12] == b"WEBP":
            if ext == ".webp":
                return

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content header does not match a valid image format (JPEG, PNG, WEBP).",
        )

    async def validate_upload_content(self, file: UploadFile) -> Tuple[bytes, str, str]:
        """Validates filename, extension, magic byte header, size cap, and raster decodability.
        
        Returns:
            Tuple of (full_content_bytes, extension, filename)
        """
        if not file.filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Filename cannot be empty.",
            )

        ext = self.validate_file_extension(file.filename)

        # Read first 16 bytes for header validation
        header = await file.read(16)
        if len(header) < 4:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Empty or corrupted file uploaded.",
            )
        self.validate_image_header(header, ext)

        max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
        chunks = [header]
        total_bytes = len(header)
        if total_bytes > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB}MB.",
            )

        chunk_size = 1024 * 1024  # 1 MB incremental read cap
        while True:
            chunk = await file.read(chunk_size)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB}MB.",
                )
            chunks.append(chunk)

        full_content = b"".join(chunks)

        try:
            with Image.open(io.BytesIO(full_content)) as img:
                img.verify()
            with Image.open(io.BytesIO(full_content)) as img:
                if img.width * img.height > Image.MAX_IMAGE_PIXELS:
                    raise ValueError("Image pixel dimensions exceed maximum limit.")
                img.load()
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or corrupted image content.",
            )

        return full_content, ext, file.filename

    def save_image(self, content: bytes, destination: Path, ext: str) -> bytes:
        """Re-encodes a verified image without EXIF/GPS/camera metadata and writes it to disk."""
        target_format = EXT_TO_PIL_FORMAT.get(ext.lower(), "JPEG")
        with Image.open(io.BytesIO(content)) as raw_img:
            raw_img.load()
            img = ImageOps.exif_transpose(raw_img)
            if target_format == "JPEG":
                if img.mode not in ("RGB", "L"):
                    img = img.convert("RGB")
            elif img.mode == "P":
                img = img.convert("RGBA" if "transparency" in img.info else "RGB")

            # Construct a clean image from raw pixels to strip all EXIF/XMP/camera metadata
            clean_img = Image.frombytes(img.mode, img.size, img.tobytes())
            out_buf = io.BytesIO()
            save_kwargs = {"format": target_format}
            if target_format in ("JPEG", "WEBP"):
                save_kwargs["quality"] = 95
            clean_img.save(out_buf, **save_kwargs)
            sanitized_bytes = out_buf.getvalue()

        with open(destination, "wb") as f:
            f.write(sanitized_bytes)
        return sanitized_bytes

    async def save_diagnostic_image(self, file: UploadFile) -> Tuple[str, str, str, bytes]:
        """Validates, strips metadata, hashes, and stores an uploaded diagnostic image.

        Returns:
            Tuple of (relative_storage_path, original_filename, sha256_hash, sanitized_content_bytes)
        """
        full_content, ext, original_filename = await self.validate_upload_content(file)

        # Date-partitioned subdirectory
        month_str = datetime.now(timezone.utc).strftime("%Y-%m")
        target_dir = self.diagnostics_dir / month_str
        target_dir.mkdir(parents=True, exist_ok=True)

        unique_filename = f"{uuid.uuid4().hex}{ext}"
        destination = target_dir / unique_filename

        sanitized_bytes = self.save_image(full_content, destination, ext)
        sha256_hash = hashlib.sha256(sanitized_bytes).hexdigest()

        relative_path = str(destination.relative_to(self.base_dir)).replace("\\", "/")
        return relative_path, original_filename, sha256_hash, sanitized_bytes


    def remove_file(self, relative_path: str) -> bool:
        full_path = self.base_dir / relative_path
        if full_path.exists() and full_path.is_file():
            try:
                full_path.unlink()
                return True
            except OSError:
                return False
        return False


storage_service = StorageService()
