"""
Appointment workflow for "Hot Deals & Exclusive Offers" (OffersForYou -> Book Now).

Customer books an appointment on ONE offer -> it goes to that offer's owner/builder (offer.user_id) ->
the owner accepts / rejects (with a reason) / proposes a new schedule -> the customer is notified in-app and
accepts or rejects a proposed schedule.

Identity follows the rest of this project: the caller sends `user_id` (the id the app keeps as `accessToken`).
Every action is authorised by comparing that id with the appointment's customer_id / owner_id, and every
status change is a compare-and-set on (status, version), so two simultaneous actions cannot both win.
Notifications are IN-APP rows only; nothing is sent by e-mail, SMS, WhatsApp or push.
"""
import json
import random
import re
import string
from datetime import datetime, timedelta

import pytz
from bson import ObjectId
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.core.validators import validate_email
from rest_framework import status as http
from rest_framework.response import Response
from rest_framework.views import APIView

from . import promotions
from .models import AppointmentNotification, Offer, OfferAppointment, Property, User

IST = pytz.timezone('Asia/Kolkata')

PENDING, ACCEPTED, REJECTED = 'PENDING', 'ACCEPTED', 'REJECTED'
RESCHEDULED, CANCELLED, COMPLETED = 'RESCHEDULED', 'CANCELLED', 'COMPLETED'
ALL_STATUSES = [PENDING, ACCEPTED, REJECTED, RESCHEDULED, CANCELLED, COMPLETED]
ACTIVE_STATUSES = [PENDING, ACCEPTED, RESCHEDULED]

OPEN_HOUR, CLOSE_HOUR = 8, 21          # appointments between 08:00 and 21:00 IST
MIN_LEAD = timedelta(minutes=30)       # not earlier than 30 minutes from now
MAX_ADVANCE = timedelta(days=90)
MAX_ACTIVE_PER_OFFER = 3               # active appointments one customer may hold on one offer


# --------------------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------------------
def _now():
    return datetime.now(IST)


def _reply(message, code=http.HTTP_200_OK, data=None, **extra):
    body = {'status': 1 if code < 400 else 0, 'message': message}
    if data is not None:
        body['data'] = data
    body.update(extra)
    return Response(body, status=code)


def _fail(message, code=http.HTTP_400_BAD_REQUEST):
    return _reply(message, code)


def _text(value, limit):
    return str(value or '').strip()[:limit]


def _load(text, default):
    try:
        return json.loads(text) if text else default
    except (TypeError, ValueError):
        return default


def _oid(value):
    try:
        return ObjectId(str(value)) if value and ObjectId.is_valid(str(value)) else None
    except Exception:
        return None


def _auth(user_id):
    """The acting user must exist, be undeleted and verified (blocked users have status 'Block')."""
    oid = _oid(user_id)
    if not oid:
        return None, _fail('Please log in to continue.', http.HTTP_401_UNAUTHORIZED)
    user = User.objects.filter(_id=oid, deleted_at__isnull=True).first()
    if not user or str(user.status).lower() != 'verified':
        return None, _fail('Your account is not allowed to perform this action.', http.HTTP_401_UNAUTHORIZED)
    return user, None


def _parse_when(date_s, time_s):
    """-> (date_str, time_str, aware datetime) or raises ValueError with a user-facing message."""
    date_s, time_s = _text(date_s, 10), _text(time_s, 5)
    try:
        day = datetime.strptime(date_s, '%Y-%m-%d')
    except ValueError:
        raise ValueError('Please choose a valid date (YYYY-MM-DD).')
    try:
        clock = datetime.strptime(time_s, '%H:%M')
    except ValueError:
        raise ValueError('Please choose a valid time (HH:MM).')
    if not (OPEN_HOUR <= clock.hour < CLOSE_HOUR or (clock.hour == CLOSE_HOUR and clock.minute == 0)):
        raise ValueError('Appointments are available between 08:00 and 21:00.')
    when = IST.localize(day.replace(hour=clock.hour, minute=clock.minute))
    now = _now()
    if when < now + MIN_LEAD:
        raise ValueError('Please choose a date and time at least 30 minutes from now.')
    if when > now + MAX_ADVANCE:
        raise ValueError('Appointments can be booked up to 90 days in advance.')
    return date_s, time_s, when


