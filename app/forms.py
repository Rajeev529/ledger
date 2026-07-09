from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import CustomUser, Folder, Bill


class SignUpForm(UserCreationForm):
    email = forms.EmailField(required=True)
    user_type = forms.ChoiceField(choices=CustomUser.USER_TYPE_CHOICES)
    mobile = forms.CharField(max_length=15)
    business_name = forms.CharField(max_length=150, required=False)
    upi_id = forms.CharField(max_length=100, required=False)

    class Meta:
        model = CustomUser
        fields = ['email', 'user_type', 'mobile', 'business_name', 'upi_id', 'password1', 'password2']

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.username = self.cleaned_data['email']  # email doubles as username
        user.user_type = self.cleaned_data['user_type']
        user.mobile = self.cleaned_data['mobile']
        user.business_name = self.cleaned_data.get('business_name')
        user.upi_id = self.cleaned_data.get('upi_id')
        user.is_active = False  # activated only after OTP email verification
        if commit:
            user.save()
        return user


class ForgotPasswordEmailForm(forms.Form):
    email = forms.EmailField()


class ResetPasswordForm(forms.Form):
    otp = forms.CharField(max_length=6)
    new_password1 = forms.CharField(widget=forms.PasswordInput, label='New Password')
    new_password2 = forms.CharField(widget=forms.PasswordInput, label='Confirm New Password')

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('new_password1') != cleaned.get('new_password2'):
            raise forms.ValidationError('Passwords do not match.')
        return cleaned


class SignInForm(forms.Form):
    email = forms.EmailField()
    password = forms.CharField(widget=forms.PasswordInput)


class OTPVerifyForm(forms.Form):
    otp = forms.CharField(max_length=6)


class FolderCreateForm(forms.Form):
    name = forms.CharField(max_length=150)
    billing_type = forms.ChoiceField(choices=Folder.BILLING_TYPE_CHOICES)
    # Required for Fixed and Fixed+Variable — every customer pays this exact base amount.
    default_fixed_fee = forms.DecimalField(required=False, max_digits=10, decimal_places=2)
    # Comma separated variable field names, only shown/used for fixed_variable folders
    # e.g. "Electricity Bill, Mess Charges, Utensils"
    variable_field_names = forms.CharField(required=False)

    def clean_variable_field_names(self):
        raw = self.cleaned_data.get('variable_field_names', '')
        return [f.strip() for f in raw.split(',') if f.strip()]

    def clean(self):
        cleaned = super().clean()
        billing_type = cleaned.get('billing_type')
        if billing_type in (Folder.FIXED, Folder.FIXED_VARIABLE) and cleaned.get('default_fixed_fee') is None:
            raise forms.ValidationError('Fixed fee is required for this billing type.')
        return cleaned


class FolderEditForm(forms.Form):
    name = forms.CharField(max_length=150)
    default_fixed_fee = forms.DecimalField(required=False, max_digits=10, decimal_places=2)
    # Only used/shown for fixed_variable folders — lets owner add/remove variable
    # field names without changing the billing_type itself.
    variable_field_names = forms.CharField(required=False)

    def clean_variable_field_names(self):
        raw = self.cleaned_data.get('variable_field_names', '')
        return [f.strip() for f in raw.split(',') if f.strip()]


class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = ['first_name', 'mobile', 'profile_pic', 'upi_id']

    def clean_profile_pic(self):
        from .image_utils import compress_image_to_limit
        pic = self.cleaned_data.get('profile_pic')
        if pic and hasattr(pic, 'file'):
            return compress_image_to_limit(pic)
        return pic


class SMTPSettingsForm(forms.Form):
    smtp_email = forms.EmailField(required=True, help_text="Your Gmail address")
    smtp_app_password = forms.CharField(
        required=False, widget=forms.PasswordInput(render_value=False),
        help_text="16-character Gmail App Password (leave blank to keep the existing one)",
    )


class BillPaymentSubmitForm(forms.ModelForm):
    class Meta:
        model = Bill
        fields = ['payment_screenshot']

    def clean_payment_screenshot(self):
        from .image_utils import compress_image_to_limit
        screenshot = self.cleaned_data.get('payment_screenshot')
        if screenshot and hasattr(screenshot, 'file'):
            return compress_image_to_limit(screenshot)
        return screenshot
