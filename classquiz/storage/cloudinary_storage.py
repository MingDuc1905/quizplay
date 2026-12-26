#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Minimal Cloudinary client: just the signed upload/destroy calls this app
needs, over aiohttp - the official `cloudinary` SDK is synchronous and would
block the event loop on every image save."""
import hashlib
import io
import time

import aiohttp


class CloudinaryStorage:
    def __init__(self, cloud_name: str, api_key: str, api_secret: str):
        self.cloud_name = cloud_name
        self.api_key = api_key
        self.api_secret = api_secret
        self.base_url = f"https://api.cloudinary.com/v1_1/{cloud_name}"

    def _sign(self, params: dict) -> str:
        # Cloudinary's signing scheme: every param except file/api_key/
        # signature/resource_type, sorted by key, joined as a query string,
        # with the api_secret appended before hashing.
        to_sign = "&".join(f"{k}={v}" for k, v in sorted(params.items()))
        return hashlib.sha1(f"{to_sign}{self.api_secret}".encode()).hexdigest()

    async def write_file(self, file_name: str, data: bytes) -> None:
        timestamp = str(int(time.time()))
        signature = self._sign({"public_id": file_name, "timestamp": timestamp})
        form = aiohttp.FormData()
        form.add_field("file", data, filename=file_name)
        form.add_field("public_id", file_name)
        form.add_field("timestamp", timestamp)
        form.add_field("api_key", self.api_key)
        form.add_field("signature", signature)
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{self.base_url}/image/upload", data=form) as resp:
                if resp.status >= 400:
                    body = await resp.text()
                    raise RuntimeError(f"Cloudinary upload failed ({resp.status}): {body}")

    async def get_file(self, file_name: str) -> io.BytesIO | None:
        url = f"https://res.cloudinary.com/{self.cloud_name}/image/upload/{file_name}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as resp:
                if resp.status == 404:
                    return None
                resp.raise_for_status()
                return io.BytesIO(await resp.read())

    async def delete_file(self, file_names: list[str]) -> None:
        async with aiohttp.ClientSession() as session:
            for file_name in file_names:
                timestamp = str(int(time.time()))
                signature = self._sign({"public_id": file_name, "timestamp": timestamp})
                form = aiohttp.FormData()
                form.add_field("public_id", file_name)
                form.add_field("timestamp", timestamp)
                form.add_field("api_key", self.api_key)
                form.add_field("signature", signature)
                await session.post(f"{self.base_url}/image/destroy", data=form)