def _start_of(appt):
    return IST.localize(datetime.strptime(f'{appt.appointment_date} {appt.appointment_time}', '%Y-%m-%d %H:%M'))


def _new_public_id():
    alphabet = string.ascii_uppercase + string.digits
    while True:
        pid = f"APT-{_now().strftime('%Y%m%d')}-{''.join(random.choices(alphabet, k=6))}"
        if not OfferAppointment.objects.filter(appointment_id=pid).exists():
            return pid


def _role(appt, user_id):
    uid = str(user_id)
    if uid == str(appt.customer_id):
        return 'customer'
    if uid == str(appt.owner_id):
        return 'owner'
    return None


def _owner_slot_taken(appt, date_s, time_s):
    return OfferAppointment.objects.filter(
        owner_id=appt.owner_id, status=ACCEPTED, appointment_date=date_s, appointment_time=time_s,
    ).exclude(_id=appt._id).exists()


def _notify(user_id, appt, event, title, message):
    """In-app notification. A failure here must never break the appointment action itself."""
    try:
        AppointmentNotification.objects.create(
            user_id=str(user_id), appointment_id=appt.appointment_id, event=event,
            title=_text(title, 200), message=_text(message, 500),
        )
    except Exception:
        pass


def _apply(appt, to_status, actor_id, role, action, note='', extra=None, entry_extra=None):
    """Compare-and-set status change + append-only history entry. False if someone else changed it first."""
    history = _load(appt.appointment_history, [])
    entry = {
        'action': action, 'from_status': appt.status, 'to_status': to_status,
        'by': str(actor_id), 'by_role': role, 'note': _text(note, 500), 'at': _now().isoformat(),
        # the schedule as it was BEFORE this change, so earlier dates/times are never lost
        'date': appt.appointment_date, 'time': appt.appointment_time,
    }
    entry.update(entry_extra or {})
    history.append(entry)
    fields = {
        'status': to_status, 'appointment_history': json.dumps(history),
        'version': appt.version + 1, 'updated_at': _now(),
    }
    fields.update(extra or {})
    changed = OfferAppointment.objects.filter(_id=appt._id, version=appt.version, status=appt.status).update(**fields)
    return changed == 1


def _allowed_actions(appt, role):
    s = appt.status
    if role == 'owner':
        if s == PENDING:
            return ['accept', 'reject', 'reschedule']
        if s == RESCHEDULED:
            return ['reschedule', 'cancel']
        if s == ACCEPTED:
            acts = ['reschedule', 'cancel']
            try:
                if _start_of(appt) <= _now():
                    acts.append('complete')
            except ValueError:
                pass
            return acts
    if role == 'customer':
        if s == PENDING or s == ACCEPTED:
            return ['cancel']
        if s == RESCHEDULED:
            return ['accept_reschedule', 'reject_reschedule', 'cancel']
    return []


def _media(path):
    path = str(path or '')
    if not path:
        return ''
    return path if path.startswith(('http://', 'https://', '/')) else f'/media/{path}'


