"""Legal Management: documents, immutable published versions, review workflow, FAQ, acceptances, permissions and audit.

Collections (all new; the four original collections term_conditions / privacy_policy / faqs / about_us are only ever READ):
  legal_documents           one per (document_type, language): the editable draft and a pointer to the live version
  legal_document_versions   immutable snapshots, written once when a document is published
  legal_acceptances         who accepted which exact version, when and how
  legal_audit_logs          every administrative action
  legal_settings            module settings and explicit staff permissions
  faq_items                 categorised questions and answers

Publishing needs: a legal review approval of exactly the current draft, no unfilled "[ADMIN INPUT REQUIRED: ...]" placeholder and
an effective date. Editing a draft after approval cancels the approval."""
import hashlib
import json
import logging
import re
from datetime import datetime, timedelta

from bson import ObjectId
from django.utils.cache import add_never_cache_headers
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import DuplicateKeyError
from rest_framework.response import Response

from .admin_common import AdminView, PublicView, Refused, aware, customer, db, iso, now, oid, ok, paginate, text, truthy, admin_name, admins
from .config_manager import _ip
from .legal_sanitize import plain_text, sanitize

log = logging.getLogger('apnaghar.legal')

LANGUAGES = {'en': 'English', 'mr': 'Marathi', 'hi': 'Hindi'}
# key: (title, slug, legacy collection)
TYPES = {
    'terms': ('Terms & Conditions', 'terms-conditions', 'term_conditions'),
    'privacy': ('Privacy Policy', 'privacy-policy', 'privacy_policy'),
    'refund': ('Refund Policy', 'refund-policy', None),
    'cancellation': ('Cancellation Policy', 'cancellation-policy', None),
    'cookies': ('Cookie Policy', 'cookies-policy', None),
    'disclaimer': ('Disclaimer', 'disclaimer', None),
    'listing_guidelines': ('Property Listing Guidelines', 'listing-guidelines', None),
    'builder_policy': ('Builder & Developer Policy', 'builder-policy', None),
    'safety': ('Safety & Security Guidelines', 'safety-guidelines', None),
    'grievance': ('Grievance Redressal Policy', 'grievance-redressal', None),
    'about': ('About Us', 'about-us', 'about_us'),
}
SIGNUP_TYPES = ('terms', 'privacy')
FAQ_CATEGORIES = ('General Information', 'Account Registration', 'Email and Mobile Login', 'Property Search', 'Property Posting', 'Buyers and Tenants',
                  'Owners', 'Builders and Developers', 'Subscription Plans', 'Payments and Refunds', 'Virtual Tours', 'Privacy and Security', 'Customer Support')
PERMISSIONS = ('legal.view', 'legal.create', 'legal.edit', 'legal.publish', 'legal.archive', 'legal.restore', 'legal.view_acceptance', 'legal.manage_settings')
PLACEHOLDER = re.compile(r'\[ADMIN INPUT REQUIRED:?[^\]]*\]')
SUPERSEDED_GRACE = timedelta(hours=1)          # a version replaced while somebody was filling the sign-up form is still what they were shown
DEFAULT_SETTINGS = {'enforce_signup_acceptance': True, 'review_reminder_days': 30}
PRIVATE_HEADERS = ('legal_documents', 'legal_document_versions', 'legal_acceptances', 'legal_audit_logs', 'legal_settings', 'faq_items')


# ------------------------------------------------------------------ storage ------------------------------------------------------------
def ensure_indexes(d=None):
    d = d if d is not None else db()
    d.legal_documents.create_index([('document_type', ASCENDING), ('language', ASCENDING)], unique=True, name='uq_type_language')
    d.legal_documents.create_index([('slug', ASCENDING), ('language', ASCENDING)], unique=True, name='uq_slug_language')
    d.legal_documents.create_index([('status', ASCENDING), ('updated_at', DESCENDING)], name='ix_status_updated')
    d.legal_document_versions.create_index([('document_id', ASCENDING), ('version', ASCENDING)], unique=True, name='uq_document_version')
    d.legal_document_versions.create_index([('document_type', ASCENDING), ('language', ASCENDING), ('created_at', DESCENDING)], name='ix_type_history')
    d.legal_acceptances.create_index([('user_id', ASCENDING), ('document_version_id', ASCENDING)], unique=True, name='uq_user_version')
    d.legal_acceptances.create_index([('accepted_at', DESCENDING)], name='ix_accepted_at')
    d.legal_audit_logs.create_index([('at', DESCENDING)], name='ix_at')
    d.faq_items.create_index([('language', ASCENDING), ('status', ASCENDING), ('category', ASCENDING), ('order', ASCENDING)], name='ix_public_order')


def settings_values():
    row = db().legal_settings.find_one({'_id': 'main'}) or {}
    return {k: row.get(k, v) for k, v in DEFAULT_SETTINGS.items()}


def log_action(request, action, doc=None, detail='', success=True):
    u = getattr(request, 'user', None)
    try:
        db().legal_audit_logs.insert_one({
            'at': now(), 'actor_id': str(getattr(u, 'pk', '') or ''), 'actor': str(getattr(u, 'username', '') or ''), 'action': action,
            'document_id': str(doc['_id']) if doc and doc.get('_id') else '', 'document_type': (doc or {}).get('document_type', ''),
            'language': (doc or {}).get('language', ''), 'detail': str(detail)[:500], 'ok': bool(success), 'ip': _ip(request) if request is not None else ''})
    except Exception as e:     # noqa: BLE001 - an audit failure must not hide the real outcome
        log.error('legal audit write failed: %s', type(e).__name__)


def permissions_of(user):
    if not (user and user.is_authenticated and user.is_active and user.is_staff):
        return []
    if user.is_superuser:
        return list(PERMISSIONS)
    row = db().legal_settings.find_one({'_id': f'perm:{user.pk}'}) or {}
    return [p for p in PERMISSIONS if p in (row.get('permissions') or [])]


def content_hash(title, description, content, effective_date):
    return hashlib.sha256(json.dumps([title, description, content, effective_date], ensure_ascii=False).encode('utf-8')).hexdigest()


def draft_hash(doc):
    return content_hash(doc.get('title', ''), doc.get('description', ''), doc.get('draft_content', ''), doc.get('effective_date', ''))


def placeholders(doc):
    return sorted(set(PLACEHOLDER.findall(plain_text(doc.get('title', '') + ' ' + doc.get('description', '') + ' ' + doc.get('draft_content', '')))))


