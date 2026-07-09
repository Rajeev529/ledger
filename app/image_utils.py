"""
Auto-compresses uploaded images (profile pictures, payment screenshots) to
stay under a size limit, so user uploads don't bloat the database/storage.
Uses Pillow: progressively lowers JPEG quality, then downsizes dimensions
if quality reduction alone isn't enough.
"""
import io

from django.core.files.uploadedfile import InMemoryUploadedFile
from PIL import Image

MAX_SIZE_BYTES = 100 * 1024  # 100 KB


def compress_image_to_limit(uploaded_file, max_bytes=MAX_SIZE_BYTES):
    """
    Takes a Django UploadedFile, returns a new UploadedFile that's <= max_bytes,
    converting to JPEG. If the file is already small enough, returns it unchanged.
    """
    if uploaded_file is None or uploaded_file.size <= max_bytes:
        return uploaded_file

    try:
        image = Image.open(uploaded_file)
        image = image.convert('RGB')  # JPEG doesn't support alpha/palette modes
    except Exception:
        return uploaded_file  # not a readable image — let normal validation catch it

    quality = 85
    buffer = io.BytesIO()

    # Step 1: reduce JPEG quality
    while quality >= 20:
        buffer.seek(0)
        buffer.truncate()
        image.save(buffer, format='JPEG', quality=quality, optimize=True)
        if buffer.tell() <= max_bytes:
            break
        quality -= 10

    # Step 2: if still too big, progressively downscale dimensions
    while buffer.tell() > max_bytes and (image.width > 200 or image.height > 200):
        image = image.resize((int(image.width * 0.8), int(image.height * 0.8)), Image.LANCZOS)
        buffer.seek(0)
        buffer.truncate()
        image.save(buffer, format='JPEG', quality=quality, optimize=True)

    buffer.seek(0)
    original_name = uploaded_file.name.rsplit('.', 1)[0]
    return InMemoryUploadedFile(
        buffer, None, f"{original_name}.jpg", 'image/jpeg', buffer.getbuffer().nbytes, None,
    )
