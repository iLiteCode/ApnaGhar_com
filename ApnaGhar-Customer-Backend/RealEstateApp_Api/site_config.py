"""General Settings: the platform configuration shown to the public site, edited from Admin > General Settings.

Storage
  settings (existing collection, one document)  the original fields keep their names - the website, the mobile app and the free-quota code read them.
  api_configurations 'general:settings'         everything added by this module. Blank means "not configured": nothing is invented.
  settings_history (NEW)                        who changed what, when (these values are all non-secret).

Feature switches are enforced twice: the website hides the feature, and FeatureGateMiddleware refuses the matching customer write."""
import io
import logging
import re
import time as time_mod
import uuid
from datetime import datetime
from urllib.parse import parse_qs, urlparse

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.http import JsonResponse
from PIL import Image
from rest_framework.authentication import TokenAuthentication
from rest_framework.response import Response

from . import redis_cache
from .admin_common import EMAIL_RE, AdminView, PublicView, Refused, admin_name, audit, db, iso, media, now, ok, oid, paginate, read_settings, text, truthy
from .config_manager import _write_row
from .subscriptions import save_image

log = logging.getLogger('apnaghar.site_config')
KEY = 'general:settings'

# existing `settings` document: field -> (kind, max length)
LEGACY = {
    'free_view_count': ('count', 6), 'free_post_count': ('count', 6), 'free_project_view_count': ('count', 6), 'free_project_post_count': ('count', 6),
    'contact': ('phone', 20), 'emaild_id': ('email', 254), 'address': ('text', 400), 'about_houzza': ('text', 400), 'latitude': ('lat', 30), 'longitude': ('lng', 30),
    'linkedin': ('url', 300), 'facebook': ('url', 300), 'instagram': ('url', 300), 'youtube': ('url', 300), 'twitter': ('url', 300),
    'playstore': ('playstore', 300), 'appstore': ('appstore', 300),
}
SOCIAL = ('linkedin', 'facebook', 'instagram', 'youtube', 'twitter', 'whatsapp_channel', 'telegram')
FEATURES = ('property_posting', 'project_posting', 'comparison', 'saved_properties', 'saved_searches', 'language_selection', 'dark_mode', 'download_app')
APP_SHOTS = tuple(f'app_shot_{s}' for s in ('home', 'search', 'details', 'saved', 'post', 'profile'))
IMAGES = ('logo', 'admin_logo', 'favicon', 'footer_logo', 'og_image', 'qr_image') + APP_SHOTS
EXTRA = {
    'business_name': ('text', 120), 'city': ('text', 80), 'state': ('text', 80), 'country': ('text', 80), 'pin_code': ('pin', 12), 'gst_number': ('gst', 15), 'registration_info': ('text', 300),
    'website_name': ('text', 80), 'website_url': ('url', 300),
    'max_images_per_property': ('count', 6), 'max_saved_properties': ('count', 6), 'max_open_tours': ('count', 6),
    'secondary_phone': ('phone', 20), 'whatsapp_number': ('phone', 20), 'enquiry_email': ('email', 254), 'office_address': ('text', 400), 'maps_url': ('maps', 600),
    'working_days': ('text', 100), 'working_hours': ('text', 100),
    'whatsapp_channel': ('url', 300), 'telegram': ('url', 300), **{f'show_{s}': ('bool', 0) for s in SOCIAL},
    'android_available': ('bool', 0), 'ios_available': ('bool', 0),
    'app_launch_status': ('launch_status', 12), 'app_version': ('version', 20), 'app_launch_date': ('date', 10),
    'app_qr_enabled': ('bool', 0), 'app_send_link_enabled': ('bool', 0), 'app_notify_enabled': ('bool', 0), 'app_sms_template_id': ('template_id', 60),
    'app_hero_heading': ('text', 120), 'app_hero_description': ('text', 300), 'app_launch_message': ('text', 240),
    'display_name': ('text', 80), 'tagline': ('text', 160), **{k: ('image', 0) for k in IMAGES},
    'meta_title': ('text', 70), 'meta_description': ('text', 200), 'meta_keywords': ('text', 300), 'og_title': ('text', 90), 'og_description': ('text', 200),
    'canonical_url': ('url', 300), 'allow_indexing': ('bool', 0),
    **{f'feature_{f}': ('bool', 0) for f in FEATURES}, 'maintenance_mode': ('bool', 0), 'maintenance_message': ('text', 300),
    'default_language': ('language', 2), 'date_format': ('date_format', 12), 'time_format': ('time_format', 3),
}
DEFAULTS = {k: ('' if kind not in ('bool', 'count') else (0 if kind == 'count' else True)) for k, (kind, _) in EXTRA.items()}
DEFAULTS.update(allow_indexing=True, maintenance_mode=False, android_available=False, ios_available=False, app_launch_status='auto', default_language='en', date_format='DD MMM YYYY', time_format='12h')
CATEGORIES = {
    'business': ['business_name', 'about_houzza', 'address', 'city', 'state', 'country', 'pin_code', 'gst_number', 'registration_info'],
    'limits': ['free_view_count', 'free_project_view_count', 'free_post_count', 'free_project_post_count', 'max_images_per_property', 'max_saved_properties', 'max_open_tours'],
    'website': ['website_name', 'website_url'],
    'contact': ['contact', 'secondary_phone', 'whatsapp_number', 'emaild_id', 'enquiry_email', 'office_address', 'maps_url', 'latitude', 'longitude', 'working_days', 'working_hours'],
    'social': list(SOCIAL) + [f'show_{s}' for s in SOCIAL],
    'apps': ['app_launch_status', 'playstore', 'android_available', 'appstore', 'ios_available', 'app_version', 'app_launch_date', 'app_qr_enabled', 'app_send_link_enabled',
             'app_sms_template_id', 'app_notify_enabled', 'app_hero_heading', 'app_hero_description', 'app_launch_message', 'qr_image', *APP_SHOTS],
    'branding': ['display_name', 'tagline', 'logo', 'admin_logo', 'favicon', 'footer_logo'],
    'seo': ['meta_title', 'meta_description', 'meta_keywords', 'og_title', 'og_description', 'og_image', 'canonical_url', 'allow_indexing'],
    'features': [f'feature_{f}' for f in FEATURES] + ['maintenance_mode', 'maintenance_message'],
    'regional': ['default_language', 'date_format', 'time_format'],
}


