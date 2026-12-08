"""Press objects have no public URL. Only authorized views open their contents."""
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.files.storage import FileSystemStorage
from storages.backends.s3 import S3Storage


class PrivateFileStorage(FileSystemStorage):
    def url(self, name):
        raise NotImplementedError("Press files must be accessed through the authorized download view")


class PrivateS3Storage(S3Storage):
    def __init__(self, **kwargs):
        bucket = getattr(settings, "PRESS_PRIVATE_BUCKET_NAME", "")
        if not bucket or bucket == getattr(settings, "AWS_STORAGE_BUCKET_NAME", None):
            raise ImproperlyConfigured("Set PRESS_PRIVATE_BUCKET_NAME to a separate private S3 bucket")
        super().__init__(bucket_name=bucket, location="press", default_acl=None,
                         querystring_auth=True, file_overwrite=False,
                         object_parameters={"CacheControl": "private, no-store"}, **kwargs)

    def url(self, name, **kwargs):
        raise NotImplementedError("Press files must be accessed through the authorized download view")