def _date(value, field, errors):
    v = text(value, 10)
    if not v:
        return ''
    try:
        datetime.strptime(v, '%Y-%m-%d')
    except ValueError:
        errors[field] = 'Enter a date as YYYY-MM-DD.'
    return v


def _slug(value):
    return re.sub(r'-{2,}', '-', re.sub(r'[^a-z0-9]+', '-', str(value or '').lower())).strip('-')[:80]


def new_document(document_type, language, title, slug, content='', description='', actor='system', origin='manual'):
    stamp = now()
    return {'document_type': document_type, 'language': language, 'title': title, 'slug': slug, 'description': description, 'draft_content': sanitize(content),
            'status': 'draft', 'review_status': 'not_reviewed', 'review': None, 'version': 0, 'published_version_id': None, 'published_hash': '',
            'effective_date': '', 'review_date': '', 'revision': 1, 'origin': origin, 'publish_history': [], 'reacceptance_since': None,
            'created_by': actor, 'updated_by': actor, 'published_by': '', 'created_at': stamp, 'updated_at': stamp, 'published_at': None, 'archived_at': None}


def public_doc(doc, full=False):
    """Admin representation."""
    pending = doc.get('status') == 'published' and draft_hash(doc) != doc.get('published_hash')
    missing = placeholders(doc)
    review = doc.get('review') or None
    out = {'id': str(doc['_id']), 'document_type': doc['document_type'], 'is_custom': doc['document_type'] not in TYPES, 'language': doc['language'],
           'title': doc['title'], 'slug': doc['slug'], 'description': doc.get('description', ''), 'status': doc['status'],
           'review_status': doc.get('review_status', 'not_reviewed'), 'version': doc.get('version', 0), 'has_unpublished_changes': pending,
           'effective_date': doc.get('effective_date', ''), 'review_date': doc.get('review_date', ''), 'revision': doc.get('revision', 1),
           'origin': doc.get('origin', 'manual'), 'missing_inputs': len(missing), 'word_count': len(plain_text(doc.get('draft_content', '')).split()),
           'created_by': doc.get('created_by', ''), 'updated_by': doc.get('updated_by', ''), 'published_by': doc.get('published_by', ''),
           'created_at': iso(doc.get('created_at')), 'updated_at': iso(doc.get('updated_at')), 'published_at': iso(doc.get('published_at')),
           'archived_at': iso(doc.get('archived_at'))}
    if full:
        out.update(content=doc.get('draft_content', ''), placeholders=missing,
                   review=None if not review else {**review, 'at': iso(review.get('at'))},
                   published_version_id=str(doc.get('published_version_id') or ''))
    return out


def version_row(v, full=False):
    out = {'id': str(v['_id']), 'document_id': str(v['document_id']), 'document_type': v['document_type'], 'version': v['version'], 'language': v['language'],
           'title': v['title'], 'change_summary': v.get('change_summary', ''), 'created_by': v.get('created_by', ''), 'created_at': iso(v.get('created_at')),
           'effective_date': v.get('effective_date', ''), 'content_hash': v.get('content_hash', ''), 'material_change': bool(v.get('material_change')),
           'legal_reviewer': (v.get('review') or {}).get('reviewer_name', '')}
    if full:
        out.update(content=v.get('content', ''), description=v.get('description', ''))
    return out


# ------------------------------------------------------------------ public reading -----------------------------------------------------
def _lang(value):
    v = str(value or 'en').strip().lower()[:2]
    return v if v in LANGUAGES else 'en'


def published(language, document_type=None, slug=None):
    """(document, version, is_fallback) for the requested language, else the English publication. Drafts are never returned."""
    q = {'status': 'published'}
    if document_type:
        q['document_type'] = document_type
    else:
        q['slug'] = slug
    for lang in dict.fromkeys([language, 'en']):
        doc = db().legal_documents.find_one({**q, 'language': lang})
        if doc is None and slug and lang != language:
            any_lang = db().legal_documents.find_one({'slug': slug})
            doc = db().legal_documents.find_one({'document_type': any_lang['document_type'], 'language': lang, 'status': 'published'}) if any_lang else None
        if doc and doc.get('published_version_id'):
            v = db().legal_document_versions.find_one({'_id': doc['published_version_id']})
            if v:
                return doc, v, lang != language
    return None, None, False


def public_page(doc, v, language, fallback):
    return {'document_type': doc['document_type'], 'slug': doc['slug'], 'language': v['language'], 'requested_language': language, 'is_fallback': fallback,
            'title': v['title'], 'description': v.get('description', ''), 'content': v['content'], 'version': v['version'], 'version_id': str(v['_id']),
            'effective_date': v.get('effective_date', ''), 'last_updated': iso(v.get('created_at'))}


def public_list(language):
    rows = {}
    for doc in db().legal_documents.find({'status': 'published'}):
        t = doc['document_type']
        if doc['language'] not in (language, 'en') or (t in rows and rows[t]['language'] == language):
            continue
        v = db().legal_document_versions.find_one({'_id': doc.get('published_version_id')})
        if v:
            rows[t] = {k: val for k, val in public_page(doc, v, language, doc['language'] != language).items() if k != 'content'}
    order = list(TYPES)
    return sorted(rows.values(), key=lambda r: (order.index(r['document_type']) if r['document_type'] in order else 99, r['title']))


def public_faqs(language):
    for lang in dict.fromkeys([language, 'en']):
        rows = list(db().faq_items.find({'language': lang, 'status': 'active'}).sort([('order', 1), ('created_at', 1)]))
        if rows:
            rows.sort(key=lambda r: FAQ_CATEGORIES.index(r['category']) if r['category'] in FAQ_CATEGORIES else 99)
            return [{'id': str(r['_id']), 'question': r['question'], 'answer': r['answer'], 'category': r['category']} for r in rows], lang, lang != language
    return [], language, False


def legacy_payload(document_type, language='en'):
    """Response body of the original get-term-conditions / get-privacy-policy / get-about-us / get-faqs routes (website + mobile app).
    HTTP is always 200: the previous 204 'No data found' carried no body, so every client failed while parsing it."""
    language = _lang(language)
    rows = []
    if document_type == 'faq':
        items, _, _ = public_faqs(language)
        if items:
            html = ''.join(f"<h3>{_esc(i['question'])}</h3>{i['answer']}" for i in items)
            rows = [{'_id': items[0]['id'], 'content': html, 'created_at': None, 'updated_at': None}]
        collection = 'faqs'
    else:
        doc, v, _ = published(language, document_type=document_type)
        if v:
            rows = [{'_id': str(doc['_id']), 'content': v['content'], 'created_at': iso(doc.get('created_at')), 'updated_at': iso(v.get('created_at'))}]
        collection = TYPES[document_type][2]
    if not rows:        # content written before this module (kept untouched in its original collection)
        rows = [{'_id': str(r['_id']), 'content': sanitize(r['content']), 'created_at': iso(r.get('created_at')), 'updated_at': iso(r.get('updated_at'))}
                for r in db()[collection].find() if str(r.get('content') or '').strip()]
    return {'status': 1 if rows else 0, 'message' if rows else 'msg': 'fetched successfully' if rows else 'No data found', 'data': rows}


