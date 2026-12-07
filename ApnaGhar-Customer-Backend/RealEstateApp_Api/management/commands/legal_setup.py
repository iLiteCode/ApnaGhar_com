"""Idempotent set-up / migration for Legal Management.

    python manage.py legal_setup --backup-dir /tmp/legal-backup [--dry-run] [--no-drafts]

1. writes a JSON backup of every legal collection (original and new) before anything changes
2. creates indexes
3. imports content from the ORIGINAL collections (never modified or deleted); content that was live stays live as version 1,
   marked as not yet legally reviewed
4. once only, adds the ApnaGhar starting drafts (status Draft) and inactive FAQ drafts for whatever does not exist yet"""
import os

from bson import json_util
from django.core.management.base import BaseCommand, CommandError
from bson import ObjectId

from RealEstateApp_Api import legal_center as lc
from RealEstateApp_Api import legal_drafts
from RealEstateApp_Api.admin_common import db, now
from RealEstateApp_Api.legal_sanitize import plain_text, sanitize

LEGACY = ('term_conditions', 'privacy_policy', 'about_us', 'faqs')


class Command(BaseCommand):
    help = 'Create Legal Management indexes, migrate existing legal content and add review drafts.'

    def add_arguments(self, parser):
        parser.add_argument('--backup-dir', required=False)
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument('--no-drafts', action='store_true')

    def handle(self, *args, **o):
        d = db()
        dry = o['dry_run']
        if not dry:
            if not o['backup_dir']:
                raise CommandError('--backup-dir is required (a backup is taken before any change).')
            os.makedirs(o['backup_dir'], exist_ok=True)
            stamp = now().strftime('%Y%m%d-%H%M%S')
            for name in LEGACY + lc.PRIVATE_HEADERS:
                rows = list(d[name].find())
                with open(os.path.join(o['backup_dir'], f'{stamp}-{name}.json'), 'w', encoding='utf-8') as fh:
                    fh.write(json_util.dumps(rows))
                self.stdout.write(f'backup {name}: {len(rows)} document(s)')
            lc.ensure_indexes(d)
            self.stdout.write('indexes ready')
        self.migrate(d, dry)
        if not o['no_drafts']:
            self.seed(d, dry)

    def migrate(self, d, dry):
        targets = {t: v[2] for t, v in lc.TYPES.items() if v[2]}
        targets['custom_faq-legacy'] = 'faqs'
        for t, collection in targets.items():
            rows = [r for r in d[collection].find() if plain_text(r.get('content'))]
            if not rows:
                self.stdout.write(f'migrate {collection}: nothing to import')
                continue
            if d.legal_documents.find_one({'document_type': t, 'language': 'en'}):
                self.stdout.write(f'migrate {collection}: {t} already exists, skipped')
                continue
            row = max(rows, key=lambda r: str(r.get('updated_at') or ''))
            self.stdout.write(f'migrate {collection}: importing {row["_id"]} as {t}' + (' (dry run)' if dry else ''))
            if dry:
                continue
            title, slug = (lc.TYPES[t][0], lc.TYPES[t][1]) if t in lc.TYPES else ('FAQ (previous content)', 'faq-legacy')
            doc = lc.new_document(t, 'en', title, slug, row['content'], actor='migration', origin='legacy')
            doc['migrated_from'] = f'{collection}:{row["_id"]}'
            doc['_id'] = ObjectId()
            if t in lc.TYPES:          # it was visible to the public before, so it stays visible, flagged as unreviewed
                effective = str(row.get('updated_at') or now())[:10]
                doc['effective_date'] = effective
                version = {'_id': ObjectId(), 'document_id': doc['_id'], 'document_type': t, 'version': 1, 'language': 'en', 'title': title, 'description': '',
                           'content': sanitize(row['content']), 'content_hash': lc.draft_hash(doc), 'change_summary': f'Imported from {collection}; not legally reviewed',
                           'material_change': False, 'review': None, 'created_by': 'migration', 'created_at': now(), 'effective_date': effective}
                d.legal_document_versions.insert_one(version)
                doc.update(status='published', version=1, published_version_id=version['_id'], published_hash=version['content_hash'], published_at=now(),
                           published_by='migration', publish_history=[{'version_id': version['_id'], 'published_at': now()}])
            d.legal_documents.insert_one(doc)

    def seed(self, d, dry):
        if d.legal_settings.find_one({'_id': 'seed'}):
            self.stdout.write('drafts: already added earlier, skipped')
            return
        from RealEstateApp_Api.site_config import values
        general = values()
        for t, (description, content) in legal_drafts.documents(general).items():
            if d.legal_documents.find_one({'$or': [{'document_type': t, 'language': 'en'}, {'slug': lc.TYPES[t][1], 'language': 'en'}]}):
                self.stdout.write(f'draft {t}: a document exists, not touched')
                continue
            self.stdout.write(f'draft {t}: added' + (' (dry run)' if dry else ''))
            if not dry:
                d.legal_documents.insert_one(lc.new_document(t, 'en', lc.TYPES[t][0], lc.TYPES[t][1], content, description, origin='generated'))
        if dry:
            return
        order = {}
        for category, question, answer in legal_drafts.faqs(general):
            if d.faq_items.find_one({'language': 'en', 'question': question}):
                continue
            order[category] = order.get(category, 0) + 1
            d.faq_items.insert_one({'question': question, 'answer': sanitize(f'<p>{answer}</p>'), 'category': category, 'language': 'en', 'order': order[category],
                                    'status': 'inactive', 'created_by': 'system', 'updated_by': 'system', 'created_at': now(), 'updated_at': now()})
        d.legal_settings.insert_one({'_id': 'seed', 'at': now()})
        self.stdout.write(f'FAQ drafts added as inactive: {sum(order.values())}')