def _serialize(appt, viewer_id):
    role = _role(appt, viewer_id)
    prop = Property.objects.filter(_id=_oid(appt.property_id)).first() if _oid(appt.property_id) else None
    offer = Offer.objects.filter(_id=_oid(appt.offer_id)).first() if _oid(appt.offer_id) else None
    owner = User.objects.filter(_id=_oid(appt.owner_id)).first() if _oid(appt.owner_id) else None
    show_owner_phone = role == 'owner' or appt.status in (ACCEPTED, COMPLETED)
    return {
        'appointment_id': appt.appointment_id,
        'status': appt.status,
        'role': role,
        'allowed_actions': _allowed_actions(appt, role),
        'appointment_date': appt.appointment_date,
        'appointment_time': appt.appointment_time,
        'offer_id': appt.offer_id,
        'offer_name': (offer.offer_name if offer else '') or appt.offer_name,
        'offer_description': offer.offer_description if offer else '',
        'offer_image': _media(offer.offer_img) if offer else '',
        'property_id': appt.property_id,
        'property_name': (prop.property_name if prop else '') or appt.property_name,
        'property_image': _media(prop.cover_image) if prop else '',
        'property_location': ', '.join(
            p for p in [(prop.address_area or '') if prop else '', (prop.city_name or '') if prop else ''] if p),
        'owner_id': appt.owner_id,
        'owner_type': appt.owner_type,
        'owner_name': (owner.full_name if owner else '') or '',
        'owner_company': (owner.company_name if owner else '') or '',
        'owner_phone': (f'{owner.country_code} {owner.mobile_number}' if owner and show_owner_phone else ''),
        'customer_id': appt.customer_id,
        'customer_name': appt.customer_name,
        'customer_phone': appt.customer_phone,
        'customer_email': appt.customer_email,
        'customer_message': appt.customer_message,
        'rejection_reason': appt.rejection_reason,
        'cancellation_reason': appt.cancellation_reason,
        'reschedule_proposal': _load(appt.reschedule_proposal, None),
        'accepted_at': appt.accepted_at, 'rejected_at': appt.rejected_at,
        'cancelled_at': appt.cancelled_at, 'completed_at': appt.completed_at,
        'created_at': appt.created_at, 'updated_at': appt.updated_at,
    }


def _status_counts(**base):
    counts = {'ALL': OfferAppointment.objects.filter(**base).count()}
    for s in ALL_STATUSES:
        counts[s] = OfferAppointment.objects.filter(status=s, **base).count()
    return counts


def _load_appt(user_id, appointment_id, allowed_roles):
    """-> (user, appt, role, error_response). Enforces that the caller belongs to THIS appointment."""
    user, err = _auth(user_id)
    if err:
        return None, None, None, err
    appt = OfferAppointment.objects.filter(appointment_id=_text(appointment_id, 40)).first()
    if not appt:
        return None, None, None, _fail('Appointment not found.', http.HTTP_404_NOT_FOUND)
    role = _role(appt, user._id)
    if role is None:
        # same response as "not found" so ids of other people's appointments are not confirmable
        return None, None, None, _fail('Appointment not found.', http.HTTP_404_NOT_FOUND)
    if role not in allowed_roles:
        return None, None, None, _fail('You are not allowed to perform this action on this appointment.',
                                       http.HTTP_403_FORBIDDEN)
    return user, appt, role, None


def _conflict():
    return _fail('This appointment was just changed by someone else. Please refresh and try again.',
                 http.HTTP_409_CONFLICT)


def _bad_state(appt, action):
    return _fail(f'An appointment that is {appt.status} cannot be {action}.', http.HTTP_409_CONFLICT)


def _fresh(appt):
    return OfferAppointment.objects.filter(_id=appt._id).first() or appt


# --------------------------------------------------------------------------------------------------
# customer: what the booking dialog shows (no owner phone / e-mail)
# --------------------------------------------------------------------------------------------------
class GetOfferBookingInfoAPIView(APIView):
    def post(self, request):
        user, err = _auth(request.data.get('user_id'))
        if err:
            return err
        offer_oid = _oid(request.data.get('offer_id'))
        offer = Offer.objects.filter(_id=offer_oid, deleted_at__isnull=True).first() if offer_oid else None
        if not offer or offer.status != 'Approved' or not promotions.is_open(offer._id):
            return _fail('This offer is no longer available.', http.HTTP_404_NOT_FOUND)
        owner = User.objects.filter(_id=_oid(offer.user_id), deleted_at__isnull=True).first()
        if not owner:
            return _fail('The owner of this offer is currently unavailable.', http.HTTP_409_CONFLICT)
        properties = []
        for pid in [p.strip() for p in str(offer.property_id or '').split(',') if p.strip()]:
            prop = Property.objects.filter(_id=_oid(pid), deleted_at__isnull=True).first()
            if prop:
                properties.append({
                    'property_id': pid, 'property_name': prop.property_name, 'property_image': _media(prop.cover_image),
                    'property_location': ', '.join(p for p in [prop.address_area or '', prop.city_name or ''] if p),
                })
        if not properties:
            return _fail('The property for this offer is no longer available.', http.HTTP_404_NOT_FOUND)
        return _reply('Booking info fetched.', data={
            'offer_id': str(offer._id), 'offer_name': offer.offer_name, 'offer_description': offer.offer_description,
            'offer_image': _media(offer.offer_img), 'properties': properties,
            'owner_name': owner.full_name or '', 'owner_company': owner.company_name or '',
            'owner_type': str(owner.user_type or ''), 'is_own_offer': str(owner._id) == str(user._id),
        })


