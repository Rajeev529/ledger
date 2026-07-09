import random
import string

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


def generate_otp():
    return ''.join(random.choices(string.digits, k=6))


class CustomUser(AbstractUser):
    """
    Custom user model. Login is by email + password.
    user_type tells the app whether this is an 'owner' (business/folder owner)
    or a 'customer' (pays into folders they've been invited to).
    """
    OWNER = 'owner'
    CUSTOMER = 'customer'
    USER_TYPE_CHOICES = [
        (OWNER, 'Owner'),
        (CUSTOMER, 'Customer'),
    ]

    email = models.EmailField(unique=True)
    user_type = models.CharField(max_length=10, choices=USER_TYPE_CHOICES)
    mobile = models.CharField(max_length=15)
    business_name = models.CharField(max_length=150, blank=True, null=True)  # relevant for owners
    upi_id = models.CharField(max_length=100, blank=True, null=True)
    profile_pic = models.ImageField(upload_to='profile_pics/', blank=True, null=True)  # store as jpeg, 300x300 px
    email_verified = models.BooleanField(default=False)
    theme = models.CharField(max_length=50, default='Default', blank=True)

    # Owner's own SMTP (so all outgoing customer emails come from the owner's
    # Gmail, not the platform's shared account — avoids shared sending limits).
    smtp_email = models.EmailField(blank=True, null=True)
    smtp_app_password_encrypted = models.TextField(blank=True, null=True)

    def set_smtp_app_password(self, raw_password):
        from .crypto_utils import encrypt_value
        self.smtp_app_password_encrypted = encrypt_value(raw_password)

    def get_smtp_app_password(self):
        from .crypto_utils import decrypt_value
        return decrypt_value(self.smtp_app_password_encrypted)

    def has_smtp_configured(self):
        return bool(self.smtp_email and self.smtp_app_password_encrypted)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    def __str__(self):
        return f"{self.email} ({self.user_type})"


class EmailOTP(models.Model):
    """One-time-password used for signup email verification and password reset."""
    email = models.EmailField()
    otp = models.CharField(max_length=6, default=generate_otp)
    created_at = models.DateTimeField(auto_now_add=True)
    is_used = models.BooleanField(default=False)

    def is_expired(self):
        return (timezone.now() - self.created_at).total_seconds() > 600  # 10 min validity

    def __str__(self):
        return f"OTP for {self.email}"


class Folder(models.Model):
    """
    A 'folder' is a billing group created by an owner - e.g. a PG, a gym,
    a set of coaching batches. Each folder has one billing type.
    """
    FIXED = 'fixed'
    FIXED_VARIABLE = 'fixed_variable'
    VARIABLE = 'variable'
    BILLING_TYPE_CHOICES = [
        (FIXED, 'Fixed Pay'),
        (FIXED_VARIABLE, 'Fixed + Variable'),
        (VARIABLE, 'Variable Pay'),
    ]

    owner = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='folders')
    name = models.CharField(max_length=150)
    billing_type = models.CharField(max_length=20, choices=BILLING_TYPE_CHOICES)

    # For FIXED_VARIABLE folders: define the variable field names up front, e.g.
    # ["Electricity Bill", "Mess Charges", "Utensils"]. Stored as JSON so it's fully dynamic.
    variable_field_names = models.JSONField(default=list, blank=True)

    # Set once when the folder is created. For FIXED, every customer pays this
    # exact amount (no per-invite fee entry). For FIXED_VARIABLE, this is the
    # base fixed portion for every customer. Can later be overridden per
    # customer from the folder's customer table — takes effect from the next
    # bill generated, past bills are untouched.
    default_fixed_fee = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    is_archived = models.BooleanField(default=False)
    archived_at = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return f"{self.name} ({self.owner.email})"


class Collaborator(models.Model):
    """A user given access to help manage a specific folder."""
    folder = models.ForeignKey(Folder, on_delete=models.CASCADE, related_name='collaborators')
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='collaborating_on')
    invited_email = models.EmailField()  # kept in case user hasn't signed up yet
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('folder', 'user')

    def __str__(self):
        return f"{self.user.email} -> {self.folder.name}"


class Membership(models.Model):
    """
    Represents a customer's invitation/relationship to a folder.
    Holds the agreed fee structure for that specific customer.
    """
    PENDING = 'pending'
    ACCEPTED = 'accepted'
    REJECTED = 'rejected'
    STATUS_CHOICES = [
        (PENDING, 'Pending'),
        (ACCEPTED, 'Accepted'),
        (REJECTED, 'Rejected'),
    ]

    folder = models.ForeignKey(Folder, on_delete=models.CASCADE, related_name='memberships')
    customer = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='memberships')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)

    # Fixed fee amount (used for FIXED and as the base for FIXED_VARIABLE)
    fixed_fee = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)

    # Variable fee amount (used for VARIABLE billing type only)
    variable_rate = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)

    invited_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(blank=True, null=True)
    is_removed = models.BooleanField(default=False)
    removed_at = models.DateTimeField(blank=True, null=True)
    leave_requested = models.BooleanField(default=False)
    leave_requested_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        unique_together = ('folder', 'customer')

    def __str__(self):
        return f"{self.customer.email} in {self.folder.name} [{self.status}]"


class Bill(models.Model):
    """A single month's invoice for a membership."""
    UNPAID = 'unpaid'
    PENDING_VERIFICATION = 'pending_verification'
    PAID = 'paid'
    STATUS_CHOICES = [
        (UNPAID, 'Unpaid'),
        (PENDING_VERIFICATION, 'Pending Verification'),
        (PAID, 'Paid'),
    ]

    membership = models.ForeignKey(Membership, on_delete=models.CASCADE, related_name='bills')
    month = models.DateField(help_text="Use the 1st of the billing month, e.g. 2026-07-01")

    fixed_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    variable_breakdown = models.JSONField(default=dict, blank=True)  # {"Electricity Bill": 500, "Mess": 1200}
    variable_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    total_due = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    status = models.CharField(max_length=25, choices=STATUS_CHOICES, default=UNPAID)
    payment_screenshot = models.ImageField(upload_to='payment_screenshots/', blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        unique_together = ('membership', 'month')
        ordering = ['-month']

    def save(self, *args, **kwargs):
        self.total_due = (self.fixed_amount or 0) + (self.variable_amount or 0)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.membership.customer.email} - {self.month} - {self.status}"


class Notification(models.Model):
    """In-app notification, e.g. 'you were added as a collaborator'."""
    recipient = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='notifications')
    message = models.CharField(max_length=255)
    link_name = models.CharField(max_length=100, blank=True, null=True)  # a url name to reverse, optional
    link_kwargs = models.JSONField(default=dict, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"To {self.recipient.email}: {self.message}"


class SimulatedClock(models.Model):
    """
    Singleton used ONLY for testing/demo: lets you fast-forward the
    'current billing month' from a control panel instead of waiting
    for a real month to pass.
    """
    current_month = models.DateField(default=timezone.now)

    @classmethod
    def get_current_month(cls):
        obj, _ = cls.objects.get_or_create(pk=1, defaults={'current_month': timezone.now().date().replace(day=1)})
        return obj.current_month.replace(day=1)

    @classmethod
    def advance_one_month(cls):
        obj, _ = cls.objects.get_or_create(pk=1, defaults={'current_month': timezone.now().date().replace(day=1)})
        year = obj.current_month.year + (obj.current_month.month // 12)
        month = (obj.current_month.month % 12) + 1
        obj.current_month = obj.current_month.replace(year=year, month=month, day=1)
        obj.save()
        return obj.current_month
