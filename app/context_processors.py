from .models import Notification, Bill, Folder, Membership


def sidebar_counts(request):
    """Provides badge counts for sidebar links: notifications, payment queue,
    archive, pending invites sent, and pending leave requests (owner side)."""
    if not request.user.is_authenticated:
        return {}

    counts = {
        'unread_notifs_count': Notification.objects.filter(recipient=request.user, is_read=False).count(),
    }

    if request.user.user_type == 'owner':
        folder_ids = Folder.objects.filter(owner=request.user).values_list('id', flat=True)
        counts['payment_queue_count'] = Bill.objects.filter(
            membership__folder_id__in=folder_ids, status=Bill.PENDING_VERIFICATION, membership__is_removed=False
        ).count()
        counts['archive_count'] = (
            Folder.objects.filter(owner=request.user, is_archived=True).count()
            + Membership.objects.filter(folder__owner=request.user, folder__is_archived=False, is_removed=True).count()
        )
        counts['pending_invites_count'] = Membership.objects.filter(
            folder__owner=request.user, status=Membership.PENDING, is_removed=False
        ).count()
        counts['pending_leave_count'] = Membership.objects.filter(
            folder__owner=request.user, leave_requested=True, is_removed=False
        ).count()

    return counts