# --------------------------------------------------------------------------------------------------
# customer: create
# --------------------------------------------------------------------------------------------------
class CreateOfferAppointmentAPIView(APIView):
    def post(self, request):
        d = request.data
        user, err = _auth(d.get('user_id'))
        if err:
            return err

        offer_oid = _oid(d.get('offer_id'))
        offer = Offer.objects.filter(_id=offer_oid, deleted_at__isnull=True).first() if offer_oid else None
        if not offer or offer.status != 'Approved' or not promotions.is_open(offer._id):
            return _fail('This offer is no longer available.', http.HTTP_404_NOT_FOUND)

        offer_property_ids = [p.strip() for p in str(offer.property_id or '').split(',') if p.strip()]
        property_id = _text(d.get('property_id'), 40) or (offer_property_ids[0] if offer_property_ids else '')
        if property_id not in offer_property_ids:
            return _fail('That property is not part of this offer.')
        prop = Property.objects.filter(_id=_oid(property_id), deleted_at__isnull=True).first()
        if not prop:
            return _fail('The property for this offer is no longer available.', http.HTTP_404_NOT_FOUND)

        # The appointment goes to whoever owns this offer, never to a fixed account.
        owner = User.objects.filter(_id=_oid(offer.user_id), deleted_at__isnull=True).first()
        if not owner:
            return _fail('The owner of this offer is currently unavailable.', http.HTTP_409_CONFLICT)
        if str(owner._id) == str(user._id):
            return _fail('You cannot book an appointment on your own offer.')

        try:
            date_s, time_s, _when = _parse_when(d.get('appointment_date'), d.get('appointment_time'))
        except ValueError as exc:
            return _fail(str(exc))

        name = _text(d.get('customer_name'), 100)
        phone = re.sub(r'[\s\-]', '', _text(d.get('customer_phone'), 20))
        phone = re.sub(r'^(\+91|91|0)(?=\d{10}$)', '', phone)
        email = _text(d.get('customer_email'), 254)
        if len(name) < 2:
            return _fail('Please enter your name.')
        if not re.fullmatch(r'\d{10}', phone):
            return _fail('Please enter a valid 10-digit contact number.')
        if email:
            try:
                validate_email(email)
            except ValidationError:
                return _fail('Please enter a valid e-mail address.')

        mine_active = OfferAppointment.objects.filter(
            customer_id=str(user._id), offer_id=str(offer._id), status__in=ACTIVE_STATUSES)
        if mine_active.filter(appointment_date=date_s, appointment_time=time_s).exists():
            return _fail('You already have an appointment for this offer at that date and time.',
                         http.HTTP_409_CONFLICT)
        if mine_active.count() >= MAX_ACTIVE_PER_OFFER:
            return _fail('You already have several open appointments for this offer. '
                         'Please wait for a response or cancel one first.', http.HTTP_409_CONFLICT)

        appt = OfferAppointment.objects.create(
            appointment_id=_new_public_id(), offer_id=str(offer._id), property_id=property_id,
            customer_id=str(user._id), owner_id=str(owner._id), owner_type=str(owner.user_type or ''),
            offer_name=_text(offer.offer_name, 255), property_name=_text(prop.property_name, 255),
            appointment_date=date_s, appointment_time=time_s,
            customer_name=name, customer_phone=phone, customer_email=email,
            customer_message=_text(d.get('customer_message'), 500),
            status=PENDING, version=0,
            appointment_history=json.dumps([{
                'action': 'CREATED', 'from_status': None, 'to_status': PENDING, 'by': str(user._id),
                'by_role': 'customer', 'note': _text(d.get('customer_message'), 500), 'at': _now().isoformat(),
                'date': date_s, 'time': time_s,
            }]),
        )

        # Two simultaneous identical submissions: keep the earliest, drop this one.
        twins = list(OfferAppointment.objects.filter(
            customer_id=str(user._id), offer_id=str(offer._id), status__in=ACTIVE_STATUSES,
            appointment_date=date_s, appointment_time=time_s).order_by('_id'))
        if len(twins) > 1 and str(twins[0]._id) != str(appt._id):
            OfferAppointment.objects.filter(_id=appt._id).delete()
            return _fail('You already have an appointment for this offer at that date and time.',
                         http.HTTP_409_CONFLICT)

        _notify(owner._id, appt, 'APPOINTMENT_REQUESTED', 'New appointment request',
                f'{name} requested an appointment for "{appt.offer_name}" on {date_s} at {time_s}.')
        return _reply('Appointment request sent. You will be notified when the owner responds.',
                      http.HTTP_201_CREATED, data=_serialize(appt, user._id))


