"""Data migration for unique mobile / e-mail. Dry run by default; --apply stores users.mobile_key / users.email_key and the unique indexes.
Idempotent. Nothing but those two derived fields is written: no account is deleted, merged, blocked or edited."""
from django.core.management.base import BaseCommand, CommandError

from RealEstateApp_Api import identity


class Command(BaseCommand):
    help = 'Report duplicate mobile numbers / e-mail addresses and store the unique identity keys.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true')

    def handle(self, *args, **options):
        groups = identity.duplicate_groups()
        for g in groups:                    # values are masked: this output ends up in logs
            value = g['value']
            shown = f'{value[:2]}***' if g['kind'] == 'email' else f'******{value[-4:]}'
            self.stdout.write(f"duplicate {g['kind']} {shown}: accounts {', '.join(g['user_ids'])}")
        self.stdout.write(f'{len(groups)} duplicate identity group(s)')
        if not options['apply']:
            self.stdout.write(f'dry run: {len(identity.planned_keys())} account(s) would get or lose a key. Use --apply to store them.')
            return
        changed = identity.sync_keys()
        names = set(identity.users().index_information())
        missing = [n for n in identity.INDEXES.values() if n not in names]
        if missing:
            raise CommandError(f'unique index missing: {", ".join(missing)}')
        self.stdout.write(f'keys updated on {changed} account(s); unique indexes present')
