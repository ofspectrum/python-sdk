"""
Image watermark resource.

Embed a token into a JPEG or PNG image and read it back from a copy, a
screenshot or a camera photo. A token is identified by its UUID only; the
watermark payload is private to the service.
"""

import asyncio
import functools
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, Callable, Dict, Optional, Tuple, Union
from email.message import Message

import httpx

from ..exceptions import OfSpectrumError, raise_for_error
from ..models.audio import DecodeResult
from ..models.image import ImageEncodeResult
from .base import BaseResource

if TYPE_CHECKING:
    from ..client import AsyncOfSpectrum

ImageInput = Union[str, Path, bytes, bytearray, BinaryIO]

#: Largest accepted upload (the service also limits images to 50 megapixels).
MAX_IMAGE_BYTES = 50 * 1024 * 1024

#: Default timeout of one image call in seconds.
DEFAULT_IMAGE_TIMEOUT = 180.0

_JPEG = b"\xff\xd8\xff"
_PNG = b"\x89PNG\r\n\x1a\n"


def _read_image(image: ImageInput) -> Tuple[str, bytes, str]:
    """Return (filename, bytes, content type) for a JPEG or PNG input."""
    if isinstance(image, (str, Path)):
        path = Path(image)
        data = path.read_bytes()
        name = path.name
    elif isinstance(image, (bytes, bytearray, memoryview)):
        data = bytes(image)
        name = "image"
    else:
        if hasattr(image, "seek"):
            image.seek(0)
        data = image.read()
        name = Path(str(getattr(image, "name", "image"))).name or "image"
    if not data:
        raise ValueError("image is empty")
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("image exceeds the 50 MiB limit")
    if data.startswith(_JPEG):
        content_type, ext = "image/jpeg", ".jpg"
    elif data.startswith(_PNG):
        content_type, ext = "image/png", ".png"
    else:
        raise ValueError("image must be a JPEG or PNG file")
    if "." not in name:
        name += ext
    return name, data, content_type


def _attachment_name(header: Optional[str]) -> Optional[str]:
    if not header:
        return None
    message = Message()
    message["content-disposition"] = header
    return message.get_filename()


def _encode_form(token_id: Optional[str]) -> Optional[Dict[str, str]]:
    if token_id is None:
        return None
    token = str(token_id or "").strip()
    if not token:
        raise ValueError("token_id must not be blank; omit it to use the account default")
    return {"token_id": token}


def _decode_form(public_key: Optional[int]) -> Optional[Dict[str, str]]:
    return {"public_key": str(public_key)} if public_key is not None else None


def _encode_result(response: httpx.Response, token: Optional[str], content_type: str) -> ImageEncodeResult:
    used_token = response.headers.get("x-token-id") or token
    if not used_token:
        raise OfSpectrumError("Image encoding response is missing the token ID")
    return ImageEncodeResult(
        image_bytes=response.content,
        content_type=response.headers.get("content-type", content_type).split(";")[0].strip(),
        token_id=used_token,
        file_name=_attachment_name(response.headers.get("content-disposition")),
        request_id=response.headers.get("x-request-id"),
    )


def _decode_result(response: httpx.Response) -> DecodeResult:
    payload: Any = response.json()
    raise_for_error(payload, response.status_code)
    return DecodeResult.from_dict(payload.get("data") or {})


async def _in_thread(fn: Callable[..., Any], *args: Any) -> Any:
    """Run blocking file I/O in the default executor (asyncio.to_thread needs 3.9)."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, functools.partial(fn, *args))


class ImageResource(BaseResource):
    """Image watermark operations (``client.image``)."""

    def encode(
        self,
        image: ImageInput,
        *,
        token_id: Optional[str] = None,
        output_path: Optional[Union[str, Path]] = None,
        timeout: Optional[float] = None,
    ) -> ImageEncodeResult:
        """
        Embed a token's watermark into a JPEG or PNG image.

        Args:
            image: Image path, bytes or binary file object (JPEG/PNG, at most
                50 MiB and 50 megapixels, at least 64x64 pixels)
            token_id: UUID of a token you own. Omit to use the account default.
            output_path: Optional path to write the watermarked image to
            timeout: Optional request timeout in seconds (default 180)

        Returns:
            ImageEncodeResult with the watermarked image bytes, in the input's
            format and displayed size (a photo with an EXIF rotation comes back
            upright).

        Example:
            result = client.image.encode("photo.jpg", output_path="photo_marked.jpg")
        """
        form = _encode_form(token_id)
        name, data, content_type = _read_image(image)
        response = self._post(
            "/image/watermark/encode",
            data=form,
            files={"image": (name, data, content_type)},
            timeout=timeout or DEFAULT_IMAGE_TIMEOUT,
        )
        result = _encode_result(response, form["token_id"] if form else None, content_type)
        if output_path is not None:
            result.save(output_path)
        return result

    def decode(
        self,
        image: ImageInput,
        *,
        public_key: Optional[int] = None,
        timeout: Optional[float] = None,
    ) -> DecodeResult:
        """
        Detect a watermark in an image (a copy, screenshot or camera photo).

        The service locates a tilted or partly framed watermarked picture by
        itself, so camera frames can be sent as they are.

        Args:
            image: Image path, bytes or binary file object (JPEG/PNG)
            public_key: The token's public key; required to see tokens you do
                not own, and checked for API keys (default 258, as for audio)
            timeout: Optional request timeout in seconds (default 180)

        Returns:
            DecodeResult. ``watermarked`` is False when no watermark was found
            or the token is not visible to you.

        Example:
            result = client.image.decode("screenshot.png")
            if result.watermarked:
                print("Token:", result.token_id)
        """
        name, data, content_type = _read_image(image)
        response = self._post(
            "/image/watermark/decode",
            data=_decode_form(public_key),
            files={"image": (name, data, content_type)},
            timeout=timeout or DEFAULT_IMAGE_TIMEOUT,
        )
        return _decode_result(response)


class AsyncImageResource:
    """Image watermark operations of ``AsyncOfSpectrum`` (``await client.image...``).

    The requests run on the client's ``httpx.AsyncClient``, and file reads and
    writes run in a worker thread, so the event loop is never blocked.
    """

    def __init__(self, client: "AsyncOfSpectrum"):
        self._client = client

    async def encode(
        self,
        image: ImageInput,
        *,
        token_id: Optional[str] = None,
        output_path: Optional[Union[str, Path]] = None,
        timeout: Optional[float] = None,
    ) -> ImageEncodeResult:
        """Async ``ImageResource.encode``: same arguments and result."""
        form = _encode_form(token_id)
        name, data, content_type = await _in_thread(_read_image, image)
        response = await self._client._arequest(
            "POST",
            "/image/watermark/encode",
            data=form,
            files={"image": (name, data, content_type)},
            timeout=timeout or DEFAULT_IMAGE_TIMEOUT,
        )
        result = _encode_result(response, form["token_id"] if form else None, content_type)
        if output_path is not None:
            await _in_thread(result.save, output_path)
        return result

    async def decode(
        self,
        image: ImageInput,
        *,
        public_key: Optional[int] = None,
        timeout: Optional[float] = None,
    ) -> DecodeResult:
        """Async ``ImageResource.decode``: same arguments and result."""
        name, data, content_type = await _in_thread(_read_image, image)
        response = await self._client._arequest(
            "POST",
            "/image/watermark/decode",
            data=_decode_form(public_key),
            files={"image": (name, data, content_type)},
            timeout=timeout or DEFAULT_IMAGE_TIMEOUT,
        )
        return _decode_result(response)
