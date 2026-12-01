"""
Image watermark result models
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Union


@dataclass
class ImageEncodeResult:
    """A watermarked image returned by ``client.image.encode``.

    The image keeps the input's format (JPEG or PNG) and displayed size; a photo
    with an EXIF rotation comes back upright. ``request_id`` is the server's ID
    of the call, as shown in usage records.
    """

    image_bytes: bytes
    content_type: str
    token_id: str
    file_name: Optional[str] = None
    request_id: Optional[str] = None

    def save(self, path: Union[str, Path]) -> Path:
        """Write the watermarked image to ``path`` and return the path."""
        target = Path(path)
        target.write_bytes(self.image_bytes)
        return target