# --------------------------------------------------------------------------------------------------
# lists + history
# --------------------------------------------------------------------------------------------------
class _ListBase(APIView):
    party_field = None   # 'customer_id' | 'owner_id'

    def post(self, request):
        d = request.data
        user, err = _auth(d.get('user_id'))
        if err:
            return err
        base = {self.party_field: str(user._id)}
        query = OfferAppointment.objects.filter(**base)
        wanted = [s.strip().upper() for s in str(d.get('status') or '').split(',') if s.strip()]
        wanted = [s for s in wanted if s in ALL_STATUSES]
        if wanted:
            query = query.filter(status__in=wanted)
        try:
            page = max(int(d.get('page', 1)), 1)
            page_size = min(max(int(d.get('page_size', 20)), 1), 50)
        except (TypeError, ValueError):
            return _fail('page and page_size must be numbers.')
        paginator = Paginator(query.order_by('-_id'), page_size)
        if page > max(paginator.num_pages, 1):
            rows = []
        else:
            rows = [_serialize(a, user._id) for a in paginator.get_page(page)]
        return _reply('Appointments fetched.', data=rows, counts=_status_counts(**base),
                      total_count=paginator.count, total_pages=max(paginator.num_pages, 1), current_page=page)


class GetMyOfferAppointmentsAPIView(_ListBase):
    party_field = 'customer_id'


class GetOfferAppointmentRequestsAPIView(_ListBase):
    party_field = 'owner_id'


class GetOfferAppointmentHistoryAPIView(APIView):
    def post(self, request):
        user, appt, _role_, err = _load_appt(
            request.data.get('user_id'), request.data.get('appointment_id'), ('customer', 'owner'))
        if err:
            return err
        return _reply('Appointment history fetched.', data=_serialize(appt, user._id),
                      history=_load(appt.appointment_history, []))


# --------------------------------------------------------------------------------------------------
# owner / builder actions
# --------------------------------------------------------------------------------------------------
class AcceptOfferAppointmentAPIView(APIView):
    def post(self, request):
        user, appt, role, err = _load_appt(request.data.get('user_id'), request.data.get('appointment_id'), ('owner',))
        if err:
            return err
        if appt.status != PENDING:
            return _bad_state(appt, 'accepted')
        if _owner_slot_taken(appt, appt.appointment_date, appt.appointment_time):
            return _fail('You already have an accepted appointment at that date and time.', http.HTTP_409_CONFLICT)
        if not _apply(appt, ACCEPTED, user._id, role, 'ACCEPTED', extra={'accepted_at': _now()}):
            return _conflict()
        appt = _fresh(appt)
        _notify(appt.customer_id, appt, 'APPOINTMENT_ACCEPTED', 'Appointment accepted',
                f'Your appointment for "{appt.offer_name}" on {appt.appointment_date} at {appt.appointment_time} was accepted.')
        return _reply('Appointment accepted.', data=_serialize(appt, user._id))


