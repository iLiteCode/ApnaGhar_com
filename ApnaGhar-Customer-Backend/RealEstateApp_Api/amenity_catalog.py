"""
Category-wise amenities catalog (Admin Amenities Management + Add Property / Add Project forms).

New endpoints (separate from the legacy get_amenities / add_property_amenities / remove_property_amenity, which keep
working unchanged):

  GET|POST /cust_api/amenity_catalog   list.  params: only_active=1, applies_to=property|project, include_usage=1
  POST     /cust_api/amenity_save      create or update (multipart). params: _id?, amenity_name, category,
                                       applicable_to, display_order, is_active, image (png/webp/jpeg/svg)
  POST     /cust_api/amenity_status    {_id, is_active}
  POST     /cust_api/amenity_delete    {_id}  - refused (409) while any property / project still references it

* Property / Project records reference amenities by _id in a comma-separated `amenities` text; ids are never changed.
* Uploaded images are validated server-side. SVG is parsed and rebuilt from a whitelist (no scripts, no external
  references); PNG / WebP / JPEG are decoded with Pillow and re-encoded as PNG (max 512 px), which strips metadata.
* Images are stored under MEDIA_ROOT/amenities/<category>/ (a bind-mounted host folder in Docker, so they persist).
"""
import io
import logging
import os
import re
import uuid
import xml.etree.ElementTree as ET
from collections import Counter

from bson import ObjectId
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from rest_framework import status as http
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Amenity, Project, Property

log = logging.getLogger('amenities')

# (slug, label) in display order
CATEGORIES = [
    ('basic', 'Basic Amenities'),
    ('security', 'Security & Safety'),
    ('sports', 'Sports & Fitness'),
    ('lifestyle', 'Lifestyle & Entertainment'),
    ('eco-friendly', 'Eco-Friendly & Smart Amenities'),
    ('commercial', 'Commercial & Convenience Amenities'),
    ('premium', 'Premium & Luxury Amenities'),
]
SLUG_BY_LABEL = {label.lower(): slug for slug, label in CATEGORIES}
LABEL_BY_SLUG = dict(CATEGORIES)
APPLICABLE = ('property', 'project', 'both')
MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_SVG_BYTES = 200 * 1024
RASTER_MAX_PX = 512


# --------------------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------------------
def norm_name(name):
    return re.sub(r'[^a-z0-9]+', '', str(name or '').lower())


def category_slug(value):
    v = str(value or '').strip().lower()
    if v in LABEL_BY_SLUG:
        return v
    return SLUG_BY_LABEL.get(v, '')


def _truthy(v, default=True):
    if v is None or v == '':
        return default
    return str(v).strip().lower() in ('1', 'true', 'yes', 'on')


def _media_path(icon):
    """The value stored in MongoDB (relative to MEDIA_ROOT) -> public URL path."""
    name = str(icon or '').lstrip('/')
    return f'{settings.MEDIA_URL}{name}' if name else ''


def _file_ok(icon):
    name = str(icon or '').lstrip('/')
    try:
        return bool(name) and default_storage.exists(name)
    except Exception:     # noqa: BLE001
        return False


def _usage_counts():
    """amenity id -> number of (not deleted) properties + projects that reference it. Two queries in total."""
    counts = Counter()
    for model in (Property, Project):
        for text in model.objects.filter(deleted_at__isnull=True).values_list('amenities', flat=True):
            for part in str(text or '').split(','):
                part = part.strip()
                if part:
                    counts[part] += 1
    return counts


def _item(a, usage=None):
    cat = category_slug(a.category)
    icon = str(a.amenity_icon or '')
    d = {
        '_id': str(a._id),
        'amenity_name': a.amenity_name,
        'category': cat,
        'category_label': LABEL_BY_SLUG.get(cat, 'Other Amenities'),
        'amenity_icon': _media_path(icon),
        'image_url': _media_path(icon),
        'image_ok': _file_ok(icon),
        'is_active': True if a.is_active is None else bool(a.is_active),
        'display_order': a.display_order or 0,
        'applicable_to': a.applicable_to if a.applicable_to in APPLICABLE else 'both',
    }
    if usage is not None:
        d['usage_count'] = usage.get(str(a._id), 0)
    return d


# --------------------------------------------------------------------------------------------------
# image validation / sanitising
# --------------------------------------------------------------------------------------------------
_SVG_TAGS = {'svg', 'g', 'path', 'circle', 'ellipse', 'rect', 'line', 'polyline', 'polygon', 'defs', 'lineargradient',
             'radialgradient', 'stop', 'clippath', 'mask', 'title', 'desc'}