def _legacy():
    return db().settings.find_one() or {}


def values():
    """Everything, merged: the original settings document plus the added configuration."""
    old = _legacy()
    return {**read_settings(KEY, DEFAULTS), **{k: str(old.get(k) or '') for k in LEGACY}}


LAUNCH_STATUSES = ('auto', 'coming_soon', 'unavailable')


def store_link(kind, value):
    """The value when it points at a real app listing (https, official store host, an app identifier), else ''."""
    v = str(value or '').strip()
    if re.search(r'[\s<>"]', v):
        return ''
    try:
        p = urlparse(v)
        if p.scheme != 'https' or p.username or p.port:
            return ''
    except ValueError:
        return ''
    if kind == 'playstore':
        good = (p.hostname == 'play.google.com' and p.path == '/store/apps/details'
                and re.fullmatch(r'[A-Za-z]\w*(\.[A-Za-z]\w*)+', (parse_qs(p.query).get('id') or [''])[0], re.ASCII))
    else:
        good = p.hostname in ('apps.apple.com', 'itunes.apple.com') and re.search(r'/app/(?:[^/]+/)?id\d{5,}/?$', p.path)
    return v if good else ''


def app_state(v):
    """-> {'status': live | coming_soon | unavailable, 'android': url or '', 'ios': url or ''}. Links are exposed only while live."""
    android = store_link('playstore', v['playstore']) if v['android_available'] else ''
    ios = store_link('appstore', v['appstore']) if v['ios_available'] else ''
    mode = v['app_launch_status']
    status = 'unavailable' if mode == 'unavailable' else 'live' if mode == 'auto' and (android or ios) else 'coming_soon'
    live = status == 'live'
    return {'status': status, 'android': android if live else '', 'ios': ios if live else ''}


