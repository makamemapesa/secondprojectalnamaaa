from rest_framework.permissions import BasePermission


class IsSuperAdmin(BasePermission):
    """
    Permission check for Super Administrator role.
    Has full access to everything in the system.
    """
    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and hasattr(request.user, 'profile')
            and request.user.profile.role == 'super_admin'
        )


class IsSuperAdminOrAdmin(BasePermission):
    """
    Permission check for Super Admin or School Administrator.
    Used for student management, academic settings, etc.
    """
    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and hasattr(request.user, 'profile')
            and request.user.profile.role in ['super_admin', 'admin']
        )


class IsTeacher(BasePermission):
    """
    Permission check for Teacher role.
    Teachers can manage their own classes, attendance, marks, lesson plans.
    """
    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and hasattr(request.user, 'profile')
            and request.user.profile.role == 'teacher'
        )


class IsTeacherOrAdmin(BasePermission):
    """
    Permission for teachers and administrators.
    Used for academic operations like attendance, marks entry.
    """
    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and hasattr(request.user, 'profile')
            and request.user.profile.role in ['teacher', 'admin', 'super_admin']
        )


class IsAccountant(BasePermission):
    """
    Permission check for Accountant role.
    Accountants manage fees and payments only.
    """
    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and hasattr(request.user, 'profile')
            and request.user.profile.role == 'accountant'
        )


class IsAccountantOrAdmin(BasePermission):
    """
    Permission for accountants and administrators.
    Used for fee and payment management.
    """
    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and hasattr(request.user, 'profile')
            and request.user.profile.role in ['accountant', 'admin', 'super_admin']
        )


class IsParent(BasePermission):
    """
    Permission check for Parent role.
    Parents can only view their own children's data.
    """
    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and hasattr(request.user, 'profile')
            and request.user.profile.role == 'parent'
        )


class ReadOnly(BasePermission):
    """
    Permission for read-only access.
    Used for parents and students to view data without modification.
    """
    def has_permission(self, request, view):
        return request.method in ['GET', 'HEAD', 'OPTIONS']


class IsTeacherOrAdminOrParentReadOnly(BasePermission):
    """
    Combined permission: Teachers and Admins have full access, Parents can only read.
    """
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated and hasattr(request.user, 'profile')):
            return False
        
        role = request.user.profile.role
        
        # Teachers and admins have full access
        if role in ['teacher', 'admin', 'super_admin']:
            return True
        
        # Parents can only read
        if role == 'parent' and request.method in ['GET', 'HEAD', 'OPTIONS']:
            return True
        
        return False


class IsAccountantOrAdminOrParentReadOnly(BasePermission):
    """
    Combined permission: Accountants and Admins have full access, Parents can only read.
    """
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated and hasattr(request.user, 'profile')):
            return False
        
        role = request.user.profile.role
        
        # Accountants and admins have full access
        if role in ['accountant', 'admin', 'super_admin']:
            return True
        
        # Parents can only read
        if role == 'parent' and request.method in ['GET', 'HEAD', 'OPTIONS']:
            return True
        
        return False

