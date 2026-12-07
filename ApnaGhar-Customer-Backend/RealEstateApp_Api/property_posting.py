"""Helpers for the existing `post_property` / `edit_property` APIs: payload clean-up, owner and quota checks, readable validation
messages, gallery images saved together with the property, and protection against double submission."""
import hashlib
import logging

from bson import ObjectId
from django.http import QueryDict
from rest_framework import serializers

from . import redis_cache
from .models import Counts, Property, PropertyImage, User

log = logging.getLogger('apnaghar.property_posting')

MAX_IMAGE_BYTES = 50 * 1024 * 1024      # the limit the website states next to the upload boxes
DUPLICATE_WINDOW_SECONDS = 120
BLANKS = ('', 'N/A', 'null', 'undefined')
QUOTA_MESSAGE = 'Your property posting limit has been reached. Please purchase a plan to continue posting.'
FEATURE_MESSAGE = 'You have no featured listings left. Please purchase a plan or post without "Featured".'

LABELS = {
    'property_name': 'property title', 'property_category_type': 'property category', 'property_type': 'property type',
    'building_type': 'building type', 'property_price': 'property price', 'rent': 'rent amount', 'custom_deposit_amount': 'security deposit amount',
    'bhk_type': 'BHK configuration', 'bathroom': 'number of bathrooms', 'area': 'built-up area', 'area_in': 'built-up area unit',
    'carpet_area': 'carpet area', 'carpet_area_unit': 'carpet area unit', 'furnished_type': 'furnishing status', 'city_name': 'city',
    'zip_code': 'zip code', 'address': 'address', 'state': 'state', 'country': 'country', 'age_of_property': 'age of property',
    'operating_since': 'operating since', 'purchase_type': 'purchase type', 'no_of_cabines': 'number of cabins',
    'no_of_meeting_Rooms': 'number of meeting rooms', 'no_of_conference_room': 'number of conference rooms',
    'connect_to_no': 'contact number', 'connect_to_name': 'contact name', 'total_beds': 'total beds', 'user_id': 'user account',
}
SELECT_FIELDS = ('property_category_type', 'property_type', 'building_type', 'bhk_type', 'furnished_type', 'area_in', 'carpet_area_unit')


def _label(field):
    return LABELS.get(field) or field.replace('_', ' ').lower()


def friendly(field, raw):
    """One readable sentence for a DRF field error."""
    text, label = str(raw), _label(field)
    low = text.lower()
    if field == 'cover_image':
        if 'no file' in low or 'required' in low:
            return 'Please upload a property image.'
        return 'The cover photo is not a valid image. Please upload a JPG, PNG, GIF, BMP or WEBP file.'
    if field == 'amenities' and ('required' in low or 'blank' in low):
        return 'Please select at least one amenity.'
    if field == 'connect_to_no' and ('required' in low or 'blank' in low):
        return 'Please add a contact number to your profile before posting a property.'
    if 'valid number' in low or 'valid integer' in low:       # DRF words this "A valid number is required."
        return f'Please enter a valid {label}.'
    if '"" is not a valid choice' in low or 'required' in low or 'may not be blank' in low or 'may not be null' in low:
        return f'Please select a {label}.' if field in SELECT_FIELDS else f'Please enter the {label}.'
    if 'valid choice' in low:
        return f'Please select a valid {label}.'
    return f'{label[:1].upper()}{label[1:]}: {text}'


def validation_body(errors):
    """Keeps the response shape the clients already know ({status, msg, errors}) with readable sentences."""
    readable = {}
    for field, raw in errors.items():
        first = raw[0] if isinstance(raw, (list, tuple)) and raw else raw
        readable[field] = [friendly(field, first)]
    msg = next(iter(readable.values()))[0] if readable else 'Error adding property'
    log.warning('property rejected: %s', {f: str(errors[f])[:200] for f in errors})
    return {'status': '0', 'msg': msg, 'message': msg, 'errors': readable}


def refusal(message, code, field=None):
    body = {'status': '0', 'msg': message, 'message': message, 'code': code}
    if field:
        body['errors'] = {field: [message]}
    log.warning('property refused: %s', code)
    return body


def mutable_copy(request_data):
    """A writable QueryDict with the same values and files (request.data itself cannot be deep-copied when uploads are large)."""
    data = QueryDict(mutable=True)
    if hasattr(request_data, 'lists'):
        for key, values in request_data.lists():
            data.setlist(key, list(values))
    else:
        for key, value in dict(request_data).items():
            data.setlist(key, [value])
    return data


def normalise(data):
    """Accept the spellings the web and admin forms send for values the model stores differently."""
    for key in list(data.keys()):
        if data.get(key) in ('null', 'undefined'):
            data[key] = ''
    purchase = str(data.get('purchase_type') or '')
    if purchase.lower() == 'new bookings':
        data['purchase_type'] = 'New bookings'
    for key in ('no_of_cabines', 'no_of_meeting_Rooms', 'no_of_conference_room'):
        value = str(data.get(key) or '')
        if value.endswith('+') and value[:-1].isdigit():       # "10+" -> 10, the column is a whole number
            data[key] = value[:-1]
    return data