def _check(kind, size, value):
    """-> (clean value, error or None)"""
    if kind == 'bool':
        return truthy(value), None
    v = str(value if value is not None else '').strip()
    if kind == 'count':
        if not re.fullmatch(r'\d{1,6}', v or '0') or int(v or 0) > 100000:
            return None, 'Enter a whole number from 0 to 100000.'
        return int(v or 0), None
    if len(v) > size:
        return None, f'At most {size} characters.'
    if kind == 'language':
        return (v, None) if v in ('en', 'mr', 'hi') else (None, 'Choose English, Marathi or Hindi.')
    if kind == 'date_format':
        return (v, None) if v in ('DD MMM YYYY', 'DD/MM/YYYY', 'YYYY-MM-DD') else (None, 'Choose a date format.')
    if kind == 'time_format':
        return (v, None) if v in ('12h', '24h') else (None, 'Choose 12 or 24 hour time.')
    if kind == 'launch_status':
        return (v, None) if v in LAUNCH_STATUSES else (None, 'Choose a launch status.')
    if not v:
        return '', None
    if kind == 'email' and not EMAIL_RE.match(v):
        return None, 'Enter a valid e-mail address.'
    if kind == 'phone' and not re.fullmatch(r'\+?[\d\s\-]{8,18}', v):
        return None, 'Enter a valid phone number (8 to 15 digits).'
    if kind == 'version' and not re.fullmatch(r'\d{1,4}(\.\d{1,4}){0,3}([-+ ][A-Za-z0-9.]{1,8})?', v):
        return None, 'Enter a version number such as 1.0.0.'
    if kind == 'date':
        try:
            datetime.strptime(v, '%Y-%m-%d')
        except ValueError:
            return None, 'Enter a date as YYYY-MM-DD.'
    if kind == 'template_id' and not re.fullmatch(r'[A-Za-z0-9_-]+', v):
        return None, 'Letters, numbers, - and _ only.'
    if kind == 'pin' and not re.fullmatch(r'[A-Za-z0-9 \-]{4,12}', v):
        return None, 'Enter a valid PIN / postal code.'
    if kind == 'gst':
        v = v.upper()
        if not re.fullmatch(r'\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]', v):
            return None, 'A GST number has 15 characters, e.g. 27ABCDE1234F1Z5.'
    if kind in ('lat', 'lng'):
        try:
            if not abs(float(v)) <= (90 if kind == 'lat' else 180):
                raise ValueError
        except ValueError:
            return None, 'Enter a valid coordinate.'
    if kind in ('url', 'playstore', 'appstore', 'maps'):
        p = urlparse(v)
        host = (p.hostname or '').lower()
        if p.scheme not in ('http', 'https') or '.' not in host or p.username or re.search(r'[\s<>"]', v):
            return None, 'Enter a complete web address starting with https://'
        if kind == 'playstore' and host != 'play.google.com':
            return None, 'Use a Google Play link (https://play.google.com/...).'
        if kind == 'appstore' and host not in ('apps.apple.com', 'itunes.apple.com'):
            return None, 'Use an App Store link (https://apps.apple.com/...).'
        if kind in ('playstore', 'appstore') and not store_link(kind, v):
            return None, ('Use the full app listing link: https://play.google.com/store/apps/details?id=your.package.name' if kind == 'playstore'
                          else 'Use the full app listing link: https://apps.apple.com/in/app/your-app/id123456789')
        if kind == 'maps' and not (host in ('maps.app.goo.gl', 'goo.gl') or re.fullmatch(r'(www\.|maps\.)?google\.[a-z.]+', host)):
            return None, 'Use a Google Maps link.'
    return v, None


