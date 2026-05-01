from django.db.models import Count, Q
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver


def _sync_attendance(date, student_class):
    """Recompute the class-level Attendance aggregate for a given date+class."""
    from .models import Attendance, StudentAttendance

    agg = StudentAttendance.objects.filter(
        date=date, student_class=student_class
    ).aggregate(
        present=Count("id", filter=Q(status="present")),
        absent=Count("id", filter=Q(status="absent")),
        late=Count("id", filter=Q(status="late")),
    )

    Attendance.objects.update_or_create(
        date=date,
        student_class=student_class,
        defaults={
            "present": agg["present"] or 0,
            "absent":  agg["absent"]  or 0,
            "late":    agg["late"]    or 0,
        },
    )


@receiver(post_save, sender="academics.StudentAttendance")
def sync_attendance_on_save(sender, instance, **kwargs):
    _sync_attendance(instance.date, instance.student_class)


@receiver(post_delete, sender="academics.StudentAttendance")
def sync_attendance_on_delete(sender, instance, **kwargs):
    _sync_attendance(instance.date, instance.student_class)