class RejectOfferAppointmentAPIView(APIView):
    def post(self, request):
        user, appt, role, err = _load_appt(request.data.get('user_id'), request.data.get('appointment_id'), ('owner',))
        if err:
            return err
        reason = _text(request.data.get('reason'), 500)
        if len(reason) < 3:
            return _fail('Please give a reason for rejecting this appointment.')
        if appt.status != PENDING:
            return _bad_state(appt, 'rejected')
        if not _apply(appt, REJECTED, user._id, role, 'REJECTED', note=reason,
                      extra={'rejection_reason': reason, 'rejected_at': _now()}):
            return _conflict()
        appt = _fresh(appt)
        _notify(appt.customer_id, appt, 'APPOINTMENT_REJECTED', 'Appointment rejected',
                f'Your appointment for "{appt.offer_name}" was rejected. Reason: {reason}')
        return _reply('Appointment rejected.', data=_serialize(appt, user._id))


class RescheduleOfferAppointmentAPIView(APIView):
    """Owner proposes a new schedule. The current schedule (and any earlier proposal) stays in the history."""

    def post(self, request):
        d = request.data
        user, appt, role, err = _load_appt(d.get('user_id'), d.get('appointment_id'), ('owner',))
        if err:
            return err
        if appt.status not in (PENDING, ACCEPTED, RESCHEDULED):
            return _bad_state(appt, 'rescheduled')
        try:
            date_s, time_s, _when = _parse_when(d.get('new_date'), d.get('new_time'))
        except ValueError as exc:
            return _fail(str(exc))
        if (date_s, time_s) == (appt.appointment_date, appt.appointment_time):
            return _fail('Please propose a different date or time.')
        if _owner_slot_taken(appt, date_s, time_s):
            return _fail('You already have an accepted appointment at that date and time.', http.HTTP_409_CONFLICT)
        message = _text(d.get('message'), 500)
        previous = _load(appt.reschedule_proposal, None)
        proposal = {'date': date_s, 'time': time_s, 'message': message,
                    'proposed_by': str(user._id), 'proposed_at': _now().isoformat()}
        entry_extra = {'proposed_date': date_s, 'proposed_time': time_s}
        if previous:
            entry_extra['replaced_proposal'] = previous
        if not _apply(appt, RESCHEDULED, user._id, role, 'RESCHEDULE_PROPOSED', note=message,
                      extra={'reschedule_proposal': json.dumps(proposal)}, entry_extra=entry_extra):
            return _conflict()
        appt = _fresh(appt)
        _notify(appt.customer_id, appt, 'RESCHEDULE_PROPOSED', 'New schedule proposed',
                f'The owner proposed {date_s} at {time_s} for "{appt.offer_name}" '
                f'(instead of {appt.appointment_date} at {appt.appointment_time}).')
        return _reply('New schedule proposed to the customer.', data=_serialize(appt, user._id))


class CompleteOfferAppointmentAPIView(APIView):
    def post(self, request):
        user, appt, role, err = _load_appt(request.data.get('user_id'), request.data.get('appointment_id'), ('owner',))
        if err:
            return err
        if appt.status != ACCEPTED:
            return _bad_state(appt, 'completed')
        if _start_of(appt) > _now():
            return _fail('This appointment has not taken place yet.', http.HTTP_409_CONFLICT)
        if not _apply(appt, COMPLETED, user._id, role, 'COMPLETED', extra={'completed_at': _now()}):
            return _conflict()
        return _reply('Appointment marked as completed.', data=_serialize(_fresh(appt), user._id))


