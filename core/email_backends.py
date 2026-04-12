import ssl

from django.core.mail.backends.smtp import EmailBackend


class UnverifiedSMTPEmailBackend(EmailBackend):
    """SMTP backend for development machines with broken local CA chains."""

    @property
    def ssl_context(self):
        return ssl._create_unverified_context()
