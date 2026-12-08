"""Idempotent, additive migration for Staff Admin management.

    python manage.py staff_setup [--dry-run]

Creates the indexes and an EMPTY-permission profile for every existing staff account that has none. It never changes a user, a password,
a role flag or any other collection."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from RealEstateApp_Api import rbac
from RealEstateApp_Api.staff_admin import ensure_indexes


class Command(BaseCommand):
    help = 'Create Staff Admin indexes and profiles for existing staff accounts.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **o):
        dry = o['dry_run']
        if not dry:
            ensure_indexes()
            self.stdout.write('indexes ready')
        for user in get_user_model().objects.all():
            if not user.is_staff or user.is_superuser or rbac.profile_of(user.pk):
                continue
            self.stdout.write(f'profile for staff account "{user.username}" (id {user.pk}): no permissions' + (' (dry run)' if dry else ''))
            if dry:
                continue
            profile = {'_id': user.pk, 'mobile': '', 'department': '', 'designation': '', 'permissions': [], 'permission_version': 1, 'must_change_password': False,
                       'created_by': 'migration', 'created_at': rbac.now(), 'updated_by': 'migration', 'updated_at': rbac.now(), 'deleted_at': None}
            if user.email:
                profile['email_lower'] = user.email.lower()
            rbac.db().staff_profiles.insert_one(profile)
