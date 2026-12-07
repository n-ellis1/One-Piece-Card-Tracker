from django.conf import settings
from django.db import models


class DemoAccount(models.Model):
    """Marks a user the seed_demo command created.

    seed_demo only ever resets accounts that carry this marker, so a real
    collector who happens to pick a demo username is never touched.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="demo_account"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Demo account: {self.user}"
