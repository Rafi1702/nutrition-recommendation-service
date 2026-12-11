from abc import ABC, abstractmethod
import os
from imagekitio import ImageKit
from fastapi import APIRouter

from service.utils import async_error_handler

class ImageUploadInterface(ABC):
    """Interface for image services."""


    @abstractmethod
    def upload_image(self) -> str:
        """Return the URL of the uploaded image."""


class ImageDownloaderInterface(ABC):
    """Interface for image services."""

    @abstractmethod
    def download_image(self, image_url: str) -> bytes:
        """Return the bytes of the downloaded image."""


class ImageClientInterface(ImageUploadInterface, ImageDownloaderInterface):
    """Interface for image services."""

    @abstractmethod
    def upload_image(self) -> str:
        """Return the URL of the uploaded image."""

    @abstractmethod
    def download_image(self, image_url: str) -> bytes:
        """Return the bytes of the downloaded image."""


    

class ImageKitUploadImpl(ImageUploadInterface):
    def __init__(self, imagekit_client):
        self.imagekit_client = imagekit_client


    """Interface for ImageKit service."""

    @abstractmethod
    def upload_image(self) -> str:
        """Return the URL of the uploaded image."""


class ImageUploaderFactory:
    """Factory for creating image uploaders."""

    @staticmethod
    def create_image_uploader(service: str, imagekit_client=None) -> ImageUploadInterface:
        if service == "imagekit":
            if imagekit_client is None:
                raise ValueError("ImageKit client must be provided for ImageKit service.")
            return ImageKitUploadImpl(imagekit_client)
        else:
            raise ValueError(f"Unsupported image upload service: {service}")




router = APIRouter()

imagekit_client = ImageKit(
        private_key=os.getenv("IMAGEKIT_PRIVATE_KEY"),
        public_key=os.getenv("IMAGEKIT_PUBLIC_KEY"),
        url_endpoint=os.getenv("IMAGEKIT_URL_ENDPOINT"),
)

@router.post("/auth",response_model=dict,)
@async_error_handler
async def image_service_auth():
    return imagekit_client.helper.get_authentication_parameters()