_SVG_ATTRS = {'xmlns', 'viewbox', 'width', 'height', 'd', 'cx', 'cy', 'r', 'rx', 'ry', 'x', 'y', 'x1', 'y1', 'x2', 'y2',
              'points', 'fill', 'stroke', 'stroke-width', 'stroke-linecap', 'stroke-linejoin', 'stroke-miterlimit',
              'stroke-dasharray', 'opacity', 'fill-opacity', 'stroke-opacity', 'fill-rule', 'clip-rule', 'transform',
              'id', 'offset', 'stop-color', 'stop-opacity', 'gradientunits', 'gradienttransform', 'clip-path', 'mask',
              'preserveaspectratio', 'fx', 'fy'}
_SVG_NS = 'http://www.w3.org/2000/svg'


def sanitize_svg(raw):
    """-> clean SVG text. Rejects DOCTYPE/ENTITY (XXE, entity bombs), scripts, event handlers, foreignObject, images,
    external references and any element / attribute that is not on the whitelist."""
    if len(raw) > MAX_SVG_BYTES:
        raise ValueError('SVG is larger than 200 KB.')
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise ValueError('SVG must be UTF-8 text.')
    if re.search(r'<!\s*(DOCTYPE|ENTITY)', text, re.I):
        raise ValueError('SVG with DOCTYPE / ENTITY declarations is not allowed.')
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        raise ValueError('The file is not valid SVG.')
    if root.tag.split('}')[-1].lower() != 'svg':
        raise ValueError('The file is not an SVG image.')

    def clean(el):
        for child in list(el):
            tag = child.tag.split('}')[-1].lower() if isinstance(child.tag, str) else ''
            if tag not in _SVG_TAGS:
                el.remove(child)
                continue
            clean(child)
        for k in list(el.attrib):
            name = k.split('}')[-1].lower()
            val = el.attrib[k]
            bad_val = re.search(r'javascript:|data:|expression\(|@import|url\(\s*[^#\s)]', val, re.I)
            if name not in _SVG_ATTRS or name.startswith('on') or bad_val or '}' in k:
                del el.attrib[k]
        if el.text and el.tag.split('}')[-1].lower() not in ('title', 'desc'):
            el.text = None
        el.tail = None

    clean(root)
    ET.register_namespace('', _SVG_NS)
    if not root.tag.startswith('{'):
        root.set('xmlns', _SVG_NS)          # source had no namespace: declare it once so <img> can render it
    return ET.tostring(root, encoding='unicode')


def process_image(upload):
    """UploadedFile -> (bytes, extension). Raises ValueError with a user-facing message."""
    if upload is None:
        raise ValueError('An amenity image is required.')
    if upload.size > MAX_UPLOAD_BYTES:
        raise ValueError('Image is larger than 2 MB.')
    data = upload.read()
    head = data[:16]
    stripped = data.lstrip()[:5].lower()
    if stripped.startswith(b'<?xml') or stripped.startswith(b'<svg') or b'<svg' in data[:512].lower():
        return sanitize_svg(data).encode('utf-8'), 'svg'
    is_png = head.startswith(b'\x89PNG\r\n\x1a\n')
    is_webp = head[:4] == b'RIFF' and head[8:12] == b'WEBP'
    is_jpg = head[:3] == b'\xff\xd8\xff'
    if not (is_png or is_webp or is_jpg):
        raise ValueError('Only PNG, WebP, JPEG or SVG images are allowed.')
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(data))
        img.load()
        img = img.convert('RGBA')
        img.thumbnail((RASTER_MAX_PX, RASTER_MAX_PX))
        buf = io.BytesIO()
        img.save(buf, 'PNG', optimize=True)
        return buf.getvalue(), 'png'
    except Exception:     # noqa: BLE001
        raise ValueError('The image file is corrupt or unsupported.')


def store_image(category, name, data, ext):
    folder = category or 'other'
    slug = re.sub(r'[^a-z0-9]+', '-', str(name).lower()).strip('-')[:40] or 'amenity'
    rel = f'amenities/{folder}/{slug}-{uuid.uuid4().hex[:6]}.{ext}'
    return default_storage.save(rel, ContentFile(data))


def _drop_old_file(old, new):
    old = str(old or '').lstrip('/')
    if old and old != new and old.startswith('amenities/'):
        try:
            default_storage.delete(old)
        except Exception:     # noqa: BLE001
            pass


# --------------------------------------------------------------------------------------------------
# views
# --------------------------------------------------------------------------------------------------
def _err(message, code, http_status, **extra):
    return Response({'status': 0, 'success': False, 'code': code, 'msg': message, **extra}, status=http_status)


def _get_amenity(pk):
    if not ObjectId.is_valid(str(pk or '')):
        return None
    return Amenity.objects.filter(_id=ObjectId(str(pk))).first()


