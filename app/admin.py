from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import CustomUser, Folder, Collaborator, Membership, Bill, EmailOTP


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    model = CustomUser
    list_display = ('email', 'user_type', 'business_name', 'email_verified', 'is_active')
    fieldsets = UserAdmin.fieldsets + (
        ('Extra Info', {'fields': ('user_type', 'mobile', 'business_name', 'upi_id', 'profile_pic', 'email_verified')}),
    )


admin.site.register(Folder)
admin.site.register(Collaborator)
admin.site.register(Membership)
admin.site.register(Bill)
admin.site.register(EmailOTP)
