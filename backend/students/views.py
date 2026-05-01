from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter

from core.permissions import IsSuperAdminOrAdmin, IsTeacherOrAdmin, IsTeacherOrAdminOrParentReadOnly
from .models import Student, StudentDocument, AcademicHistory
from .serializers import (
    StudentListSerializer,
    StudentDetailSerializer,
    StudentCreateSerializer,
    StudentDocumentSerializer,
    AcademicHistorySerializer,
)


class StudentViewSet(viewsets.ModelViewSet):
    """
    Student management with role-based access:
    - Super Admin/Admin: Full access to all students
    - Teacher: View students in their classes only
    - Parent: View only their own children
    - Accountant: View all students (for fee management)
    """
    queryset = Student.objects.select_related("student_class", "donor").all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["status", "fee_status", "student_type", "gender", "is_orphan", "student_class"]
    search_fields = ["first_name", "last_name", "reg_no", "student_class__name"]
    ordering_fields = ["last_name", "first_name", "admission_date", "reg_no"]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_permissions(self):
        """
        Set permissions based on action:
        - Create/Update/Delete: Only admins
        - View: Admins, teachers (their classes), parents (their children), accountants
        """
        if self.action in ['create', 'destroy', 'promote']:
            return [IsSuperAdminOrAdmin()]
        elif self.action in ['update', 'partial_update']:
            return [IsSuperAdminOrAdmin()]
        return [IsTeacherOrAdminOrParentReadOnly()]

    def get_queryset(self):
        """
        Filter students based on user role.
        """
        user = self.request.user
        role = user.profile.role if hasattr(user, 'profile') else None

        if role in ['super_admin', 'admin', 'accountant']:
            # Admins and accountants see all students
            return Student.objects.select_related("student_class", "donor").all()
        
        elif role == 'teacher':
            # Teachers see students in their classes (homeroom + subject-assigned)
            from academics.models import Teacher, Class, TeacherAssignment
            try:
                teacher = Teacher.objects.get(email=user.email)
                homeroom_ids = set(Class.objects.filter(class_teacher=teacher).values_list('id', flat=True))
                assigned_ids = set(TeacherAssignment.objects.filter(teacher=teacher, status='active').values_list('student_class_id', flat=True))
                all_ids = homeroom_ids | assigned_ids
                return Student.objects.filter(
                    student_class_id__in=all_ids
                ).select_related("student_class", "donor")
            except Teacher.DoesNotExist:
                return Student.objects.none()
        
        elif role == 'parent':
            # Parents see only their own children
            return Student.objects.filter(
                parent__user=user
            ).select_related("student_class", "donor")
        
        # Default: no access
        return Student.objects.none()

    def get_serializer_class(self):
        if self.action == "list":
            return StudentListSerializer
        if self.action in ["create", "update", "partial_update"]:
            return StudentCreateSerializer
        return StudentDetailSerializer

    @action(detail=True, methods=["post"])
    def upload_document(self, request, pk=None):
        """Upload student document - Only admins."""
        if not (hasattr(request.user, 'profile') and 
                request.user.profile.role in ['super_admin', 'admin']):
            return Response(
                {"error": "Only administrators can upload documents."},
                status=status.HTTP_403_FORBIDDEN
            )
        student = self.get_object()
        serializer = StudentDocumentSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save(student=student)
        return Response(
            StudentDocumentSerializer(serializer.instance, context={"request": request}).data,
            status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["post"])
    def promote(self, request, pk=None):
        """
        Move student to a new class. Supports all movement types:
          - promotion:     move up (e.g. Form 1 → Form 2)
          - stream_change: same level different section (e.g. Form 1A → Form 1B)
          - repetition:    stay in same class (fail / attendance)
          - demotion:      move down (parent/school decision)
        Records the movement in AcademicHistory.
        Only admins can perform this action.
        """
        student = self.get_object()
        new_class_id = request.data.get("new_class")
        movement_type = request.data.get("movement_type", "promotion")
        reason = request.data.get("reason", "")
        academic_session = request.data.get("academic_session", "")
        term = request.data.get("term", "")

        VALID_MOVEMENTS = ["promotion", "stream_change", "repetition", "demotion"]
        if movement_type not in VALID_MOVEMENTS:
            return Response({"error": f"movement_type must be one of: {', '.join(VALID_MOVEMENTS)}"}, status=400)

        if not new_class_id:
            return Response({"error": "new_class is required"}, status=400)

        from academics.models import Class
        from .models import AcademicHistory
        from core.models import SchoolSettings

        try:
            new_class = Class.objects.get(pk=new_class_id)
        except Class.DoesNotExist:
            return Response({"error": "Class not found"}, status=404)

        # Resolve session/term if not provided
        if not academic_session or not term:
            cfg = SchoolSettings.objects.first()
            academic_session = academic_session or (cfg.academic_session if cfg else "2026")
            term = term or (cfg.current_term if cfg else "Term 3")

        old_class_name = student.class_name

        # Record academic history before moving
        try:
            from exams.models import ExamResult
            result = ExamResult.objects.filter(
                student=student,
                academic_session=academic_session,
                term=term,
            ).first()
            AcademicHistory.objects.update_or_create(
                student=student,
                term=term,
                academic_session=academic_session,
                defaults={
                    "position": result.position if result else 0,
                    "average": result.average if result else 0,
                    "grade": result.grade if result else "",
                    "division": result.division if result else "",
                    "previous_class": old_class_name,
                    "new_class": new_class.name,
                    "movement_type": movement_type,
                    "reason": reason,
                },
            )
        except Exception:
            pass  # History recording is best-effort; never block the move

        # Perform the move
        student.student_class = new_class
        if movement_type == "repetition":
            student.status = "active"
        elif movement_type == "demotion":
            student.status = "active"
        student.save()

        return Response({
            "detail": f"Student moved to {new_class.name} ({movement_type})",
            **StudentDetailSerializer(student).data,
        })


class AcademicHistoryViewSet(viewsets.ModelViewSet):
    """
    Academic history per student - Admins manage, teachers/parents can read their own.
    """
    queryset = AcademicHistory.objects.select_related("student").all()
    serializer_class = AcademicHistorySerializer
    permission_classes = [IsTeacherOrAdminOrParentReadOnly]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["student", "term", "academic_session"]
    ordering_fields = ["academic_session", "term"]
    ordering = ["-academic_session", "term"]

    def get_queryset(self):
        user = self.request.user
        role = getattr(getattr(user, 'profile', None), 'role', None)
        if role in ['super_admin', 'admin']:
            return AcademicHistory.objects.select_related("student").all()
        elif role == 'teacher':
            from academics.models import Teacher, Class, TeacherAssignment
            try:
                teacher = Teacher.objects.get(email=user.email)
                homeroom_ids = set(Class.objects.filter(class_teacher=teacher).values_list('id', flat=True))
                assigned_ids = set(TeacherAssignment.objects.filter(teacher=teacher, status='active').values_list('student_class_id', flat=True))
                all_ids = homeroom_ids | assigned_ids
                return AcademicHistory.objects.filter(
                    student__student_class_id__in=all_ids
                ).select_related("student")
            except Teacher.DoesNotExist:
                return AcademicHistory.objects.none()
        elif role == 'parent':
            return AcademicHistory.objects.filter(
                student__parent__user=user
            ).select_related("student")
        return AcademicHistory.objects.none()

    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [IsSuperAdminOrAdmin()]
        return [IsTeacherOrAdminOrParentReadOnly()]