def _bump():
    redis_cache.bump('settings')
    redis_cache.bump('catalog')
    _cache['at'] = 0


def save_values(request, changes):
    """Validate, store changed fields only, record history + audit. -> list of changed keys."""
    current, errors, clean = values(), {}, {}
    for k, v in changes.items():
        spec = LEGACY.get(k) or EXTRA.get(k)
        if spec is None or spec[0] == 'image':
            continue
        if str(v).strip() == str(current.get(k, '')).strip() or (spec[0] == 'bool' and truthy(v) == bool(current.get(k))):
            continue                       # untouched values (even older ones that would not validate today) are left alone
        value, error = _check(spec[0], spec[1], v)
        if error:
            errors[k] = error
        elif str(value) != str(current.get(k, '')):
            clean[k] = value
    merged = {**current, **clean}
    for flag, link, label in (('android_available', 'playstore', 'Google Play'), ('ios_available', 'appstore', 'App Store')):
        if (flag in clean or link in clean) and merged.get(flag) and not merged.get(link):
            errors[flag] = f'Add the {label} link before marking the app as available.'
    if errors:
        raise Refused('Please correct the highlighted fields.', errors=errors)
    if not clean:
        return []
    _store(request, clean, current)
    return list(clean)


def _store(request, clean, current):
    legacy = {k: str(v) for k, v in clean.items() if k in LEGACY}
    extra = {k: v for k, v in clean.items() if k in EXTRA}
    if legacy:
        doc = _legacy()
        if doc:
            db().settings.update_one({'_id': doc['_id']}, {'$set': legacy})
        else:
            db().settings.insert_one({**{k: '' for k in LEGACY}, **legacy})
    if extra:
        _write_row(KEY, 'general', {**read_settings(KEY, DEFAULTS), **extra}, None, admin_name(request))
    changes = {k: {'from': current.get(k), 'to': v} for k, v in clean.items()}
    db().settings_history.insert_one({'by': admin_name(request), 'by_id': str(request.user.pk), 'at': now(), 'changes': changes})
    audit(request, 'general_settings', KEY, list(clean), '; '.join(f"{k}: {str(c['from'])[:40]} -> {str(c['to'])[:40]}" for k, c in list(changes.items())[:4]))
    _bump()


def public_config():
    """Safe for anyone: only the values the website displays or obeys. No secrets exist in this module."""
    v = values()
    apps = app_state(v)
    social = {s: v[s] for s in SOCIAL if v.get(s) and v.get(f'show_{s}', True)}
    from . import feedback_center, notify_center, promotions, tour_admin
    return {
        'business': {k: v[k] for k in ('business_name', 'about_houzza', 'address', 'city', 'state', 'country', 'pin_code', 'gst_number', 'website_name', 'website_url')},
        'contact': {k: v[k] for k in ('contact', 'secondary_phone', 'whatsapp_number', 'emaild_id', 'enquiry_email', 'office_address', 'maps_url', 'latitude', 'longitude', 'working_days', 'working_hours')},
        'social': social,
        'apps': {'status': apps['status'], 'playstore': apps['android'], 'appstore': apps['ios'], 'android': bool(apps['android']), 'ios': bool(apps['ios']),
                 'qr_image': media(v['qr_image']) if apps['status'] == 'live' else ''},
        'branding': {'display_name': v['display_name'], 'tagline': v['tagline'], **{k: media(v[k]) for k in ('logo', 'admin_logo', 'favicon', 'footer_logo')}},
        'seo': {**{k: v[k] for k in ('meta_title', 'meta_description', 'meta_keywords', 'og_title', 'og_description', 'canonical_url', 'allow_indexing')}, 'og_image': media(v['og_image'])},
        'features': {**{f: bool(v[f'feature_{f}']) for f in FEATURES}, 'maintenance': bool(v['maintenance_mode']), 'maintenance_message': v['maintenance_message'],
                     'feedback': feedback_center.get_settings()['enabled'], 'offers': promotions.get_settings()['offers_enabled'], 'virtual_tours': tour_admin.get_settings()['enabled'],
                     'notifications': notify_center.get_settings()['in_app_enabled']},
        'limits': {k: int(v[k] or 0) for k in CATEGORIES['limits']},
        'regional': {'default_language': v['default_language'], 'date_format': v['date_format'], 'time_format': v['time_format'], 'timezone': 'Asia/Kolkata', 'currency': 'INR'},
    }


