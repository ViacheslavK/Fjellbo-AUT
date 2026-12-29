"""Dev mailbox model for capturing outgoing emails (Section 7)."""

from django.db import models

from config import clock


class CapturedEmail(models.Model):
    """Captured email readable via GET /api/testkit/mailbox when testkit is enabled."""

    to_email = models.EmailField(db_index=True)
    subject = models.CharField(max_length=200)
    body_text = models.TextField()
    action_url = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(default=clock.now)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"CapturedEmail(to={self.to_email}, subject={self.subject})"