class AmenityCatalogView(APIView):
    def get(self, request):
        return self._list(request.query_params)

    def post(self, request):
        return self._list(request.data)

    def _list(self, p):
        only_active = _truthy(p.get('only_active'), False)
        applies = str(p.get('applies_to') or '').lower()
        usage = _usage_counts() if _truthy(p.get('include_usage'), False) else None
        items = [_item(a, usage) for a in Amenity.objects.all()]
        if only_active:
            items = [i for i in items if i['is_active']]
        if applies in ('property', 'project'):
            items = [i for i in items if i['applicable_to'] in ('both', applies)]
        order = {slug: n for n, (slug, _) in enumerate(CATEGORIES)}
        items.sort(key=lambda i: (order.get(i['category'], 99), i['display_order'], i['amenity_name'].lower()))
        categories = [{'slug': s, 'label': l} for s, l in CATEGORIES]
        return Response({'status': 1, 'success': True, 'data': items, 'categories': categories, 'total': len(items)})


class AmenitySaveView(APIView):
    def post(self, request):
        d = request.data
        name = str(d.get('amenity_name') or '').strip()
        if not name or len(name) > 100:
            return _err('Amenity name is required (max 100 characters).', 'invalid_name', http.HTTP_400_BAD_REQUEST)
        cat = category_slug(d.get('category'))
        if not cat:
            return _err('Please choose a valid category.', 'invalid_category', http.HTTP_400_BAD_REQUEST)
        applicable = str(d.get('applicable_to') or 'both').lower()
        if applicable not in APPLICABLE:
            return _err('Applicable To must be property, project or both.', 'invalid_applicable', http.HTTP_400_BAD_REQUEST)
        try:
            order = int(d.get('display_order') or 0)
            if not 0 <= order <= 9999:
                raise ValueError
        except (TypeError, ValueError):
            return _err('Display order must be a number between 0 and 9999.', 'invalid_order', http.HTTP_400_BAD_REQUEST)

        pk = d.get('_id') or d.get('id')
        current = None
        if pk:
            current = _get_amenity(pk)
            if not current:
                return _err('Amenity not found.', 'not_found', http.HTTP_404_NOT_FOUND)
        key = norm_name(name)
        for a in Amenity.objects.all():
            if norm_name(a.amenity_name) == key and (not current or a._id != current._id):
                return _err('An amenity with this name already exists.', 'duplicate', http.HTTP_409_CONFLICT)

        upload = request.FILES.get('image') or request.FILES.get('amenity_icon')
        stored = None
        if upload is not None:
            try:
                data, ext = process_image(upload)
            except ValueError as e:
                return _err(str(e), 'invalid_image', http.HTTP_400_BAD_REQUEST)
            stored = store_image(cat, name, data, ext)
        elif not current:
            return _err('An amenity image is required.', 'image_required', http.HTTP_400_BAD_REQUEST)

        # an update that does not mention is_active keeps the current status (it must not silently re-activate)
        keep = True if (current is None or current.is_active is None) else bool(current.is_active)
        is_active = _truthy(d.get('is_active'), keep)
        if current:
            old_icon = str(current.amenity_icon or '')
            current.amenity_name, current.category, current.applicable_to = name, cat, applicable
            current.display_order, current.is_active = order, is_active
            if stored:
                current.amenity_icon = stored
            current.save()
            if stored:
                _drop_old_file(old_icon, stored)
            obj = current
            log.info('amenity updated id=%s name=%r image_replaced=%s', obj._id, name, bool(stored))
        else:
            obj = Amenity.objects.create(user_id=str(d.get('user_id') or 'ADMIN123'), amenity_name=name, amenity_icon=stored,
                                         category=cat, applicable_to=applicable, display_order=order, is_active=is_active)
            log.info('amenity created id=%s name=%r', obj._id, name)
        return Response({'status': 1, 'success': True, 'msg': 'Amenity saved.', 'data': _item(obj)},
                        status=http.HTTP_200_OK if current else http.HTTP_201_CREATED)


class AmenityStatusView(APIView):
    def post(self, request):
        a = _get_amenity(request.data.get('_id'))
        if not a:
            return _err('Amenity not found.', 'not_found', http.HTTP_404_NOT_FOUND)
        a.is_active = _truthy(request.data.get('is_active'), True)
        a.save()
        return Response({'status': 1, 'success': True, 'data': _item(a)})


class AmenityDeleteView(APIView):
    def post(self, request):
        a = _get_amenity(request.data.get('_id'))
        if not a:
            return _err('Amenity not found.', 'not_found', http.HTTP_404_NOT_FOUND)
        used = _usage_counts().get(str(a._id), 0)
        if used:
            return _err(f'This amenity is used by {used} saved propert{"y" if used == 1 else "ies"}/project(s). '
                        'Deactivate it instead of deleting.', 'in_use', http.HTTP_409_CONFLICT, usage_count=used)
        icon = str(a.amenity_icon or '')
        a.delete()
        _drop_old_file(icon, None)
        log.info('amenity deleted id=%s', request.data.get('_id'))
        return Response({'status': 1, 'success': True, 'msg': 'Amenity deleted.'})