# ------------------------------------------------------------------------------------------------------------------ enforcement
_cache = {'at': 0, 'v': None}


def _flags():
    if time_mod.monotonic() - _cache['at'] > 3:
        _cache.update(v=read_settings(KEY, DEFAULTS), at=time_mod.monotonic())
    return _cache['v']


# customer write endpoints -> the feature that must be on (None = only affected by maintenance mode)
GATES = {
    'post_property': 'property_posting', 'add_property_images': None, 'post_project': 'project_posting', 'add_to_favorite': 'saved_properties',
    'add_favorite_project': 'saved_properties', 'add_save_search_property': 'saved_searches', 'add_virtual_tour_schedule': None, 'create_razorpay_order': None,
    'give_us_feedback': None, 'add_offer': None, 'add_property_enquiry': None, 'add_project_enquiry': None, 'create_offer_appointment': None, 'update_property': None,
}
LABELS = {'property_posting': 'Property posting', 'project_posting': 'Project posting', 'saved_properties': 'Saved properties', 'saved_searches': 'Saved searches'}


def _is_admin(request):
    try:
        found = TokenAuthentication().authenticate(request)
    except Exception:     # noqa: BLE001
        return False
    return bool(found and found[0].is_active and found[0].is_staff)


def limit_problem(path, request):
    """Optional per-account limits (0 = no limit)."""
    v = _flags()
    if path in ('add_to_favorite', 'add_favorite_project') and v['max_saved_properties']:
        uid = str(request.POST.get('user_id') or _body(request).get('user_id') or '')
        if uid and db().favourite_property.count_documents({'user_id': uid}) + db().favourite_project.count_documents({'user_id': uid}) >= int(v['max_saved_properties']):
            return f"You can save up to {v['max_saved_properties']} listings. Remove one to save another."
    if path == 'add_property_images' and v['max_images_per_property']:
        pid = oid(request.POST.get('property_id'))
        adding = len(request.FILES.getlist('property_image'))
        if pid and db().property_images.count_documents({'property_id': pid}) + adding > int(v['max_images_per_property']):
            return f"A property can have at most {v['max_images_per_property']} photos."
    return None


def _body(request):
    if 'json' in (request.META.get('CONTENT_TYPE') or ''):
        import json
        try:
            data = json.loads(request.body or b'{}')
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}
    return {}