def _esc(v):
    from html import escape
    return escape(str(v or ''), quote=False)


# ------------------------------------------------------------------ acceptance ---------------------------------------------------------
def signup_requirements(language):
    out = []
    for t in SIGNUP_TYPES:
        doc, v, fallback = published(language, document_type=t)
        if v:
            out.append({'document_type': t, 'title': v['title'], 'slug': doc['slug'], 'version': v['version'], 'version_id': str(v['_id']),
                        'language': v['language'], 'is_fallback': fallback})
    return out


def _payload(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def _was_shown(version, document_type):
    """The version a client claims to have shown: live now, or replaced within the grace period."""
    doc = db().legal_documents.find_one({'_id': version['document_id'], 'document_type': document_type, 'status': 'published'})
    if not doc:
        return False
    if doc.get('published_version_id') == version['_id']:
        return True
    history = doc.get('publish_history') or []
    for i, h in enumerate(history[:-1]):
        if h['version_id'] == version['_id']:
            replaced = aware(history[i + 1]['published_at'])
            return bool(replaced and now() - replaced <= SUPERSEDED_GRACE)
    return False


def check_signup(raw, enforce=None):
    """-> (snapshot list to record, None) or (None, (code, message)).
    Only published documents can be required: with nothing published there is no version a person could have agreed to."""
    required = [t for t in SIGNUP_TYPES if db().legal_documents.find_one({'document_type': t, 'status': 'published'}, {'_id': 1})]
    if not required:
        return [], None
    enforce = settings_values()['enforce_signup_acceptance'] if enforce is None else enforce
    data = _payload(raw)
    accepted = data.get('accepted') is True or str(data.get('accepted')).lower() == 'true'
    ids = [oid(x) for x in (data.get('versions') if isinstance(data.get('versions'), list) else [])[:10]]
    versions = list(db().legal_document_versions.find({'_id': {'$in': [i for i in ids if i]}})) if accepted else []
    snapshot, missing = [], []
    for t in required:
        hit = next((v for v in versions if v['document_type'] == t and _was_shown(v, t)), None)
        if hit:
            snapshot.append({'document_id': str(hit['document_id']), 'document_version_id': str(hit['_id']), 'document_type': t,
                             'version': hit['version'], 'language': hit['language'], 'accepted_at': now()})
        else:
            missing.append(t)
    if missing and enforce:
        if not accepted:
            return None, ('legal_acceptance_required', "Please accept ApnaGhar's Terms & Conditions and Privacy Policy to continue.")
        return None, ('legal_version_changed', 'Our policies were updated. Please reload the page, review the current Terms & Conditions and Privacy Policy and accept them again.')
    return snapshot, None


def record_acceptances(user_id, snapshot, method):
    saved = 0
    for s in snapshot or []:
        row = {**s, 'user_id': str(user_id), 'acceptance_method': method, 'accepted_at': s.get('accepted_at') or now()}
        try:
            db().legal_acceptances.insert_one(row)
            saved += 1
        except DuplicateKeyError:
            pass
        except Exception as e:     # noqa: BLE001 - the account exists already; the gap is visible in the log and the user is asked again if required
            log.error('acceptance write failed: %s', type(e).__name__)
    return saved


def pending_reacceptance(user_id, language):
    out = []
    for t in SIGNUP_TYPES:
        since = [aware(d['reacceptance_since']) for d in db().legal_documents.find({'document_type': t, 'status': 'published'}) if d.get('reacceptance_since')]
        if not since:
            continue
        floor = max(since)
        rows = db().legal_acceptances.find({'user_id': str(user_id), 'document_type': t})
        if any(aware(r['accepted_at']) >= floor - timedelta(seconds=1) or _is_current(r) for r in rows):
            continue
        doc, v, fallback = published(language, document_type=t)
        if v:
            out.append({'document_type': t, 'title': v['title'], 'slug': doc['slug'], 'version': v['version'], 'version_id': str(v['_id']),
                        'language': v['language'], 'is_fallback': fallback, 'change_summary': v.get('change_summary', '')})
    return out


def _is_current(acceptance):
    d = db().legal_documents.find_one({'_id': oid(acceptance['document_id']), 'status': 'published'})
    return bool(d and str(d.get('published_version_id')) == acceptance['document_version_id'])


# ------------------------------------------------------------------ public views -------------------------------------------------------
class _LegalPublic(PublicView):
    def get(self, request):
        return self._safe(request, request.query_params)

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        add_never_cache_headers(response)          # a publication is visible on the next request
        return response


class PublicDocumentsView(_LegalPublic):
    def run(self, request, d):
        return Response({'status': 1, 'documents': public_list(_lang(d.get('language')))})


class PublicDocumentView(_LegalPublic):
    def run(self, request, d):
        t, slug = text(d.get('type'), 90), text(d.get('slug'), 90)
        if not t and not slug:
            raise Refused('Choose a document.')
        language = _lang(d.get('language'))
        doc, v, fallback = published(language, document_type=t or None, slug=slug or None)
        if v is None:
            raise Refused('This document has not been published yet.', 404, 'not_published')
        return Response({'status': 1, 'document': public_page(doc, v, language, fallback)})


class PublicFaqsView(_LegalPublic):
    def run(self, request, d):
        items, lang, fallback = public_faqs(_lang(d.get('language')))
        return Response({'status': 1, 'faqs': items, 'language': lang, 'is_fallback': fallback, 'categories': list(FAQ_CATEGORIES)})


class SignupRequirementsView(_LegalPublic):
    def run(self, request, d):
        return Response({'status': 1, 'required': signup_requirements(_lang(d.get('language')))})


class PendingAcceptanceView(_LegalPublic):
    def run(self, request, d):
        u = customer(d.get('user_id'))
        if u is None:
            raise Refused('Account not found.', 404, 'user_not_found')
        return Response({'status': 1, 'pending': pending_reacceptance(u._id, _lang(d.get('language')))})


class AcceptPoliciesView(_LegalPublic):
    """Re-acceptance by an existing customer, only for policies the administrator flagged."""
    def get(self, request):
        return Response({'status': 0, 'msg': 'Method not allowed.'}, status=405)

    def run(self, request, d):
        u = customer(d.get('user_id'))
        if u is None:
            raise Refused('Account not found.', 404, 'user_not_found')
        language = _lang(d.get('language'))
        pending = pending_reacceptance(u._id, language)
        if not pending:
            return Response({'status': 1, 'pending': [], 'recorded': 0})
        data = _payload(d.get('legal_acceptance'))
        if data.get('accepted') is not True:
            raise Refused('Please tick the box to accept the updated policies.', 400, 'legal_acceptance_required')
        ids = {str(x) for x in (data.get('versions') if isinstance(data.get('versions'), list) else [])}
        if any(p['version_id'] not in ids for p in pending):
            raise Refused('Our policies were updated again. Please review the current version.', 409, 'legal_version_changed')
        snapshot = []
        for p in pending:
            v = db().legal_document_versions.find_one({'_id': oid(p['version_id'])})
            snapshot.append({'document_id': str(v['document_id']), 'document_version_id': str(v['_id']), 'document_type': v['document_type'],
                             'version': v['version'], 'language': v['language'], 'accepted_at': now()})
        n = record_acceptances(u._id, snapshot, 'reacceptance_prompt')
        return Response({'status': 1, 'recorded': n, 'pending': pending_reacceptance(u._id, language)})


# ------------------------------------------------------------------ admin views --------------------------------------------------------
class _Legal(AdminView):
    perm = 'legal.view'

    def check(self, request):
        self.perms = permissions_of(request.user)
        if self.perm and self.perm not in self.perms:
            log_action(request, 'permission_denied', detail=f'{type(self).__name__} needs {self.perm}', success=False)
            raise Refused('You do not have permission to do this in Legal Management.', 403, 'forbidden')

    def need(self, perm):
        if perm not in self.perms:
            raise Refused('You do not have permission to do this in Legal Management.', 403, 'forbidden')

    @staticmethod
    def doc(d):
        doc = db().legal_documents.find_one({'_id': oid(d.get('id'))}) if oid(d.get('id')) else None
        if doc is None:
            raise Refused('Document not found.', 404, 'not_found')
        return doc

    @staticmethod
    def write(doc, d, changes, extra=None):
        """Compare-and-set on `revision`: two administrators can never overwrite each other silently."""
        try:
            revision = int(d.get('revision'))
        except (TypeError, ValueError):
            raise Refused('Reload the document before saving.', 409, 'stale')
        update = {'$set': changes, '$inc': {'revision': 1}, **(extra or {})}
        if db().legal_documents.update_one({'_id': doc['_id'], 'revision': revision}, update).modified_count != 1:
            raise Refused('Someone else changed this document. Reload it before saving, so their work is not overwritten.', 409, 'stale')
        return db().legal_documents.find_one({'_id': doc['_id']})


class MeView(_Legal):
    perm = None

    def run(self, request, d):
        return ok('OK', permissions=self.perms, all_permissions=list(PERMISSIONS), is_superuser=bool(request.user.is_superuser),
                  types=[{'key': k, 'title': t[0], 'slug': t[1]} for k, t in TYPES.items()], languages=LANGUAGES, faq_categories=list(FAQ_CATEGORIES))


class DashboardView(_Legal):
    def run(self, request, d):
        docs = list(db().legal_documents.find())
        live = [x for x in docs if x['status'] != 'archived']
        horizon = (now() + timedelta(days=int(settings_values()['review_reminder_days']))).strftime('%Y-%m-%d')

        def reason(x):
            if x.get('review_status') == 'in_review':
                return 'Waiting for legal review'
            if x.get('review_status') == 'changes_requested':
                return 'Reviewer requested changes'
            if x.get('review_date') and x['review_date'] <= horizon:
                return f"Review date {x['review_date']}"
            if public_doc(x)['has_unpublished_changes']:
                return 'Unpublished changes'
            if x['status'] == 'draft' and x.get('review_status') == 'not_reviewed':
                return 'New draft, not yet reviewed'
            return ''
        newest = sorted(docs, key=lambda x: aware(x['updated_at']), reverse=True)
        pubs = sorted((x for x in live if x['status'] == 'published'), key=lambda x: aware(x['published_at']), reverse=True)
        needing = [{**public_doc(x), 'reason': reason(x)} for x in newest if x['status'] != 'archived' and reason(x)]
        last = next((x for x in newest if x.get('updated_by') not in ('', 'system', None)), None)
        stats = {'total': len(docs), 'published': sum(x['status'] == 'published' for x in docs), 'draft': sum(x['status'] == 'draft' for x in docs),
                 'archived': sum(x['status'] == 'archived' for x in docs), 'pending_review': sum(x.get('review_status') == 'in_review' for x in live),
                 'acceptances': db().legal_acceptances.count_documents({}), 'versions': db().legal_document_versions.count_documents({}),
                 'faqs_active': db().faq_items.count_documents({'status': 'active'}), 'faqs_total': db().faq_items.count_documents({})}
        return ok('OK', stats=stats, recent=[public_doc(x) for x in newest[:6]], recently_published=[public_doc(x) for x in pubs[:5]],
                  needs_review=needing[:12], last_editor=None if not last else {'name': last['updated_by'], 'at': iso(last['updated_at']), 'title': last['title']})


class ListView(_Legal):
    def run(self, request, d):
        q = {}
        if d.get('status') in ('draft', 'published', 'archived'):
            q['status'] = d['status']
        if d.get('language') in LANGUAGES:
            q['language'] = d['language']
        if d.get('document_type'):
            q['document_type'] = text(d['document_type'], 90)
        if d.get('review_status') in ('not_reviewed', 'in_review', 'approved', 'changes_requested'):
            q['review_status'] = d['review_status']
        rows = list(db().legal_documents.find(q).sort('updated_at', -1))
        s = text(d.get('search'), 80).lower()
        if s:
            rows = [r for r in rows if s in f"{r['title']} {r['slug']} {r.get('description', '')} {plain_text(r.get('draft_content', ''))}".lower()]
        page, meta = paginate(rows, d, 25)
        return ok('OK', documents=[public_doc(r) for r in page], meta=meta)


class DetailView(_Legal):
    """By id, or by type + language. A type that has no document yet is a normal answer (document: null), not an error."""
    def run(self, request, d):
        if d.get('id'):
            doc = self.doc(d)
        else:
            t = text(d.get('document_type'), 90)
            if not t:
                raise Refused('Choose a document.')
            doc = db().legal_documents.find_one({'document_type': t, 'language': _lang(d.get('language'))})
        siblings = []
        t = doc['document_type'] if doc else text(d.get('document_type'), 90)
        for x in db().legal_documents.find({'document_type': t}):
            siblings.append({'id': str(x['_id']), 'language': x['language'], 'status': x['status'], 'version': x.get('version', 0)})
        return ok('OK', document=public_doc(doc, full=True) if doc else None, languages=siblings)


class CreateView(_Legal):
    perm = 'legal.create'

    def run(self, request, d):
        language = text(d.get('language'), 2) or 'en'
        errors = {}
        if language not in LANGUAGES:
            errors['language'] = 'Choose English, Marathi or Hindi.'
        t = text(d.get('document_type'), 90)
        source = None
        if t and t != 'custom':
            if t in TYPES:
                title, slug = text(d.get('title'), 150) or TYPES[t][0], TYPES[t][1]
            else:
                source = db().legal_documents.find_one({'document_type': t})
                if not source:
                    errors['document_type'] = 'Unknown document type.'
                title, slug = text(d.get('title'), 150) or (source or {}).get('title', ''), (source or {}).get('slug', '')
        else:
            title = text(d.get('title'), 150)
            slug = _slug(d.get('slug') or title)
            if not title:
                errors['title'] = 'Enter a title.'
            if not slug:
                errors['slug'] = 'Enter a slug using letters and numbers.'
            elif slug in {x[1] for x in TYPES.values()} or db().legal_documents.find_one({'slug': slug}):
                errors['slug'] = 'This slug is already in use.'
            t = f'custom_{slug}'
        if errors:
            raise Refused('Please correct the highlighted fields.', errors=errors)
        existing = db().legal_documents.find_one({'document_type': t, 'language': language})
        if existing:
            msg = 'This document is archived. Restore it instead of creating a new one.' if existing['status'] == 'archived' else 'This document already exists in this language.'
            raise Refused(msg, 409, 'exists')
        content = str(d.get('content') or '')
        if truthy(d.get('copy_english')) and language != 'en':
            base = db().legal_documents.find_one({'document_type': t, 'language': 'en'})
            if base:
                content = f'<p>[ADMIN INPUT REQUIRED: translate this English text into {LANGUAGES[language]} and delete this line]</p>' + base.get('draft_content', '')
        doc = new_document(t, language, title, slug, content, text(d.get('description'), 400), admin_name(request))
        try:
            doc['_id'] = db().legal_documents.insert_one(doc).inserted_id
        except DuplicateKeyError:
            raise Refused('This document or slug already exists.', 409, 'exists')
        log_action(request, 'create', doc)
        return ok('Draft created.', document=public_doc(doc, full=True))


class SaveView(_Legal):
    perm = 'legal.edit'

    def run(self, request, d):
        doc = self.doc(d)
        if doc['status'] == 'archived':
            raise Refused('Restore this document before editing it.', 409, 'archived')
        errors = {}
        title = text(d.get('title'), 150)
        if not title:
            errors['title'] = 'Enter a title.'
        raw = str(d.get('content') or '')
        if len(raw) > 400000:
            errors['content'] = 'The document is too long.'
        content = sanitize(raw)
        effective, review_date = _date(d.get('effective_date'), 'effective_date', errors), _date(d.get('review_date'), 'review_date', errors)
        slug = doc['slug']
        if doc['document_type'] not in TYPES and d.get('slug') and _slug(d['slug']) != slug:
            if doc.get('version'):
                errors['slug'] = 'The slug of a document that has been published cannot change.'
            else:
                slug = _slug(d['slug'])
                clash = db().legal_documents.find_one({'slug': slug, 'document_type': {'$ne': doc['document_type']}})
                if not slug or clash or slug in {x[1] for x in TYPES.values()}:
                    errors['slug'] = 'This slug is not available.'
        if errors:
            raise Refused('Please correct the highlighted fields.', errors=errors)
        if not plain_text(content) and plain_text(doc.get('draft_content')) and not truthy(d.get('confirm_empty')):
            raise Refused('The new content is empty. Confirm that you want to clear this draft.', 409, 'confirm_empty')
        changes = {'title': title, 'slug': slug, 'description': text(d.get('description'), 400), 'draft_content': content, 'effective_date': effective,
                   'review_date': review_date, 'updated_by': admin_name(request), 'updated_at': now()}
        if content_hash(title, changes['description'], content, effective) != draft_hash(doc):
            changes.update(review_status='not_reviewed', review=None)          # an approval covers exactly one text
        doc = self.write(doc, d, changes)
        log_action(request, 'save_draft', doc, f"revision {doc['revision']}")
        return ok('Draft saved.', document=public_doc(doc, full=True), sanitized=content != raw.strip())


class PreviewView(_Legal):
    def run(self, request, d):
        if d.get('content') is None:
            doc = self.doc(d)
            return ok('OK', preview={'title': doc['title'], 'content': doc.get('draft_content', '')})
        return ok('OK', preview={'title': text(d.get('title'), 150), 'content': sanitize(d.get('content'))})


class ReviewView(_Legal):
    perm = None

    def run(self, request, d):
        action = text(d.get('action'), 20)
        doc = self.doc(d)
        if doc['status'] == 'archived':
            raise Refused('Restore this document first.', 409, 'archived')
        note = text(d.get('note'), 600)
        if action == 'submit':
            self.need('legal.edit')
            if not plain_text(doc.get('draft_content')):
                raise Refused('Write the document before sending it for review.', 409, 'empty')
            changes = {'review_status': 'in_review', 'review': None}
        elif action == 'approve':
            self.need('legal.publish')
            reviewer = text(d.get('reviewer_name'), 120)
            errors = {}
            if len(reviewer) < 3:
                errors['reviewer_name'] = 'Name the qualified person who reviewed this text.'
            if not truthy(d.get('confirmed')):
                errors['confirmed'] = 'Confirm that a qualified legal review took place.'
            if errors:
                raise Refused('Approval needs the legal review details.', errors=errors)
            if placeholders(doc):
                raise Refused('Fill in every "[ADMIN INPUT REQUIRED]" item before approval.', 409, 'missing_inputs')
            changes = {'review_status': 'approved', 'review': {'by': admin_name(request), 'reviewer_name': reviewer, 'note': note, 'at': now(), 'hash': draft_hash(doc)}}
        elif action == 'request_changes':
            self.need('legal.publish')
            if not note:
                raise Refused('Say what needs to change.', errors={'note': 'Required.'})
            changes = {'review_status': 'changes_requested', 'review': {'by': admin_name(request), 'reviewer_name': '', 'note': note, 'at': now(), 'hash': ''}}
        else:
            raise Refused('Unknown review action.')
        changes.update(updated_by=admin_name(request), updated_at=now())
        doc = self.write(doc, d, changes)
        log_action(request, 'review_' + action, doc, note)
        return ok('Review status updated.', document=public_doc(doc, full=True))


class PublishView(_Legal):
    perm = 'legal.publish'

    def run(self, request, d):
        doc = self.doc(d)
        if doc['status'] == 'archived':
            raise Refused('Restore this document first.', 409, 'archived')
        summary = text(d.get('change_summary'), 600)
        errors = {}
        if len(summary) < 3:
            errors['change_summary'] = 'Describe what changed.'
        if not doc.get('effective_date'):
            errors['effective_date'] = 'Set and save an effective date.'
        if errors:
            raise Refused('The document is not ready to publish.', errors=errors)
        if not plain_text(doc.get('draft_content')):
            raise Refused('An empty document cannot be published.', 409, 'empty')
        if placeholders(doc):
            raise Refused('Fill in every "[ADMIN INPUT REQUIRED]" item before publishing.', 409, 'missing_inputs')
        review = doc.get('review') or {}
        if doc.get('review_status') != 'approved' or review.get('hash') != draft_hash(doc):
            raise Refused('A legal review approval of the current text is required before publishing.', 409, 'review_required')
        if doc.get('status') == 'published' and draft_hash(doc) == doc.get('published_hash'):
            raise Refused('This text is already published.', 409, 'unchanged')
        stamp, number = now(), int(doc.get('version', 0)) + 1
        material = truthy(d.get('material_change'))
        reaccept = truthy(d.get('require_reacceptance')) and doc['document_type'] in SIGNUP_TYPES
        version = {'_id': ObjectId(), 'document_id': doc['_id'], 'document_type': doc['document_type'], 'version': number, 'language': doc['language'],
                   'title': doc['title'], 'description': doc.get('description', ''), 'content': doc['draft_content'], 'content_hash': draft_hash(doc),
                   'change_summary': summary, 'material_change': material, 'review': review, 'created_by': admin_name(request), 'created_at': stamp,
                   'effective_date': doc['effective_date']}
        try:
            db().legal_document_versions.insert_one(version)
        except DuplicateKeyError:
            raise Refused('Someone else published this document just now. Reload it.', 409, 'stale')
        changes = {'status': 'published', 'version': number, 'published_version_id': version['_id'], 'published_hash': version['content_hash'],
                   'published_by': admin_name(request), 'published_at': stamp, 'updated_by': admin_name(request), 'updated_at': stamp}
        if reaccept:
            changes['reacceptance_since'] = stamp
        try:
            doc = self.write(doc, d, changes, {'$push': {'publish_history': {'version_id': version['_id'], 'published_at': stamp}}})
        except Refused:
            db().legal_document_versions.delete_one({'_id': version['_id']})        # never referenced, so it was never published
            raise
        log_action(request, 'publish', doc, f'v{number}: {summary}' + (' [re-acceptance required]' if reaccept else ''))
        return ok(f'Version {number} published.', document=public_doc(doc, full=True))


class UnpublishView(_Legal):
    perm = 'legal.publish'

    def run(self, request, d):
        doc = self.doc(d)
        if doc['status'] != 'published':
            raise Refused('This document is not published.', 409, 'not_published')
        doc = self.write(doc, d, {'status': 'draft', 'published_version_id': None, 'published_hash': '', 'reacceptance_since': None,
                                  'updated_by': admin_name(request), 'updated_at': now()})
        log_action(request, 'unpublish', doc, text(d.get('reason'), 300))
        return ok('Document unpublished. Its version history is kept.', document=public_doc(doc, full=True))


class ArchiveView(_Legal):
    perm = 'legal.archive'

    def run(self, request, d):
        doc = self.doc(d)
        if doc['status'] == 'published':
            raise Refused('Unpublish the document before archiving it.', 409, 'published')
        if doc['status'] == 'archived':
            raise Refused('Already archived.', 409)
        doc = self.write(doc, d, {'status': 'archived', 'archived_at': now(), 'updated_by': admin_name(request), 'updated_at': now()})
        log_action(request, 'archive', doc)
        return ok('Document archived.', document=public_doc(doc, full=True))


class UnarchiveView(_Legal):
    perm = 'legal.restore'

    def run(self, request, d):
        doc = self.doc(d)
        if doc['status'] != 'archived':
            raise Refused('This document is not archived.', 409)
        doc = self.write(doc, d, {'status': 'draft', 'archived_at': None, 'review_status': 'not_reviewed', 'review': None,
                                  'updated_by': admin_name(request), 'updated_at': now()})
        log_action(request, 'unarchive', doc)
        return ok('Document restored as a draft.', document=public_doc(doc, full=True))


class VersionsView(_Legal):
    def run(self, request, d):
        q = {}
        if oid(d.get('id')):
            q['document_id'] = oid(d['id'])
        if d.get('document_type'):
            q['document_type'] = text(d['document_type'], 90)
        if d.get('language') in LANGUAGES:
            q['language'] = d['language']
        rows = list(db().legal_document_versions.find(q, {'content': 0}).sort('created_at', -1))
        page, meta = paginate(rows, d, 25)
        live = {x.get('published_version_id') for x in db().legal_documents.find({'status': 'published'})}
        return ok('OK', versions=[{**version_row(v), 'is_live': v['_id'] in live} for v in page], meta=meta)


class VersionView(_Legal):
    def run(self, request, d):
        v = db().legal_document_versions.find_one({'_id': oid(d.get('version_id'))}) if oid(d.get('version_id')) else None
        if v is None:
            raise Refused('Version not found.', 404, 'not_found')
        return ok('OK', version=version_row(v, full=True))


class RestoreView(_Legal):
    """Copies an old version into the draft. History and the live version are not touched."""
    perm = 'legal.restore'

    def run(self, request, d):
        doc = self.doc(d)
        if doc['status'] == 'archived':
            raise Refused('Restore this document from the archive first.', 409, 'archived')
        v = db().legal_document_versions.find_one({'_id': oid(d.get('version_id')), 'document_id': doc['_id']}) if oid(d.get('version_id')) else None
        if v is None:
            raise Refused('Version not found for this document.', 404, 'not_found')
        doc = self.write(doc, d, {'title': v['title'], 'description': v.get('description', ''), 'draft_content': v['content'], 'effective_date': v.get('effective_date', ''),
                                  'review_status': 'not_reviewed', 'review': None, 'updated_by': admin_name(request), 'updated_at': now()})
        log_action(request, 'restore_version', doc, f"v{v['version']} copied to the draft")
        return ok(f"Version {v['version']} restored as a new draft.", document=public_doc(doc, full=True))


class AcceptancesView(_Legal):
    perm = 'legal.view_acceptance'

    def run(self, request, d):
        from .models import User
        q = {}
        if d.get('document_type'):
            q['document_type'] = text(d['document_type'], 90)
        if d.get('method') in ('email_signup', 'mobile_signup', 'reacceptance_prompt'):
            q['acceptance_method'] = d['method']
        if d.get('language') in LANGUAGES:
            q['language'] = d['language']
        s = text(d.get('search'), 80)
        if s:
            if ObjectId.is_valid(s):
                q['user_id'] = s
            else:
                rx = {'$regex': re.escape(s), '$options': 'i'}
                ids = [str(u['_id']) for u in db().users.find({'$or': [{'full_name': rx}, {'email': rx}, {'mobile_number': rx}]}, {'_id': 1}).limit(200)]
                q['user_id'] = {'$in': ids}
        total = db().legal_acceptances.count_documents(q)
        _, meta = paginate(range(total), d, 25)
        rows = list(db().legal_acceptances.find(q).sort('accepted_at', -1).skip((meta['page'] - 1) * meta['page_size']).limit(meta['page_size']))
        users = {str(u._id): u for u in User.objects.filter(_id__in=[oid(r['user_id']) for r in rows if oid(r['user_id'])])} if rows else {}
        out = []
        for r in rows:
            u = users.get(r['user_id'])
            out.append({'id': str(r['_id']), 'user_id': r['user_id'], 'user_name': (u.full_name or 'Unnamed') if u else 'Unknown account',
                        'contact': _mask(u), 'document_type': r['document_type'], 'version': r['version'], 'version_id': r['document_version_id'],
                        'language': r['language'], 'method': r['acceptance_method'], 'accepted_at': iso(r['accepted_at'])})
        log_action(request, 'view_acceptances', detail=f'page {meta["page"]}')
        return ok('OK', acceptances=out, meta=meta)


def _mask(u):
    if u is None:
        return ''
    if u.email:
        name, _, domain = u.email.partition('@')
        return f'{name[:2]}***@{domain}'
    m = str(u.mobile_number or '')
    return f'******{m[-4:]}' if m else ''


class AuditView(_Legal):
    perm = 'legal.manage_settings'

    def run(self, request, d):
        total = db().legal_audit_logs.count_documents({})
        _, meta = paginate(range(total), d, 25)
        rows = db().legal_audit_logs.find().sort('at', -1).skip((meta['page'] - 1) * meta['page_size']).limit(meta['page_size'])
        return ok('OK', logs=[{'id': str(r['_id']), 'at': iso(r['at']), 'actor': r['actor'], 'action': r['action'], 'document_type': r['document_type'],
                               'language': r['language'], 'detail': r['detail'], 'ok': r['ok']} for r in rows], meta=meta)


class SettingsView(_Legal):
    perm = 'legal.manage_settings'

    def run(self, request, d):
        staff = []
        if request.user.is_superuser:
            for a in sorted(admins().values(), key=lambda a: a['name'].lower()):
                row = db().legal_settings.find_one({'_id': f"perm:{a['id']}"}) or {}
                staff.append({**a, 'permissions': list(PERMISSIONS) if a['is_superuser'] else row.get('permissions', [])})
        from .site_config import values as general
        g = general()
        business = {k: g.get(k, '') for k in ('business_name', 'registration_info', 'gst_number', 'address', 'office_address', 'city', 'state', 'pin_code', 'contact', 'emaild_id')}
        return ok('OK', settings=settings_values(), staff=staff, business=business)


class SettingsSaveView(_Legal):
    perm = 'legal.manage_settings'

    def run(self, request, d):
        try:
            days = int(d.get('review_reminder_days', DEFAULT_SETTINGS['review_reminder_days']))
            assert 1 <= days <= 365
        except (TypeError, ValueError, AssertionError):
            raise Refused('Reminder days must be between 1 and 365.', errors={'review_reminder_days': '1 to 365.'})
        values = {'enforce_signup_acceptance': truthy(d.get('enforce_signup_acceptance')), 'review_reminder_days': days}
        db().legal_settings.update_one({'_id': 'main'}, {'$set': {**values, 'updated_by': admin_name(request), 'updated_at': now()}}, upsert=True)
        log_action(request, 'settings', detail=json.dumps(values))
        return ok('Settings saved.', settings=settings_values())


class PermissionsSaveView(_Legal):
    perm = None

    def run(self, request, d):
        if not request.user.is_superuser:
            log_action(request, 'permission_denied', detail='permissions change', success=False)
            raise Refused('Only a Super Admin can assign permissions.', 403, 'forbidden')
        target = admins().get(str(d.get('admin_id')))
        if not target or target['is_superuser']:
            raise Refused('Choose a staff account.', 404, 'not_found')
        wanted = d.get('permissions') if isinstance(d.get('permissions'), list) else []
        perms = [p for p in PERMISSIONS if p in wanted]
        if perms and 'legal.view' not in perms:
            perms.insert(0, 'legal.view')
        db().legal_settings.update_one({'_id': f"perm:{target['id']}"}, {'$set': {'permissions': perms, 'updated_by': admin_name(request), 'updated_at': now()}}, upsert=True)
        log_action(request, 'permissions', detail=f"{target['name']}: {', '.join(perms) or 'none'}")
        return ok('Permissions saved.', permissions=perms)


# ------------------------------------------------------------------ FAQ ----------------------------------------------------------------
def faq_row(r):
    return {'id': str(r['_id']), 'question': r['question'], 'answer': r['answer'], 'category': r['category'], 'language': r['language'], 'order': r['order'],
            'status': r['status'], 'missing_inputs': len(PLACEHOLDER.findall(plain_text(r['question'] + ' ' + r['answer']))),
            'updated_by': r.get('updated_by', ''), 'updated_at': iso(r.get('updated_at'))}


class FaqListView(_Legal):
    def run(self, request, d):
        q = {}
        if d.get('language') in LANGUAGES:
            q['language'] = d['language']
        if d.get('category') in FAQ_CATEGORIES:
            q['category'] = d['category']
        if d.get('status') in ('active', 'inactive', 'archived'):
            q['status'] = d['status']
        rows = list(db().faq_items.find(q).sort([('order', 1), ('created_at', 1)]))
        rows.sort(key=lambda r: FAQ_CATEGORIES.index(r['category']) if r['category'] in FAQ_CATEGORIES else 99)
        s = text(d.get('search'), 80).lower()
        if s:
            rows = [r for r in rows if s in f"{r['question']} {plain_text(r['answer'])}".lower()]
        return ok('OK', faqs=[faq_row(r) for r in rows], categories=list(FAQ_CATEGORIES))


class FaqSaveView(_Legal):
    perm = None

    def run(self, request, d):
        existing = db().faq_items.find_one({'_id': oid(d.get('id'))}) if oid(d.get('id')) else None
        if d.get('id') and not existing:
            raise Refused('Question not found.', 404, 'not_found')
        self.need('legal.edit' if existing else 'legal.create')
        errors = {}
        question, answer = text(d.get('question'), 300), sanitize(str(d.get('answer') or '')[:20000])
        category, language = text(d.get('category'), 60), text(d.get('language'), 2)
        if len(question) < 5:
            errors['question'] = 'Enter the question.'
        if not plain_text(answer):
            errors['answer'] = 'Enter the answer.'
        if category not in FAQ_CATEGORIES:
            errors['category'] = 'Choose a category.'
        if language not in LANGUAGES:
            errors['language'] = 'Choose a language.'
        if errors:
            raise Refused('Please correct the highlighted fields.', errors=errors)
        values = {'question': question, 'answer': answer, 'category': category, 'language': language, 'updated_by': admin_name(request), 'updated_at': now()}
        if existing:
            if existing['status'] == 'active':
                if PLACEHOLDER.search(plain_text(question + ' ' + answer)):
                    raise Refused('An active question cannot contain "[ADMIN INPUT REQUIRED]" items.', 409, 'missing_inputs')
                if (question, answer) != (existing['question'], existing['answer']):
                    self.need('legal.publish')          # the change is visible to the public immediately
            if (category, language) != (existing['category'], existing['language']):
                values['order'] = _next_order(category, language)
            db().faq_items.update_one({'_id': existing['_id']}, {'$set': values})
            fid = existing['_id']
        else:
            values.update(status='inactive', order=_next_order(category, language), created_by=admin_name(request), created_at=now())
            fid = db().faq_items.insert_one(values).inserted_id
        log_action(request, 'faq_edit' if existing else 'faq_add', detail=f'{fid}: {question}')
        return ok('Question saved.', faq=faq_row(db().faq_items.find_one({'_id': fid})))


def _next_order(category, language):
    last = list(db().faq_items.find({'category': category, 'language': language}).sort('order', -1).limit(1))
    return (last[0]['order'] + 1) if last else 1


class FaqStatusView(_Legal):
    perm = None

    def run(self, request, d):
        row = db().faq_items.find_one({'_id': oid(d.get('id'))}) if oid(d.get('id')) else None
        if not row:
            raise Refused('Question not found.', 404, 'not_found')
        status = text(d.get('status'), 10)
        if status not in ('active', 'inactive', 'archived'):
            raise Refused('Unknown status.')
        self.need({'active': 'legal.publish', 'inactive': 'legal.restore' if row['status'] == 'archived' else 'legal.publish', 'archived': 'legal.archive'}[status])
        if status == 'active':
            if PLACEHOLDER.search(plain_text(row['question'] + ' ' + row['answer'])):
                raise Refused('Fill in the "[ADMIN INPUT REQUIRED]" items before activating this question.', 409, 'missing_inputs')
            if not truthy(d.get('confirmed')):
                raise Refused('Confirm that this answer has been reviewed and may be shown to the public.', 409, 'confirm_review')
        db().faq_items.update_one({'_id': row['_id']}, {'$set': {'status': status, 'updated_by': admin_name(request), 'updated_at': now()}})
        log_action(request, 'faq_' + status, detail=f"{row['_id']}: {row['question']}")
        return ok('Status updated.')


class FaqDeleteView(_Legal):
    perm = 'legal.archive'

    def run(self, request, d):
        row = db().faq_items.find_one({'_id': oid(d.get('id'))}) if oid(d.get('id')) else None
        if not row:
            raise Refused('Question not found.', 404, 'not_found')
        if row['status'] != 'archived':
            raise Refused('Archive the question first, then delete it.', 409)
        db().faq_items.delete_one({'_id': row['_id']})
        log_action(request, 'faq_delete', detail=f"{row['_id']}: {row['question']} | {plain_text(row['answer'])[:300]}")
        return ok('Question deleted.')


class FaqReorderView(_Legal):
    perm = 'legal.edit'

    def run(self, request, d):
        ids = [oid(x) for x in (d.get('ids') if isinstance(d.get('ids'), list) else [])[:500]]
        rows = list(db().faq_items.find({'_id': {'$in': [i for i in ids if i]}}))
        if not ids or len(rows) != len(ids) or len({(r['category'], r['language']) for r in rows}) != 1:
            raise Refused('Questions can be reordered within one category and language.')
        slots = sorted(r['order'] for r in rows)
        if len(set(slots)) != len(slots):
            slots = list(range(slots[0], slots[0] + len(ids)))
        for position, i in zip(slots, ids):
            db().faq_items.update_one({'_id': i}, {'$set': {'order': position}})
        log_action(request, 'faq_reorder', detail=f"{rows[0]['category']} ({rows[0]['language']})")
        return ok('Order saved.')


ADMIN_ROUTES = (
    ('me', MeView), ('dashboard', DashboardView), ('list', ListView), ('detail', DetailView), ('create', CreateView), ('save', SaveView),
    ('preview', PreviewView), ('review', ReviewView), ('publish', PublishView), ('unpublish', UnpublishView), ('archive', ArchiveView),
    ('unarchive', UnarchiveView), ('versions', VersionsView), ('version', VersionView), ('restore', RestoreView), ('acceptances', AcceptancesView),
    ('audit', AuditView), ('settings', SettingsView), ('settings/save', SettingsSaveView), ('permissions/save', PermissionsSaveView),
    ('faq/list', FaqListView), ('faq/save', FaqSaveView), ('faq/status', FaqStatusView), ('faq/delete', FaqDeleteView), ('faq/reorder', FaqReorderView),
)
PUBLIC_ROUTES = (
    ('legal/documents', PublicDocumentsView), ('legal/document', PublicDocumentView), ('legal/faqs', PublicFaqsView),
    ('legal/signup-requirements', SignupRequirementsView), ('legal/pending', PendingAcceptanceView), ('legal/accept', AcceptPoliciesView),
)