def find_owner(user_id):
    if not ObjectId.is_valid(str(user_id or '')):
        return None
    return User.objects.filter(_id=ObjectId(str(user_id)), deleted_at__isnull=True).first()


def fill_contact(data, user):
    """Contact details come from the account when the browser has none (e-mail sign-ups often store "N/A")."""
    mobile = getattr(user, 'mobile_number', '') or getattr(user, 'unverified_mobile', '') or ''
    for field, fallback in (('connect_to_name', user.full_name), ('connect_to_no', mobile), ('connect_to_email', user.email)):
        if str(data.get(field) or '').strip() in BLANKS:
            data[field] = str(fallback or '').strip()[:50]
    valid_types = {value for value, _ in Property.PROPERTY_OWNER_CHOICES}
    if data.get('user_type') not in valid_types:
        data['user_type'] = user.user_type if user.user_type in valid_types else ''


def quota_problem(user_id, featured):
    """Same rule the posting page applies: posting needs a free or paid post left. Accounts without a quota record are unchanged."""
    counts = Counts.objects.filter(user_id=str(user_id)).first()
    if counts is None:
        return None
    if (counts.free_post_count or 0) <= 0 and (counts.paid_post_count or 0) <= 0:
        return refusal(QUOTA_MESSAGE, 'limit_reached')
    if featured and (counts.feature_count or 0) <= 0:
        return refusal(FEATURE_MESSAGE, 'feature_limit_reached', 'mark_as_featured')
    return None


def check_images(files):
    """Validate every gallery file before anything is written. Returns an error message or None."""
    from .site_config import _flags
    limit = int(_flags().get('max_images_per_property') or 0)
    if limit and len(files) > limit:
        return f'A property can have at most {limit} photos.'
    for upload in files:
        name = str(upload.name)[:60]
        if upload.size > MAX_IMAGE_BYTES:
            return f'"{name}" is larger than 50MB. Please choose a smaller image.'
        try:
            serializers.ImageField().run_validation(upload)
        except Exception:     # noqa: BLE001 - any decode failure means "not an image we can keep"
            return f'"{name}" is not a valid image. Please upload JPG, PNG, GIF, BMP or WEBP files.'
        finally:
            upload.seek(0)
    return None


def save_property(validated, gallery):
    """Create the property and its gallery together: if any part fails, nothing (rows or files) is left behind."""
    validated = {k: v for k, v in validated.items() if k != 'property_images'}
    obj = Property(**validated)
    images = []
    try:
        obj.save()
        for upload in gallery:
            image = PropertyImage(property=obj)
            images.append(image)
            image.image.save(upload.name, upload, save=False)
            image.save()
    except Exception:
        discard(obj, images)
        raise
    return obj


def discard(obj, images):
    def quietly(action):
        try:
            action()
        except Exception as e:     # noqa: BLE001 - keep cleaning up the rest
            log.error('property rollback step failed: %s', type(e).__name__)

    for image in images:
        if image.image and image.image._committed:
            quietly(lambda: image.image.delete(save=False))
        if image.pk and not image._state.adding:
            quietly(image.delete)
    for stored in (obj.cover_image, obj.property_video):
        if stored and stored._committed:
            quietly(lambda: stored.delete(save=False))
    if obj.pk and not obj._state.adding:
        quietly(lambda: Property.objects.filter(_id=obj._id).delete())


_FINGERPRINT = ('property_name', 'property_category_type', 'building_type', 'property_type', 'address', 'area', 'carpet_area',
                'property_price', 'rent', 'bhk_type', 'property_floor', 'property_no', 'plot_no', 'property_description')


def _same(a, b):
    return ('' if a is None else str(a).strip()) == ('' if b is None else str(b).strip())


def submission_key(user_id, validated):
    text = '|'.join(str(validated.get(f) if validated.get(f) is not None else '').strip() for f in _FINGERPRINT)
    return 'ag:property:posting:%s:%s' % (user_id, hashlib.sha256(text.encode()).hexdigest()[:24])


def recent_duplicate(user_id, validated):
    """The identical listing this user saved moments ago (a double click or a retried request)."""
    from datetime import timedelta
    from django.utils import timezone
    since = timezone.now() - timedelta(seconds=DUPLICATE_WINDOW_SECONDS)
    rows = Property.objects.filter(user_id=str(user_id), property_name=validated.get('property_name'), created_at__gte=since)
    for row in rows:
        if row.deleted_at is None and all(_same(getattr(row, f), validated.get(f)) for f in _FINGERPRINT if f in validated):
            return row
    return None


def claim(key):
    return redis_cache.claim(key, DUPLICATE_WINDOW_SECONDS)


def release(key):
    redis_cache.release(key)