class FeatureGateMiddleware:
    """Refuses customer writes to switched-off features (and all gated writes during maintenance). Admin tokens always pass."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path.rstrip('/').rsplit('/', 1)[-1]
        if request.method not in ('GET', 'HEAD', 'OPTIONS') and path in GATES and '/cust_api/' in request.path:
            try:
                v = _flags()
                feature = GATES[path]
                message, code = None, 'feature_disabled'
                if v['maintenance_mode']:
                    message, code = v['maintenance_message'] or 'ApnaGhar is under maintenance. Please try again shortly.', 'maintenance'
                elif feature and not v[f'feature_{feature}']:
                    message = f'{LABELS[feature]} is currently unavailable.'
                else:
                    message, code = limit_problem(path, request), 'limit_reached'
                if message and not _is_admin(request):
                    return JsonResponse({'status': 0, 'msg': message, 'message': message, 'code': code}, status=503 if code == 'maintenance' else 403)
            except Exception:     # noqa: BLE001 - a settings read problem must never take the site down
                log.exception('feature gate skipped')
        return self.get_response(request)


# ------------------------------------------------------------------------------------------------------------------ views
class SiteConfigView(PublicView):
    def get(self, request):
        return self._safe(request, {})

    def run(self, request, d):
        key = f"ag:site:config:v{redis_cache.version('settings')}"
        data = redis_cache.get_json(key)
        if data is None:
            data = public_config()
            redis_cache.set_json(key, data, 20)
        return Response({'status': 1, 'data': data})


class GeneralGetView(AdminView):
    def run(self, request, d):
        v = values()
        last = db().settings_history.find_one(sort=[('at', -1)])
        from . import feedback_center, notify_center, promotions, tour_admin
        return ok('OK', values=v, previews={k: media(v[k]) for k in IMAGES}, categories=CATEGORIES,
                  can_edit=bool(request.user.is_superuser), last={'by': last['by'], 'at': iso(last['at'])} if last else None,
                  dedicated={'feedback': feedback_center.get_settings()['enabled'], 'offers': promotions.get_settings()['offers_enabled'],
                             'virtual_tours': tour_admin.get_settings()['enabled'], 'notifications': notify_center.get_settings()['in_app_enabled']})


class GeneralSaveView(AdminView):
    superuser_only = True

    def run(self, request, d):
        category = d.get('category')
        if category not in CATEGORIES:
            raise Refused('Unknown settings category.')
        posted = d.get('values') if isinstance(d.get('values'), dict) else {}
        changed = save_values(request, {k: v for k, v in posted.items() if k in CATEGORIES[category]})
        return ok('Settings saved.' if changed else 'Nothing to change.', changed=changed, values=values())


class GeneralUploadView(AdminView):
    superuser_only = True

    def run(self, request, d):
        key = d.get('key')
        if key not in IMAGES:
            raise Refused('Unknown image setting.')
        current = values()
        if truthy(d.get('remove')):
            if current.get(key):
                _store(request, {key: ''}, current)
            return ok('Image removed; the default is used again.', values=values(), preview='')
        name = save_image(request, {'max_image_mb': 2}, field='image', folder='branding', prefix=key)
        if name and key in APP_SHOTS:
            name = _as_webp(name, key)
        if not name:
            raise Refused('Choose an image to upload.', errors={'image': 'Required.'})
        _store(request, {key: name}, current)          # older files are kept so history and caches never break
        return ok('Image saved.', values=values(), preview=media(name), ok_exists=default_storage.exists(name))


def _as_webp(name, key):
    """App screenshots are stored as WebP no larger than 720 x 1600."""
    with default_storage.open(name, 'rb') as f:
        img = Image.open(io.BytesIO(f.read()))
        img.load()
    img = img.convert('RGBA' if img.mode in ('RGBA', 'LA', 'P') else 'RGB')
    img.thumbnail((720, 1600))
    out = io.BytesIO()
    img.save(out, 'WEBP', quality=82)
    saved = default_storage.save(f'branding/{key}_{uuid.uuid4().hex[:20]}.webp', ContentFile(out.getvalue()))
    default_storage.delete(name)
    return saved


class GeneralHistoryView(AdminView):
    def run(self, request, d):
        rows = [{'by': h['by'], 'at': iso(h['at']), 'changes': [{'field': k, 'from': c.get('from'), 'to': c.get('to')} for k, c in h['changes'].items()]}
                for h in db().settings_history.find().sort('at', -1).limit(500)]
        items, meta = paginate(rows, d)
        return ok('OK', history=items, **meta)


ADMIN_ROUTES = (('get', GeneralGetView), ('save', GeneralSaveView), ('upload', GeneralUploadView), ('history', GeneralHistoryView))