# --------------------------------------------------------------------------------------------------
# customer actions
# --------------------------------------------------------------------------------------------------
class RespondOfferRescheduleAPIView(APIView):
    """Customer accepts or rejects the owner's proposed schedule."""

    def post(self, request):
        d = request.data
        user, appt, role, err = _load_appt(d.get('user_id'), d.get('appointment_id'), ('customer',))
        if err:
            return err
        decision = _text(d.get('decision'), 10).lower()
        if decision not in ('accept', 'reject'):
            return _fail("decision must be 'accept' or 'reject'.")
        proposal = _load(appt.reschedule_proposal, None)
        if appt.status != RESCHEDULED or not proposal:
            return _fail('There is no proposed schedule to respond to.', http.HTTP_409_CONFLICT)
        note = _text(d.get('message'), 500)

        if decision == 'accept':
            if _owner_slot_taken(appt, proposal['date'], proposal['time']):
                return _fail('That slot has just been taken. Please ask the owner for another schedule.',
                             http.HTTP_409_CONFLICT)
            ok = _apply(appt, ACCEPTED, user._id, role, 'RESCHEDULE_ACCEPTED', note=note,
                        extra={'appointment_date': proposal['date'], 'appointment_time': proposal['time'],
                               'reschedule_proposal': '', 'accepted_at': _now()},
                        entry_extra={'new_date': proposal['date'], 'new_time': proposal['time']})
            if not ok:
                return _conflict()
            appt = _fresh(appt)
            _notify(appt.owner_id, appt, 'RESCHEDULE_ACCEPTED', 'Schedule accepted',
                    f'{appt.customer_name} accepted {appt.appointment_date} at {appt.appointment_time} for "{appt.offer_name}".')
            return _reply('Appointment confirmed for the new schedule.', data=_serialize(appt, user._id))

        # rejected: back to PENDING so the owner can accept the original request, reject it, or propose again
        ok = _apply(appt, PENDING, user._id, role, 'RESCHEDULE_REJECTED', note=note,
                    extra={'reschedule_proposal': ''}, entry_extra={'rejected_proposal': proposal})
        if not ok:
            return _conflict()
        appt = _fresh(appt)
        _notify(appt.owner_id, appt, 'RESCHEDULE_REJECTED', 'Schedule declined',
                f'{appt.customer_name} declined {proposal["date"]} at {proposal["time"]} for "{appt.offer_name}". '
                f'Please accept the original time ({appt.appointment_date} {appt.appointment_time}), reject, or propose another.')
        return _reply('Proposed schedule declined. The owner can propose another.', data=_serialize(appt, user._id))


class CancelOfferAppointmentAPIView(APIView):
    """Customer: PENDING / ACCEPTED / RESCHEDULED. Owner: ACCEPTED / RESCHEDULED (a PENDING one is rejected instead)."""

    def post(self, request):
        user, appt, role, err = _load_appt(
            request.data.get('user_id'), request.data.get('appointment_id'), ('customer', 'owner'))
        if err:
            return err
        allowed = ACTIVE_STATUSES if role == 'customer' else (ACCEPTED, RESCHEDULED)
        if appt.status not in allowed:
            return _bad_state(appt, 'cancelled')
        reason = _text(request.data.get('reason'), 500)
        if role == 'owner' and len(reason) < 3:
            return _fail('Please give a reason for cancelling.')
        if not _apply(appt, CANCELLED, user._id, role, 'CANCELLED', note=reason,
                      extra={'cancellation_reason': reason, 'cancelled_at': _now(), 'reschedule_proposal': ''}):
            return _conflict()
        appt = _fresh(appt)
        other = appt.owner_id if role == 'customer' else appt.customer_id
        who = 'The customer' if role == 'customer' else 'The owner'
        _notify(other, appt, 'APPOINTMENT_CANCELLED', 'Appointment cancelled',
                f'{who} cancelled the appointment for "{appt.offer_name}" on {appt.appointment_date} at '
                f'{appt.appointment_time}.' + (f' Reason: {reason}' if reason else ''))
        return _reply('Appointment cancelled.', data=_serialize(appt, user._id))


# --------------------------------------------------------------------------------------------------
# in-app notifications
# --------------------------------------------------------------------------------------------------
class GetAppointmentNotificationsAPIView(APIView):
    def post(self, request):
        user, err = _auth(request.data.get('user_id'))
        if err:
            return err
        query = AppointmentNotification.objects.filter(user_id=str(user._id))
        rows = list(query.order_by('-_id')[:50])
        data = [{'id': str(n._id), 'appointment_id': n.appointment_id, 'event': n.event, 'title': n.title,
                 'message': n.message, 'is_read': bool(n.is_read), 'created_at': n.created_at} for n in rows]
        return _reply('Notifications fetched.', data=data, unread_count=query.filter(is_read=0).count())


class MarkAppointmentNotificationsReadAPIView(APIView):
    def post(self, request):
        user, err = _auth(request.data.get('user_id'))
        if err:
            return err
        AppointmentNotification.objects.filter(user_id=str(user._id), is_read=0).update(is_read=1)
        return _reply('Notifications marked as read.')
