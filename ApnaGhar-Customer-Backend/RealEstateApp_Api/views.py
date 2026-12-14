import operator
import random
from Admin import settings
import os
import requests
from sqlite3 import DatabaseError
from rest_framework import generics
from rest_framework.response import Response
from rest_framework import status
from . import rbac
from .models import *
from .serializers import *
from Api.models import DynamicPricingKeys
from rest_framework.authtoken.models import Token
from django.contrib.auth import authenticate
from .serializers import *
from rest_framework.exceptions import ValidationError
from bson import ObjectId
from bson.errors import InvalidId
from rest_framework import generics, status
from rest_framework.response import Response
from django.db import DatabaseError
from django.db.models import Count
from django.db.models import Q, F, Func, IntegerField,Min,Max 
from bson.regex import Regex
# from nltk.corpus import stopwords
from django.db import DatabaseError
from datetime import datetime, timedelta
from django.utils import timezone
import logging
import re
import json
import time
from . import customer_session, feedback_center, ownership, payments, promotions, subscriptions, tour_admin
from agora_token_builder import RtcTokenBuilder
from rest_framework.pagination import PageNumberPagination
from django.core.paginator import Paginator

# firebase notification 
from Api.firebase_helper import send_push_notification
from rest_framework.views import APIView

from dateutil.relativedelta import relativedelta
logger = logging.getLogger(__name__)
from functools import reduce
from operator import or_
from django.db.models import Q,F,Case,When,FloatField
from django.db.models.functions import Cast
from datetime import datetime
from pytz import timezone as pytz_timezone
from bson.decimal128 import Decimal128
from decimal import Decimal
from collections import defaultdict 
import razorpay
from .config_manager import (
    ConfigError, get_razorpay_config, verify_payment_signature,
)
from django.conf import settings
import hmac, hashlib
from django.utils.timezone import now
from datetime import timedelta
from . import identity, sms_otp
from django.db.models import Q



# ------------------------------------------------------------------------------------------------
# --------------------------------- User api's --------------------------------- #
# ------------------------------------------------------------------------------------------------

class UserCreateAPIView(generics.CreateAPIView):
    # queryset = User.objects.all()
    serializer_class = UserSerializer

    def post(self, request, *args, **kwargs):
        try:
            mobile_number, _cc = identity.tidy_mobile(request.data.get('mobile_number'), request.data.get('country_code'))

            # Check if the mobile number is registered
            user = User.objects.filter(mobile_number=mobile_number, deleted_at__isnull=True).first()
            if not user:
                return Response({
                    'status': 0,
                    'message': 'Mobile Number is not registered or User is Deleted.'
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # Ensure the mobile number is verified before allowing updates
            if user.status != 'Verified':
                return Response({
                    'status': 0,
                    'message': 'Mobile Number is not verified. Please verify OTP first.'
                }, status=status.HTTP_400_BAD_REQUEST)

            # This anonymous endpoint only COMPLETES a new mobile sign-up. It must never rewrite an account that already exists
            # (otherwise a second "registration" with the same number would replace that customer's e-mail, name and role).
            email = identity.clean_email(request.data.get('email'))
            if str(user.full_name or '').strip():
                same = (str(request.data.get('full_name') or '').strip() == user.full_name.strip() and email == identity.clean_email(user.email))
                if same:        # a retry of the call that has just succeeded
                    return Response({'status': 1, 'message': 'User updated successfully', 'data': self.get_serializer(user).data}, status=status.HTTP_200_OK)
                return Response(identity.body('mobile'), status=status.HTTP_409_CONFLICT)
            identity.assert_free(user.mobile_number, user.country_code, email, exclude=user._id)

            # First completion of a mobile sign-up: the published Terms / Privacy versions must have been accepted
            from . import legal_center
            legal_snapshot, refused = legal_center.check_signup(request.data.get('legal_acceptance'))
            if refused:
                return Response({'status': 0, 'code': refused[0], 'message': refused[1]}, status=status.HTTP_400_BAD_REQUEST)

            # profile fields only: the login number, status and account flags are never taken from the request
            data = {k: request.data.get(k) for k in ('full_name', 'company_name', 'city', 'user_type', 'experience', 'proprietorship') if k in request.data}
            if email:
                data['email'] = email
            if request.FILES.get('profile_image'):
                data['profile_image'] = request.FILES['profile_image']
            if data.get('user_type') == 'Builder/Developer':
                data['user_type'] = 'Builder'
            serializer = self.get_serializer(user, data=data, partial=True)
            if serializer.is_valid():
                updated_user = serializer.save()
                legal_center.record_acceptances(updated_user._id, legal_snapshot, 'mobile_signup')
                headers = self.get_success_headers(serializer.data)

                # Log user update in Activity (Optional)
                Activity.objects.create(
                    activity_id=updated_user._id,
                    type='User',
                    sentance='Account updated by',
                    user_id=updated_user._id,
                    username=updated_user.mobile_number,
                    user_profile=updated_user.profile_image,
                )

                return Response({
                    'status': 1,
                    'message': 'User updated successfully',
                    'data': serializer.data
                }, status=status.HTTP_200_OK, headers=headers)

            return Response({
                'status': 0,
                'message': 'Failed to update user',
                'errors': serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)

        except identity.IdentityTaken as e:
            return Response(e.detail, status=status.HTTP_409_CONFLICT)
        except Exception as e:
            return Response({
                'status': 0,
                'message': 'An error occurred',
                'error': str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class GenerateOTPAPIView(generics.CreateAPIView):
    serializer_class = UserSerializer

    def post(self, request, *args, **kwargs):
        data = {k: request.data.get(k) for k in ('mobile_number', 'country_code') if k in request.data}
        if data.get('mobile_number'):
            data['mobile_number'], data['country_code'] = identity.tidy_mobile(data['mobile_number'], data.get('country_code'))
        email = identity.clean_email(request.data.get('email'))
        serializer = self.get_serializer(data=data)
        if not serializer.is_valid():
            return Response({
                'status': 0,
                'message': 'Validation error',
                'errors': serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)

        mobile_number = serializer.validated_data['mobile_number']
        country_code = serializer.validated_data['country_code']

        if 'legal_acceptance' in request.data:          # refuse before an SMS is spent and an account is created
            from .legal_center import check_signup
            _refused = check_signup(request.data.get('legal_acceptance'))[1]
            if _refused:
                return Response({'status': 0, 'code': _refused[0], 'message': _refused[1]}, status=status.HTTP_400_BAD_REQUEST)

        _blocked = sms_otp.precheck(country_code, mobile_number)
        if _blocked:
            return Response({'status': 0, 'message': _blocked[0]}, status=_blocked[1])

        # No SMS and no account row when the number or e-mail already belongs to someone. The only number that may be "registered again"
        # is this account's own sign-up that was never completed (not verified yet, or verified but with no name and no e-mail).
        existing = User.objects.filter(
            mobile_number=mobile_number,
            country_code=country_code,
            deleted_at__isnull=True
        ).first()
        unfinished = existing and (existing.status == 'Unverified' or (existing.status == 'Verified' and not (existing.full_name or existing.email)))
        resume = existing._id if unfinished else None
        if identity.taken(mobile_number, country_code, email, exclude=resume):
            from .auth_password import duplicate_signup_reply
            return duplicate_signup_reply(_otp_client_ip(request))

        # Send BEFORE creating the account: the send slot is atomic, so parallel clicks cannot create duplicate accounts
        sent = sms_otp.send(country_code, mobile_number, 'register', ip=_otp_client_ip(request))
        if not sent['ok']:
            return _otp_send_response(sent)

        # Check if the user already exists and is unverified
        user = User.objects.filter(
            mobile_number=mobile_number,
            country_code=country_code,
            deleted_at__isnull=True
        ).first()

        if user:
            user.otp = ''
            if user.status != 'Verified':          # never take away a verification that was already proven
                user.status = 'Unverified'
            user.save()
        else:
            # Create a new user with Unverified status
            user = User.objects.create(
                mobile_number=mobile_number,
                country_code=country_code,
                otp='',
                status='Unverified'
            )

            # Fetch first Settings object
            settings = Settings.objects.first()

            # Only create Counts if not already created
            if not Counts.objects.filter(user_id=str(user._id)):
                Counts.objects.create(
                    user_id=str(user._id),
                    free_view_count=int(settings.free_view_count or 0),
                    free_post_count=int(settings.free_post_count or 0),
                    free_project_view_count=int(settings.free_project_view_count or 0),
                    free_project_post_count=int(settings.free_project_post_count or 0),
                )

        return _otp_send_response(sent)


def _otp_client_ip(request):
    return (request.META.get('HTTP_X_REAL_IP') or request.META.get('REMOTE_ADDR') or '')[:60]


def _otp_send_response(sent):
    """The code itself is never part of a response."""
    if not sent['ok']:
        return Response({'status': 0, 'message': sent['message']}, status=sent['http'])
    return Response({'status': 1, 'message': sent['message'], 'otp_length': sent['otp_length'], 'resend_after': sent['resend_after']},
                    status=status.HTTP_200_OK)


class GenerateLoginOTPAPIView(generics.CreateAPIView):
    # queryset = User.objects.all()
    serializer_class = UserSerializer

    def post(self, request, *args, **kwargs):
        from .auth_settings import policy as _auth_policy
        if not _auth_policy().get('mobile_otp_login_enabled'):
            return Response({'status': 0, 'code': 'feature_disabled', 'message': 'Mobile OTP login is currently unavailable.'}, status=status.HTTP_403_FORBIDDEN)
        mobile_number = request.data.get('mobile_number')
        country_code = request.data.get('country_code')
        if mobile_number and country_code:
            mobile_number, country_code = identity.tidy_mobile(mobile_number, country_code)

        if not mobile_number or not country_code:
            return Response({
                'status': 0,
                'message': 'Validation error',
                'errors': {'mobile_number': ['This field is required.'], 'country_code': ['This field is required.']}
            }, status=status.HTTP_400_BAD_REQUEST)

        _blocked = sms_otp.precheck(country_code, mobile_number)
        if _blocked:
            return Response({'status': 0, 'message': _blocked[0]}, status=_blocked[1])

        # The account is checked first: no SMS is spent on unknown or blocked numbers
        contact = User.objects.filter(mobile_number=mobile_number, country_code=country_code, deleted_at__isnull=True).first()
        if not contact:
            return Response({'status': 0, 'message': 'Not found..!'}, status=status.HTTP_200_OK)
        if __import__('RealEstateApp_Api.account_guard', fromlist=['x']).is_blocked_now(contact):
            return Response({
                'status': 0,
                'message': 'Mobile number is blocked.'
            }, status=status.HTTP_400_BAD_REQUEST)

        sent = sms_otp.send(country_code, mobile_number, 'login', ip=_otp_client_ip(request))
        return _otp_send_response(sent)


class VerifyOTPAPIView(generics.GenericAPIView):
    serializer_class = VerifyOTPSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        mobile_number = serializer.validated_data.get('mobile_number')
        country_code = serializer.validated_data.get('country_code')
        otp = serializer.validated_data.get('otp')
        mobile_number, country_code = identity.tidy_mobile(mobile_number, country_code)

        try:
            contact = User.objects.get(
                mobile_number=mobile_number,
                country_code=country_code,
                deleted_at__isnull=True
            )
        except User.DoesNotExist:
            return Response({
                'status': 0,
                'message': 'Contact not found'
            }, status=status.HTTP_404_NOT_FOUND)

        _otp_ok, _otp_why = sms_otp.verify(country_code, mobile_number, otp, 'register')

        if _otp_ok:

            contact.status = 'Verified'
            contact.otp = ''
            # Record which contact was proven. Registration method is only set once (never overwritten), and email stays unverified.
            if not contact.registration_method:
                contact.registration_method = 'mobile'
                contact.email_verified = contact.email_verified or 0
            contact.mobile_verified = 1
            contact.mobile_verified_at = now()
            contact.save()

            return Response({
                'status': 1,
                'message': 'OTP verified successfully',
                'data': {'_id': str(contact._id)},     # the OTP proved this number: customer_session issues the sign-up's session here
            }, status=status.HTTP_200_OK)
        else:
            return Response({
                'status': 0,
                'message': _otp_why or 'Invalid OTP'
            }, status=status.HTTP_400_BAD_REQUEST)
            
            
            
def sync_plans_after_login(user, contact, token):
    """Plan expiry / pending-plan activation that runs on every successful login (shared by OTP and e-mail login)."""
    if token:
        contact.token = token
        contact.save()

    now = timezone.now().date()
    active_plans = PlanPurchase.objects.filter(user_id=contact._id, plan_status='Active')

    for active_plan in active_plans:
        plan_expiry = active_plan.plan_expiry_date
        if isinstance(plan_expiry, str):
            plan_expiry = datetime.strptime(plan_expiry, '%Y-%m-%d').date()

        expired = plan_expiry <= now
        count_exhausted = False

        try:
            counts = Counts.objects.get(user_id=user._id)

            if active_plan.category_type == 'Post Properties':
                count_exhausted = int(counts.paid_post_count or 0) <= 0
            elif active_plan.category_type == 'Contact Details':
                count_exhausted = int(counts.paid_view_count or 0) <= 0
            elif active_plan.category_type == 'Offers':
                count_exhausted = int(counts.offer_count or 0) <= 0
            elif active_plan.category_type == 'Featured Properties':
                count_exhausted = int(counts.feature_count or 0) <= 0
            elif active_plan.category_type == 'Upcoming Projects':
                count_exhausted = int(counts.upcoming_project_count or 0) <= 0
            elif active_plan.category_type == 'Top Developers':
                count_exhausted = int(counts.mark_as_developer_count or 0) <= 0

        except Counts.DoesNotExist:
            count_exhausted = True

        if expired or count_exhausted:
            active_plan.plan_status = 'Expired'
            active_plan.plan_expiry_date = now
            active_plan.save()

            pending_plan = PlanPurchase.objects.filter(
                user_id=user._id,
                category_type=active_plan.category_type,
                plan_status='Pending'
            ).order_by('plan_purchase_date').first()

            if pending_plan:
                pending_plan.plan_status = 'Active'
                pending_plan.plan_start_date = now

                validity, unit = subscriptions.validity_for(pending_plan._id)

                if unit == "Days":
                    expiry_date = now + timedelta(days=validity)
                elif unit == "Month":
                    expiry_date = now + relativedelta(months=validity)
                elif unit == "Year":
                    expiry_date = now + relativedelta(years=validity)
                else:
                    expiry_date = now

                pending_plan.plan_expiry_date = expiry_date
                pending_plan.save()

                no_of_units = int(pending_plan.no_of_units)
                try:
                    if active_plan.category_type == 'Post Properties':
                        counts.paid_post_count = no_of_units
                    elif active_plan.category_type == 'Contact Details':
                        counts.paid_view_count = no_of_units
                    elif active_plan.category_type == 'Offers':
                        counts.offer_count = no_of_units
                    elif active_plan.category_type == 'Featured Properties':
                        counts.feature_count = no_of_units
                    elif active_plan.category_type == 'Upcoming Projects':
                        counts.upcoming_project_count = no_of_units
                    elif active_plan.category_type == 'Top Developers':
                        counts.mark_as_developer_count = no_of_units
                    counts.save()
                    subscriptions.grant_extras(pending_plan._id)
                except:
                    pass

    # No active plans but pending plan exists
    if not active_plans.exists():
        pending_plans = PlanPurchase.objects.filter(
            user_id=user._id,
            plan_status='Pending'
        ).order_by('plan_purchase_date')

        for pending_plan in pending_plans:
            pending_category = pending_plan.category_type
            now = timezone.now().date()
            pending_plan.plan_status = 'Active'
            pending_plan.plan_start_date = now

            validity, unit = subscriptions.validity_for(pending_plan._id)

            if unit == "Days":
                expiry_date = now + timedelta(days=validity)
            elif unit == "Month":
                expiry_date = now + relativedelta(months=validity)
            elif unit == "Year":
                expiry_date = now + relativedelta(years=validity)
            else:
                expiry_date = now

            pending_plan.plan_expiry_date = expiry_date
            pending_plan.save()

            no_of_units = int(pending_plan.no_of_units)
            try:
                counts = Counts.objects.get(user_id=user._id)

                if pending_category == 'Post Properties':
                    counts.paid_post_count = no_of_units
                elif pending_category == 'Contact Details':
                    counts.paid_view_count = no_of_units
                elif pending_category == 'Offers':
                    counts.offer_count = no_of_units
                elif pending_category == 'Featured Properties':
                    counts.feature_count = no_of_units
                elif pending_category == 'Upcoming Projects':
                    counts.upcoming_project_count = no_of_units
                elif pending_category == 'Top Developers':
                    counts.mark_as_developer_count = no_of_units

                counts.save()
                subscriptions.grant_extras(pending_plan._id)
            except Counts.DoesNotExist:
                continue



class UserLoginAPIView(generics.GenericAPIView):
    serializer_class = VerifyOTPSerializer
    def post(self, request, *args, **kwargs):
        from .auth_settings import policy as _auth_policy
        if not _auth_policy().get('mobile_otp_login_enabled'):
            return Response({'status': 0, 'code': 'feature_disabled', 'message': 'Mobile OTP login is currently unavailable.'}, status=status.HTTP_403_FORBIDDEN)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = request.data.get('token')  # Default to None if not provided
        # mobile_number=request.data.get('mobile_number')
        
        
        mobile_number = serializer.validated_data.get('mobile_number')
        otp = serializer.validated_data.get('otp')
        mobile_number = identity.tidy_mobile(mobile_number, serializer.validated_data.get('country_code'))[0]

        try:
            user = User.objects.get(mobile_number=mobile_number, deleted_at__isnull=True)
        except User.DoesNotExist:
            return Response({
                'status': 0,
                'message': 'Invalid mobile number or user does not exist'
            }, status=status.HTTP_401_UNAUTHORIZED)
            
        try:
            contact = User.objects.get(mobile_number=mobile_number, status='Verified', deleted_at__isnull=True)
        except User.DoesNotExist:
            return Response({
                'status': 0,
                'message': 'User is not verified'
            }, status=status.HTTP_400_BAD_REQUEST)
            
        # Check if OTP matches
        _otp_ok, _otp_why = sms_otp.verify(contact.country_code, mobile_number, otp, 'login')
        if not _otp_ok:
            return Response({
                'status': 0,
                'message': _otp_why or 'Invalid OTP'
            }, status=status.HTTP_400_BAD_REQUEST)

        # Check if the user's account is blocked
        if __import__('RealEstateApp_Api.account_guard', fromlist=['x']).is_blocked_now(contact):  # Assuming 'Blocked' is the status indicating a blocked user
            return Response({
                'status': 0,
                'message': 'Your account is blocked by the admin. Please contact the admin for assistance.'
            }, status=status.HTTP_403_FORBIDDEN)


        sync_plans_after_login(user, contact, token)

        user_data = UserSerializer(user).data 

        return Response({
            'status': 1,
            'message': 'Login successful',
            'user': user_data
        }, status=status.HTTP_200_OK)


class GetProfileAPIView(APIView):

        def post(self, request, *args, **kwargs):
            user_id = request.data.get('user_id')
            
            if not user_id:
                return Response({"status": 0, "error": "User ID is required."}, status=status.HTTP_400_BAD_REQUEST)

            try:
                user_data = User.objects.get(_id=ObjectId(user_id), deleted_at__isnull=True)
            except User.DoesNotExist:
                return Response({"status": 0, "msg": "User not found."}, status=status.HTTP_404_NOT_FOUND)

            latest_count = Counts.objects.filter(user_id=user_id).order_by('-_id').first()
            serializer = UserSerializer(user_data, context={'request': request})
            user_type = getattr(user_data, 'user_type', '').strip().lower()

            if latest_count:
                count_serializer = CountsSerializer(latest_count)
                cdata = count_serializer.data
            else:
                cdata = {
                    "free_view_count": 0,
                    "free_post_count": 0,
                    "paid_view_count": 0,
                    "paid_post_count": 0,
                    "feature_count": 0,
                    "offer_count": 0,
                    "upcoming_project_count": 0,
                    "mark_as_developer_count": 0,
                    "free_project_view_count":0,
                    "free_project_post_count":0,
                }

            # Property and Project counts
            property_count = Property.objects.filter(user_id=user_id, deleted_at__isnull=True).count()
            project_count = Project.objects.filter(user_id=user_id, deleted_at__isnull=True).count()
            total = property_count + project_count

            if total > 0:
                property_percent = round((property_count / total) * 100, 2)
                project_percent = round((project_count / total) * 100, 2)
            else:
                property_percent = project_percent = 0

            # Building type breakdown
            residential_property_count = Property.objects.filter(user_id=user_id, building_type='Residential', deleted_at__isnull=True).count()
            commercial_property_count = Property.objects.filter(user_id=user_id, building_type='Commercial', deleted_at__isnull=True).count()
            residential_project_count = Project.objects.filter(user_id=user_id, building_type='Residential', deleted_at__isnull=True).count()
            commercial_project_count = Project.objects.filter(user_id=user_id, building_type='Commercial', deleted_at__isnull=True).count()

            total_residential = residential_property_count + residential_project_count
            total_commercial = commercial_property_count + commercial_project_count
            total_buildings = total_residential + total_commercial

            if total_buildings > 0:
                residential_percent = round((total_residential / total_buildings) * 100, 2)
                commercial_percent = round((total_commercial / total_buildings) * 100, 2)
            else:
                residential_percent = commercial_percent = 0

        
            from .enquiry_center import visible
            property_leads_count = visible(PropertyEnquiry.objects.filter(user_id=user_id), 'property').count()
            project_leads_count = visible(ProjectEnquiry.objects.filter(user_id=user_id), 'project').count()

            # New additions:
            if user_type == 'owner':
                listings_count = property_count
                leads_count = property_leads_count
            else:  # agent or builder
                listings_count = property_count + project_count
                leads_count = property_leads_count + project_leads_count

            
            
            virtual_tour_count = VirtualTour.objects.filter(property_owner_id=user_id, deleted_at__isnull=True).count()

            return Response({
                "status": 1,
                "msg": "data",
                "data": serializer.data,
                "count_data": cdata,
                "compare_data": {
                    "property_percentage": property_percent,
                    "project_percentage": project_percent,
                    "property_count": property_count,
                    "project_count": project_count,
                    "residential_percentage": residential_percent,
                    "commercial_percentage": commercial_percent,
                    "residential_count": total_residential,
                    "commercial_count": total_commercial,
                    "listings_count": listings_count,
                    "leads_count": leads_count,
                    "virtual_tour_count": virtual_tour_count
                }
            }, status=status.HTTP_200_OK)


class EditProfileAPIView(generics.GenericAPIView):
    serializer_class = EditProfileSerializer

    def post(self, request, *args, **kwargs):
        incoming = {k: v for k, v in request.data.items() if not (k == 'email' and str(v).strip() in ('', 'null', 'undefined', 'None'))}
        serializer = self.get_serializer(data=incoming)
        # serializer.is_valid(raise_exception=True)

        try:
            serializer.is_valid(raise_exception=True)

            user_id = serializer.validated_data.get('user_id')

            user = User.objects.get(_id=ObjectId(user_id),deleted_at__isnull=True)
        except User.DoesNotExist:
            return Response({
                'status': 0,
                'message': 'User not found.'
            }, status=status.HTTP_404_NOT_FOUND)

        # A different e-mail address is only saved after the code sent to it is confirmed (auth/change-email/*)
        email = identity.clean_email(serializer.validated_data.get('email'))
        if email and email != identity.clean_email(user.email):
            signed_in = customer_session.current_customer(request)
            if signed_in and signed_in._id == user._id:
                identity.assert_free(email=email, exclude=user._id)
            return Response({'status': 0, 'code': 'email_verification_required',
                             'message': 'Please verify your new email address with the code we send to it before it can be saved.'},
                            status=status.HTTP_400_BAD_REQUEST)

        # Update user details
        if 'full_name' in serializer.validated_data:
            user.full_name = serializer.validated_data.get('full_name')

        if 'experience' in serializer.validated_data:
            user.experience = serializer.validated_data.get('experience')

        if 'proprietorship' in serializer.validated_data:
            user.proprietorship = serializer.validated_data.get('proprietorship')

        if 'company_name' in serializer.validated_data:
            user.company_name = serializer.validated_data.get('company_name')
        if 'profile_image' in serializer.validated_data:
            user.profile_image = serializer.validated_data.get('profile_image')

        if 'city' in serializer.validated_data:
            user.city = serializer.validated_data.get('city')

        # user.save()

        # # Update owner details in all existing properties
        # Property.objects.filter(
        # user_id=str(user._id),
        # deleted_at__isnull=True
        #     ).update(
        # connect_to_name=user.full_name,
        # connect_to_email=user.email
        #     )
        # return Response({
        # 'status': 1,
        # 'message': 'Profile updated successfully.',
        # 'data': UserSerializer(user).data
        # }, status=status.HTTP_200_OK)
        user.save()

# Update owner details in all existing properties
        updated_count = Property.objects.filter(
        user_id=str(user._id),
        deleted_at__isnull=True
        ).update(
        connect_to_name=user.full_name,
        connect_to_email=user.email
        )
        _rc.bump('catalog')  # queryset.update() fires no model signal

        print("=" * 50)
        print("USER ID:", str(user._id))
        print("USER NAME:", user.full_name)
        print("USER EMAIL:", user.email)
        print("UPDATED PROPERTY COUNT:", updated_count)
        print("=" * 50)

        return Response({
    'status': 1,
    'message': 'Profile updated successfully.',
    'updated_property_count': updated_count,
    'data': UserSerializer(user).data
}, status=status.HTTP_200_OK)

class DeleteProfileAPIView(generics.GenericAPIView):

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')

        try:
            user = User.objects.get(_id=ObjectId(user_id),deleted_at__isnull=True)
        except User.DoesNotExist:
            return Response({
                'status': 0,
                'message': 'User not found.'
            }, status=status.HTTP_404_NOT_FOUND)

        # Delete user details
        user.soft_delete()

        # Delete related data
        Favorite.objects.filter(user_id=user_id).delete()
        RecentSearch.objects.filter(user_id=user_id).delete()
        SaveSearch.objects.filter(user_id=user_id).delete()
        UserSearch.objects.filter(user_id=user_id).delete()
        Property.objects.filter(user_id=user_id).delete()
        PropertyEnquiry.objects.filter(user_id=user_id).delete()
        Project.objects.filter(user_id=user_id).delete()
        Offer.objects.filter(user_id=user_id).delete()

        return Response({
            'status': 1,
            'message': 'Profile deleted successfully.',
        }, status=status.HTTP_200_OK) 


class RestoreProfileAPIView(generics.GenericAPIView):

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')

        if not user_id:
            return Response({
                'status': 0,
                'message': 'User ID is required.'
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            # Fetch soft-deleted user (i.e., deleted_at is NOT null)
            user = User.objects.get(_id=ObjectId(user_id), deleted_at__isnull=False)
        except User.DoesNotExist:
            return Response({
                'status': 0,
                'message': 'User not found or not soft-deleted.'
            }, status=status.HTTP_404_NOT_FOUND)

        if getattr(user, 'deleted_by', None):        # deleted by an administrator: only an administrator may restore it
            return Response({'status': 0, 'message': 'This account was removed by the administrator. Please contact support.'}, status=status.HTTP_403_FORBIDDEN)
        if identity.active_conflicts(user._id):
            return Response(identity.body('account'), status=status.HTTP_409_CONFLICT)
        # Restore user by removing deleted_at
        user.deleted_at = None
        user.save()

        return Response({
            'status': 1,
            'message': 'User profile restored successfully.'
        }, status=status.HTTP_200_OK)
    
# ------------------------------------------------------------------------------------------------
# --------------------------------- Property api's --------------------------------- #
# ------------------------------------------------------------------------------------------------

_AREA_UNIT_VALUES = {u for u, _ in Property.AREA_UNITS}


def _area_unit_problems(data, creating):
    """Carpet area / built-up area and BOTH units are mandatory when a property is created; on update a value or unit that is
    sent may not be blank or unknown. Returns {field: message} (empty = ok)."""
    problems = {}
    for value_f, unit_f, label in (('area', 'area_in', 'Built-up area'), ('carpet_area', 'carpet_area_unit', 'Carpet area')):
        unit = str(data.get(unit_f) or '').strip()
        if (creating or unit_f in data) and unit not in _AREA_UNIT_VALUES:
            problems[unit_f] = label + ' unit is required and must be one of the listed units.'
        if creating or value_f in data:
            try:
                ok = float(str(data.get(value_f) or '').strip()) > 0
            except ValueError:
                ok = False
            if not ok:
                problems[value_f] = label + ' is required and must be a number greater than 0.'
    return problems


class PostPropertyView(generics.CreateAPIView):
    
    serializer_class = PropertySerializer

    def post(self, request, *args, **kwargs):
        from . import property_posting as posting
        from .account_guard import BLOCKED_MESSAGE, is_blocked_now
        from .site_config import _is_admin

        _area_errors = _area_unit_problems(request.data, creating=True)
        if _area_errors:
            _first = next(iter(_area_errors.values()))
            return Response({'status': '0', 'msg': 'Area details are incomplete: ' + _first, 'errors': _area_errors}, status=status.HTTP_400_BAD_REQUEST)

        data = posting.normalise(posting.mutable_copy(request.data))
        is_admin = _is_admin(request)
        data, _denied = rbac.staff_listing_data(request.user, data, 'property')
        user_id = str(data.get('user_id') or '').strip()
        user = posting.find_owner(user_id)
        if user is None:
            return Response(posting.refusal('Your session has expired. Please log in again.', 'session_expired', 'user_id'), status=status.HTTP_401_UNAUTHORIZED)
        if not is_admin:
            if is_blocked_now(user):        # the account guard cannot read user_id from multipart bodies
                return Response(posting.refusal(BLOCKED_MESSAGE, 'account_blocked'), status=status.HTTP_403_FORBIDDEN)
            # only an administrator may publish without approval or mark a listing as posted by admin
            data = ownership.customer_listing_data(request, data, creating=True)
            data['posted_by_admin'] = 'No'
        posting.fill_contact(data, user)

        gallery = request.FILES.getlist('property_image')
        serializer = self.get_serializer(data=data)
        valid = serializer.is_valid()
        image_error = posting.check_images(gallery)
        if not valid or image_error:
            errors = dict(serializer.errors)
            body = posting.validation_body(errors)
            if image_error:
                body['errors']['property_image'] = [image_error]
                if valid:
                    body['msg'] = body['message'] = image_error
            return Response(body, status=status.HTTP_400_BAD_REQUEST)

        lock = posting.submission_key(user_id, serializer.validated_data)
        if not posting.claim(lock):
            saved = posting.recent_duplicate(user_id, serializer.validated_data)
            if saved is None:
                return Response(posting.refusal('This property is already being submitted. Please wait a moment.', 'in_progress'), status=status.HTTP_409_CONFLICT)
            return self._already_saved(saved)
        try:
            saved = posting.recent_duplicate(user_id, serializer.validated_data)
            if saved is not None:
                return self._already_saved(saved)
            if not is_admin:
                over = posting.quota_problem(user_id, data.get('mark_as_featured') == 'Yes')
                if over:
                    return Response(over, status=status.HTTP_403_FORBIDDEN)

            postproperty = posting.save_property(serializer.validated_data, gallery)
            serializer.instance = postproperty
            try:        # Admin > Property Settings > 'Property Approval Required' (default off = previous behaviour)
                _pm = __import__('RealEstateApp_Api.property_admin', fromlist=['x'])
                if _pm.get_settings()['require_approval'] and (postproperty.posted_by_admin or 'No') != 'Yes':
                    Property.objects.filter(_id=postproperty._id).update(admin_approval='Review')
                    postproperty.admin_approval = 'Review'
            except Exception:
                logging.getLogger('apnaghar.property_posting').exception('approval setting not applied')
            _rc.bump('catalog')

            # Create an entry in the Activity model
            try:
                Activity.objects.create(
                    activity_id=postproperty._id,
                    type='Property',
                    sentance='Property posted by',
                    user_id=user._id,
                    username=user.full_name,
                    user_profile=user.profile_image,
                )
            except Exception:     # the property is saved; a failed activity entry must not make the user submit it again
                logging.getLogger('apnaghar.property_posting').exception('activity entry failed')

            # Send push notification to users in the same city
            try:
                # Get the city name of the posted property
                property_city_name = postproperty.city_name  # Use city_name field
                
                # Fetch users whose city_name matches the property city_name
                users = User.objects.filter(city=property_city_name,deleted_at__isnull=True)
                for user in users:
                    if user.token:  # Ensure the user has a token
                        send_push_notification(
                            str(user.token),
                            "New Property Posted",
                            "A new property has been posted! Check it out before it’s gone."
                        )
            except Exception as e:
                # Handle any exceptions if needed (e.g., failed notification sending)
                pass

            try:
                count_obj = Counts.objects.get(user_id=str(user_id))
                if count_obj:
                    # Reduce from free_post_count if available
                    if count_obj.free_post_count > 0:
                        count_obj.free_post_count -= 1
                    else:
                        # If no free posts left, reduce from paid_post_count
                        count_obj.paid_post_count = max(count_obj.paid_post_count - 1, 0)

                    featured = data.get('mark_as_featured') == 'Yes'
                    if featured:        # Reduce feature count if marked as featured
                        count_obj.feature_count = max(count_obj.feature_count - 1, 0)
                    count_obj.save()

                    check_and_expire_plan_if_needed(user_id, 'Post Properties')
                    if featured:
                        check_and_expire_plan_if_needed(user_id, 'Featured Properties')

            except Counts.DoesNotExist:
                # No count object, skip updates
                pass
            except Exception:     # the property is already saved: never report it as failed
                logging.getLogger('apnaghar.property_posting').exception('quota update failed')

            return Response({'status': '1', 'msg': 'Property added successfully!', 'data': serializer.data}, status=status.HTTP_201_CREATED)
        except Exception:
            logging.getLogger('apnaghar.property_posting').exception('property could not be saved')
            return Response(posting.refusal('The property could not be saved. Nothing was posted; please try again.', 'save_failed'),
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        finally:
            posting.release(lock)

    def _already_saved(self, saved):
        return Response({'status': '1', 'msg': 'Property added successfully!', 'duplicate': True, 'data': self.get_serializer(saved).data},
                        status=status.HTTP_200_OK)



    
class UpdatePropertyView(APIView):
    def post(self, request):
        _id = request.data.get('property_id')

        try:
            property_instance = Property.objects.get(_id=ObjectId(_id),deleted_at__isnull=True)
        except Property.DoesNotExist:
            return Response({"status": 0,"error": "Property not found"}, status=status.HTTP_404_NOT_FOUND)

         
        _area_errors = _area_unit_problems(request.data, creating=False)
        if _area_errors:
            return Response({'status': 0, 'error': 'Area details are invalid', 'errors': _area_errors}, status=status.HTTP_400_BAD_REQUEST)
        from .property_posting import mutable_copy, normalise
        _data, _denied = rbac.staff_listing_data(request.user, normalise(mutable_copy(request.data)), 'property', current=property_instance.admin_approval or '')
        if _denied:
            return Response({'status': 0, 'error': _denied, 'msg': _denied}, status=status.HTTP_403_FORBIDDEN)
        _data = ownership.customer_listing_data(request, _data, creating=False)
        if (_data.get('mark_as_featured') == 'Yes' and property_instance.mark_as_featured != 'Yes'
                and ownership.lacks_quota(request, property_instance.user_id, 'feature_count')):
            from .property_posting import FEATURE_MESSAGE, refusal
            return Response(refusal(FEATURE_MESSAGE, 'feature_limit_reached', 'mark_as_featured'), status=status.HTTP_403_FORBIDDEN)
        serializer = PropertySerializer(property_instance, data=_data, partial=True)
        was_featured = property_instance.mark_as_featured      # save() updates this same object
        # Save the updated property
        if serializer.is_valid():
            serializer.save()

            try:
                count_obj = Counts.objects.filter(user_id=str(property_instance.user_id)).first()
                if count_obj:
                    if _data.get('mark_as_featured') == 'Yes' and was_featured != 'Yes' and not rbac.is_admin(request.user):
                        count_obj.feature_count = max(count_obj.feature_count - 1, 0)
                        count_obj.save()
                        check_and_expire_plan_if_needed(str(property_instance.user_id), 'Featured Properties')
            except Exception as e:
                # Log or handle unexpected errors
                pass
            # Push Notification Logic
            try:
                property_city_name = property_instance.city_name

                users = User.objects.filter(
                    city=property_city_name,
                    deleted_at__isnull=True
                )  

                for user in users:
                    if user.token:
                        send_push_notification(
                            str(user.token),
                            "Property Updated",
                            "A property in your city has just been updated. Check it out!"
                        )
            except Exception as e:
                pass  # Optionally log error here

            return Response({"status": 1,"msg": "Property updated successfully!"}, status=status.HTTP_200_OK)
        
        return Response({"status": 0, "error": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
    

class AddPropertyImagesView(APIView):
    def post(self, request):
       
        property_id = request.data.get('property_id')
        images = request.FILES.getlist('property_image')  

        if not property_id or not images:
            return Response({"error": "Property ID and images are required."}, status=status.HTTP_400_BAD_REQUEST)

        if len(images) > 5:
            return Response({"error": "You can upload a maximum of 5 images."}, status=status.HTTP_400_BAD_REQUEST)

        
        try:
            property_instance = Property.objects.get(_id=ObjectId(property_id),deleted_at__isnull=True)
        except Property.DoesNotExist:
            return Response({"error": "Property not found"}, status=status.HTTP_404_NOT_FOUND)

       
        for image in images:
            data = {
                'property_id': property_id,
                'image': image
            }
            serializer = PropertyImageSerializer(data=data)
            if serializer.is_valid():
                serializer.save()
            else:
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        return Response({"msg": "Images added successfully!"}, status=status.HTTP_201_CREATED)


class GetPropertyImages(APIView):
    def post(self, request):
        property_id = request.data.get('property_id')
        try:
            pimages = PropertyImage.objects.filter(property_id=ObjectId(property_id)).order_by('-_id')
            serializer = PropertyImageSerializer(pimages, many=True)
            if pimages:
                return Response({"status": 1, "message": "fetched successfully", "data": serializer.data }, status=status.HTTP_200_OK)

            else:
                return Response({
                   "status": 0,
                   "msg": "No data found",
                }, status=status.HTTP_204_NO_CONTENT)
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
     

class RemovePropertyImageView(APIView):

    def delete(self, request):
        property_image_id = request.data.get('property_image_id')

        if not property_image_id:
            return Response({"status": 0, "error": "Property Image ID is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            pimage_instance = PropertyImage.objects.get(_id=ObjectId(property_image_id))
        except PropertyImage.DoesNotExist:
            return Response({"status": 0, "error": "Property Image not found."}, status=status.HTTP_404_NOT_FOUND)

        pimage_instance.delete()
        return Response({"status": 1, "msg": "Property Image removed successfully!"}, status=status.HTTP_200_OK)

    
class AddPropertyAmenitiesView(APIView):

    def post(self, request):
        user_id = request.data.get('user_id')
        amenity_icon = request.FILES.get('amenity_icon')
        amenity_name = request.data.get('amenity_name')

        if not user_id or not amenity_icon or not amenity_name:
            return Response({"status": 0, "error": "user_id, amenity icon, and amenity name are required."}, status=status.HTTP_400_BAD_REQUEST)


        amenity_data = {
            'user_id': user_id,  
            'amenity_icon': amenity_icon,
            'amenity_name': amenity_name
        }

        amenity_serializer = AmenitySerializer(data=amenity_data)

        if amenity_serializer.is_valid():
            amenity_serializer.save()
            return Response({"status": 1, "msg": "Amenity added successfully!"}, status=status.HTTP_201_CREATED)
        else:
            return Response({"status": 0, "error": amenity_serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

class GetAminitiesAPIView(APIView):
    def post(self, request):
        user_id = request.data.get('user_id')
        try:
            if not user_id:
                # Fetch all featured properties
                aminity = Amenity.objects.all().order_by('-_id')

            else:
                # Fetch featured properties for a specific user
                aminity = Amenity.objects.filter(user_id=user_id).order_by('-_id')

            serializer = AmenitySerializer(aminity, many=True)
            if aminity:
                return Response({"status": 1, "message": "fetched successfully", "data": serializer.data }, status=status.HTTP_200_OK)

            else:
                return Response({
                   "status": 0,
                   "msg": "No data found",
                }, status=status.HTTP_204_NO_CONTENT)
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

             
class RemovePropertyAmenityView(APIView):

    def delete(self, request):
        property_amenity_id = request.data.get('property_amenity_id')

        if not property_amenity_id:
            return Response({"status": 0, "error": "Property Amenity ID is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            amenity_instance = Amenity.objects.get(_id=ObjectId(property_amenity_id))
        except Amenity.DoesNotExist:
            return Response({"status": 0, "error": "Amenity not found."}, status=status.HTTP_404_NOT_FOUND)

        amenity_instance.delete()
        return Response({"status": 1, "msg": "Amenity removed successfully!"}, status=status.HTTP_200_OK)
    
class AddToFavoriteView(APIView):
    def post(self, request):
        # Validate incoming data with serializer
        serializer = AddToFavoriteSerializer(data=request.data)
        user_id = request.data.get('user_id')
        property_id = request.data.get('property_id')

        # Ensure `user_id` and `property_id` are provided
        if not user_id:
            return Response({
                "status": 0,
                "msg": "User ID is required."
            }, status=status.HTTP_400_BAD_REQUEST)

        if not property_id:
            return Response({
                "status": 0,
                "msg": "Property ID is required."
            }, status=status.HTTP_400_BAD_REQUEST)

        

        if serializer.is_valid():
            try:
                # Check if the user has already favorited this property
                existing_favorite = Favorite.objects.filter(user_id=user_id, property_id=property_id).first()
                if existing_favorite:
                    return Response({
                        "status": 0,
                        "msg": "This property is already added to your favorites."
                    }, status=status.HTTP_400_BAD_REQUEST)


                favorite=serializer.save()

                # Fetch the user who added the favorite
                try:
                    user = User.objects.get(_id=ObjectId(user_id), deleted_at__isnull=True)
                except User.DoesNotExist:
                    return Response({
                        "status": 0,
                        "msg": "User not found."
                    }, status=status.HTTP_404_NOT_FOUND)

                # Check how many times this property has been saved
                favorite_count = Favorite.objects.filter(property_id=property_id).count()

                # Send push notification every 10th save of the property
                if favorite_count % 10 == 0:
                    if user.token:
                        try:
                            notify = send_push_notification(
                                str(user.token),
                                 "Your property has reached a new milestone!",
                                f"Your property is a favorite of {favorite_count} users! Boost it to attract more buyers."
                            )
                        except Exception as e:
                            # Log the error if needed
                            pass

                # Return success response
                return Response({
                    "status": 1,
                    "message": "Property added to favorites.",
                    "favorite_id": str(favorite._id)
                }, status=status.HTTP_201_CREATED)

            except Exception as e:
                # Handle unexpected errors during the save process
                return Response({
                    "status": 0,
                    "msg": "An error occurred while adding the property to favorites.",
                    "error": str(e)
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # Return validation errors
        return Response({
            "status": 0,
            "error": serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)

class RemoveFromFavoriteView(APIView):
    def delete(self, request, *args, **kwargs):
        serializer = RemoveFromFavoriteSerializer(data=request.data)
        if serializer.is_valid():
            favorite_id = serializer.validated_data['favorite_id']
            
            try:
                # ObjectId
                favorite_instance = Favorite.objects.get(_id=ObjectId(favorite_id))
                favorite_instance.delete()
                return Response({"status": 1, "message": "Favorite removed successfully"}, status=status.HTTP_200_OK)
            except Favorite.DoesNotExist:
                return Response({"status": 0, "error": "Favorite not found"}, status=status.HTTP_404_NOT_FOUND)
            except Exception as e:
                return Response({"status": 0, "error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        else:
            return Response({"status": 0, "error": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
        

class AddFavoriteProjectView(APIView):
    def post(self, request):
        # Validate incoming data with serializer
        serializer = FavoriteProjectSerializer(data=request.data)
        user_id = request.data.get('user_id')
        project_id = request.data.get('project_id')

        # Ensure `user_id` and `property_id` are provided
        if not user_id:
            return Response({
                "status": 0,
                "msg": "User ID is required."
            }, status=status.HTTP_400_BAD_REQUEST)

        if not project_id:
            return Response({
                "status": 0,
                "msg": "Project ID is required."
            }, status=status.HTTP_400_BAD_REQUEST)

        if serializer.is_valid():
            try:
                # Check if the user has already favorited this property
                existing_favorite = FavoriteProjects.objects.filter(user_id=user_id, project_id=project_id).first()
                if existing_favorite:
                    return Response({
                        "status": 0,
                        "msg": "This project is already added to your favorites."
                    }, status=status.HTTP_400_BAD_REQUEST)


                serializer.save()

                # Fetch the user who added the favorite
                try:
                    user = User.objects.get(_id=ObjectId(user_id), deleted_at__isnull=True)
                except User.DoesNotExist:
                    return Response({
                        "status": 0,
                        "msg": "User not found."
                    }, status=status.HTTP_404_NOT_FOUND)

                # Check how many times this property has been saved
                favorite_count = FavoriteProjects.objects.filter(project_id=project_id).count()

                # Send push notification every 10th save of the property
                if favorite_count % 10 == 0:
                    if user.token:
                        try:
                            notify = send_push_notification(
                                str(user.token),
                                 "Your project has reached a new milestone!",
                                f"Your project is a favorite of {favorite_count} users! Boost it to attract more buyers."
                            )
                        except Exception as e:
                            # Log the error if needed
                            pass

                # Return success response
                return Response({
                    "status": 1,
                    "message": "Project added to favorites."
                }, status=status.HTTP_201_CREATED)

            except Exception as e:
                # Handle unexpected errors during the save process
                return Response({
                    "status": 0,
                    "msg": "An error occurred while adding the project to favorites.",
                    "error": str(e)
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # Return validation errors
        return Response({
            "status": 0,
            "error": serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)


class RemoveFavoriteProjectView(APIView):
    def delete(self, request, *args, **kwargs):
        favorite_id = request.data.get('favorite_id')
        if favorite_id:
            try:
                # ObjectId
                favorite_instance = FavoriteProjects.objects.get(_id=ObjectId(favorite_id))
                favorite_instance.delete()
                return Response({"status": 1, "message": "Favorite removed successfully"}, status=status.HTTP_200_OK)
            except FavoriteProjects.DoesNotExist:
                return Response({"status": 0, "error": "Favorite not found"}, status=status.HTTP_404_NOT_FOUND)
            except Exception as e:
                return Response({"status": 0, "error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        else:
            return Response({"status": 0, "error": "Favorite ID is required, not found"}, status=status.HTTP_400_BAD_REQUEST)

class PropertyPagination(PageNumberPagination):
    page_size = 10  # Default page size
    page_size_query_param = 'page_size'
    max_page_size = 100

    def get_paginated_response(self, data,page_obj):
         return Response({
            "status": 1,
            "total_count": page_obj.paginator.count,
            "total_pages": page_obj.paginator.num_pages,
            "current_page": page_obj.number,
            "next_page": page_obj.next_page_number() if page_obj.has_next() else  0,
            "previous_page": page_obj.previous_page_number() if page_obj.has_previous() else 0,
            "data": data
        })


# Get property list with dynamic pricing
# class GetPropertyListView(APIView):
#     pagination_class = PropertyPagination

#     def post(self, request, *args, **kwargs):
#         user_id = request.data.get('user_id') 
#         page = int(request.data.get('page', 1)) 
#         page_size = request.data.get('page_size', self.pagination_class.page_size)
#         properties = Property.objects.filter( admin_approval__in=['Approved', 'Pending'], available_status='Available', deleted_at__isnull=True).order_by('-_id')


#         # Apply manual pagination using Django's Paginator
#         paginator = Paginator(properties, page_size)
#         page_obj = paginator.get_page(page)

#         serializer = PropertyListSerializer(page_obj, many=True, context={'request': request, 'user_id': user_id})

#         # Call pagination class explicitly
#         paginator_instance = self.pagination_class()
#         return paginator_instance.get_paginated_response(serializer.data, page_obj)

# Get property list with dynamic pricing
class GetPropertyListView(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')
        page = int(request.data.get('page', 1))
        page_size = int(
            request.data.get(
                'page_size',
                self.pagination_class.page_size
            )
        )

        properties = Property.objects.filter(
            admin_approval__in=['Approved', 'Pending'],
            available_status='Available',
            deleted_at__isnull=True
        ).order_by('-_id')

        paginator = Paginator(properties, page_size)
        page_obj = paginator.get_page(page)

        adjusted_properties = []

        for property_instance in page_obj:

            serializer = PropertyListSerializer(
                property_instance,
                context={
                    'request': request,
                    'user_id': user_id
                }
            )

            property_data = serializer.data

            # -------------------------------
            # PRICE
            # -------------------------------

            property_category = str(
                property_instance.property_category_type or ''
            ).strip().lower()

            if property_category == 'rent':

                try:
                    rent_value = float(
                        property_instance.rent or 0
                    )
                except (TypeError, ValueError):
                    rent_value = 0.0

                property_data['price'] = rent_value
                property_data['rent'] = rent_value
                property_data['display_price'] = rent_value
                property_data['price_type'] = 'rent'

                property_data['rent_duration'] = (
                    str(property_instance.rent_duration)
                    if property_instance.rent_duration
                    else 'Per Month'
                )

            else:

                try:
                    sale_price = float(
                        property_instance.property_price or 0
                    )
                except (TypeError, ValueError):
                    sale_price = 0.0

                property_data['price'] = sale_price
                property_data['property_price'] = sale_price
                property_data['display_price'] = sale_price
                property_data['price_type'] = 'sale'
                property_data['rent_duration'] = ''

            property_data['price_available'] = (
                property_data['display_price'] > 0
            )

            # View count
            property_data['view_count'] = ViewProperty.objects.filter(
                property_id=property_instance._id
            ).count()

            # Leads count
            property_data['leads_count'] = PropertyEnquiry.objects.filter(
                property_id=property_instance._id
            ).count()

            adjusted_properties.append(property_data)

        paginator_instance = self.pagination_class()

        return paginator_instance.get_paginated_response(
            adjusted_properties,
            page_obj
        )


# #   Get property details, images and amenities with dynamic pricing
# class GetPropertyDetailsView(APIView):
#     def post(self, request, *args, **kwargs):
#         property_id = request.data.get('property_id')
#         user_id = request.data.get('user_id')

#         if not property_id:
#             return Response({"status": 0, "detail": "Enter property_id"}, status=status.HTTP_400_BAD_REQUEST)
        

#         # Validate property_id format
#         try:
#             property_id = ObjectId(property_id)  # Convert to ObjectId
#         except InvalidId:
#             return Response({"status": 0, "detail": "Invalid property_id format"}, status=status.HTTP_400_BAD_REQUEST)

#         try:
#             property_instance = Property.objects.get(_id=property_id,deleted_at__isnull=True)
#         except Property.DoesNotExist:
#             return Response({"status": 0, "error": "Property not found"}, status=status.HTTP_404_NOT_FOUND)

#         # Serialize property details
#         serializer = PropertyDetailsSerializer(property_instance, context={'request': request,
#         'user_id': user_id  })

#         # Fetch amenities
#         amenity_ids = property_instance.amenities.split(",") if property_instance.amenities else []
#         amenities = Amenity.objects.filter(_id__in=[ObjectId(amenities_id) for amenities_id in amenity_ids])

class GetPropertyDetailsView(APIView):
    def post(self, request, *args, **kwargs):
        property_id = request.data.get('property_id')
        user_id = request.data.get('user_id')

        # Validate property_id
        if not property_id:
            return Response(
                {
                    "status": 0,
                    "detail": "Enter property_id"
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # Validate ObjectId
        try:
            property_object_id = ObjectId(str(property_id))
        except (ValueError, TypeError, InvalidId):
            return Response(
                {
                    "status": 0,
                    "detail": "Invalid property_id format"
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # Fetch property
        try:
            property_instance = Property.objects.get(
                _id=property_object_id,
                deleted_at__isnull=True
            )
        except Property.DoesNotExist:
            return Response(
                {
                    "status": 0,
                    "error": "Property not found"
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # Rejected / blocked / unpublished / held-for-review properties are not public (their owner still sees them).
        if (property_instance.admin_approval or '') not in ('Approved', 'Pending') and str(property_instance.user_id) != str(user_id or ''):
            return Response({"status": 0, "error": "Property not found"}, status=status.HTTP_404_NOT_FOUND)

        # Property details
        serializer = PropertyDetailsSerializer(
            property_instance,
            context={
                'request': request,
                'user_id': user_id
            }
        )

        # -----------------------------
        # Amenities
        # -----------------------------
        amenity_ids = (
            property_instance.amenities.split(",")
            if property_instance.amenities
            else []
        )

        valid_amenity_ids = []

        for amenity_id in amenity_ids:
            try:
                valid_amenity_ids.append(
                    ObjectId(str(amenity_id).strip())
                )
            except (ValueError, TypeError, InvalidId):
                continue

        amenities = Amenity.objects.filter(
            _id__in=valid_amenity_ids
        )

        amenities_data = [
            {
                "name": amenity.amenity_name,
                "_id": str(amenity._id),
                "icon": str(amenity.amenity_icon),
            }
            for amenity in amenities
        ]

        # -----------------------------
        # Property Images
        # -----------------------------
        property_images = PropertyImage.objects.filter(
            property_id=property_object_id
        )

        property_images_data = PropertyImageSerializer(
            property_images,
            many=True,
            context={'request': request}
        ).data

        # -----------------------------
        # Virtual Tour
        # -----------------------------
        tour_schedule = VirtualTour.objects.filter(
            user_id=user_id,
            property_id=property_object_id,
            deleted_at__isnull=True
        ).order_by("-_id")

        tour_schedule_data = VirtualTourSerializer(
            tour_schedule,
            many=True,
            context={'request': request}
        ).data

        # -----------------------------
        # Property Owner
        # -----------------------------
        user_details = User.objects.filter(
            _id=ObjectId(property_instance.user_id),
            deleted_at__isnull=True
        )

        user_details_data = UserSerializer(
            user_details,
            many=True,
            context={'request': request}
        ).data

        # -----------------------------
        # Final Response
        # -----------------------------
        response_data = {
            "property_details": serializer.data,
            "amenities": amenities_data,
            "property_images": property_images_data,
            "tour_schedule": tour_schedule_data,
            "user_details": user_details_data,
        }

        return Response(
            {
                "status": 1,
                "data": response_data
            },
            status=status.HTTP_200_OK
        )


        # )
        # amenities_data = [
        #     {
        #         "name": amenity.amenity_name,
        #         "_id": str(amenity._id),
        #         "icon": str(amenity.amenity_icon),
        #     }
        #     for amenity in amenities
        # ]

        # # Fetch property images
        # property_images = PropertyImage.objects.filter(property_id=ObjectId(property_id))
        # property_images_data = PropertyImageSerializer(property_images, many=True, context={'request': request}).data

        # tour_schedule = VirtualTour.objects.filter(user_id=user_id, property_id=property_id)
        # tour_schedule_data = VirtualTourSerializer(tour_schedule, many=True, context={'request': request}).data

        # user_details = User.objects.filter(_id=ObjectId(property_instance.user_id),deleted_at__isnull=True)
        # user_details_data = UserSerializer(user_details, many=True, context={'request': request}).data

        # response_data = {
        #     "property_details": serializer.data,
        #     "amenities": amenities_data,
        #     "property_images": property_images_data,
        #     "tour_schedule": tour_schedule_data,
        #     "user_details": user_details_data,
        # }

        # return Response({"status": 1, "data": response_data}, status=status.HTTP_200_OK)

        
# Get favorite properties with dynamic pricing
class GetFavoritePropertiesView(APIView):
    pagination_class = PropertyPagination  

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')
        page = int(request.data.get('page', 1))  
        page_size = int(request.data.get('page_size', self.pagination_class.page_size)) 
        
        try:
            # Fetch favorite properties with both property_id and _id
            favorite_properties = Favorite.objects.filter(user_id=user_id).values('property_id', '_id')
            
            if not favorite_properties:
                return Response({
                    "status": 0,
                    "msg": "No favorite properties found for the given user ID"
                }, status=status.HTTP_404_NOT_FOUND)
            
            # Create a mapping of property_id to favorite_id (_id)
            favorite_map = {str(fav['property_id']): str(fav['_id']) for fav in favorite_properties}
            
            # Fetch all properties based on the extracted property IDs
            property_ids = [ObjectId(fav['property_id']) for fav in favorite_properties]
            fav_properties = Property.objects.filter(_id__in=property_ids,deleted_at__isnull=True,admin_approval__in=['Approved','Pending'])

            # Apply pagination
            paginator = Paginator(fav_properties, page_size)
            page_obj = paginator.get_page(page)


            
            response_data = []
            
            for property_instance in page_obj:
                # Serialize the adjusted property
                serializer = PropertyListSerializer(property_instance, context={'request': request,'user_id':user_id})
                property_data = serializer.data


                property_id = property_data['_id']
                # Add the favorite_id to the property details
                property_images = PropertyImage.objects.filter(property_id=ObjectId(property_id))
                property_images_data = PropertyImageSerializer(property_images, many=True, context={'request': request}).data

                favorite_id = favorite_map.get(property_id)
                property_data['property_images'] = property_images_data
                property_data['favorite_id'] = favorite_id
                property_data['is_favorite'] = True
                response_data.append(property_data)

            return self.pagination_class().get_paginated_response(response_data, page_obj)
        
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
  
    
class GetFavoriteProjectsView(APIView):
    pagination_class = PropertyPagination  

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')
        page = int(request.data.get('page', 1))  
        page_size = int(request.data.get('page_size', self.pagination_class.page_size)) 
        
        try:
            # Fetch favorite properties with both property_id and _id
            favorite_projects = FavoriteProjects.objects.filter(user_id=user_id).values('project_id', '_id')
            
            if not favorite_projects:
                return Response({
                    "status": 0,
                    "msg": "No favorite properties found for the given user ID"
                }, status=status.HTTP_404_NOT_FOUND)
            
            # Create a mapping of property_id to favorite_id (_id)
            favorite_map = {str(fav['project_id']): str(fav['_id']) for fav in favorite_projects}
            
            # Fetch all properties based on the extracted property IDs
            project_ids = [ObjectId(fav['project_id']) for fav in favorite_projects]
            fav_projects = Project.objects.filter(_id__in=project_ids, deleted_at__isnull=True)

            # Apply pagination
            paginator = Paginator(fav_projects, page_size)
            page_obj = paginator.get_page(page)


            
            response_data = []
            
            for project_instance in page_obj:
                # Serialize the adjusted property
                serializer = ProjectListSerializer(project_instance, context={'request': request})
                project_data = serializer.data


                project_id = project_data['_id']
                # Add the favorite_id to the property details
                project_images = ProjectImage.objects.filter(project_id=ObjectId(project_id))
                project_images_data = ProjectImageSerializer(project_images, many=True, context={'request': request}).data

                project_properties = ProjectProperty.objects.filter(project_id=ObjectId(project_id))
                project_properties_data = ProjectPropertySerializer(project_properties, many=True, context={'request': request}).data

                favorite_id = favorite_map.get(project_id)
                project_data['project_images'] = project_images_data
                project_data['project_properties'] = project_properties_data
                project_data['favorite_id'] = favorite_id
                project_data['is_favorite'] = True
                response_data.append(project_data)

            return self.pagination_class().get_paginated_response(response_data, page_obj)
        
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# Get listing properties with dynamic pricing changes
class PropertyListView(generics.GenericAPIView):
    serializer_class = PropertyListSerializer
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)

        user_id = request.data.get('user_id')
        property_category_type = request.data.get('property_category_type', None)
        page = int(request.data.get('page', 1))  # Default to page 1
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))
 

        filters = {'user_id': user_id, 'deleted_at__isnull': True}
        if property_category_type:
            filters['property_category_type'] = property_category_type

        properties = Property.objects.filter(**filters).order_by('-_id')

         # Apply pagination
        paginator = Paginator(properties, page_size)
        page_obj = paginator.get_page(page)

        adjusted_properties = []

        for property_instance in page_obj:
            # Serialize the property (dynamic pricing will be handled inside the serializer)
            serialized_data = self.serializer_class(property_instance, context={'request': request}).data
             # Count how many ViewProperty entries match this property_id
            view_count = ViewProperty.objects.filter(property_id=property_instance._id).count() 
            # Add view_count to the serialized data
            serialized_data['view_count'] = view_count 

            # Add leads count
            leads_count = PropertyEnquiry.objects.filter(property_id=property_instance._id).count()
            serialized_data['leads_count'] = leads_count


            adjusted_properties.append(serialized_data)

        if adjusted_properties:
            return self.pagination_class().get_paginated_response(adjusted_properties, page_obj)
        else:
            return Response({
                "status": 0,
                "msg": "No data found",
            }, status=status.HTTP_204_NO_CONTENT)

class PropertyListAdminView(generics.GenericAPIView):
    serializer_class = PropertyListSerializer
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)

        property_category_type = request.data.get('property_category_type', None)
        page = int(request.data.get('page', 1))  # Default to page 1
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))
 

        filters = {'posted_by_admin': 'Yes', 'deleted_at__isnull': True}
        if property_category_type:
            filters['property_category_type'] = property_category_type

        properties = Property.objects.filter(**filters).order_by('-_id')

         # Apply pagination
        paginator = Paginator(properties, page_size)
        page_obj = paginator.get_page(page)

        adjusted_properties = []

        for property_instance in page_obj:
            # Serialize the property (dynamic pricing will be handled inside the serializer)
            serialized_data = self.serializer_class(property_instance, context={'request': request}).data
             # Count how many ViewProperty entries match this property_id
            view_count = ViewProperty.objects.filter(property_id=property_instance._id).count() 
            # Add view_count to the serialized data
            serialized_data['view_count'] = view_count 

            # Add leads count
            leads_count = PropertyEnquiry.objects.filter(property_id=property_instance._id).count()
            serialized_data['leads_count'] = leads_count


            adjusted_properties.append(serialized_data)

        if adjusted_properties:
            return self.pagination_class().get_paginated_response(adjusted_properties, page_obj)
        else:
            return Response({
                "status": 0,
                "msg": "No data found",
            }, status=status.HTTP_204_NO_CONTENT)



class DeletePropertyView(APIView):
    def delete(self, request, *args, **kwargs):
        # POST
        property_id = request.data.get('property_id')
        
        if not property_id:
            return Response({"status": 0, "detail": "Property ID is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        # MongoDB ObjectId
        try:
            if not ObjectId.is_valid(property_id):
                raise ValueError
        except (ValueError, TypeError):
            return Response({"status": 0, "detail": "Property ID is not valid"}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            property_instance = Property.objects.get(_id=ObjectId(property_id))
           
        except Property.DoesNotExist:
            return Response({"status": 0, "detail": "Property not found"}, status=status.HTTP_404_NOT_FOUND)
        
        kolkata_tz = pytz.timezone('Asia/Kolkata')
        property_instance.deleted_at = now().astimezone(kolkata_tz)  # Set timestamp
        property_instance.save()

        Offer.objects.filter(property_id=property_id).update(
            deleted_at=now().astimezone(kolkata_tz)
        )
        _rc.bump('catalog')  # queryset.update() fires no model signal


        return Response({"status": 1, "detail": "Property deleted successfully"}, status=status.HTTP_200_OK)
    

# Get properties by category type with dynamic pricing changes
class GetPropertiesByCategoryTypeView(APIView):
    def post(self, request, *args, **kwargs):
        category_type = request.data.get('property_category_type')
        user_id = request.data.get('user_id') 

        if category_type is None:
            return Response({"status": 0, "detail": "Property category type is not provided"}, status=status.HTTP_400_BAD_REQUEST)

        if user_id is None:
            return Response({"status": 0, "detail": "User ID is not provided"}, status=status.HTTP_400_BAD_REQUEST)

        queryset = Property.objects.filter(property_category_type=category_type, deleted_at__isnull=True).order_by('-_id')
        adjusted_properties = []

        for property_instance in queryset:

            # Serialize the adjusted property
            serializer = PropertyListSerializer(property_instance, context={'request': request, 'user_id':user_id})
            adjusted_properties.append(serializer.data)

        if adjusted_properties:
            return Response({"status": 1, "data": adjusted_properties}, status=status.HTTP_200_OK)
        else:
            return Response({
                "status": 0,
                "msg": "No data found",
            }, status=status.HTTP_204_NO_CONTENT)

            
# Search properties on the basis of location with dynamic pricing changes
class SearchLocationView(APIView):
    pagination_class = PropertyPagination
    def post(self, request, *args, **kwargs):

        user_id = request.data.get('user_id')

        # Extracting data from the request
        city_name = request.data.get('city_name')
        category_type = request.data.get('property_category_type')
        building_type = request.data.get('building_type')
        bhk_type = request.data.get('bhk_type')
        properties_latitude = request.data.get('property_latitude')  
        properties_longitude = request.data.get('property_longitude')  
        min_price = request.data.get('min_price')  
        max_price = request.data.get('max_price')  
        amenities = request.data.get('amenities') 
        property_type = request.data.get('property_type')
        area = request.data.get('area')

        page=int(request.data.get('page',1))
        page_size=int(request.data.get('page_size',self.pagination_class.page_size))

        sort_by = str(request.data.get('sort_by', 'latest')).strip().lower()

        # Initial queryset
        queryset = Property.objects.filter( admin_approval__in=['Approved', 'Pending'], deleted_at__isnull=True).order_by('-_id')


       # Applying filters
        if city_name:
            city_names = [name.strip() for name in city_name.split(',')]
            city_filters = reduce(
                operator.or_,
                [Q(city_name__iexact=name) for name in city_names]
            )
            queryset = queryset.filter(city_filters)

        if area:  
            area_names = [name.strip() for name in area.split(',')]
            area_filters = reduce(
                operator.or_,
                [Q(address__icontains=name) for name in area_names]
            )
            queryset = queryset.filter(area_filters)

        if bhk_type:
            queryset = queryset.filter(bhk_type=bhk_type)
        if category_type:
            queryset = queryset.filter(property_category_type=category_type)
        if building_type:
            queryset = queryset.filter(building_type=building_type)
        if properties_latitude and properties_longitude:
            latitudes = properties_latitude.split(',')
            longitudes = properties_longitude.split(',')
            if len(latitudes) != len(longitudes):
                return Response({"status": 0, "detail": "Latitude and Longitude counts do not match."},
                                status=status.HTTP_400_BAD_REQUEST)
            queryset = queryset.filter(latitude__in=latitudes, longitude__in=longitudes)
        if min_price and max_price:
                queryset = queryset.filter(property_price__gte=min_price, property_price__lte=max_price)
           
        if amenities:
            amenities_list = amenities.split(',')
            queryset = queryset.filter(amenities__id__in=amenities_list)
        if property_type:
            queryset = queryset.filter(property_type=property_type)

        if not queryset.exists():
            return Response({"status": 0, "msg": "No data found"}, status=status.HTTP_204_NO_CONTENT)


        properties = list(queryset)

        if sort_by == 'oldest':
            properties.sort(key=lambda x: x.created_at)
        elif sort_by in ['newest', 'latest']:
            properties.sort(key=lambda x: x.created_at, reverse=True)
        elif sort_by in ['low_to_high', 'high_to_low']:
            for prop in properties:
                try:
                    prop.effective_price = float(prop.rent or 0) if prop.property_category_type == "Rent" else float(prop.property_price or 0)
                except Exception:
                    prop.effective_price = 0.0
            properties.sort(key=lambda x: x.effective_price, reverse=(sort_by == 'high_to_low'))
        else:
            properties.sort(key=lambda x: x.created_at, reverse=True)
        
        paginator=Paginator(properties,page_size)
        page_obj=paginator.get_page(page)


        
        adjusted_properties = []
        for property_instance in page_obj:

            serializer = PropertyListSerializer(property_instance, context={'request': request, 'user_id':user_id})
            adjusted_properties.append(serializer.data)
        
        paginator_instance=self.pagination_class()
    
        return paginator_instance.get_paginated_response(adjusted_properties,page_obj)
        
        
class AddRecentSearchPropertyAPIView(APIView):
    def post(self, request):
        try:
            serializer = RecentSearchPropertySerializer(data=request.data)
            if serializer.is_valid():
                serializer.save()
                return Response({
                    "status": 1,
                    "msg": "Successfully added recent search property",
                    "data": serializer.data
                }, status=status.HTTP_201_CREATED)
            return Response({
                "status": 0,
                "msg": "Failed to add recent search property",
                "errors": serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            
           
# Get recently searched properties with dynamic pricing changes
class UserRecentSearchPropertyAPIView(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')
        page = int(request.data.get('page', 1))
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))

        
        try:
            # Validate user_id and fetch recent search properties
            recentsearch_properties = RecentSearch.objects.filter(user_id=user_id).values_list('property_id', flat=True)

            if not recentsearch_properties:
                return Response({
                    "status": 0,
                    "msg": "No recent search data found"
                }, status=status.HTTP_404_NOT_FOUND)
            
            # Fetch properties based on recent search property IDs
            rsproperties = Property.objects.filter(_id__in=[ObjectId(prop_id) for prop_id in recentsearch_properties],deleted_at__isnull=True,admin_approval__in=['Approved','Pending'])

            adjusted_properties = []

            for property_instance in rsproperties:

                serializer = PropertyListSerializer(property_instance, context={'request': request})
                adjusted_properties.append(serializer.data)
            
            paginator = Paginator(adjusted_properties, page_size)
            page_obj = paginator.get_page(page)

            paginator_instance = self.pagination_class()


            if adjusted_properties:
                return paginator_instance.get_paginated_response(serializer.data, page_obj)
            else:
                return Response({
                    "status": 0,
                    "msg": "No data found",
                }, status=status.HTTP_204_NO_CONTENT)
        
        except RecentSearch.DoesNotExist:
            return Response({
                "status": 0,
                "msg": "No recent search properties found for the given user ID"
            }, status=status.HTTP_404_NOT_FOUND)
        
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)




def apply_multi_filter(queryset, field, value, mode="icontains"):
    if not value:
        return queryset

    values = [v.strip() for v in value.split(',') if v.strip()]

    if not values:
        return queryset

    # Exact match (for normalized DB fields)
    if mode == "in":
        return queryset.filter(**{f"{field}__in": values})

    # Partial match (for comma stored fields)
    query = Q()
    for v in values:
        query |= Q(**{f"{field}__icontains": v})

    return queryset.filter(query)

    
                  
class AddSaveSearchPropertyAPIView(APIView):

    def post(self, request):
        try:
            user_id = request.data.get('user_id')
            search_by = request.data.get('search_by', 'Normal')

            property_ids = request.data.get('property_id', '').split('|')
            property_names = request.data.get('property_name', '').split('|')
            building_types = request.data.get('building_type', '').split('|')
            property_category_types = request.data.get('property_category_type', '').split('|')

            if not (
                len(property_ids)
                == len(property_names)
                == len(building_types)
                == len(property_category_types)
            ):
                return Response({
                    "status": 0,
                    "msg": "Property data count mismatch."
                }, status=400)

            saved_entries = []

            common_filters = {
                "city_name": request.data.get("city_name"),
                "search_keyword": request.data.get("search_keyword"),

                "property_type": request.data.get("property_type"),
                "office_type": request.data.get("office_type"),
                "sub_sub_property_type": request.data.get("sub_sub_property_type"),

                "bhk_type": request.data.get("bhk_type"),
                "furnished_type": request.data.get("furnished_type"),

                "min_price": request.data.get("min_price"),
                "max_price": request.data.get("max_price"),

                "min_area": request.data.get("min_area"),
                "max_area": request.data.get("max_area"),
                "area_in": request.data.get("area_in"),

                "user_type": request.data.get("user_type"),

                "construction_status": request.data.get("construction_status"),

                "amenities": request.data.get("amenities"),

                "no_of_bathrooms": request.data.get("no_of_bathrooms"),
                "facing": request.data.get("facing"),

                "with_photo": request.data.get("with_photo"),
                "with_videos": request.data.get("with_videos"),

                "available_for": request.data.get("available_for"),
                "sharing_type": request.data.get("sharing_type"),
                "available_from": request.data.get("available_from"),
                "available_beds": request.data.get("available_beds"),

                "investment_options": request.data.get("investment_options"),
                "purchase_type": request.data.get("purchase_type"),
            }

            for prop_id, prop_name, build_type, prop_cat_type in zip(
                property_ids,
                property_names,
                building_types,
                property_category_types
            ):
                data = {
                    "user_id": user_id,
                    "property_id": prop_id.strip(),
                    "property_name": prop_name.strip(),
                    "building_type": build_type.strip(),
                    "property_category_type": prop_cat_type.strip(),
                    "search_by": search_by,
                    **common_filters
                }

                serializer = SaveSearchSerializer(data=data)

                if serializer.is_valid():
                    serializer.save()
                    saved_entries.append(serializer.data)
                else:
                    return Response({
                        "status": 0,
                        "errors": serializer.errors
                    }, status=400)

            return Response({
                "status": 1,
                "msg": "Saved successfully",
                "data": saved_entries
            }, status=201)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": str(e)
            }, status=500)





class GetSaveSearchAPIView(APIView):
    pagination_class = PropertyPagination

    def post(self, request):

        user_id = request.data.get('user_id')
        search_by = request.data.get('search_by', 'Normal')

        page = int(request.data.get('page', 1))
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))

        try:
            queryset = SaveSearch.objects.filter(
                user_id=user_id,
                search_by=search_by
            )

            # =========================
            # SIMPLE FILTERS
            # =========================

            if request.data.get('building_type'):
                queryset = queryset.filter(
                    building_type__iexact=request.data.get('building_type')
                )

            if request.data.get('property_category_type'):
                queryset = queryset.filter(
                    property_category_type__iexact=request.data.get('property_category_type')
                )

            if request.data.get('bhk_type'):
                queryset = queryset.filter(
                    bhk_type__icontains=request.data.get('bhk_type')
                )

            if request.data.get('furnished_type'):
                queryset = queryset.filter(
                    furnished_type__icontains=request.data.get('furnished_type')
                )

            if request.data.get('user_type'):
                queryset = queryset.filter(
                    user_type__iexact=request.data.get('user_type')
                )

            if request.data.get('no_of_bathrooms'):
                queryset = queryset.filter(
                    no_of_bathrooms=request.data.get('no_of_bathrooms')
                )

            if request.data.get('facing'):
                queryset = queryset.filter(
                    facing__icontains=request.data.get('facing')
                )

            if request.data.get('with_photo'):
                queryset = queryset.filter(
                    with_photo__iexact=request.data.get('with_photo')
                )

            if request.data.get('with_videos'):
                queryset = queryset.filter(
                    with_videos__iexact=request.data.get('with_videos')
                )

            # =========================
            # PRICE (FIXED)
            # =========================

            if request.data.get('min_price'):
                queryset = queryset.filter(
                    min_price=request.data.get('min_price')
                )

            if request.data.get('max_price'):
                queryset = queryset.filter(
                    max_price=request.data.get('max_price')
                )

            # =========================
            # AREA (FIXED)
            # =========================

            if request.data.get('min_area'):
                queryset = queryset.filter(
                    min_area=request.data.get('min_area')
                )

            if request.data.get('max_area'):
                queryset = queryset.filter(
                    max_area=request.data.get('max_area')
                )

            # =========================
            # MULTI SELECT FILTERS
            # =========================

            queryset = apply_multi_filter(queryset, "property_type", request.data.get('property_type'))
            queryset = apply_multi_filter(queryset, "office_type", request.data.get('office_type'))
            queryset = apply_multi_filter(queryset, "sub_sub_property_type", request.data.get('sub_sub_property_type'))

            queryset = apply_multi_filter(queryset, "construction_status", request.data.get('construction_status'))

            queryset = apply_multi_filter(queryset, "available_for", request.data.get('available_for'))
            queryset = apply_multi_filter(queryset, "sharing_type", request.data.get('sharing_type'))
            queryset = apply_multi_filter(queryset, "available_from", request.data.get('available_from'))
            queryset = apply_multi_filter(queryset, "available_beds", request.data.get('available_beds'))

            queryset = apply_multi_filter(queryset, "investment_options", request.data.get('investment_options'))
            queryset = apply_multi_filter(queryset, "purchase_type", request.data.get('purchase_type'))

            # =========================
            # AMENITIES (STRICT AND MATCH)
            # =========================

            amenities = request.data.get('amenities')

            if amenities:
                ids = [a.strip() for a in amenities.split(',') if a.strip()]

                for aid in ids:
                    queryset = queryset.filter(
                        amenities__icontains=aid
                    )

            # =========================
            # FINAL SORT + PAGINATION
            # =========================

            queryset = queryset.order_by('-_id')

            paginator = Paginator(queryset, page_size)
            page_obj = paginator.get_page(page)

            serializer = SaveSearchSerializer(page_obj, many=True)

            return self.pagination_class().get_paginated_response(
                serializer.data,
                page_obj
            )

        except Exception as e:
            return Response({
                "status": 0,
                "msg": str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class DeleteSaveSearchPropertyAPIView(APIView):
    def delete(self, request, *args, **kwargs):
        try:
            saved_search_id = request.data.get('saved_search_id')

            if not saved_search_id:
                return Response({
                    "status": 0,
                    "msg": "Saved search ID is required."
                }, status=status.HTTP_400_BAD_REQUEST)

            # Validate ObjectId format
            try:
                obj_id = ObjectId(saved_search_id)
            except Exception:
                return Response({
                    "status": 0,
                    "msg": "Invalid Saved Search ID format."
                }, status=status.HTTP_400_BAD_REQUEST)

            # Attempt to delete the record
            deleted_count, _ = SaveSearch.objects.filter(_id=obj_id).delete()

            if deleted_count == 0:
                return Response({
                    "status": 0,
                    "msg": "Saved search property not found."
                }, status=status.HTTP_404_NOT_FOUND)

            return Response({
                "status": 1,
                "msg": "Saved search property deleted successfully."
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    

# Get recommended properties with dynamic pricing  
class RecommendedPropertiesView(APIView):
    pagination_class = PropertyPagination

    def post(self, request):
        city_name = request.data.get('city_name', '').strip()
        user_id = request.data.get('user_id')
        page = int(request.data.get('page', 1))
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))

        try:
            user_search = UserSearch.objects.filter(user_id=user_id).first()
            search_filters = Q()

            if user_search and user_search.search_keywords:
                keywords = user_search.search_keywords.split(',')
                for keyword in keywords:
                    keyword = keyword.strip()
                    if keyword:
                        search_filters |= (
                            Q(property_type__icontains=keyword) |
                            Q(bhk_type__icontains=keyword) |
                            Q(furnished_type__icontains=keyword) |
                            Q(city_name__icontains=keyword) |
                            Q(address__icontains=keyword) |
                            Q(property_description__icontains=keyword) |
                            Q(bathroom__icontains=keyword) |
                            Q(property_name__icontains=keyword)
                        )

            related_properties = Property.objects.filter(
                search_filters,
                admin_approval__in=['Approved', 'Pending'],
                available_status='Available',
                deleted_at__isnull=True
            ).order_by('-_id') 

            if city_name:
                related_properties = related_properties.filter(city_name__icontains=city_name)

            if not related_properties.exists():
                related_properties = Property.objects.all()  

                if city_name:
                    related_properties = related_properties.filter(city_name__icontains=city_name)
            else:
                pass

            # Pagination
            paginator = Paginator(related_properties, page_size)
            page_obj = paginator.get_page(page)

            adjusted_properties = []

            for property in page_obj:
                serializer = PropertyListSerializer(property, context={'request': request, 'user_id':user_id})
                data = serializer.data

                adjusted_properties.append(data)

            paginator_instance = self.pagination_class()
            return paginator_instance.get_paginated_response(adjusted_properties, page_obj)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        

######################################
# Original public CMS routes (website + mobile app). Content comes from Legal Management (published documents only).
class _LegacyLegalView(APIView):
    document_type = ''

    def get(self, request):
        from .legal_center import legacy_payload
        try:
            return Response(legacy_payload(self.document_type, request.query_params.get('language')), status=status.HTTP_200_OK)
        except Exception:     # noqa: BLE001
            logging.getLogger('apnaghar.legal').exception('legal read failed')
            return Response({"status": 0, "msg": "The document could not be loaded."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class FAQRetrieveAPIView(_LegacyLegalView):
    document_type = 'faq'


class PrivacyPolicyRetrieveAPIView(_LegacyLegalView):
    document_type = 'privacy'


class TermConditionRetrieveAPIView(_LegacyLegalView):
    document_type = 'terms'


class AboutUsRetrieveAPIView(_LegacyLegalView):
    document_type = 'about'


# Filter properties with dynamic pricing changes
class FilterPropertyView(APIView):
        pagination_class = PropertyPagination

        def post(self, request, *args, **kwargs):
            user_id = request.data.get('user_id')
            customer_id = request.data.get('customer_id')
            search_keyword = request.data.get('search_keyword', '').strip()

            # Extract POST request data
            address_area = request.data.get("address_area")
            facing = request.data.get('facing')
            city_name = request.data.get('city_name')
            area = request.data.get('area')
            mark_as_featured = request.data.get('mark_as_featured')
            bhk_type = request.data.get('bhk_type')
            min_area = request.data.get('min_area')
            max_area = request.data.get('max_area')
            min_price = request.data.get('min_price')
            area_in = request.data.get('area_in')
            min_bathrooms = request.data.get('number_of_minimum_bathrooms')
            available_from = request.data.get('available_from')
            available_for = request.data.get("available_for")
            age_filter = request.data.get('age_of_property')
            # office_filter = request.data.get('office_type')
            inv_options_filter = request.data.get('investment_options')
            purchase_type = request.data.get('purchase_type')
            max_price = request.data.get('max_price')
            amenities = request.data.get('amenities')
            ownership = request.data.get('ownership')
            with_photo = request.data.get('with_photo')
            # The customer UI sends "with_videos"; "with_video" is kept for existing callers.
            with_video = request.data.get('with_video') or request.data.get('with_videos')
            sub_sub_property_filter = request.data.get('sub_sub_property_type')
            property_type = request.data.get('property_type')
            furnished_type = request.data.get('furnished_type')
            property_listed_by = request.data.get('property_listed_by')
            property_category_type = request.data.get('property_category_type')
            office_type_filter = request.data.get('office_type')
            building_type = request.data.get('building_type')
            builder_name = request.data.get('builder_name')
            is_verified = request.data.get('verified')
            user_type_filter = request.data.get("user_type")
            attached_bathroom_filter = request.data.get("attached_bathroom")
            project_owner_name = request.data.get('project_owner_name')
            property_floor_filter = request.data.get('property_floor')
            sharing_type = request.data.get('sharing_type')
            possession_by = request.data.get('possession_by')
            total_number_of_rooms = request.data.get('total_number_of_rooms')
            available_beds = request.data.get('available_beds')
            construction_status = request.data.get('construction_status')   
            sort_by = str(request.data.get('sort_by', 'latest')).strip().lower()
            page = int(request.data.get('page', 1))
            units = request.data.get("units")
            page_size = int(request.data.get('page_size', self.pagination_class.page_size))

            try:
                queryset = Property.objects.filter(admin_approval__in=['Approved', 'Pending'], deleted_at__isnull=True)
                
                # one listing, picked from the homepage suggestions
                property_id = str(request.data.get('property_id') or '').strip()
                if property_id:
                    queryset = queryset.filter(_id=ObjectId(property_id)) if ObjectId.is_valid(property_id) else queryset.none()
                
                if builder_name:
                    
                    
                    matching_users = User.objects.filter(full_name__icontains=builder_name.strip())
                    
                    if matching_users.exists():
                    
                        user_ids = [str(u._id) for u in matching_users]
                        
                        queryset = queryset.filter(user_id__in=user_ids)
                    else:
                        queryset = queryset.none()
                        
                        
                        
                        
                if project_owner_name:
                    users = User.objects.filter(
                    full_name__icontains=project_owner_name.strip()
                    )

                    user_ids = [str(u._id) for u in users]

                    projects = Project.objects.filter(
                    user_id__in=user_ids
                    )

                    project_ids = [str(p._id) for p in projects]

                    queryset = queryset.filter(
                    developer__in=project_ids
                    )



                if sub_sub_property_filter:
                    sub_sub_list = [item.strip() for item in sub_sub_property_filter.split(',')]
                    queryset = queryset.filter(sub_sub_property_type__in=sub_sub_list)    
                
                
                OFFICE_TYPE_MAPPING = {
                    "ready to move office spaces": "Ready to move office space",
                    "ready to move office space": "Ready to move office space",
                    "bare shell office spaces": "Bare shell office space",
                    "bare shell office space": "Bare shell office space",
                    "co-working office spaces": "Co-working office space",
                    "co-working office space": "Co-working office space",
                    "commercial shops": "Commercial Shops",
                    "commercial showrooms": "Commercial Showrooms",
                    "commercial land/inst. land": "Commercial Land/Inst. Land",
                    "Commercial Land/Inst. Land": "Commercial Land/Inst. Land",
                    "industrial lands/plots": "Industrial Lands/Plots",
                    "agricultural/farm land": "Agricultural/Farm Land",
                    "ware house": "Ware House",
                    "cold storage": "Cold Storage",
                    "factory": "Factory",
                    "manufacturing": "Manufacturing",
                    "hotel/resorts": "Hotel/Resorts",
                    "guest-house/banquet-halls": "Guest-House/Banquet-Halls",
                    
                }

                if office_type_filter:
                    office_type_list = []

                    for item in office_type_filter.split(','):
                        normalized_input = item.strip().lower()
                        mapped_value = OFFICE_TYPE_MAPPING.get(normalized_input)

                        if mapped_value:
                            office_type_list.append(mapped_value)

                    if office_type_list:
                        queryset = queryset.filter(office_type__in=office_type_list)
                    else:
                        queryset = queryset.none()
        
                
                photo_filter = str(with_photo).strip().lower()
                property_ids_with_images = list(
                PropertyImage.objects.values_list('property_id', flat=True).distinct()
                )

                if (
                photo_filter in ['true', 'yes', '1', 'y'] ):
                    if property_ids_with_images:
                        queryset = queryset.filter(_id__in=property_ids_with_images)
                    else:
                        queryset = queryset.none()

                elif (
                    photo_filter in ['false', 'no', '0', 'n'] 
                ):
                                
                    queryset = queryset.exclude(_id__in=property_ids_with_images)
                
                
                units = request.data.get("units")

                if units:        
                    unit_list = [item.strip().lower() for item in units.split(',')]

                    query = Q()
                    for u in unit_list:
                        query |= Q(units__iexact=u)

                    queryset = queryset.filter(query)
                
                
                
                # ----------------------------------------

                video_filter = str(with_video).strip().lower()

                if video_filter in ['true', 'yes', '1', 'y']:
                    queryset = queryset.exclude(
                    property_video__isnull=True
                    ).exclude(
                    property_video=''
                    )

                elif video_filter in ['false', 'no', '0', 'n']:
                    queryset = queryset.filter(
                    Q(property_video__isnull=True) | Q(property_video='')
                    )
                
                
                sharing_type = request.data.get('sharing_type')

                if sharing_type:
                    sharing_value = sharing_type.strip().lower().replace("-", " ").replace("_", " ")

                    if sharing_value in ("private room", "private rooms"):
                        queryset = queryset.filter(no_of_peoples="1")

                    elif sharing_value == "2 per room":
                        queryset = queryset.filter(no_of_peoples="2")

                    elif sharing_value == "more than 2 per room":
                        queryset = queryset.filter(no_of_peoples__in=["3", "4", "4+"])    
                
                
                if user_id:
                    queryset = queryset.filter(user_id=user_id)
                    if search_keyword:
                        queryset = queryset.filter(property_name__icontains=search_keyword)
                elif search_keyword:
                    # Public search box. "Baner, Pune, Maharashtra" is treated as three parts: every part
                    # must appear in at least one of the listing's name / location fields.
                    for part in [p.strip() for p in search_keyword.split(',') if p.strip()]:
                        queryset = queryset.filter(
                            Q(property_name__icontains=part)
                            | Q(address__icontains=part)
                            | Q(address_area__icontains=part)
                            | Q(city_name__icontains=part)
                            | Q(state__icontains=part)
                            | Q(country__icontains=part)
                            | Q(near_landmark__icontains=part)
                        )

                if sharing_type and sharing_type.strip().lower().replace("-", " ").replace("_", " ") not in ("private room", "private rooms", "2 per room", "more than 2 per room"):
                    queryset = queryset.filter(no_of_peoples__icontains=sharing_type)

                # homepage PG search: people per room, e.g. "1,2" (single, double, triple)
                occupancy = [o.strip() for o in str(request.data.get('occupancy') or '').split(',') if o.strip()]
                if occupancy:
                    occupancy_q = Q(no_of_peoples__in=occupancy)
                    if '1' in occupancy:      # the posting form saves a single room as room_type "Private" with no people count
                        occupancy_q |= Q(room_type__iexact='Private')
                    queryset = queryset.filter(occupancy_q)
                
                        
                if facing:
                    queryset = queryset.filter(facing__in=facing.split(','))
                
                

                if str(is_verified).strip().lower() in ['true', 'yes', 'verified']: 
                    verified_user_ids = User.objects.filter(
                    status__iexact='Verified'
                    ).values_list('_id', flat=True)

                    queryset = queryset.filter(
                    user_id__in=[str(user_id) for user_id in verified_user_ids]
                    )

                elif str(is_verified).strip().lower() in ['false', 'no', 'unverified']:
                    unverified_user_ids = User.objects.filter(
                        status__iexact='Unverified'
                    ).values_list('_id', flat=True)
                    queryset = queryset.filter(
                        user_id__in=[str(user_id) for user_id in unverified_user_ids]
                    )
                
                
                
                attached_bathroom_filter = str(
                request.data.get('attached_bathroom', '')
                ).strip().lower()

                if attached_bathroom_filter in ['yes', 'true', '1']:
                    queryset = queryset.filter(attached_bathroom='Yes')

                elif attached_bathroom_filter in ['no', 'false', '0']:
                    queryset = queryset.filter(attached_bathroom='No')
                
                
                if available_for: 
                    avail_list = [item.strip() for item in available_for.split(',')]
                    query = Q()
                    for item in avail_list:
                    
                        query |= Q(available_for__icontains=item)
                    
                    queryset = queryset.filter(query)

                if available_beds:
                    beds_list = [item.strip() for item in available_beds.split(',')]

                    query = Q()

                    for item in beds_list:
                        if item == "1-2":
                            query |= Q(available_beds__gte=1, available_beds__lte=2)

                        elif item == "2-4":
                            query |= Q(available_beds__gte=2, available_beds__lte=4)

                        elif item == "4-10":
                            query |= Q(available_beds__gte=4, available_beds__lte=10)

                        elif item == "10+":
                            query |= Q(available_beds__gte=10)

                    queryset = queryset.filter(query)
                                
                if user_type_filter:
                    normalized = user_type_filter.strip().title()
                    queryset = queryset.filter(user_type__iexact=normalized)
                
                
                TYPE_MAPPING = {
                    "Flat/Apartment": ["Apartment", "Flat/Apartment"],
                    "Home/Villa": ["Independent House/Villa"],
                }

                # Homepage "Property Type + BHK" selection: {"types": [...keys], "bhk": [...keys]} (see property_type_filters.py).
                # AND with every other filter; types are OR-ed; BHK only constrains dwelling types.
                type_filter_raw = request.data.get('type_filter')
                if type_filter_raw:
                    from .property_type_filters import build_q, TypeFilterError
                    try:
                        tf = json.loads(type_filter_raw) if isinstance(type_filter_raw, str) else dict(type_filter_raw)
                        if not isinstance(tf, dict):
                            raise ValueError
                    except (TypeError, ValueError):
                        return Response({"status": 0, "code": "invalid_type_filter", "message": "type_filter must be a JSON object."},
                                        status=status.HTTP_400_BAD_REQUEST)
                    try:
                        tf_q = build_q(tf.get('types'), tf.get('bhk'))
                    except TypeFilterError as tfe:
                        return Response({"status": 0, "code": tfe.code, "message": tfe.message}, status=status.HTTP_400_BAD_REQUEST)
                    if tf_q is not None:
                        queryset = queryset.filter(tf_q)

                if property_type:
                    property_types = [ptype.strip() for ptype in property_type.split(',')]

                    mapped_types = []
                    for ptype in property_types:
                        mapped_value = TYPE_MAPPING.get(ptype, [ptype])

                        if isinstance(mapped_value, list):
                            mapped_types.extend(mapped_value)
                        else:
                            mapped_types.append(mapped_value)

                    queryset = queryset.filter(property_type__in=mapped_types)
                
                
                if possession_by:
                    queryset = queryset.filter(possession_by__icontains=possession_by.strip())

                if total_number_of_rooms:
                    queryset = queryset.filter(
                    total_number_of_rooms__icontains=total_number_of_rooms.strip()
                    )
                
                        
                
                if ownership:
                    queryset = queryset.filter(ownership__in=ownership.split(','))
                    
                    
                if min_bathrooms:
                    
                    try:
                        queryset = queryset.filter(bathroom__gte=int(min_bathrooms))
                    except (ValueError, TypeError):
                        pass
                    
                

                if available_from:
                    options = [item.strip() for item in available_from.split(',')]

                    today = now().date()
                    query = Q()

                    for option in options:

                        #  Immediate / Any Time
                        if option in ["Immediately", "Any Time"]:
                            query |= Q(isImmediateAvailable="Yes")

                        #  Within 1 Month
                        elif option == "Within 1 Month":
                            query |= Q(
                                possession_date__gte=today,
                                possession_date__lte=today + timedelta(days=30)
                            )

                        #  After 1 Month
                        elif option == "After 1 Month":
                            query |= Q(
                                possession_date__gt=today + timedelta(days=30)
                            )

                        #  Within 3 Month
                        elif option == "Within 3 Month":
                            query |= Q(
                                possession_date__gte=today,
                                possession_date__lte=today + timedelta(days=90)
                            )

                        #  After 3 Month
                        elif option == "After 3 Month":
                            query |= Q(
                                possession_date__gt=today + timedelta(days=90)
                            )

                    queryset = queryset.filter(query)
                                
                if age_filter:
                    age_list = [item.strip() for item in age_filter.split(',')]
                    queryset = queryset.filter(age_of_property__in=age_list)
                    

                if property_floor_filter:
                    floor_list = [f.strip() for f in property_floor_filter.split(',')]
                    queryset = queryset.filter(property_floor__in=floor_list)
                    
                if inv_options_filter:
                    inv_list = [item.strip() for item in inv_options_filter.split(',')]  
                    queryset = queryset.filter(investment_options__in=inv_list)

                if city_name:
                    # Case-insensitive: stored values include "Pune", "PUNE" and "pune".
                    city_q = Q()
                    for name in city_name.split(','):
                        if name.strip():
                            city_q |= Q(city_name__iexact=name.strip())
                    queryset = queryset.filter(city_q)
                    
                    
                if address_area:
                    queryset = queryset.filter(
                    address_area__icontains= address_area.strip())

                if mark_as_featured:
                    queryset = queryset.filter(mark_as_featured__icontains=mark_as_featured)

                if area:
                    queryset = queryset.filter(address__icontains=area)

                if property_category_type:
                    queryset = queryset.filter(property_category_type__in=property_category_type.split(','))

                if building_type:
                    queryset = queryset.filter(building_type__in=building_type.split(','))

                if bhk_type:
                    queryset = queryset.filter(bhk_type__in=bhk_type.split(','))

                if construction_status:
                    status_list = [item.strip() for item in construction_status.split(',') if item.strip()]
                    queryset = queryset.filter(possession_status__in=status_list)

                if purchase_type:
                    purchase_type_list = [item.strip() for item in purchase_type.split(',') if item.strip()]
                    queryset = queryset.filter(purchase_type__in=purchase_type_list)

                
                if furnished_type is not None:            
                    furnished_value = furnished_type.strip()

                    if furnished_value == "":
                        queryset = queryset.filter(furnished_type__iexact="Unfurnished")
                    else:
                        queryset = queryset.filter(
                            furnished_type__in=[item.strip() for item in furnished_value.split(',')]
                        )

                if property_listed_by:
                    queryset = queryset.filter(user_type__in=property_listed_by.split(','))

                if amenities:
                    amenity_ids = [item.strip() for item in amenities.split(',') if item.strip()]

                    filtered_ids = []

                    for prop in queryset:
                        if prop.amenities:
                            property_amenity_ids = [
                                item.strip() for item in prop.amenities.split(',') if item.strip()
                            ]

                            if all(aid in property_amenity_ids for aid in amenity_ids):
                                filtered_ids.append(prop._id)

                    queryset = queryset.filter(_id__in=filtered_ids)
                
                # if area_in:          
                #     area_unit_list = [item.strip() for item in area_in.split(',')]
                #     query = Q()
                #     for unit in area_unit_list:
                #         query |= Q(area_in__iexact=unit)

                #     queryset = queryset.filter(query)

                            

                # ---------- UNIT CONVERSION (ALL UNITS) ----------
                # UNIT_CONVERSIONS = {
                #     "sq.ft": 1.0,
                #     "sq ft": 1.0,
                #     "sq.yards": 9.0,
                #     "sq yard": 9.0,
                #     "sq.m": 10.7639,
                #     "sq mt": 10.7639,
                #     "acre": 43560.0,
                #     "marla": 272.25,
                #     "cents": 435.6,
                #     "bigha": 27000.0,
                #     "kottah": 720.0,
                #     "kanal": 5445.0,
                #     "grounds": 2400.0,
                #     "ares": 1076.39,
                #     "biswa": 1350.0,
                #     "guntha": 1089.0,
                #     "aankadam": 72.0,
                #     "hectares": 107639.0,
                #     "rood": 10890.0,
                #     "chataks": 45.0,
                #     "perch": 272.25,
                # }

                # # ---------- AREA FILTER ----------
                # if min_area or max_area:

                #     #  Assume frontend input is in sq.ft (IMPORTANT)
                #     min_area_sqft = float(min_area) if min_area else None
                #     max_area_sqft = float(max_area) if max_area else None

                #     filtered_ids = []

                #     for prop in queryset:
                #         try:
                #             if not prop.area:
                #                 continue

                #             #  Convert property area to sq ft
                #             unit = (prop.area_in or "sq.ft").strip().lower()
                #             multiplier = UNIT_CONVERSIONS.get(unit, 1.0)

                #             prop_area_sqft = float(prop.area) * multiplier

                #             #  Apply filter
                #             if ((not min_area_sqft or prop_area_sqft >= min_area_sqft) and
                #                 (not max_area_sqft or prop_area_sqft <= max_area_sqft)):

                #                 filtered_ids.append(prop._id)

                #         except Exception:
                #             continue

                #     queryset = queryset.filter(_id__in=filtered_ids)
                
                
                # Yeh dictionary aapke paas already hai
                UNIT_CONVERSIONS = {
                    "sq.ft": 1.0, "sq ft": 1.0, "sq.yards": 9.0, "sq yard": 9.0,
                    "sq.m": 10.7639, "sq mt": 10.7639, "acre": 43560.0,
                    "marla": 272.25, "cents": 435.6, "bigha": 27000.0,
                    "kottah": 720.0, "kanal": 5445.0, "grounds": 2400.0,
                    "ares": 1076.39, "biswa": 1350.0, "guntha": 1089.0,
                    "aankadam": 72.0, "hectares": 107639.0, "rood": 10890.0,
                    "chataks": 45.0, "perch": 272.25,
                }


                if min_area or max_area:
                    
                    search_unit = (area_in or "sq.ft").strip().lower()
                    search_multiplier = UNIT_CONVERSIONS.get(search_unit, 1.0)

                    try:
                        min_area_sqft = (float(min_area) * search_multiplier) if min_area else None
                        max_area_sqft = (float(max_area) * search_multiplier) if max_area else None
                    except ValueError:
                        min_area_sqft = None
                        max_area_sqft = None

                    filtered_ids = []

                    for prop in queryset:
                        try:
                            if not prop.area:
                                continue

                            prop_unit = (prop.area_in or "sq.ft").strip().lower()
                            prop_multiplier = UNIT_CONVERSIONS.get(prop_unit, 1.0)
                            
                            prop_area_sqft = float(prop.area) * prop_multiplier

                            if ((min_area_sqft is None or prop_area_sqft >= min_area_sqft) and
                                (max_area_sqft is None or prop_area_sqft <= max_area_sqft)):
                                
                                filtered_ids.append(prop._id) 

                        except Exception as e:
                            print(f"Error checking property {getattr(prop, '_id', 'Unknown')}: {e}")
                            continue

                    queryset = queryset.filter(_id__in=filtered_ids)
                            
                            
                    
                # ---------- PRICE FILTER ----------
                
                # if min_price or max_price:
                #     filtered_ids = []
                #     for prop in queryset:
                #         try:
                #             price_val = float(prop.rent or 0) if prop.property_category_type == "Rent" else float(prop.property_price or 0)
                #             if ((not min_price or price_val >= float(min_price)) and
                #                 (not max_price or price_val <= float(max_price))):
                #                 filtered_ids.append(prop._id)
                #         except Exception:
                #             continue
                #     queryset = queryset.filter(_id__in=filtered_ids)

                # ---------- PRICE FILTER IN PYTHON ----------
                if min_price or max_price:
                    # Reject non-numeric bounds instead of silently dropping every listing.
                    try:
                        if min_price:
                            float(min_price)
                        if max_price:
                            float(max_price)
                    except (TypeError, ValueError):
                        return Response(
                            {"status": 0, "message": "min_price and max_price must be numbers."},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    if min_price and max_price and float(min_price) > float(max_price):
                        return Response({"status": 0, "message": "The minimum budget cannot be more than the maximum budget."},
                                        status=status.HTTP_400_BAD_REQUEST)

                    def _is_rent_type(cat):
                        cat = str(cat or "").strip().lower()
                        return cat == "rent" or "lease" in cat or "pg" in cat or "co-living" in cat or "coliving" in cat

                    # A budget is a monthly-rent range only when every selected category is rent-type.
                    # Otherwise (sale, or no category chosen) it is a sale-price range and monthly
                    # rent / PG amounts must not be compared against it.
                    selected_categories = [
                        c.strip() for c in str(property_category_type or '').split(',') if c.strip()
                    ]
                    rent_scale = bool(selected_categories) and all(_is_rent_type(c) for c in selected_categories)

                    filtered_ids = []

                    for prop in queryset:
                        try:
                            prop_is_rent = _is_rent_type(prop.property_category_type)

                            if prop_is_rent != rent_scale:
                                continue

                            if prop_is_rent:
                                price_val = float(prop.rent or 0)
                            else:
                                price_val = float(prop.property_price or 0)

                            # No price on the listing: it cannot satisfy a budget.
                            if price_val <= 0:
                                continue

                            if (
                                (not min_price or price_val >= float(min_price))
                                and
                                (not max_price or price_val <= float(max_price))
                            ):
                                filtered_ids.append(prop._id)

                        except (TypeError, ValueError):
                            continue

                    queryset = queryset.filter(_id__in=filtered_ids)

                if not queryset.exists():
                    return Response({"status": 0, "msg": "No data found"}, status=status.HTTP_204_NO_CONTENT)

                # ---------- CONVERT TO LIST ----------
                properties = list(queryset)

                # ---------- SORTING IN PYTHON ----------
                if sort_by == 'oldest':
                    properties.sort(key=lambda x: x.created_at)
                elif sort_by in ['newest', 'latest']:
                    properties.sort(key=lambda x: x.created_at, reverse=True)
                # elif sort_by in ['low_to_high', 'high_to_low']:
                #     for prop in properties:
                #         try:
                #             prop.effective_price = float(prop.rent or 0) if prop.property_category_type == "Rent" else float(prop.property_price or 0)
                #         except Exception:
                #             prop.effective_price = 0.0
                #     properties.sort(key=lambda x: x.effective_price, reverse=(sort_by == 'high_to_low'))
                # else:
                #     properties.sort(key=lambda x: x.created_at, reverse=True)

                elif sort_by in ['low_to_high', 'high_to_low']:
                    for prop in properties:
                        try:
                            category = str(
                                prop.property_category_type or ""
                            ).strip().lower()

                            # Rent / PG / Co-Living
                            if (
                                category == "rent"
                                or "pg" in category
                                or "co-living" in category
                                or "coliving" in category
                            ):
                                prop.effective_price = float(prop.rent or 0)

                            # Buy / Sale
                            else:
                                prop.effective_price = float(prop.property_price or 0)

                        except (TypeError, ValueError):
                            prop.effective_price = 0.0

                    properties.sort(
                        key=lambda x: x.effective_price,
                        reverse=(sort_by == 'high_to_low')
                    )
                # ---------- PAGINATION ----------
                paginator = Paginator(properties, page_size)
                page_obj = paginator.get_page(page)

                adjusted_properties = [
                    PropertyListSerializer(prop, context={'request': request, 'user_id': customer_id or user_id}).data
                    for prop in page_obj
                ]

                paginator_instance = self.pagination_class()
                return paginator_instance.get_paginated_response(adjusted_properties, page_obj)

            except Exception as e:
                logging.getLogger(__name__).exception("filter_property failed")
                return Response({"status": 0, "msg": "Search is temporarily unavailable. Please try again."},
                                status=status.HTTP_500_INTERNAL_SERVER_ERROR)

                
               
class AddOfferAPIView(APIView):
    def post(self, request):
        try:
            user_id = request.data.get('user_id')
            property_id = request.data.get('property_id')

            if Offer.objects.filter(property_id=property_id,deleted_at__isnull=True).exists():
                return Response({
                    "status": 0,
                    "msg": "Offer already created on this property"
                }, status=status.HTTP_200_OK)
            if not promotions.get_settings()['offers_enabled']:
                return Response({"status": 0, "msg": "Offers are currently unavailable."}, status=status.HTTP_200_OK)
            data = {k: request.data.get(k) for k in ('user_id', 'property_id', 'offer_name', 'offer_description', 'offer_img') if request.data.get(k) is not None}
            serializer = OfferPropertySerializer(data=data)         # approval fields are never taken from the request
            if serializer.is_valid():
                created_offer = serializer.save()
                promotions.owner_offer_defaults(created_offer._id)

                try:
                    count_obj = Counts.objects.get(user_id=str(user_id))
                    if count_obj:

                        count_obj.offer_count = max(count_obj.offer_count - 1, 0)
                        count_obj.save()

                        check_and_expire_plan_if_needed(user_id, 'Offers')
                except Counts.DoesNotExist:
                    # No count object, skip updates
                    pass

                #  Push Notification Logic
                try:
                    # Get the property and its city_name
                    property_obj = Property.objects.get(_id=ObjectId(property_id), deleted_at__isnull=True)
                    city_name = property_obj.city_name

                    # Get users in same city excluding the one who created the offer
                    users = User.objects.filter(city=city_name, deleted_at__isnull=True).exclude(_id=ObjectId(user_id))

                    for user in users:
                        if user.token:
                            send_push_notification(
                                str(user.token),
                                "New Offer Added",
                                "A new offer has been added in your city. Check it out now!"
                            )
                except Property.DoesNotExist:
                    pass  # Property not found, skip notification
                except Exception as e:
                    pass  # Log if needed


                return Response({
                    "status": 1,
                    "msg": "added successfully",
                    "data": serializer.data
                }, status=status.HTTP_201_CREATED)
            return Response({
                "status": 0,
                "msg": "Failed to add data",
                "errors": serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class GetOfferAPIView(APIView):
    pagination_class = PropertyPagination

    def post(self, request):
        user_id = request.data.get('user_id')
        search = request.data.get('search')
        page = int(request.data.get('page', 1))
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))

        try:
            # Base query
            query = Q(deleted_at__isnull=True)

            extras = {}
            if user_id:                     # the owner's own offers, whatever their state
                query &= Q(user_id=user_id)
                if search:
                    query &= Q(offer_name__icontains=search) | Q(offer_description__icontains=search)
                offer_searches = list(Offer.objects.filter(query).order_by('-_id'))
            else:                           # what this visitor may see: approved, live, targeted; featured first
                docs = promotions.public_offers(request.data.get('viewer_id'), search, request.data.get('placement'))
                found = {o._id: o for o in Offer.objects.filter(_id__in=[d['_id'] for d in docs])} if docs else {}
                offer_searches = [found[d['_id']] for d in docs if d['_id'] in found]
                extras = {str(d['_id']): promotions.public_extras(d) for d in docs}

            if not offer_searches:
                return Response({
                    "status": 0,
                    "msg": "No data found",
                }, status=status.HTTP_204_NO_CONTENT)

            # Convert property_ids to ObjectIds
            property_ids = [ObjectId(offer.property_id) for offer in offer_searches 
                            if offer.property_id and ObjectId.is_valid(offer.property_id)]

            # Fetch properties with proper ObjectId conversion
            properties = Property.objects.filter(
                _id__in=property_ids,
                deleted_at__isnull=True
            )

            # Create mapping with string IDs for JSON serialization
            property_map = {str(prop._id): prop for prop in properties}

            # Paginate offers
            paginator = Paginator(offer_searches, page_size)
            page_obj = paginator.get_page(page)

            # Serialize offers
            offer_serializer = OfferPropertySerializer(page_obj, many=True)
            serialized_offers = offer_serializer.data

            # Add property data with view and lead counts
            for offer in serialized_offers:
                offer.update(extras.get(str(offer.get('_id')), {}))
                property_id = offer.get('property_id')
                if property_id and property_id in property_map:
                    property_serializer = PropertySerializer(property_map[property_id])
                    property_data = property_serializer.data

                    # Add counts
                    property_data['view_count'] = ViewProperty.objects.filter(property_id=ObjectId(property_id)).count()
                    property_data['leads_count'] = PropertyEnquiry.objects.filter(property_id=ObjectId(property_id)).count()

                    offer['property_data'] = property_data
                else:
                    offer['property_data'] = None

            return self.pagination_class().get_paginated_response(serialized_offers, page_obj)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)




class CheckOfferPropertyAPIView(APIView):
    def post(self, request):
        try:
            user_id = request.data.get('user_id')
            property_id = request.data.get('property_id')

            if Offer.objects.filter(user_id=user_id, property_id=property_id, deleted_at__isnull=True).exists():
                return Response({
                    "status": 0,
                    "msg": "You have already created an offer on this property"
                }, status=status.HTTP_200_OK)
            
            return Response({
                "status": 1,
                "msg": "No offer exists for this user on this property"
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
class DeleteOfferAPIView(APIView):
    def delete(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')
        offer_auto_id = request.data.get('offer_auto_id')
        
        if not user_id:
            return Response({"status": 0, "detail": "User ID is required"}, status=status.HTTP_400_BAD_REQUEST)

        if not offer_auto_id:
            return Response({"status": 0, "detail": "Offer ID is required"}, status=status.HTTP_400_BAD_REQUEST)
        
    
        try:
            if not ObjectId.is_valid(offer_auto_id):
                raise ValueError
        except (ValueError, TypeError):
            return Response({"status": 0, "detail": "Offer ID is not valid"}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            ops_instance = Offer.objects.get(_id=ObjectId(offer_auto_id),user_id=user_id ,deleted_at__isnull=True)
        except Offer.DoesNotExist:
            return Response({"status": 0, "detail": "Offer not found or already deleted"}, status=status.HTTP_404_NOT_FOUND)
        
        ops_instance.soft_delete()
        return Response({"status": 1, "detail": "Offer deleted successfully"}, status=status.HTTP_200_OK)

class UpdateOfferAPIView(APIView):
    def post(self, request, *args, **kwargs):
        # Get user_id and offer_auto_id from request
        user_id = request.data.get('user_id')
        offer_auto_id = request.data.get('offer_auto_id')
      

        if not user_id:
            return Response({"status": 0, "detail": "User ID is required"}, status=status.HTTP_400_BAD_REQUEST)

        if not offer_auto_id:
            return Response({"status": 0, "detail": "Offer ID is required"}, status=status.HTTP_400_BAD_REQUEST)

        # Validate offer_auto_id as MongoDB ObjectId
        try:
            if not ObjectId.is_valid(offer_auto_id):
                raise ValueError
        except (ValueError, TypeError):
            return Response({"status": 0, "detail": "Offer ID is not valid"}, status=status.HTTP_400_BAD_REQUEST)

        # Find the offer
        try:
            offer_instance = Offer.objects.get(_id=ObjectId(offer_auto_id), user_id=user_id, deleted_at__isnull=True)
        except Offer.DoesNotExist:
            return Response({"status": 0, "detail": "Offer not found or has been deleted"}, status=status.HTTP_404_NOT_FOUND)
        
        #  Ensure property_id does not change
        if "property_id" in request.data and str(request.data["property_id"]) != str(offer_instance.property_id):
            return Response({
                "status": 0,
                "msg": "You cannot change the property of an existing offer."
            }, status=status.HTTP_400_BAD_REQUEST)

        if 'offer_img' in request.FILES and offer_instance.offer_img:
            old_image_path = os.path.join(settings.MEDIA_ROOT, str(offer_instance.offer_img))
            if os.path.exists(old_image_path):
                os.remove(old_image_path)

        # Update the offer with the provided data
        data = {k: request.data.get(k) for k in ('offer_name', 'offer_description', 'offer_img') if request.data.get(k) is not None}
        serializer = OfferPropertySerializer(offer_instance, data=data, partial=True)  # owners cannot change approval fields

        if serializer.is_valid():
            serializer.save(updated_at=now())  # Update `updated_at` timestamp
            
             # 🔔 Push Notification Logic
            try:
                # Fetch the property using offer's property_id
                property_obj = Property.objects.get(_id=ObjectId(offer_instance.property_id), deleted_at__isnull=True)
                city_name = property_obj.city_name

                # Find users in same city excluding the one who updated
                users = User.objects.filter(city=city_name, deleted_at__isnull=True).exclude(_id=ObjectId(user_id))

                for user in users:
                    if user.token:
                        send_push_notification(
                            str(user.token),
                            "Offer Updated",
                            "An offer in your city has just been updated. Check it now!"
                        )
            except Property.DoesNotExist:
                pass
            except Exception as e:
                pass  # Optionally log the error

            return Response({
                "status": 1,
                "message": "Offer updated successfully",
                "data": serializer.data
            }, status=status.HTTP_200_OK)
        return Response({
            "status": 0,
            "detail": "Failed to update offer",
            "errors": serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)

#property enquiry
class AddPropertyEnquiryAPIView(APIView):
    def post(self, request):
        try:
            # Extract user and property data
            user_id = request.data.get('user_id')
            customer_id = request.data.get('customer_id')
            property_id = request.data.get('property_id')

            if not user_id and not customer_id:
                return Response({"status": 0, "msg": "User ID or Customer ID is required"}, status=status.HTTP_400_BAD_REQUEST)

            # Fetch property details
            property_instance = Property.objects.filter(_id=ObjectId(property_id), deleted_at__isnull=True).first()
            if not property_instance:
                return Response({"status": 0, "msg": "Property not found or Deleted "}, status=status.HTTP_404_NOT_FOUND)

            # Prepare data dictionary
            data = {key: str(value).strip() if value else "" for key, value in request.data.items()}

            if property_instance.property_category_type == "Rent":
                effective_price = float(property_instance.rent or 0)
            else:
                effective_price = float(property_instance.property_price or 0)

            # Assign property details
            data.update({
                "property_id": property_id,
                "enquiry_property_category_type": str(property_instance.property_category_type) if property_instance.property_category_type else "",
                "enquiry_address": str(property_instance.address) if property_instance.address else "",
                "enquiry_property_price": effective_price,
                "enquiry_property_name": str(property_instance.property_name) if property_instance.property_name else "",
                "enquiry_property_city": str(property_instance.city_name) if property_instance.city_name else "",
                "enquiry_property_type": str(property_instance.property_type) if property_instance.property_type else "",
                "enquiry_building_type": str(property_instance.building_type) if property_instance.building_type else "",
                "enquiry_bhk_type": str(property_instance.bhk_type) if property_instance.bhk_type else "",
                "rent": float(property_instance.rent) if property_instance.rent else 0,
                "rent_duration": str(property_instance.rent_duration) if property_instance.rent_duration else "",
                "enquiry_cover_image" : str(property_instance.cover_image) if property_instance.cover_image else ""
            })

       
            from .enquiry_center import prepare_submission, release_submission
            earlier, claim_key = prepare_submission('property', data)
            if earlier is not None:      # double click or retried request: already stored
                return Response({"status": 1, "msg": "Enquiry added successfully", "duplicate": True, "data": PropertyEnquirySerializer(earlier).data}, status=status.HTTP_201_CREATED)

            # Validate and save data
            serializer = PropertyEnquirySerializer(data=data)
            if serializer.is_valid():
                serializer.save()
                return Response({
                    "status": 1,
                    "msg": "Enquiry added successfully",
                    "data": serializer.data
                }, status=status.HTTP_201_CREATED)

            release_submission(claim_key)
            return Response({
                "status": 0,
                "msg": "Failed to add data",
                "errors": serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR) 


# Property Enquiry...........................................
class GetPropertyEnquiryAPIView(APIView):
    pagination_class = PropertyPagination

    def post(self, request):
        try:
            user_id = request.data.get('user_id')
            customer_id = request.data.get('customer_id')
            search = request.data.get('search', '').strip()
            sort_by = request.data.get('sortby', 'latest')

            # Extra filters
            property_category_type = request.data.get('property_category_type')
            city_name = request.data.get('city_name')
            address = request.data.get('address')
            property_type = request.data.get('property_type')
            min_price = request.data.get('min_price')
            max_price = request.data.get('max_price')
            furnish_type = request.data.get('furnish_type')
            bhk_type = request.data.get('bhk_type')

            # Get pagination parameters
            page = int(request.data.get('page', 1))
            page_size = int(request.data.get('page_size', self.pagination_class.page_size))

            # Validate input
            # if not user_id and not customer_id:
            #     return Response({
            #         "status": 0,
            #         "msg": "Please provide either user_id or customer_id."
            #     }, status=status.HTTP_400_BAD_REQUEST)

            # Base query
            if user_id and customer_id:
                enquiries = PropertyEnquiry.objects.filter(user_id=user_id, customer_id=customer_id)
            elif user_id:
                enquiries = PropertyEnquiry.objects.filter(user_id=user_id)
            elif customer_id:
                enquiries = PropertyEnquiry.objects.filter(customer_id=customer_id)
            else:      # every customer's contact details: administrators only
                from .subscriptions import is_admin_request
                if not is_admin_request(request):
                    return Response({"status": 0, "msg": "Please provide either user_id or customer_id."}, status=status.HTTP_401_UNAUTHORIZED)
                enquiries = PropertyEnquiry.objects.all()
            from .enquiry_center import visible
            enquiries = visible(enquiries, 'property')
            # Initialize filters
            filters = Q()

            # Search filtering
            if search:
                enquiries = enquiries.filter(
                    Q(name__icontains=search) |
                    Q(enquiry_property_name__icontains=search) |
                    Q(enquiry_property_city__icontains=search) |
                    Q(enquiry_property_type__icontains=search) |
                    Q(enquiry_bhk_type__icontains=search) |
                    Q(enquiry_address__icontains=search) |
                    Q(enquiry_building_type__icontains=search) 
                )
           
            # Apply filters
            enquiries = enquiries.filter(filters)

                        # === Related Property Filters ===
            property_filter_q = Q()

            if property_category_type:
                property_filter_q &= Q(property_category_type__icontains=property_category_type)
            if city_name:
                property_filter_q &= Q(city_name__icontains=city_name)
            if address:
                property_filter_q &= Q(address__icontains=address)
            if property_type:
                property_filter_q &= Q(property_type__icontains=property_type)
            if furnish_type:
                furnish_list = [x.strip() for x in furnish_type.split('|') if x.strip()]
                if furnish_list:
                    property_filter_q &= Q(furnished_type__in=furnish_list)
            if bhk_type:
                bhk_list = [x.strip() for x in bhk_type.split('|') if x.strip()]
                if bhk_list:
                    property_filter_q &= Q(bhk_type__in=bhk_list)

            
            

            # Apply property filters by property_id
            if property_filter_q:
                matching_property_ids = Property.objects.filter(property_filter_q).values_list('_id', flat=True)
                matching_property_ids = [str(pid) for pid in matching_property_ids]  # Convert ObjectId → str
                enquiries = enquiries.filter(property_id__in=matching_property_ids)


            if min_price or max_price:
                if min_price:
                    enquiries = enquiries.filter(enquiry_property_price__gte=float(min_price))
                if max_price:
                    enquiries = enquiries.filter(enquiry_property_price__lte=float(max_price))

            

           # Sorting
            if sort_by == 'oldest':
                enquiries = enquiries.order_by('created_at')
            elif sort_by in ['newest', 'latest']:
                enquiries = enquiries.order_by('-created_at')
            elif sort_by == 'low_to_high':
                enquiries = enquiries.order_by('enquiry_property_price')
            elif sort_by == 'high_to_low':
                enquiries = enquiries.order_by('-enquiry_property_price')
            else:
                enquiries = enquiries.order_by('-created_at')


            # Pagination
            paginator = Paginator(enquiries, page_size)
            page_obj = paginator.get_page(page)

            # Serialize data
            serialized_data = PropertyEnquirySerializer(page_obj, many=True).data

            # Get paginated response
            paginator_instance = self.pagination_class()
            return paginator_instance.get_paginated_response(serialized_data, page_obj)

        except ValueError:
            return Response({
                "status": 0,
                "msg": "Invalid page or page_size parameter. Must be an integer."
            }, status=status.HTTP_400_BAD_REQUEST)

        except PropertyEnquiry.DoesNotExist:
            return Response({
                "status": 0,
                "msg": "No enquiries found."
            }, status=status.HTTP_404_NOT_FOUND)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


      
#Project Enquiry.............................

class AddProjectEnquiryAPIView(APIView):
    def post(self, request):
        try:
            # Extract user and project data
            user_id = request.data.get('user_id')
            customer_id = request.data.get('customer_id')
            project_id = request.data.get('project_id')

            if not user_id and not customer_id:
                return Response({"status": 0, "msg": "User ID or Customer ID is required"}, status=status.HTTP_400_BAD_REQUEST)

            # Fetch project details
            project_instance = Project.objects.filter(_id=ObjectId(project_id), deleted_at__isnull=True).first()
            if not project_instance:
                return Response({"status": 0, "msg": "Project not found"}, status=status.HTTP_404_NOT_FOUND)

            # Prepare data dictionary
            data = {key: str(value).strip() if value else "" for key, value in request.data.items()}

            # Assign project details
            from .enquiry_center import project_type_of
            data.update({
                "project_id": project_id,
                "project_name": str(project_instance.project_name) if project_instance.project_name else "",
                "project_city": str(project_instance.city_name) if project_instance.city_name else "",
                "enquiry_project_type": project_type_of(project_instance),
                "enquiry_building_type": str(project_instance.building_type) if project_instance.building_type else "",
                "enquiry_address": str(project_instance.address) if project_instance.address else "",
                "enquiry_average_project_price": str(project_instance.average_project_price) if project_instance.average_project_price else None,
                "enquiry_cover_image" : str(project_instance.cover_image) if project_instance.cover_image else ""
            })


            from .enquiry_center import prepare_submission, release_submission
            earlier, claim_key = prepare_submission('project', data)
            if earlier is not None:      # double click or retried request: already stored
                return Response({"status": 1, "msg": "Enquiry added successfully", "duplicate": True, "data": ProjectEnquirySerializer(earlier).data}, status=status.HTTP_201_CREATED)

            # Validate and save data
            serializer = ProjectEnquirySerializer(data=data)
            if serializer.is_valid():
                serializer.save()
                return Response({
                    "status": 1,
                    "msg": "Enquiry added successfully",
                    "data": serializer.data
                }, status=status.HTTP_201_CREATED)

            release_submission(claim_key)
            return Response({
                "status": 0,
                "msg": "Failed to add data",
                "errors": serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        

class GetProjectEnquiryAPIView(APIView):
    pagination_class = PropertyPagination

    def post(self, request):
        try:
            user_id = request.data.get('user_id')
            customer_id = request.data.get('customer_id')
            search = request.data.get('search', '').strip()
            sort_by = request.data.get('sortby', 'latest')
            project_type = request.data.get('project_type')
            city_name = request.data.get('city_name')
            address = request.data.get('address')
            min_price = request.data.get('min_price', None)
            max_price = request.data.get('max_price', None)
            bhk_type = request.data.get('bhk_type')

            # Get pagination parameters
            page = int(request.data.get('page', 1))
            page_size = int(request.data.get('page_size', self.pagination_class.page_size))

            # Validate input
            if not user_id and not customer_id:
                return Response({
                    "status": 0,
                    "msg": "Please provide either user_id or customer_id."
                }, status=status.HTTP_400_BAD_REQUEST)

            if user_id and customer_id:
                enquiries = ProjectEnquiry.objects.filter(user_id=user_id, customer_id=customer_id)
            else:
                if user_id:
                    enquiries = ProjectEnquiry.objects.filter(user_id=user_id)
                else:
                    enquiries = ProjectEnquiry.objects.filter(customer_id=customer_id)
            from .enquiry_center import visible
            enquiries = visible(enquiries, 'project')


             # Search filtering
            if search:
                enquiries = enquiries.filter(
                    Q(name__icontains=search) |
                    Q(project_name__icontains=search) |
                    Q(project_city__icontains=search) |
                    Q(enquiry_building_type__icontains=search) |
                    Q(enquiry_project_type__icontains=search) | 
                    Q(enquiry_address__icontains=search)
                )

            project_filter_q = Q()

            if city_name:
                project_filter_q &= Q(city_name__icontains=city_name)
            if address:
                project_filter_q &= Q(address__icontains=address)
            if project_type:
                project_filter_q &= Q(project_type__icontains=project_type)

            

            # --- Price & BHK filtering via ProjectProperty ---
            project_property_q = Q()
            if min_price:
                project_property_q &= Q(price__gte=float(min_price))
            if max_price:
                project_property_q &= Q(price__lte=float(max_price))
            if bhk_type:
                project_property_q &= Q(bhk__iexact=bhk_type)

            # Get matching project IDs from ProjectProperty
            matching_project_ids = ProjectProperty.objects.filter(project_property_q).values_list('project_id', flat=True)
            matching_project_ids = [str(pid) for pid in matching_project_ids]


            # Apply filters on Project model and get matching IDs
            if project_filter_q:
                project_ids_from_project = Project.objects.filter(project_filter_q).values_list('_id', flat=True)
                project_ids_from_project = [str(pid) for pid in project_ids_from_project]
                # Intersection with property-based filtering
                matching_project_ids = list(set(matching_project_ids) & set(project_ids_from_project))

            enquiries = enquiries.filter(project_id__in=matching_project_ids)

            # --- Sorting ---
            if sort_by == 'oldest':
                enquiries = enquiries.order_by('created_at')
            elif sort_by == 'low_to_high':
                # Order by the minimum price in related ProjectProperty
                enquiries = enquiries.annotate(
                    min_price=Min('project__projectproperty__price')
                ).order_by('min_price')
            elif sort_by == 'high_to_low':
                # Order by the maximum price in related ProjectProperty
                enquiries = enquiries.annotate(
                    max_price=Max('project__projectproperty__price')
                ).order_by('-max_price')
            else:
                enquiries = enquiries.order_by('-created_at')  
            
            paginator = Paginator(enquiries, page_size)
            page_obj = paginator.get_page(page)

            # Serialize data
            serialized_data = ProjectEnquirySerializer(page_obj, many=True).data

            paginator_instance = self.pagination_class()
            return paginator_instance.get_paginated_response(serialized_data, page_obj)
        
        except ValueError:
            return Response({
                "status": 0,
                "msg": "Invalid page or page_size parameter. Must be an integer."
            }, status=status.HTTP_400_BAD_REQUEST)
        
        except ProjectEnquiry.DoesNotExist:
            return Response({
                "status": 0,
                "msg": "No enquiries found."
            }, status=status.HTTP_404_NOT_FOUND)
        
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
#feebback..........................................................................
class AddFeedbackAPIView(APIView):
    """Website feedback. Validation, spam protection, attachments and alerts live in feedback_center."""
    def post(self, request):
        try:
            fid = feedback_center.submit(request)
            return Response({"status": 1, "msg": "added successfully", "data": FeedbackSerializer(Feedback.objects.get(_id=fid)).data}, status=status.HTTP_201_CREATED)
        except subscriptions.Refused as e:
            return Response({"status": 0, "msg": e.message, "code": e.code, "errors": e.errors or {}}, status=e.status)
        except Exception:
            logger.exception("feedback submission failed")
            return Response({"status": 0, "msg": "Your feedback could not be saved. Please try again."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


#plan purchase
class PlanPurchaseAPIView(APIView):
    """Activates a subscription only for a server-created, signature-verified payment of that plan (or a free plan). Idempotent."""
    def post(self, request):
        user_id = request.data.get('user_id')
        plan_auto_id = request.data.get('plan_auto_id')
        try:
            if not User.objects.filter(_id=ObjectId(str(user_id)), deleted_at__isnull=True):
                return Response({"status": 0, "msg": "Please log in again to purchase a plan."}, status=status.HTTP_400_BAD_REQUEST)
            doc = subscriptions.purchase(user_id, plan_auto_id, request.data.get('transaction_id'))
            data = PlanPurchaseSerializer(PlanPurchase.objects.get(_id=doc['_id'])).data
            return Response({"status": 1, "msg": "Added successfully", "data": data}, status=status.HTTP_201_CREATED)
        except subscriptions.Refused as e:
            return Response({"status": 0, "msg": e.message, "message": e.message, "code": e.code}, status=e.status)
        except Exception as e:
            logger.exception("plan purchase failed")
            return Response({"status": 0, "msg": "The subscription could not be recorded. Please contact support."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class GetPlanPurchasedHistoryAPIView(APIView):
    def post(self, request):
        user_id = request.data.get('user_id')
        try:
            plan_purchases = PlanPurchase.objects.filter(user_id=user_id).order_by('-_id')
            current_date = datetime.now().date()

            final_data = []

            for plan in plan_purchases:
                # Convert expiry date and update status
                plan_expiry_date = datetime.strptime(plan.plan_expiry_date, "%Y-%m-%d").date()
                if plan_expiry_date < current_date:
                    plan.plan_status = "Expired"
                    plan.save()

                # The terms the customer agreed to (snapshot); rows older than snapshots show the plan as it is
                terms = subscriptions.terms_of(subscriptions._db().purchase_plan_orders.find_one({'_id': plan._id}) or {'plan_auto_id': plan.plan_auto_id})
                plan_price = terms.get('plan_price') or ''
                final_price = terms.get('final_price') or ''
                validity = terms.get('validity') or ''
                validity_unit = terms.get('validity_unit') or ''
                offer_percentage = terms.get('offer_percentage') or ''
                features = terms.get('features') or ''
                description = terms.get('description') or ''
                plan_image = "/media/" + str(terms.get('plan_image')) if terms.get('plan_image') else ''

                plan_data = {
                    "id": str(plan._id),
                    "plan_auto_id": str(plan.plan_auto_id),
                    "plan_name": plan.plan_name,
                    "user_name": plan.user_name,
                    "transaction_id": plan.transaction_id,
                    "transaction_status": plan.transaction_status,
                    "plan_status": plan.plan_status,
                    "plan_purchase_date": plan.plan_purchase_date,
                    "plan_expiry_date": plan.plan_expiry_date,
                    "category_type": plan.category_type,
                    "no_of_units": plan.no_of_units,
                    "payment_mode": plan.payment_mode,
                    "plan_price": plan_price,
                    "final_price": final_price,
                    "validity": validity,
                    "validity_unit": validity_unit,
                    "plan_image": plan_image,
                    "offer_percentage": offer_percentage,
                    "features": features,
                    "description": description,
                }

                final_data.append(plan_data)

            if final_data:
                return Response({"status": 1, "message": "Fetched successfully", "data": final_data}, status=status.HTTP_200_OK)
            else:
                return Response({"status": 0, "msg": "No data found"}, status=status.HTTP_204_NO_CONTENT)

        except Exception as e:
            return Response({"status": 0, "msg": f"An error occurred: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class GetSubscriptionPlanAPIView(APIView):
    def get(self, request):
        try:
            plans = subscriptions.public_plans()      # active, not archived, honouring Admin > Subscription Settings
            if plans:
                return Response({"status": 1, "message": "fetched successfully", "data": plans}, status=status.HTTP_200_OK)
            return Response({"status": 0, "msg": "No data found"}, status=status.HTTP_204_NO_CONTENT)
        except Exception:
            logger.exception("plan list failed")
            return Response({"status": 0, "msg": "Plans are temporarily unavailable."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class UpdatePlanStatusAPIView(APIView):

    def post(self, request):
        if not subscriptions.is_admin_request(request, need_manage=True):
            return Response({"status": 0, "msg": "Admin permission is required."}, status=status.HTTP_401_UNAUTHORIZED)
        _id = request.data.get('plan_purchased_auto_id')
        plan_status = request.data.get('plan_status')

        try:
            plan_instance = PlanPurchase.objects.get(_id=ObjectId(_id))
        except PlanPurchase.DoesNotExist:
            return Response({"status": 0,"error": "Plan purchased not found"}, status=status.HTTP_404_NOT_FOUND)

        # Update fields
        plan_instance.plan_status = request.data.get('plan_status', plan_instance.plan_status)

        plan_instance.save()

        return Response({"status": 1,"msg": "Plan status updated successfully!"}, status=status.HTTP_200_OK)

#Payment Gateway
class CreateRazorpayOrderAPIView(APIView):
    def post(self, request):
        customer = customer_session.current_customer(request)
        if customer is None:
            return Response({"status": 0, "msg": customer_session.LOGIN_REQUIRED, "code": "login_required"}, status=status.HTTP_401_UNAUTHORIZED)
        user_id = str(customer._id)
        plan_auto_id = request.data.get("plan_auto_id")
        if request.data.get("user_id") and str(request.data.get("user_id")) != user_id:
            return Response({"status": 0, "msg": "This payment belongs to a different account.", "code": "wrong_account"}, status=status.HTTP_403_FORBIDDEN)

        if not plan_auto_id:
            return Response({"status": 0, "msg": "user_id and plan_auto_id required"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            # amount, availability and credentials are all decided on the server (see subscriptions.create_order)
            created = subscriptions.create_order(user_id, plan_auto_id, request.data.get("coupon_code") or '')
            created.pop('quote', None)
            created['prefill'] = {'name': customer.full_name or '', 'email': customer.email or '', 'contact': str(customer.mobile_number or '')}
            return Response({"status": 1, "msg": "Razorpay order created", **created}, status=status.HTTP_200_OK)
        except subscriptions.Refused as e:
            return Response({"status": 0, "msg": e.message, "code": e.code}, status=e.status)
        except Exception:
            logger.exception("razorpay order failed")
            return Response({"status": 0, "msg": "The payment could not be started."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class VerifyPaymentAPIView(APIView):
    """Checkout success callback. The subscription is activated only after the signature, the owner of the order and Razorpay's
    own record of the payment (this order, this amount, INR, captured) have all been checked."""

    def post(self, request):
        razorpay_payment_id = request.data.get("razorpay_payment_id")
        razorpay_order_id = request.data.get("razorpay_order_id")
        razorpay_signature = request.data.get("razorpay_signature")

        if not all([razorpay_payment_id, razorpay_order_id, razorpay_signature]):
            return Response({"status": 0, "msg": "Missing parameters"}, status=status.HTTP_400_BAD_REQUEST)
        customer = customer_session.current_customer(request)
        if customer is None:
            return Response({"status": 0, "msg": customer_session.LOGIN_REQUIRED, "code": "login_required"}, status=status.HTTP_401_UNAUTHORIZED)

        try:
            # Verify the signature with the credentials that may have created this order (active one first, then the
            # other environment and the legacy settings), so a key change never invalidates an order already paid.
            if verify_payment_signature(razorpay_order_id, razorpay_payment_id, razorpay_signature) is None:
                return Response({"status": 0, "msg": "Payment verification failed", "code": "bad_signature"}, status=status.HTTP_400_BAD_REQUEST)
            body, code = payments.verify_checkout(customer, str(razorpay_order_id), str(razorpay_payment_id))
            return Response(body, status=code)
        except subscriptions.Refused as e:
            return Response({"status": 0, "msg": e.message, "code": e.code}, status=e.status)
        except Exception:
            logger.exception("payment verification failed")
            return Response({"status": 0, "msg": "Your payment could not be confirmed yet. It will be checked again automatically.", "code": "server_error"},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR)

#view property
class AddViewPropertyAPIView(APIView):
    def post(self, request):
        property_id = request.data.get('property_id')
        customer_id = request.data.get('customer_id')
        user_id = request.data.get('user_id')

        try:
            # Check if the property has already been viewed by this user
            if ViewProperty.objects.filter(property_id=property_id, customer_id=customer_id).exists():
                return Response({
                    'status': 0,
                    'message': 'This property has already been viewed'
                }, status=status.HTTP_400_BAD_REQUEST)

            serializer = ViewPropertySerializer(data=request.data)
            if serializer.is_valid():
                # Save the view property record
                view_property = serializer.save()

                try:
                    # Fetch the property owner
                    owner = User.objects.get(_id=ObjectId(user_id),deleted_at__isnull=True)

                    # Count the number of views for this property
                    view_count = ViewProperty.objects.filter(property_id=property_id).count()

                    # Send push notification only if the view count is a multiple of 10
                    if view_count % 10 == 0:
                        if owner.token:  # Ensure the owner has a valid token
                            send_push_notification(
                                str(owner.token),
                                "Property Viewed",
                                f"Your property has been viewed {view_count} times! Keep it updated to attract more interest."
                            )
                except Property.DoesNotExist:
                    return Response({
                        "status": 0,
                        "msg": "Property not found"
                    }, status=status.HTTP_404_NOT_FOUND)
                except User.DoesNotExist:
                    # If the property owner doesn't exist, skip the notification
                    pass

                return Response({
                    "status": 1,
                    "msg": "Added successfully",
                    "data": serializer.data
                }, status=status.HTTP_201_CREATED)

            return Response({
                "status": 0,
                "msg": "Failed to add data",
                "errors": serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)



# Get view properties with dynamic pricing changes
class GetViewPropertyAPIView(APIView):
    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')
        
        try:
            # Check if user_id is valid and cast to ObjectId if needed
            viewproperty = ViewProperty.objects.filter(user_id=user_id).values_list('property_id', flat=True)

            if not viewproperty:
                return Response({
                    "status": 0,
                    "msg": "No data found"
                }, status=status.HTTP_404_NOT_FOUND)
            
            # Fetch all properties based on recent search property IDs
            vproperties = Property.objects.filter(_id__in=[ObjectId(prop_id) for prop_id in viewproperty],deleted_at__isnull=True,admin_approval__in=['Approved','Pending'])
            
            adjusted_properties = []

            for property in vproperties:
                # Serialize the adjusted property
                serializer = PropertyListSerializer(property, context={'request': request})
                adjusted_properties.append(serializer.data)

            # Return response with adjusted properties
            if adjusted_properties:
                return Response({
                    "status": 1,
                    "msg": "Data fetched successfully",
                    "data": adjusted_properties
                }, status=status.HTTP_200_OK)
            else:
                return Response({
                    "status": 0,
                    "msg": "No data found"
                }, status=status.HTTP_204_NO_CONTENT)

        except ViewProperty.DoesNotExist:
            return Response({
                "status": 0,
                "msg": "No view properties found for the given user ID"
            }, status=status.HTTP_404_NOT_FOUND)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# featured propertis with dynamic pricong changes
class GetFeaturedPropertyAPIView(APIView):
    pagination_class = PropertyPagination
    def post(self, request):
        user_id = request.data.get('user_id')
        owner_id = request.data.get('owner_id')
        city_name = request.data.get('city_name')

        page = int(request.data.get('page', 1))
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))

        try:
            # If user_id is not defined or evaluated as False
            if not owner_id:
                # Fetch all featured properties
                __import__('RealEstateApp_Api.property_admin', fromlist=['x']).expire_featured()
                featured_property = Property.objects.filter(mark_as_featured='Yes', admin_approval__in=['Approved', 'Pending'], available_status='Available',deleted_at__isnull=True).order_by('-_id')

                   # Applying filters
                if city_name:
                    featured_property = featured_property.filter(city_name__icontains=city_name)

            else:
                # Fetch featured properties for a specific user
                __import__('RealEstateApp_Api.property_admin', fromlist=['x']).expire_featured()
                featured_property = Property.objects.filter(user_id=owner_id, mark_as_featured='Yes', admin_approval__in=['Approved', 'Pending'],deleted_at__isnull=True).order_by('-_id')
                
                # Applying filters
                if city_name:
                    featured_property = featured_property.filter(city_name__icontains=city_name)

            paginator = Paginator(featured_property, page_size)
            page_obj = paginator.get_page(page)


            adjusted_properties = []
            
            for property in page_obj:
                # Serialize the adjusted property
                serializer = PropertyListSerializer(property, context={'request': request, 'user_id': user_id})
                data = serializer.data

                adjusted_properties.append(data)

            
            paginator_instance = self.pagination_class()

            # Return response with adjusted properties
            if adjusted_properties:
                return paginator_instance.get_paginated_response(adjusted_properties, page_obj)

            else:
                return Response({
                    "status": 0,
                    "msg": "No data found",
                }, status=status.HTTP_204_NO_CONTENT)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)



#offer properties with dynamic pricing changes
class GetOfferPropertyAPIView(APIView):
    def post(self, request, *args, **kwargs):
        offer_id = request.data.get('offer_id')
        user_id = request.data.get('user_id')

        try:
            # Check if offer_id is valid and cast to ObjectId if needed
            offer = Offer.objects.filter(_id=ObjectId(offer_id),deleted_at__isnull=True).first()

            if not offer or (str(offer.user_id) != str(user_id) and not promotions.is_open(offer_id)):
                return Response({
                    "status": 0,
                    "msg": "No offer properties found"
                }, status=status.HTTP_404_NOT_FOUND)

            # Assuming property_id is a comma-separated string
            property_ids = offer.property_id.split(',')  # Split the string into a list
            property_ids = [prop_id.strip() for prop_id in property_ids]  # Remove extra spaces if any

            # Convert property IDs to ObjectId and filter the properties
            offer_properties = Property.objects.filter(
                _id__in=[ObjectId(prop_id) for prop_id in property_ids],
                admin_approval__in=['Approved', 'Pending'],
                deleted_at__isnull=True
            )
            adjusted_properties = []

            for property in offer_properties:
                # Serialize the adjusted property
                serializer = PropertyListSerializer(property, context={'request': request,'user_id': user_id})
                adjusted_properties.append(serializer.data)

            # Return response with adjusted properties
            if adjusted_properties:
                return Response({
                    "status": 1,
                    "msg": "Data fetched successfully",
                    "data": adjusted_properties
                }, status=status.HTTP_200_OK)
            else:
                return Response({
                    "status": 0,
                    "msg": "No data found",
                }, status=status.HTTP_204_NO_CONTENT)

        except Offer.DoesNotExist:
            return Response({
                "status": 0,
                "msg": "No offer properties found for the given offer ID"
            }, status=status.HTTP_404_NOT_FOUND)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class AddContactAPIView(APIView):
    def post(self, request):
        property_id = request.data.get('property_id')
        user_id = request.data.get('user_id')

        try:
            if Contact.objects.filter(property_id=property_id,user_id=user_id).exists():
                return Response({
                    'status': 0,
                    'message': 'This property already contacted'
                }, status=status.HTTP_400_BAD_REQUEST)

            serializer = ContactSerializer(data=request.data)
            if serializer.is_valid():
                serializer.save()


                return Response({
                    "status": 1,
                    "msg": "added successfully",
                    "data": serializer.data
                }, status=status.HTTP_201_CREATED)
            return Response({
                "status": 0,
                "msg": "Failed to add data",
                "errors": serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)     

#contact property with dynamic pricing
class GetContactAPIView(APIView):
    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')
        
        try:
            # Check if user_id is valid and cast to ObjectId if needed
            contact_properties = Contact.objects.filter(user_id=user_id).values_list('property_id', flat=True)
            
            if not contact_properties:
                return Response({
                    "status": 0,
                    "msg": "No contact properties found"
                }, status=status.HTTP_404_NOT_FOUND)
            
            # Fetch all properties based on favorite property IDs
            cont_properties = Property.objects.filter(_id__in=[ObjectId(prop_id) for prop_id in contact_properties], deleted_at__isnull=True)

            adjusted_properties = []

            for property in cont_properties:
                # Serialize the adjusted property
                serializer = PropertyListSerializer(property, context={'request': request})
                adjusted_properties.append(serializer.data)

            if adjusted_properties:
                return Response({
                    "status": 1,
                    "msg": "Data fetched successfully",
                    "data": adjusted_properties
                }, status=status.HTTP_200_OK)
            else:
                return Response({
                    "status": 0,
                    "msg": "No data found",
                }, status=status.HTTP_204_NO_CONTENT)
        
        except Contact.DoesNotExist:
            return Response({
                "status": 0,
                "msg": "No contacted properties found for the given user ID"
            }, status=status.HTTP_404_NOT_FOUND)
        
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


#add setting
class AddSettingAPIView(APIView):
    def post(self, request):
        from rest_framework.authentication import TokenAuthentication as _Token
        try:
            _found = _Token().authenticate(request)
        except Exception:
            _found = None
        if not (_found and _found[0].is_active and _found[0].is_superuser):     # this endpoint used to accept changes from anyone
            return Response({"status": 0, "msg": "A Super Admin login is required. Use Admin > General Settings."}, status=status.HTTP_401_UNAUTHORIZED)
        try:
            # Check if setting_id is present in the request data
            setting_id = request.data.get('setting_id')
            
            if setting_id:
                # If setting_id is provided, try to update the existing setting
                try:
                    setting_instance = Settings.objects.get(_id=ObjectId(setting_id))
                except Settings.DoesNotExist:
                    return Response({
                        "status": 0,
                        "msg": "Setting not found"
                    }, status=status.HTTP_404_NOT_FOUND)

                # Update the existing setting with the provided data
                serializer = SettingSerializer(setting_instance, data=request.data, partial=True)
            else:
                # If no setting_id, create a new setting
                serializer = SettingSerializer(data=request.data)
            
            # Validate and save the data
            if serializer.is_valid():
                serializer.save()
                action = "updated" if setting_id else "added"
                return Response({
                    "status": 1,
                    "msg": f"{action} successfully",
                    "data": serializer.data
                }, status=status.HTTP_200_OK if setting_id else status.HTTP_201_CREATED)

            # If the data is invalid, return the errors
            return Response({
                "status": 0,
                "msg": "Failed to add/update data",
                "errors": serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)
        
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)



class GetSettingAPIView(APIView):
    def get(self, request):
        try:
            setting = Settings.objects.all()
            serializer = SettingSerializer(setting, many=True)
            if setting:
                return Response({"status": 1, "message": "fetched successfully", "data": serializer.data }, status=status.HTTP_200_OK)

            else:
                return Response({
                   "status": 0,
                   "msg": "No data found",
                }, status=status.HTTP_204_NO_CONTENT)
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# add counts
class AddCountsAPIView(APIView):
    def post(self, request):
        user_id = request.data.get('user_id')

        try:
            incoming_data = request.data

            if not subscriptions.is_admin_request(request, need_manage=True):
                if not subscriptions.lower_only_counts(user_id, incoming_data):
                    return Response({"status": 0, "msg": "Unknown user."}, status=status.HTTP_400_BAD_REQUEST)
                for _category in subscriptions.BENEFITS:
                    check_and_expire_plan_if_needed(user_id, _category)
                return Response({"status": 1, "msg": "Data updated successfully",
                                 "data": CountsSerializer(Counts.objects.get(user_id=user_id)).data})

            try:
                count_obj = Counts.objects.get(user_id=user_id)
                
                # Add to existing values
                for field in [
                    'free_view_count', 'free_post_count', 'paid_view_count',
                    'paid_post_count', 'feature_count', 'offer_count', 'upcoming_project_count','free_project_view_count','free_project_post_count',
                ]:
                    incoming_val = int(incoming_data.get(field, 0) or 0)
                    existing_val = getattr(count_obj, field, 0) or 0
                    setattr(count_obj, field, existing_val + incoming_val)

                count_obj.save()
                serializer = CountsSerializer(count_obj)

                check_and_expire_plan_if_needed(user_id, 'Post Properties')
                check_and_expire_plan_if_needed(user_id, 'Featured Properties')
                check_and_expire_plan_if_needed(user_id, 'Upcoming Projects')
                check_and_expire_plan_if_needed(user_id, 'Offers')
                check_and_expire_plan_if_needed(user_id, 'Contact Details')
                check_and_expire_plan_if_needed(user_id, 'Top Developers')

                return Response({
                    "status": 1,
                    "msg": "Data updated successfully",
                    "data": serializer.data
                })

            except Counts.DoesNotExist:
                # If not exists, create new
                serializer = CountsSerializer(data=incoming_data)
                if serializer.is_valid():
                    serializer.save()

                    check_and_expire_plan_if_needed(user_id, 'Post Properties')
                    check_and_expire_plan_if_needed(user_id, 'Featured Properties')
                    check_and_expire_plan_if_needed(user_id, 'Upcoming Projects')
                    check_and_expire_plan_if_needed(user_id, 'Offers')
                    check_and_expire_plan_if_needed(user_id, 'Contact Details')
                    check_and_expire_plan_if_needed(user_id, 'Top Developers')

                    return Response({
                        "status": 1,
                        "msg": "Data added successfully",
                        "data": serializer.data
                    })
                else:
                    return Response({
                        "status": 0,
                        "msg": "Validation failed",
                        "errors": serializer.errors
                    }, status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class GetCityPropertyCountAPIView(APIView):
    def get(self, request):
        try:
            # Group by city_name and get the count of properties for each city
            city_property_counts = Property.objects.filter(admin_approval__in=['Approved', 'Pending'],deleted_at__isnull=True).values('city_name').annotate(property_count=Count('_id'))

            if city_property_counts:
                return Response({
                    "status": 1,
                    "message": "Fetched successfully",
                    "data": city_property_counts
                }, status=status.HTTP_200_OK)
            else:
                return Response({
                    "status": 0,
                    "msg": "No data found",
                }, status=status.HTTP_204_NO_CONTENT)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# search properties random query wise or keywords wise with dynamic pricing changes
class SearchProperties(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        search_keywords = request.data.get('search_keywords', '').strip()
        search_query = request.data.get('search_query', '').strip()
        building_type = request.data.get('building_type')
        city_name = request.data.get('city_name')
        area = request.data.get('area')
        user_type = request.data.get('user_type')
        property_type_filter = request.data.get('property_type') # New: comma-separated
        user_id = request.data.get('user_id', '')
        page = int(request.data.get('page', 1))
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))
        sort_by = str(request.data.get('sort_by', 'latest')).strip().lower()


        if not search_keywords and not search_query and not city_name and not building_type:
            return Response({"status": 0, "message": "Search keywords or query required."}, status=status.HTTP_400_BAD_REQUEST)

        queryset = Property.objects.filter(admin_approval__in=['Approved', 'Pending'], deleted_at__isnull=True)
        search_filters = Q()

        try:

            # Combine search_keywords and extracted keywords from search_query
            combined_keywords = search_keywords
            if search_query:
                extracted_keywords = self.extract_keywords_from_query(search_query)
                combined_keywords += '|' + extracted_keywords if combined_keywords else extracted_keywords

            if combined_keywords:

                if user_id and user_id != '':
                    self.save_user_search(user_id, combined_keywords)
                    # pass

            if combined_keywords: 
                keywords_list = combined_keywords.split('|')

            # Prepare the search filters
            search_filters = Q()

            if search_keywords: 
                # Collect amenity IDs based on keywords
                amenity_property_ids = set()
                if combined_keywords:
                    for keyword in keywords_list:
                        if len(keyword) > 3 and not keyword.isdigit():
                            # Match amenities based on keyword and extract their IDs
                            matching_amenities = Amenity.objects.filter(amenity_name__icontains=keyword).values_list('_id', flat=True)
                            amenity_property_ids.update(matching_amenities)


                # Apply remaining conditions for keywords if no address/amenities restricts the result
                if combined_keywords:
                    for keyword in keywords_list:
                        if len(keyword) > 3 and not keyword.isdigit():
                            # Add other OR conditions
                            search_filters |= (
                                Q(city_name__icontains=keyword) |
                                Q(address__icontains=keyword) |
                                Q(property_type__icontains=keyword) |
                                Q(building_type__icontains=keyword) |
                                Q(property_category_type__icontains=keyword) |
                                Q(furnished_type__icontains=keyword) |
                                Q(property_name__icontains=keyword)  |
                                Q(connect_to_name__icontains=keyword) |
                                Q(area__icontains=keyword) |
                                Q(area_in__icontains=keyword) | 
                                Q(address_area__icontains=keyword)

                            )

                # Add filters for numeric keywords (bhk_type) if any
                if combined_keywords:
                    # Check if "rk" is present in keywords_list
                    if "rk" in [k.lower() for k in keywords_list]:
                        # Enforce strict "1 RK" bhk_type for "RK" keyword
                        search_filters &= Q(bhk_type__icontains="1 RK")
                    else:
                        for keyword in keywords_list:
                            if keyword.isdigit():
                                # Concatenate the keyword with " BHK" (with a space) and apply filtering
                                bhk_keyword = f"{keyword} BHK"
                                search_filters &= Q(bhk_type__icontains=bhk_keyword)

                # Apply strict filtering when both address and amenities are present
                if amenity_property_ids:
                    # If only amenities are provided, filter properties containing all matching amenities
                    for amenity_id in amenity_property_ids:
                        search_filters |= Q(amenities__icontains=amenity_id)
                        
                #  Changed here → if both city_name and search_query exist → OR logic
                # if city_name and search_query:
                #     city_names = [name.strip() for name in city_name.split(',')]
                #     city_filters = reduce(
                #         operator.or_,
                #         [Q(city_name__iexact=name) for name in city_names]
                #     )
                #     search_filters = search_filters | city_filters
                # elif city_name:
                #     city_names = [name.strip() for name in city_name.split(',')]
                #     city_filters = reduce(
                #         operator.or_,
                #         [Q(city_name__iexact=name) for name in city_names]
                #     )
                #     queryset = queryset.filter(city_filters)

                if city_name:
                    city_names = [name.strip() for name in city_name.split(',')]
                    city_q = reduce(operator.or_, [Q(city_name__iexact=name) for name in city_names])
                    search_filters &= city_q

                if area:
                    search_filters &= Q(address__icontains=area)

            else:

                # Collect property IDs from address matches
                address_property_ids = set()
                if combined_keywords:
                    # keywords_list = combined_keywords.split('|')
                    for keyword in keywords_list:
                        if len(keyword) > 3 and not keyword.isdigit():
                            # Match keywords with address and extract property IDs
                            matching_properties = queryset.filter(address__icontains=keyword).values_list('_id', flat=True)
                            address_property_ids.update(matching_properties)

                # Collect amenity IDs based on keywords
                amenity_property_ids = set()
                if combined_keywords:
                    for keyword in keywords_list:
                        if len(keyword) > 3 and not keyword.isdigit():
                            # Match amenities based on keyword and extract their IDs
                            matching_amenities = Amenity.objects.filter(amenity_name__icontains=keyword).values_list('_id', flat=True)
                            amenity_property_ids.update(matching_amenities)


                # Apply remaining conditions for keywords if no address/amenities restricts the result
                if combined_keywords:
                    for keyword in keywords_list:
                        if len(keyword) > 3 and not keyword.isdigit():
                            # Add other OR conditions
                            search_filters |= (
                                Q(city_name__icontains=keyword) |
                                Q(address__icontains=keyword) |
                                Q(property_type__icontains=keyword) |
                                Q(building_type__icontains=keyword) |
                                Q(property_category_type__icontains=keyword) |
                                Q(furnished_type__icontains=keyword) |
                                Q(property_name__icontains=keyword)  |
                                Q(connect_to_name__icontains=keyword) |
                                Q(area__icontains=keyword) |
                                Q(area_in__icontains=keyword) |
                                Q(address_area__icontains=keyword)
                            )

                # Add filters for numeric keywords (bhk_type) if any
                if combined_keywords:
                    # Check if "rk" is present in keywords_list
                    if "rk" in [k.lower() for k in keywords_list]:
                        # Enforce strict "1 RK" bhk_type for "RK" keyword
                        search_filters &= Q(bhk_type__icontains="1 RK")
                    elif "Studio" in [k.lower() for k in keywords_list]:
                        # Enforce strict "1 RK" bhk_type for "RK" keyword
                        search_filters &= Q(bhk_type__icontains="Studio")
                    else:
                        for keyword in keywords_list:
                            if keyword.isdigit():
                                # Concatenate the keyword with " BHK" (with a space) and apply filtering
                                bhk_keyword = f"{keyword} BHK"
                                search_filters &= Q(bhk_type__icontains=bhk_keyword)

                    for keyword in keywords_list:
                        keyword_lower = keyword.lower()

                        # Apply condition for "residential"
                        if keyword_lower == "residential":
                            search_filters &= Q(building_type__icontains="Residential")

                        # Apply condition for "commercial"
                        elif keyword_lower == "commercial":
                            search_filters &= Q(building_type__icontains="Commercial")

                        # Apply condition for furnished types with regex
                        elif re.search(r"furnish(ed|ing)?", keyword_lower):
                            search_filters &= Q(furnished_type__in=["Furnished", "SemiFurnished"])
                        
                        elif re.search(r"unfurnish(ed|ing)?", keyword_lower):
                            search_filters &= Q(furnished_type__icontains="UnFurnished")
                        
                        elif re.search(r"semi(furnish(ed|ing)?)?", keyword_lower):
                            search_filters &= Q(furnished_type__icontains="SemiFurnished")

                        # Apply condition for price type (Sell, Rent, PG)
                        elif re.search(r"(buy|rent)", keyword_lower):
                            search_filters &= Q(property_category_type__icontains=keyword.capitalize())

                        elif re.search(r"(boy|boys)", keyword_lower):
                            search_filters &= Q(available_for__icontains="Boys")

                        elif re.search(r"(girl|girls)", keyword_lower):
                            search_filters &= Q(available_for__icontains="Girls")

                        elif re.search(r"(buy)", keyword_lower):
                            search_filters &= Q(property_category_type__icontains="Buy")

                        elif re.search(r"rent(ed|al)?", keyword_lower):
                            search_filters &= Q(property_category_type__icontains="Rent")

                        # Apply condition for property type (Apartment, Plot, etc.)
                        elif re.search(r"apartment|flat|plot|house|office|shop|warehouse|hostel|pg", keyword_lower):
                            search_filters &= Q(property_type__icontains=keyword.capitalize())

                # Apply strict filtering when both address and amenities are present
                if address_property_ids and amenity_property_ids:
                    # Filter properties that match the address and contain all required amenities
                    search_filters &= Q(_id__in=address_property_ids)
                    for amenity_id in amenity_property_ids:
                        search_filters &= Q(amenities__icontains=amenity_id)
                elif address_property_ids:
                    # If only address matches, filter by address IDs
                    search_filters &= Q(_id__in=address_property_ids)
                elif amenity_property_ids:
                    # If only amenities are provided, filter properties containing all matching amenities
                    for amenity_id in amenity_property_ids:
                        search_filters |= Q(amenities__icontains=amenity_id)
                        
                # Handle individual fields dynamically
                # #  Changed here → OR logic for both city_name + search_query
                # if city_name and search_query:
                #     search_filters |= Q(city_name__icontains=city_name)
                # elif city_name:
                #     search_filters &= Q(city_name__icontains=city_name)

                if city_name:
                    city_names = [name.strip() for name in city_name.split(',')]
                    city_q = reduce(operator.or_, [Q(city_name__iexact=name) for name in city_names])
                    search_filters &= city_q

                if area:
                    search_filters &= Q(address__icontains=area)

                if building_type:
                    search_filters &= Q(building_type__iexact=building_type)

            # Apply user_type filter
            if user_type:
                search_filters &= Q(user_type__iexact=user_type)

            # Apply property_type filter (comma-separated)
            if property_type_filter:
                property_types = [ptype.strip() for ptype in property_type_filter.split(',')]
                property_type_q = reduce(operator.or_, [Q(property_type__iexact=ptype) for ptype in property_types])
                search_filters &= property_type_q


            # Ensure the queryset is filtered
            if search_filters:
                queryset = queryset.filter(search_filters).distinct()

            queryset = list(queryset)

            if sort_by == 'oldest':
                queryset.sort(key=lambda x: x.created_at)
            elif sort_by in ['newest', 'latest']:
                queryset.sort(key=lambda x: x.created_at, reverse=True)
            elif sort_by in ['low_to_high', 'high_to_low']:
                for prop in queryset:
                    try:
                        prop.effective_price = float(prop.rent or 0) if prop.property_category_type == "Rent" else float(prop.property_price or 0)
                    except Exception:
                        prop.effective_price = 0.0
                queryset.sort(key=lambda x: x.effective_price, reverse=(sort_by == 'high_to_low'))
            else:
                queryset.sort(key=lambda x: x.created_at, reverse=True)
            
            paginator = Paginator(queryset, page_size)
            page_obj = paginator.get_page(page)

            adjusted_properties = []

            for property in page_obj:
                # Serialize the adjusted property
                serializer = PropertyListSerializer(property, context={'request': request, 'user_id': user_id})
                data = serializer.data

                adjusted_properties.append(data)

            
            paginator_instance = self.pagination_class()

            # Return response with adjusted properties
            if adjusted_properties:
                return paginator_instance.get_paginated_response(adjusted_properties, page_obj)
            else:
                return Response({"status": 0, "message": "No properties found"}, status=status.HTTP_204_NO_CONTENT)

        except DatabaseError as e:
            print("DATABASE ERROR:", str(e))
            return Response(
                {
                    "status": 0,
                    "message": "Database error encountered.",
                    "error": str(e)
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        except Exception as e:
            import traceback
            print("SEARCH API ERROR:", str(e))
            traceback.print_exc()
            return Response(
                {
                    "status": 0,
                    "message": "Search API error.",
                    "error": str(e) 
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def save_user_search(self, user_id, keywords):
        try:
            user_search = UserSearch.objects.filter(user_id=user_id).first()

            if user_search:
                existing_keywords = set(user_search.search_keywords.split(',')) if user_search.search_keywords else set()
                new_keywords = set(keywords.split('|'))
                combined_keywords = existing_keywords.union(new_keywords)
                user_search.search_keywords = ','.join(filter(None, combined_keywords))
                user_search.save()
            else:
                UserSearch.objects.create(
                    user_id=user_id,
                    search_keywords=','.join(filter(None, keywords.split('|'))),
                )
        except Exception as e:
            print(f"Error saving user search: {e}")
   
    def extract_keywords_from_query(self, query):
        if not query:
            return ""

        query = query.lower().strip()

        # Preserve decimal BHK values
        # Example:
        # 1 BHK
        # 2 BHK
        # 2.5 BHK
        bhk_matches = re.findall(
            r'\b\d+(?:\.\d+)?\s*bhk\b',
            query,
            re.IGNORECASE
        )

        keywords = []

        # Add complete BHK expressions
        for bhk in bhk_matches:
            bhk = re.sub(
                r'\s+',
                ' ',
                bhk.strip()
            )

            keywords.append(bhk)

        # Remove BHK from original query
        cleaned_query = re.sub(
            r'\b\d+(?:\.\d+)?\s*bhk\b',
            '',
            query,
            flags=re.IGNORECASE
        )

        # Extract remaining words
        words = re.findall(
            r'\b[\w.]+\b',
            cleaned_query
        )

        # We don't need NLTK stopwords
        stop_words = {
            "for",
            "the",
            "and",
            "with",
            "in",
            "on",
            "at",
            "near",
            "a",
            "an"
        }

        for word in words:
            word = word.strip().lower()

            if not word:
                continue

            if word in stop_words:
                continue

            # Keep RK and PG
            if word in ["rk", "pg"]:
                keywords.append(word)
                continue

            # Keep meaningful words
            if len(word) >= 2:
                keywords.append(word)

        # Remove duplicate keywords
        return "|".join(
            dict.fromkeys(keywords)
        )


# Search and filter combination - 

class PropertySearchAndFilter(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        data = request.data
        user_id = data.get('user_id')
        customer_id = data.get('customer_id')
        search_keywords = data.get('search_keywords', '').strip()
        search_query = data.get('search_query', '').strip()
        city_name = data.get('city_name')
        area = data.get('area')
        mark_as_featured = data.get('mark_as_featured')
        bhk_type = data.get('bhk_type')
        min_area = data.get('min_area')
        max_area = data.get('max_area')
        min_price = data.get('min_price')
        max_price = data.get('max_price')
        amenities = data.get('amenities')
        property_type = data.get('property_type')
        furnished_type = data.get('furnished_type')
        property_listed_by = data.get('property_listed_by')
        property_category_type = data.get('property_category_type')
        building_type = data.get('building_type')
        page = int(data.get('page', 1))
        page_size = int(data.get('page_size', self.pagination_class.page_size))

        try:
            queryset = Property.objects.filter(admin_approval__in=['Approved', 'Pending'], deleted_at__isnull=True).order_by('-_id')
            search_filters = Q()

            # Merge search keywords from query
            combined_keywords = search_keywords
            if search_query:
                extracted = self.extract_keywords_from_query(search_query)
                combined_keywords += '|' + extracted if combined_keywords else extracted

            if combined_keywords:
                keywords_list = combined_keywords.split('|')
                if user_id:
                    self.save_user_search(user_id, combined_keywords)

                amenity_property_ids = set()
                address_property_ids = set()

                for keyword in keywords_list:
                    k = keyword.lower()
                    if len(k) > 3 and not k.isdigit():
                        search_filters |= (
                            Q(city_name__icontains=k) |
                            Q(address__icontains=k) |
                            Q(property_type__icontains=k) |
                            Q(building_type__icontains=k) |
                            Q(property_category_type__icontains=k) |
                            Q(furnished_type__icontains=k)
                        )
                        amenity_property_ids.update(
                            Amenity.objects.filter(amenity_name__icontains=k).values_list('_id', flat=True)
                        )
                        address_property_ids.update(
                            queryset.filter(address__icontains=k).values_list('_id', flat=True)
                        )

                    if k == "rk":
                        search_filters &= Q(bhk_type__icontains="1 RK")
                    elif k == "studio":
                        search_filters &= Q(bhk_type__icontains="Studio")
                    elif k.isdigit():
                        search_filters &= Q(bhk_type__icontains=f"{k} BHK")
                    elif "residential" in k:
                        search_filters &= Q(building_type__icontains="Residential")
                    elif "commercial" in k:
                        search_filters &= Q(building_type__icontains="Commercial")
                    elif re.search(r"furnish(ed|ing)?", k):
                        search_filters &= Q(furnished_type__in=["Furnished", "SemiFurnished"])
                    elif "unfurnish" in k:
                        search_filters &= Q(furnished_type__icontains="UnFurnished")
                    elif "semi" in k:
                        search_filters &= Q(furnished_type__icontains="SemiFurnished")
                    elif "rent" in k:
                        search_filters &= Q(property_category_type__icontains="Rent")
                    elif "buy" in k:
                        search_filters &= Q(property_category_type__icontains="Buy")
                    elif "pg" in k:
                        search_filters &= Q(property_category_type__icontains="PG")

                if amenity_property_ids:
                    for aid in amenity_property_ids:
                        search_filters |= Q(amenities__icontains=aid)
                if address_property_ids:
                    search_filters &= Q(_id__in=address_property_ids)

            # Apply filters
            if city_name:
                city_list = [c.strip() for c in city_name.split(',')]
                city_filter = reduce(operator.or_, [Q(city_name__iexact=c) for c in city_list])
                queryset = queryset.filter(city_filter)

            if mark_as_featured:
                queryset = queryset.filter(mark_as_featured__icontains=mark_as_featured)

            if area:
                search_filters &= Q(address__icontains=area)

            if property_category_type:
                queryset = queryset.filter(property_category_type__in=property_category_type.split(','))

            if building_type:
                queryset = queryset.filter(building_type__in=building_type.split(','))

            if bhk_type:
                queryset = queryset.filter(bhk_type__in=bhk_type.split(','))

            if min_area and max_area:
                queryset = queryset.filter(area__gte=min_area, area__lte=max_area)

            if furnished_type:
                queryset = queryset.filter(furnished_type__in=furnished_type.split(','))

            if property_listed_by:
                queryset = queryset.filter(user_type__in=property_listed_by.split(','))

            if min_price and max_price:
                queryset = queryset.filter(property_price__gte=min_price, property_price__lte=max_price)

            if amenities:
                queryset = queryset.filter(amenities__id__in=amenities.split(','))

            if property_type:
                queryset = queryset.filter(property_type__in=property_type.split(','))

            if search_filters:
                queryset = queryset.filter(search_filters).distinct()

            if not queryset.exists():
                return Response({"status": 0, "message": "No properties found"}, status=status.HTTP_204_NO_CONTENT)

            paginator = Paginator(queryset, page_size)
            page_obj = paginator.get_page(page)

            serialized_data = [
                PropertyListSerializer(obj, context={'request': request, 'user_id': customer_id or user_id}).data
                for obj in page_obj
            ]

            return self.pagination_class().get_paginated_response(serialized_data, page_obj)

        except DatabaseError:
            return Response({"status": 0, "message": "Database error encountered."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except Exception as e:
            return Response({"status": 0, "message": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)



    # Extract meaningful keywords from a natural language search query
    # def extract_keywords_from_query(self, query):
    #     stop_words = set(stopwords.words('english'))
    #     words = re.findall(r'\w+', query.lower())  # Extract words and numbers
        
    #     # Filter: Keep only numbers or words with length greater than 3 and not in stopwords
    #     keywords = [word for word in words if (word.isdigit() or len(word) > 3  or word.lower() == 'rk' or word.lower() == 'pg') and word not in stop_words]
        
    #     return '|'.join(keywords)

    def extract_keywords_from_query(self, query):

        if not query:
            return ""

        query = query.lower().strip()

        # -----------------------------------------
        # Preserve decimal BHK values
        # Example:
        # 2.5 BHK
        # 1.5 BHK
        # 3 BHK
        # -----------------------------------------

        bhk_matches = re.findall(
            r'\b\d+(?:\.\d+)?\s*bhk\b',
            query,
            re.IGNORECASE
        )

        keywords = []

        # Add complete BHK expressions first
        for bhk in bhk_matches:

            bhk = re.sub(
                r'\s+',
                ' ',
                bhk.strip()
            )

            keywords.append(bhk)

        # Remove BHK expressions from query
        cleaned_query = re.sub(
            r'\b\d+(?:\.\d+)?\s*bhk\b',
            '',
            query,
            flags=re.IGNORECASE
        )

        # -----------------------------------------
        # Extract remaining words
        # -----------------------------------------

        words = re.findall(
            r'\b[\w.]+\b',
            cleaned_query
        )

        stop_words = {
            "for",
            "the",
            "and",
            "with",
            "in",
            "on",
            "at",
            "near",
            "a",
            "an"
        }

        for word in words:

            word = word.strip().lower()

            if not word:
                continue

            if word in stop_words:
                continue

            if word in ["rk", "pg"]:
                keywords.append(word)
                continue

            if len(word) >= 2:
                keywords.append(word)

        # -----------------------------------------
        # Remove duplicates
        # -----------------------------------------

        return "|".join(
                dict.fromkeys(keywords)
        )

    #Save or update the user's search keywords
    def save_user_search(self, user_id, keywords):
        try:
            # Retrieve or create the user's search record
            user_search = UserSearch.objects.filter(user_id=user_id).first()

            if user_search:
                # Append new keywords to existing keywords
                existing_keywords = set(user_search.search_keywords.split(',')) if user_search.search_keywords else set()
                new_keywords = set(keywords.split('|'))
                combined_keywords = existing_keywords.union(new_keywords)
                user_search.search_keywords = ','.join(filter(None, combined_keywords))
                user_search.save()
            else:
                # Save new record
                UserSearch.objects.create(
                    user_id=user_id,
                    search_keywords=','.join(filter(None, keywords.split('|'))),
                )

        except Exception as e:
            raise DatabaseError(f"Error saving user search: {e}")
        
        
    
# ------------------------------------------------------------------------------------------------
# --------------------------------- Description for property api's --------------------------------- #
# ------------------------------------------------------------------------------------------------

# Add description 
class AddDescription(generics.CreateAPIView):
    
    serializer_class = DescriptionSerializer
 
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data = request.data)
        if serializer.is_valid():
            serializer.save()

            return Response({
                'status': '1', 
                'msg': 'Description suggestion for property added successfully!', 
                'data': serializer.data
            }, status=status.HTTP_201_CREATED)

        # If not found any data
        return Response({
            'status': '0', 
            'msg': 'Error while adding description', 
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)


# Get descriptions of particular type
class GetDescriptions(APIView):
    def post(self, request, *args, **kwargs):
        try:

            category_type = request.data.get('category_type')

            if not category_type:
                return Response({
                    "status": 0,
                    "msg": "Category type is required."
                }, status=status.HTTP_400_BAD_REQUEST)

            descriptions = Descriptions.objects.filter(category_type=category_type)

            # Serialize the plan object
            serializer = DescriptionSerializer(descriptions, many = True)

            if descriptions:

                return Response({
                    "status": 1, 
                    "msg": "Descriptions fetched successfully!", 
                    "data": serializer.data 
                }, status=status.HTTP_200_OK)

            else:

                return Response({
                   "status": 0,
                   "msg": "No data found",
                }, status=status.HTTP_204_NO_CONTENT)

        except Exception as e:

            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# Delete description
class DeleteDescription(APIView):
    def delete(self, request, *args, **kwargs):
        description_id = request.data.get('description_id')
        
        if not description_id:

            return Response({
                "status": 0, 
                "msg": "Description ID is required"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # MongoDB ObjectId
        try:
            if not ObjectId.is_valid(description_id):
                raise ValueError

        except (ValueError, TypeError):

            return Response({
                "status": 0, 
                "msg": "Description ID is not valid"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            description = Descriptions.objects.get(_id = ObjectId(description_id))

        except Descriptions.DoesNotExist:

            return Response({
                "status": 0, 
                "msg": "Description not found"
            }, status=status.HTTP_404_NOT_FOUND)
        
        description.delete()

        return Response({
            "status": 1, 
            "msg": "Description deleted successfully!"
        }, status=status.HTTP_200_OK)

# ------------------------------------------------------------------------------------------------
# --------------------------------- Virtual Tour property api's --------------------------------- #
# ------------------------------------------------------------------------------------------------

def build_agora_token(channel_name):
    """Token for the in-app (Agora) virtual tour call, valid for one week. Also used when an admin schedules a tour."""
    appId = "1cdbce7343934585a6708b001e064f5b"
    appCertificate = "fe3543e1c3264479a94464338d3319d3"
    privilegeExpiredTs = int(time.time()) + 604800
    return RtcTokenBuilder.buildTokenWithAccount(appId, appCertificate, channel_name, 0, 0, privilegeExpiredTs)


# Add Virtual Tour Schedule
class AddVirtualTour(generics.CreateAPIView):
    serializer_class = VirtualTourSerializer

    def post(self, request, *args, **kwargs):
        # Extract data from request
        user_id = request.data.get('user_id')
        property_owner_id = request.data.get('property_owner_id')
        schedule_date = request.data.get('schedule_date')
        timeslot = request.data.get('timeslot')
        time_unit = request.data.get('time_unit')
        channel_name = request.data.get('channel_name')
        tour_type=request.data.get('tour_type')

        try:
            problem = tour_admin.check_customer_booking(request.data)       # Admin > Virtual Tour Settings, availability and conflicts
            if problem:
                return Response({'status': '0', 'msg': problem}, status=status.HTTP_400_BAD_REQUEST)

            token = build_agora_token(channel_name)

            # Make a mutable copy of request.data and add the token
            request_data = request.data.copy()  # This makes a mutable copy
            request_data['agora_token'] = token
            request_data['status'] = 'Pending'          # a customer cannot book a tour that is already confirmed / completed

            # Create and validate the serializer
            serializer = self.get_serializer(data=request_data)

            if serializer.is_valid():
                # Save the VirtualTour instance
                saved = serializer.save()
                tour_admin.after_customer_booking(saved._id)


                 # Send push notification to the property owner
                try:
                    property_owner = User.objects.get(_id=ObjectId(property_owner_id),deleted_at__isnull=True)
                    if property_owner.token:
                        send_push_notification(
                            str(property_owner.token),
                            "Virtual Tour Scheduled!",
                            f"A virtual tour has been scheduled for your property on {schedule_date} at {timeslot}. Don't forget to join!"
                        )
                except User.DoesNotExist:
                    pass  # Property owner not found, skip notification
                except Exception as e:
                    pass  # Log or handle notification error if needed



                return Response({
                    'status': '1', 
                    'msg': 'Virtual tour schedule for property added successfully!', 
                    'data': serializer.data
                }, status=status.HTTP_201_CREATED)

            # If the serializer is not valid, return errors
            return Response({
                'status': '0', 
                'msg': 'Error while adding schedule', 
                'errors': serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            return Response({
                'status': '0',
                'msg': f'An error occurred: {str(e)}'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# Get Virtual Tour Schedule of particular user
class GetVirtualTour(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        try:
            user_id = request.data.get('user_id')
            property_owner_id = request.data.get('property_owner_id')
            page = int(request.data.get('page', 1))
            page_size = int(request.data.get('page_size', self.pagination_class.page_size))
            status_filter = request.data.get('status')

            # Fetch tours based on filters; the complete list (every customer's contact details) is for admins only
            if not user_id and not property_owner_id:
                if not tour_admin.is_admin_request(request):
                    return Response({"status": 0, "msg": "Please log in to see your virtual tours."}, status=status.HTTP_401_UNAUTHORIZED)
                scope = {}
            elif user_id:
                scope = {'user_id': user_id}
            else:
                scope = {'property_owner_id': property_owner_id}

            # Persist 'Expired' for tours whose time has passed (rule shared with the Admin panel)
            tour_admin.expire_due(scope)
            tours = VirtualTour.objects.filter(deleted_at__isnull=True, **scope).order_by('-_id')

            if status_filter:
                tours = tours.filter(status=status_filter).order_by('-_id')

            # ---------- Pagination ----------
            paginator = Paginator(tours, page_size)
            page_obj = paginator.get_page(page)

            serializer = VirtualTourSerializer(page_obj, many=True)
            tours_data = serializer.data
            _sees_owner_number = tour_admin.is_admin_request(request)

            # Enhance tours with details
            for tour in tours_data:
                # User details
                tour["user_details"] = (
                    User.objects.filter(_id=ObjectId(tour["user_id"]), deleted_at__isnull=True)
                    .values("full_name", "email", "mobile_number", "user_type", "profile_image")
                    .first()
                    or {}
                )

                # Property owner details
                tour["property_owner_details"] = (
                    User.objects.filter(_id=ObjectId(tour["property_owner_id"]), deleted_at__isnull=True)
                    .values("full_name", "email", "mobile_number", "user_type", "profile_image")
                    .first()
                    or {}
                )
                # The owner's / builder's number is a protected contact: a visitor gets it only through
                # contact_access/reveal (subscription + contact quota), never from a booked tour. Owners and admins keep it.
                if tour["property_owner_details"].get("mobile_number") and not _sees_owner_number:
                    if customer_session.viewer_id(request) != str(tour["property_owner_id"]):
                        tour["property_owner_details"]["mobile_number"] = ""

                # Property/Project details
                if tour.get("tour_type", "").lower() == "property":
                    property_obj = Property.objects.filter(
                        _id=ObjectId(tour["property_id"]), deleted_at__isnull=True
                    ).first()
                    tour["property_details"] = PropertySerializer(property_obj).data if property_obj else {}

                elif tour.get("tour_type", "").lower() == "project":
                    project_obj = Project.objects.filter(
                        _id=ObjectId(tour["property_id"]), deleted_at__isnull=True
                    ).first()
                    tour["project_details"] = ProjectSerializer(project_obj).data if project_obj else {}

            paginator_instance = self.pagination_class()
            if tours_data:
                return paginator_instance.get_paginated_response(tours_data, page_obj)
            else:
                return Response({"status": 0, "msg": "No data found"}, status=status.HTTP_204_NO_CONTENT)

        except Exception as e:
            return Response(
                {"status": 0, "msg": f"An error occurred: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

# Update Virtual Tour Schedule
class UpdateTourStatus(APIView):
    def post(self, request, *args, **kwargs):
        tour_schedule_id = request.data.get('tour_schedule_id')
        new_status = request.data.get('status')

        if not tour_schedule_id:

            return Response({
                "status": 0, 
                "msg": "Tour schedule ID is required"
            }, status=status.HTTP_400_BAD_REQUEST)

        if not new_status:

            return Response({
                "status": 0, 
                "msg": "Status is required"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        
        # Check if the new status is valid (the other statuses are set only from the Admin panel)
        valid_statuses = ['Pending', 'Accepted', 'Rejected', 'Expired']
        if new_status not in valid_statuses:
            return Response({
                "status": 0,
                "msg": f"Invalid status. Allowed values are: {', '.join(valid_statuses)}"
            }, status=status.HTTP_400_BAD_REQUEST)

        # MongoDB ObjectId
        try:
            if not ObjectId.is_valid(tour_schedule_id):
                raise ValueError

        except (ValueError, TypeError):

            return Response({
                "status": 0, 
                "msg": "Tour schedule ID is not valid"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            tour = VirtualTour.objects.get(_id = ObjectId(tour_schedule_id))

        except VirtualTour.DoesNotExist:

            return Response({
                "status": 0, 
                "msg": "Tour schedule not found"
            }, status=status.HTTP_404_NOT_FOUND)
        
        blocked = tour_admin.customer_change_problem(tour_schedule_id, new_status=new_status)
        if blocked:
            return Response({"status": 0, "msg": blocked[0]}, status=blocked[1])

        # Update the status
        tour.status = new_status
        tour.save()
        tour_admin.after_customer_change(tour_schedule_id, 'status', f'Status set to {new_status}.')

         # Send notifications
        try:
            # Notify the property owner
            if ObjectId.is_valid(tour.property_owner_id):
                property_owner = User.objects.get(_id=ObjectId(tour.property_owner_id),deleted_at__isnull=True)
                if property_owner.token:
                    send_push_notification(
                        str(property_owner.token),
                        "Virtual Tour Status Updated",
                        f"The status of your virtual tour has been updated to {new_status}."
                    )

            # Notify the user
            if ObjectId.is_valid(tour.user_id):
                user = User.objects.get(_id=ObjectId(tour.user_id),deleted_at__isnull=True)
                if user.token:
                    send_push_notification(
                        str(user.token),
                        "Virtual Tour Status Updated",
                        f"The status of your scheduled virtual tour has been updated to {new_status}."
                    )
        except Exception as e:
            # Handle any notification errors if needed
            pass

        return Response({
            "status": 1, 
            "msg": "Status updated successfully!"
        }, status=status.HTTP_200_OK)


# Reschedule virtual tour
class RescheduleVirtualTour(APIView):
    def post(self, request, *args, **kwargs):
        tour_schedule_id = request.data.get('tour_schedule_id')
        schedule_date = request.data.get('schedule_date')
        timeslot = request.data.get('timeslot')
        time_unit = request.data.get('time_unit')

        if not tour_schedule_id:

            return Response({
                "status": 0, 
                "msg": "Tour schedule ID is required"
            }, status=status.HTTP_400_BAD_REQUEST)

        # MongoDB ObjectId
        try:
            if not ObjectId.is_valid(tour_schedule_id):
                raise ValueError

        except (ValueError, TypeError):

            return Response({
                "status": 0, 
                "msg": "Tour schedule ID is not valid"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            tour = VirtualTour.objects.get(_id = ObjectId(tour_schedule_id))

        except VirtualTour.DoesNotExist:

            return Response({
                "status": 0, 
                "msg": "Tour schedule not found"
            }, status=status.HTTP_404_NOT_FOUND)
        
        blocked = tour_admin.customer_change_problem(
            tour_schedule_id, new_when={'schedule_date': schedule_date, 'timeslot': timeslot, 'time_unit': time_unit})
        if blocked:
            return Response({"status": 0, "msg": blocked[0]}, status=blocked[1])

        # Update the status
        tour.status = 'Pending'
        if schedule_date:
            tour.schedule_date = schedule_date
        if timeslot:
            tour.timeslot = timeslot
        if time_unit:
            tour.time_unit = time_unit
        tour.save()
        tour_admin.after_customer_change(tour_schedule_id, 'reschedule', f'Moved to {tour.schedule_date} {tour.timeslot} {tour.time_unit}.', count_reschedule=True)

        # Send notifications
        try:
            # Notify the property owner
            if ObjectId.is_valid(tour.property_owner_id):
                property_owner = User.objects.get(_id=ObjectId(tour.property_owner_id),deleted_at__isnull=True)
                if property_owner.token:
                    send_push_notification(
                        str(property_owner.token),
                        "Virtual Tour Status Updated",
                        f"The virtual tour has been rescheduled."
                    )

            # Notify the user
            if ObjectId.is_valid(tour.user_id):
                user = User.objects.get(_id=ObjectId(tour.user_id),deleted_at__isnull=True)
                if user.token:
                    send_push_notification(
                        str(user.token),
                        "Virtual Tour Status Updated",
                        f"The virtual tour has been rescheduled."
                    )
        except Exception as e:
            # Handle any notification errors if needed
            pass

        return Response({
            "status": 1, 
            "msg": "Status updated successfully!"
        }, status=status.HTTP_200_OK)
    

class PostProjectView(generics.CreateAPIView):
    
    serializer_class = ProjectSerializer

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')
        _data, _denied = rbac.staff_listing_data(request.user, request.data, 'project')
        _data = ownership.customer_listing_data(request, _data, creating=True)
        _wanted = ('upcoming_project_count', 'mark_as_developer_count') if request.data.get('mark_as_featured') == 'Yes' else ('upcoming_project_count',)
        if ownership.lacks_quota(request, user_id, *_wanted):
            return Response({'status': '0', 'code': 'limit_reached',
                             'msg': 'You have reached your maximum limit for posting projects. Please purchase a plan to continue creating new projects.'},
                            status=status.HTTP_403_FORBIDDEN)
        serializer = self.get_serializer(data=_data)
        
        if serializer.is_valid():
            postproject = serializer.save()
            try:        # Admin > Project Settings > 'Require Admin Approval for New Projects' (default off = previous behaviour)
                _pm = __import__('RealEstateApp_Api.project_admin', fromlist=['x'])
                if _pm.get_settings()['require_approval'] and (postproject.posted_by_admin or 'No') != 'Yes':
                    Project.objects.filter(_id=postproject._id).update(admin_approval='Pending')
            except Exception:
                pass

            user = User.objects.get(_id=ObjectId(user_id))
            # Create an entry in the Activity model
            Activity.objects.create(
                activity_id=postproject._id,  
                type='Project',
                sentance='Project posted by',
                user_id=user._id,
                username=user.full_name,
                user_profile=user.profile_image,
            )

            # Send push notification to users in the same city
            try:
               
                project_city_name = postproject.city_name  
                users = User.objects.filter(city=project_city_name)
                for user in users:
                    if user.token: 
                        send_push_notification(
                            str(user.token),
                            "New Project Posted",
                            "A new Project has been posted! Check it out before it’s gone."
                        )
            except Exception as e:
                pass


            try:
                count_obj = Counts.objects.get(user_id=user_id)
                if count_obj:

                    count_obj.upcoming_project_count = max(count_obj.upcoming_project_count - 1, 0)
                    featured = request.data.get('mark_as_featured') == 'Yes'
                    if featured:        # Reduce feature count if marked as featured
                        count_obj.mark_as_developer_count = max(count_obj.mark_as_developer_count - 1, 0)
                    count_obj.save()

                    check_and_expire_plan_if_needed(user_id, 'Upcoming Projects')
                    if featured:
                        check_and_expire_plan_if_needed(user_id, 'Top Developers')

            except Counts.DoesNotExist:
                # No count object, skip updates
                pass

            return Response({'status': '1', 'msg': 'Project added successfully!', 'data': serializer.data}, status=status.HTTP_201_CREATED)

        return Response({'status': '0', 'msg': 'Error adding project', 'errors': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
    
class UpdateProjectView(APIView):

    def post(self, request):
        _id = request.data.get('project_id')

        try:
            project_instance = Project.objects.get(_id=ObjectId(_id),deleted_at__isnull=True)
        except Project.DoesNotExist:
            return Response({"status": 0,"error": "Project not found"}, status=status.HTTP_404_NOT_FOUND)

         
        _data, _denied = rbac.staff_listing_data(request.user, request.data, 'project', current=project_instance.admin_approval or '')
        if _denied:
            return Response({'status': 0, 'error': _denied, 'msg': _denied}, status=status.HTTP_403_FORBIDDEN)
        _data = ownership.customer_listing_data(request, _data, creating=False)
        if (_data.get('mark_as_featured') == 'Yes' and project_instance.mark_as_featured != 'Yes'
                and ownership.lacks_quota(request, project_instance.user_id, 'mark_as_developer_count')):
            return Response({'status': '0', 'code': 'feature_limit_reached', 'msg': 'You have no featured listings left. Please purchase a plan to feature this project.'},
                            status=status.HTTP_403_FORBIDDEN)
        serializer = ProjectSerializer(project_instance, data=_data, partial=True)
        was_featured = project_instance.mark_as_featured       # save() updates this same object
        # Save the updated property
        if serializer.is_valid():
            serializer.save()

            try:        # Featuring on edit uses one credit, as featuring a new project does
                if _data.get('mark_as_featured') == 'Yes' and was_featured != 'Yes' and not rbac.is_admin(request.user):
                    count_obj = Counts.objects.filter(user_id=str(project_instance.user_id)).first()
                    if count_obj:
                        count_obj.mark_as_developer_count = max(count_obj.mark_as_developer_count - 1, 0)
                        count_obj.save()
                        check_and_expire_plan_if_needed(str(project_instance.user_id), 'Top Developers')
            except Exception:
                pass

             # Push Notification Logic
            try:
                project_city_name = project_instance.city_name
                project_user_id = project_instance.user_id

                users = User.objects.filter(
                    city=project_city_name,
                    deleted_at__isnull=True
                ).exclude(_id=ObjectId(project_user_id))  # Optional: exclude updater

                for user in users:
                    if user.token:
                        send_push_notification(
                            str(user.token),
                            "Project Updated",
                            "A project in your city has just been updated. Take a look now!"
                        )
            except Exception as e:
                pass  # Optional: log the error


            return Response({"status": 1,"msg": "Project updated successfully!"}, status=status.HTTP_200_OK)
        
        return Response({"status": 0, "error": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)


class DeleteProjectView(APIView):
    def delete(self, request, *args, **kwargs):
       
        project_id = request.data.get('project_id')
        
        if not project_id:
            return Response({"status": 0, "detail": "Project ID is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        # MongoDB ObjectId चेक करणे
        try:
            if not ObjectId.is_valid(project_id):
                raise ValueError
        except (ValueError, TypeError):
            return Response({"status": 0, "detail": "Project ID is not valid"}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            project_instance = Project.objects.get(_id=ObjectId(project_id))
        except Project.DoesNotExist:
            return Response({"status": 0, "detail": "Project not found"}, status=status.HTTP_404_NOT_FOUND)
        
        kolkata_tz = pytz.timezone('Asia/Kolkata')
        project_instance.deleted_at = now().astimezone(kolkata_tz)  # Set timestamp
        project_instance.save()
        return Response({"status": 1, "detail": "Project deleted successfully"}, status=status.HTTP_200_OK)



class GetProjectDetailsView(APIView):
    def post(self, request, *args, **kwargs):
        project_id = request.data.get('project_id')
        user_id = request.data.get('user_id')

        if not project_id:
            return Response({"status": 0, "detail": "Enter project_id"}, status=status.HTTP_400_BAD_REQUEST)

        # Validate project_id format
        try:
            project_id = ObjectId(project_id)  # Convert to ObjectId
        except (ValueError, TypeError):
            return Response({"status": 0, "detail": "Invalid project_id format"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            project_instance = Project.objects.get(_id=ObjectId(project_id), deleted_at__isnull=True)
        except Project.DoesNotExist:
            return Response({"status": 0, "error": "project not found"}, status=status.HTTP_404_NOT_FOUND)

        # Only approved + published projects are public. Rejected / pending / unpublished ones stay visible to their owner only.
        if (project_instance.admin_approval or '') != 'Approved' and str(project_instance.user_id) != str(user_id or ''):
            return Response({"status": 0, "error": "project not found"}, status=status.HTTP_404_NOT_FOUND)

        # Serialize property details
        serializer = ProjectSerializer(project_instance, context={'request': request, 'user_id': user_id})

        # Fetch amenities
        amenity_ids = project_instance.amenities.split(",") if project_instance.amenities else []
        amenities = Amenity.objects.filter(_id__in=[ObjectId(amenities_id) for amenities_id in amenity_ids])
        amenities_data = [
            {
                "name": amenity.amenity_name,
                "_id": str(amenity._id),
                "icon": str(amenity.amenity_icon),
            }
            for amenity in amenities
        ]

        # Fetch project images
        project_images = ProjectImage.objects.filter(project_id=ObjectId(project_id))
        project_images_data = ProjectImageSerializer(project_images, many=True, context={'request': request}).data

         # Fetch project properties
        project_properties = ProjectProperty.objects.filter(project_id=ObjectId(project_id))
        project_properties_data = ProjectPropertySerializer(project_properties, many=True, context={'request': request}).data

        tour_schedule = VirtualTour.objects.filter(user_id=user_id, property_id=project_id, deleted_at__isnull=True).order_by("-_id")
        tour_schedule_data = VirtualTourSerializer(tour_schedule, many=True, context={'request': request}).data

        user_details = User.objects.filter(_id=ObjectId(project_instance.user_id), deleted_at__isnull=True)
        user_details_data = UserSerializer(user_details, many=True, context={'request': request}).data

        response_data = {
            "project_details": serializer.data,
            "amenities": amenities_data,
            "project_images": project_images_data,
            "project_properties": project_properties_data,
            "tour_schedule": tour_schedule_data,
            "user_details": user_details_data,
        }

        return Response({"status": 1, "data": response_data}, status=status.HTTP_200_OK)


class GetProjectListView(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id') 
        page = int(request.data.get('page', 1)) 
        page_size = request.data.get('page_size', self.pagination_class.page_size)
        sort_by = request.data.get('sort_by', None)

        # Base queryset
        # Projects = Project.objects.filter(admin_approval='Approved', deleted_at__isnull=True, user_id=user_id)

        # Filter by user_id only if it is not empty or None
        
        if user_id:
            base_filter = {'deleted_at__isnull': True, 'user_id': user_id}
        else:
            base_filter = {'deleted_at__isnull': True, 'admin_approval': 'Approved'}

        

        # Separate featured and non-featured
        __import__('RealEstateApp_Api.project_admin', fromlist=['x']).expire_featured()
        featured_projects = Project.objects.filter(**base_filter, mark_as_featured='Yes')
        non_featured_projects = Project.objects.filter(**base_filter).exclude(mark_as_featured='Yes')

        # Combine: featured first, then non-featured
        all_projects = list(featured_projects) + list(non_featured_projects)

        def extract_price(project):
            try:
                price_str = str(project.average_project_price).strip()
                if not price_str:
                    return 0

                # If it's a range (e.g., "500000 - 7500000"), take the first part
                if '-' in price_str:
                    first_val = price_str.split('-')[0].strip()
                else:
                    first_val = price_str.strip()

                return int(first_val.replace(",", "").strip())
            except Exception:
                return 0

        if sort_by == 'low_to_high':
            all_projects.sort(key=lambda x: extract_price(x))
        elif sort_by == 'high_to_low':
            all_projects.sort(key=lambda x: extract_price(x), reverse=True)
        elif sort_by == 'newest':
            all_projects.sort(key=lambda x: x.created_at, reverse=True)
        else:  # default
            all_projects.sort(key=lambda x: x.created_at, reverse=True)

        # Apply pagination
        paginator = Paginator(all_projects, page_size)
        page_obj = paginator.get_page(page)

        serialized_projects = []
        for project in page_obj:
            serialized_data = ProjectListSerializer(project, context={'request': request, 'user_id': user_id}).data

            # Add leads count from ProjectEnquiry
            leads_count = ProjectEnquiry.objects.filter(project_id=project._id).count()
            serialized_data['leads_count'] = leads_count 

             # Add view count from Project view
            view_count = ViewProject.objects.filter(project_id=project._id).count()
            serialized_data['view_count'] = view_count

            # Add project properties
            project_properties = ProjectProperty.objects.filter(project_id=ObjectId(project._id))
            project_properties_data = ProjectPropertySerializer(
                project_properties, many=True, context={'request': request}
            ).data
            serialized_data['project_properties'] = project_properties_data
            

            serialized_projects.append(serialized_data)

        if serialized_projects:
            return self.pagination_class().get_paginated_response(serialized_projects, page_obj)
        else:
            return Response({
                "status": 0,
                "msg": "No data found"
            }, status=status.HTTP_204_NO_CONTENT)
        
class GetProjectListView(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        user_id = request.data.get("user_id")
        page = int(request.data.get("page", 1))
        page_size = request.data.get(
            "page_size", self.pagination_class.page_size
        )
        sort_by = request.data.get("sort_by", None)

        if user_id:
            base_filter = {
                "deleted_at__isnull": True,
                "user_id": user_id,
            }
        else:
            base_filter = {
                "deleted_at__isnull": True,
                "admin_approval": "Approved",
            }

        __import__('RealEstateApp_Api.project_admin', fromlist=['x']).expire_featured()

        featured_projects = Project.objects.filter(
            **base_filter, mark_as_featured="Yes"
        )
        non_featured_projects = Project.objects.filter(
            **base_filter
        ).exclude(mark_as_featured="Yes")

        all_projects = list(featured_projects) + list(non_featured_projects)

        def extract_price(project):
            try:
                price_str = str(project.average_project_price).strip()

                if not price_str:
                    return 0

                if "-" in price_str:
                    first_val = price_str.split("-")[0].strip()
                else:
                    first_val = price_str.strip()

                return int(first_val.replace(",", ""))
            except Exception:
                return 0

        if sort_by == "low_to_high":
            all_projects.sort(key=lambda x: extract_price(x))
        elif sort_by == "high_to_low":
            all_projects.sort(
                key=lambda x: extract_price(x), reverse=True
            )
        else:
            all_projects.sort(
                key=lambda x: x.created_at, reverse=True
            )

        paginator = Paginator(all_projects, page_size)
        page_obj = paginator.get_page(page)

        serialized_projects = []

        # for project in page_obj:
        #     serialized_data = ProjectListSerializer(
        #         project,
        #         context={
        #             "request": request,
        #             "user_id": user_id,
        #         },
        #     ).data

        #     serialized_data["leads_count"] = ProjectEnquiry.objects.filter(
        #         project_id=project._id
        #     ).count()

        #     serialized_data["view_count"] = ViewProject.objects.filter(
        #         project_id=project._id
        #     ).count()

        #     project_properties = ProjectProperty.objects.filter(
        #         project_id=ObjectId(project._id)
        #     )

        #     serialized_data["project_properties"] = ProjectPropertySerializer(
        #         project_properties,
        #         many=True,
        #         context={"request": request},
        #     ).data
        for project in page_obj:

            serialized_data = ProjectListSerializer(
                project,
                context={
                    "request": request,
                    "user_id": user_id,
                },
            ).data

            # --------------------------------------------------
            # Existing project price
            # --------------------------------------------------
            serialized_data["average_project_price"] = (
                str(project.average_project_price)
                if project.average_project_price
                else ""
            )

            # --------------------------------------------------
            # Leads count
            # --------------------------------------------------
            serialized_data["leads_count"] = ProjectEnquiry.objects.filter(
                project_id=project._id
            ).count()

            # --------------------------------------------------
            # View count
            # --------------------------------------------------
            serialized_data["view_count"] = ViewProject.objects.filter(
                project_id=project._id
            ).count()

            # --------------------------------------------------
            # Project Properties / BHK / Price
            # --------------------------------------------------
            project_properties = ProjectProperty.objects.filter(
                project_id=ObjectId(project._id)
            )

            serialized_data["project_properties"] = ProjectPropertySerializer(
                project_properties,
                many=True,
                context={"request": request},
            ).data

            # --------------------------------------------------
            # Display configuration
            # --------------------------------------------------
            if project.building_type == "Commercial":

                serialized_data["display_configuration"] = ", ".join(
                    dict.fromkeys(
                        p.project_type
                        for p in project_properties
                        if p.project_type
                    )
                )

            else:

                serialized_data["display_configuration"] = (
                    project.congfigurations
                )
            serialized_projects.append(serialized_data)

        if serialized_projects:
            return self.pagination_class().get_paginated_response(
                serialized_projects,
                page_obj,
            )

        return Response(
            {
                "status": 0,
                "msg": "No data found",
            },
            status=status.HTTP_204_NO_CONTENT,
        )

class GetProjectListAdminView(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
      
        page = int(request.data.get('page', 1)) 
        page_size = request.data.get('page_size', self.pagination_class.page_size)
        sort_by = request.data.get('sort_by', None)

        # Base queryset
        # Projects = Project.objects.filter(admin_approval='Approved', deleted_at__isnull=True, user_id=user_id)

        # Filter by user_id only if it is not empty or None
        
        
        base_filter = {'posted_by_admin':'Yes','deleted_at__isnull': True, 'admin_approval': 'Approved'}

        

        # Separate featured and non-featured
        __import__('RealEstateApp_Api.project_admin', fromlist=['x']).expire_featured()
        featured_projects = Project.objects.filter(**base_filter, mark_as_featured='Yes')
        non_featured_projects = Project.objects.filter(**base_filter).exclude(mark_as_featured='Yes')

        # Combine: featured first, then non-featured
        all_projects = list(featured_projects) + list(non_featured_projects)

        def extract_price(project):
            try:
                price_str = str(project.average_project_price).strip()
                if not price_str:
                    return 0

                # If it's a range (e.g., "500000 - 7500000"), take the first part
                if '-' in price_str:
                    first_val = price_str.split('-')[0].strip()
                else:
                    first_val = price_str.strip()

                return int(first_val.replace(",", "").strip())
            except Exception:
                return 0

        if sort_by == 'low_to_high':
            all_projects.sort(key=lambda x: extract_price(x))
        elif sort_by == 'high_to_low':
            all_projects.sort(key=lambda x: extract_price(x), reverse=True)
        elif sort_by == 'newest':
            all_projects.sort(key=lambda x: x.created_at, reverse=True)
        else:  # default
            all_projects.sort(key=lambda x: x.created_at, reverse=True)

        # Apply pagination
        paginator = Paginator(all_projects, page_size)
        page_obj = paginator.get_page(page)

        serialized_projects = []
        for project in page_obj:
            serialized_data = ProjectListSerializer(project, context={'request': request}).data

            # Add leads count from ProjectEnquiry
            leads_count = ProjectEnquiry.objects.filter(project_id=project._id).count()
            serialized_data['leads_count'] = leads_count 

             # Add view count from Project view
            view_count = ViewProject.objects.filter(project_id=project._id).count()
            serialized_data['view_count'] = view_count

            # Add project properties
            project_properties = ProjectProperty.objects.filter(project_id=ObjectId(project._id))
            project_properties_data = ProjectPropertySerializer(
                project_properties, many=True, context={'request': request}
            ).data
            serialized_data['project_properties'] = project_properties_data

            serialized_projects.append(serialized_data)

        if serialized_projects:
            return self.pagination_class().get_paginated_response(serialized_projects, page_obj)
        else:
            return Response({
                "status": 0,
                "msg": "No data found"
            }, status=status.HTTP_204_NO_CONTENT)



class AllProjectListView(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id') 
        page = int(request.data.get('page', 1)) 
        page_size = request.data.get('page_size', self.pagination_class.page_size)
        sort_by = request.data.get('sort_by', None)

        # Base queryset
        # Projects = Project.objects.filter(admin_approval='Approved', deleted_at__isnull=True, user_id=user_id)

        # Filter by user_id only if it is not empty or None
        
       
        base_filter = {'deleted_at__isnull': True, 'admin_approval': 'Approved'}

        

        # Separate featured and non-featured
        __import__('RealEstateApp_Api.project_admin', fromlist=['x']).expire_featured()
        featured_projects = Project.objects.filter(**base_filter, mark_as_featured='Yes')
        non_featured_projects = Project.objects.filter(**base_filter).exclude(mark_as_featured='Yes')

        # Combine: featured first, then non-featured
        all_projects = list(featured_projects) + list(non_featured_projects)

        # optional homepage / results-page search fields (none sent = the full public list, as before)
        from .search_options import SearchInputError, filter_projects
        try:
            all_projects = filter_projects(all_projects, request.data)
        except SearchInputError as e:
            return Response({"status": 0, "msg": str(e)}, status=status.HTTP_400_BAD_REQUEST)

        def extract_price(project):
            try:
                price_str = str(project.average_project_price).strip()
                if not price_str:
                    return 0

                # If it's a range (e.g., "500000 - 7500000"), take the first part
                if '-' in price_str:
                    first_val = price_str.split('-')[0].strip()
                else:
                    first_val = price_str.strip()

                return int(first_val.replace(",", "").strip())
            except Exception:
                return 0

        if sort_by == 'low_to_high':
            all_projects.sort(key=lambda x: extract_price(x))
        elif sort_by == 'high_to_low':
            all_projects.sort(key=lambda x: extract_price(x), reverse=True)
        elif sort_by == 'newest':
            all_projects.sort(key=lambda x: x.created_at, reverse=True)
        else:  # default
            all_projects.sort(key=lambda x: x.created_at, reverse=True)

        # Apply pagination
        paginator = Paginator(all_projects, page_size)
        page_obj = paginator.get_page(page)

        serialized_projects = []
        for project in page_obj:
            serialized_data = ProjectListSerializer(project, context={'request': request, 'user_id': user_id}).data

            # Add leads count from ProjectEnquiry
            leads_count = ProjectEnquiry.objects.filter(project_id=project._id).count()
            serialized_data['leads_count'] = leads_count 

             # Add view count from Project view
            view_count = ViewProject.objects.filter(project_id=project._id).count()
            serialized_data['view_count'] = view_count

            # Add project properties
            project_properties = ProjectProperty.objects.filter(project_id=ObjectId(project._id))
            project_properties_data = ProjectPropertySerializer(
                project_properties, many=True, context={'request': request}
            ).data
            serialized_data['project_properties'] = project_properties_data

            serialized_projects.append(serialized_data)

        if serialized_projects:
            return self.pagination_class().get_paginated_response(serialized_projects, page_obj)
        else:
            return Response({
                "status": 0,
                "msg": "No data found"
            }, status=status.HTTP_204_NO_CONTENT)




class AddProjectImagesView(APIView):
    def post(self, request):
       
        project_id = request.data.get('project_id')
        images = request.FILES.getlist('project_image')  

        if not project_id or not images:
            return Response({"error": "Project ID and images are required."}, status=status.HTTP_400_BAD_REQUEST)

        if len(images) > 5:
            return Response({"error": "You can upload a maximum of 5 images."}, status=status.HTTP_400_BAD_REQUEST)

        
        try:
            project_instance = Project.objects.get(_id=ObjectId(project_id))
        except Project.DoesNotExist:
            return Response({"error": "Project not found"}, status=status.HTTP_404_NOT_FOUND)

       
        for image in images:
            data = {
                'project_id': project_id,
                'image': image
            }
            serializer = ProjectImageSerializer(data=data)
            if serializer.is_valid():
                serializer.save()
            else:
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        return Response({"msg": "Images added successfully!"}, status=status.HTTP_201_CREATED)


class GetProjectImages(APIView):
    def post(self, request):
        project_id = request.data.get(' ')
        try:
            pimages = ProjectImage.objects.filter(project_id=ObjectId(project_id)).order_by('-_id')
            serializer = ProjectImageSerializer(pimages, many=True)
            if pimages:
                return Response({"status": 1, "message": "fetched successfully", "data": serializer.data }, status=status.HTTP_200_OK)

            else:
                return Response({
                   "status": 0,
                   "msg": "No data found",
                }, status=status.HTTP_204_NO_CONTENT)
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        

     

class RemoveProjectImageView(APIView):

    def delete(self, request):
        project_image_id = request.data.get('project_image_id')

        if not project_image_id:
            return Response({"status": 0, "error": "Project Image ID is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            pimage_instance = ProjectImage.objects.get(_id=ObjectId(project_image_id))
        except ProjectImage.DoesNotExist:
            return Response({"status": 0, "error": "Project Image not found."}, status=status.HTTP_404_NOT_FOUND)

        pimage_instance.delete()
        return Response({"status": 1, "msg": "Project Image removed successfully!"}, status=status.HTTP_200_OK)
    

class GetProjectProperty(APIView):
    def post(self, request):
        project_id = request.data.get('project_id')
        try:
            project_properties = ProjectProperty.objects.filter(project_id=ObjectId(project_id)).order_by('-_id')
            serializer = ProjectPropertySerializer(project_properties, many=True)
            if project_properties:
                return Response({"status": 1, "message": "fetched successfully", "data": serializer.data }, status=status.HTTP_200_OK)

            else:
                return Response({
                   "status": 0,
                   "msg": "No data found",
                }, status=status.HTTP_204_NO_CONTENT)
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    


    
class AddProjectPropertiesView(APIView):
    def post(self, request):
        project_id = request.data.get("project_id")

        if not project_id:
            return Response(
                {"error": "Project ID is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            Project.objects.get(_id=ObjectId(project_id))
        except Project.DoesNotExist:
            return Response(
                {"error": "Project not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        mutable_data = request.data.copy()
        mutable_data["project_id"] = project_id

        serializer = ProjectPropertySerializer(data=mutable_data)

        if serializer.is_valid():
            project_property = serializer.save()

            return Response(
                {
                    "status": "1",
                    "msg": "Property added successfully!",
                    "property_id": str(project_property._id),
                },
                status=status.HTTP_201_CREATED,
            )

        return Response(
            {
                "status": "0",
                "errors": serializer.errors,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    
class DeleteProjectPropertyView(APIView):
    def delete(self, request):
        project_property_id = request.data.get("project_property_id")  # Get ID from request body

        if not project_property_id:
            return Response(
                {"status": "0", "msg": "Project Property ID is required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            project_property = ProjectProperty.objects.get(_id=ObjectId(project_property_id))
            project_property.delete()
            return Response(
                {"status": "1", "msg": "Project Property deleted successfully!"},
                status=status.HTTP_200_OK
            )
        except ProjectProperty.DoesNotExist:
            return Response(
                {"status": "0", "msg": "Project Property not found."},
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            return Response(
                {"status": "0", "msg": f"An error occurred: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )



# For the my Properties Search -
class MyPropertiesSearch(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')
        show_featured = request.data.get('show_featured', False)
        search_keyword = request.data.get('search_keyword', '').strip()
        
        # Ensure search_keyword is not None
        # Get pagination parameters
        page = int(request.data.get('page', 1))
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))


        try:
            if not search_keyword:
                return Response({"status": 0, "msg": "search_keyword is required"}, status=status.HTTP_400_BAD_REQUEST)

            # Fetch properties for the given user_id, ordered by latest property_added_date
            filters = Q(deleted_at__isnull=True)

            # Add optional user_id filter
            if user_id:
                filters &= Q(user_id=user_id)

            # Add search filters
            search_filters = (
                Q(property_name__icontains=search_keyword) |
                Q(city_name__icontains=search_keyword) |
                Q(address__icontains=search_keyword) |
                Q(property_type__icontains=search_keyword) |
                Q(building_type__icontains=search_keyword) |
                Q(property_category_type__icontains=search_keyword) |
                Q(furnished_type__icontains=search_keyword)
            )
            filters &= search_filters

            # Add featured filter
            if show_featured in ['true', True, 'True', 1, '1']:
                filters &= Q(mark_as_featured='Yes')

            # Final queryset
            property_objs = Property.objects.filter(filters).order_by('-_id')

            paginator = Paginator(property_objs, page_size)
            page_obj = paginator.get_page(page)

            serializer = PropertyListSerializer(page_obj, many=True, context={'user_id': user_id})

            paginator_instance=self.pagination_class()

            if page_obj:
               return paginator_instance.get_paginated_response(serializer.data,page_obj)
            
            else:
                return Response({"status": 0, "msg": "No properties found"}, status=status.HTTP_204_NO_CONTENT)

        except Exception as e:
            # Log the actual error

            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
# For search my Properties by filtering a multiple fields - 
class MyPropertiesFilter(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')
        property_category_type = request.data.get('property_category_type')
        city_name = request.data.get('city_name')
        address = request.data.get('address')
        property_type = request.data.get('property_type')
        min_price = request.data.get('min_price', None)
        max_price = request.data.get('max_price', None)
        sort_by = request.data.get('sort_by', None)
        

        try:
            print(f"Received data: {request.data}")
            filters = Q(deleted_at__isnull=True)

            if user_id:
                filters &= Q(user_id=user_id)
            if property_category_type:
                filters &= Q(property_category_type__icontains=property_category_type)
            if city_name:
                filters &= Q(city_name__icontains=city_name)
            if address:
                filters &= Q(address__icontains=address)
            if property_type:
                filters &= Q(property_type__icontains=property_type)

            if min_price is not None:
                try:
                    min_price = int(min_price)
                except ValueError:
                    return Response({"status": 0, "msg": "Invalid min_price"}, status=status.HTTP_400_BAD_REQUEST)

            if max_price is not None:
                try:
                    max_price = int(max_price)
                except ValueError:
                    return Response({"status": 0, "msg": "Invalid max_price"}, status=status.HTTP_400_BAD_REQUEST)

            if min_price is not None and max_price is not None:
                filters &= Q(property_price__gte=min_price, property_price__lte=max_price)
            elif min_price is not None:
                filters &= Q(property_price__gte=min_price)
            elif max_price is not None:
                filters &= Q(property_price__lte=max_price)

            sort_by = request.data.get('sort_by', None)

            # Determine sorting
            if sort_by == 'low_to_high':
                order_by_field = 'property_price'
            elif sort_by == 'high_to_low':
                order_by_field = '-property_price'
            elif sort_by == 'newest':
                order_by_field = '-_id'
            else:
                order_by_field = '_id'  # default fallback


            property_objs = Property.objects.filter(filters).order_by(order_by_field)

            if not property_objs.exists():
                return Response({"status": 0, "msg": "No properties found"}, status=status.HTTP_204_NO_CONTENT)

            # Use DRF pagination
            paginator_instance = self.pagination_class()
            paginated_queryset = paginator_instance.paginate_queryset(property_objs, request)

            # Safe serialization
            adjusted_properties = []
            for property_instance in paginated_queryset:
                serializer = PropertyListSerializer(property_instance, context={'request': request, 'user_id': user_id})
                adjusted_properties.append(serializer.data)

            return paginator_instance.get_paginated_response(adjusted_properties, paginator_instance.page)

        except Exception as e:
            import traceback
            print("Error in MyPropertiesFilter API:", str(e))
            traceback.print_exc()
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)



class MyPropertiesSearchFilter(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')
        search_keyword = request.data.get('search_keyword', '').strip()
        show_featured = request.data.get('show_featured', False)

        # Filters
        property_category_type = request.data.get('property_category_type')
        city_name = request.data.get('city_name')
        address = request.data.get('address')
        property_type = request.data.get('property_type')
        min_price = request.data.get('min_price')
        max_price = request.data.get('max_price')
        sort_by = str(request.data.get('sort_by', 'latest')).strip().lower()
        furnish_type = request.data.get('furnish_type')  # Pipe-separated
        bhk_type = request.data.get('bhk_type')          # Pipe-separated

        page = int(request.data.get('page', 1))
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))

        try:
            queryset = Property.objects.filter(deleted_at__isnull=True)

            if user_id:
                queryset = queryset.filter(user_id=user_id)

            if search_keyword:
                queryset = queryset.filter(
                    Q(property_name__icontains=search_keyword) |
                    Q(city_name__icontains=search_keyword) |
                    Q(address__icontains=search_keyword) |
                    Q(property_type__icontains=search_keyword) |
                    Q(building_type__icontains=search_keyword) |
                    Q(property_category_type__icontains=search_keyword) |
                    Q(furnished_type__icontains=search_keyword)
                )

            if show_featured in ['true', True, 'True', 1, '1']:
                queryset = queryset.filter(mark_as_featured='Yes')

            # Additional Filters
            if property_category_type:
                queryset = queryset.filter(property_category_type__icontains=property_category_type)
            if city_name:
                city_list = [c.strip() for c in city_name.split(',') if c.strip()]
                if city_list:
                    queryset = queryset.filter(city_name__in=city_list)
            if address:
                queryset = queryset.filter(address__icontains=address)
            if property_type:
                type_list = [t.strip() for t in property_type.split('|') if t.strip()]
                if type_list:
                    queryset = queryset.filter(property_type__in=type_list)
            if furnish_type:
                furnish_list = [x.strip() for x in furnish_type.split('|') if x.strip()]
                if furnish_list:
                    queryset = queryset.filter(furnished_type__in=furnish_list)
            if bhk_type:
                bhk_list = [x.strip() for x in bhk_type.split('|') if x.strip()]
                if bhk_list:
                    queryset = queryset.filter(bhk_type__in=bhk_list)

            # ---------- PRICE FILTER IN PYTHON ----------
            if min_price or max_price:
                filtered_ids = []
                for prop in queryset:
                    try:
                        price_val = float(prop.rent or 0) if prop.property_category_type == "Rent" else float(prop.property_price or 0)
                        if ((not min_price or price_val >= float(min_price)) and
                            (not max_price or price_val <= float(max_price))):
                            filtered_ids.append(prop._id)
                    except Exception:
                        continue
                queryset = queryset.filter(_id__in=filtered_ids)

            if not queryset.exists():
                return Response({"status": 0, "msg": "No properties found"}, status=status.HTTP_204_NO_CONTENT)

            properties = list(queryset)

            # ---------- SORTING IN PYTHON ----------
            if sort_by == 'oldest':
                properties.sort(key=lambda x: x.created_at)
            elif sort_by in ['newest', 'latest']:
                properties.sort(key=lambda x: x.created_at, reverse=True)
            elif sort_by in ['low_to_high', 'high_to_low']:
                for prop in properties:
                    try:
                        prop.effective_price = float(prop.rent or 0) if prop.property_category_type == "Rent" else float(prop.property_price or 0)
                    except Exception:
                        prop.effective_price = 0.0
                properties.sort(key=lambda x: x.effective_price, reverse=(sort_by == 'high_to_low'))
            else:
                properties.sort(key=lambda x: x.created_at, reverse=True)

            # ---------- PAGINATION ----------
            paginator = Paginator(properties, page_size)
            page_obj = paginator.get_page(page)

            enriched_properties = []
            for prop in page_obj:
                serialized_data = PropertyListSerializer(prop, context={'user_id': user_id}).data
                serialized_data['view_count'] = ViewProperty.objects.filter(property_id=prop._id).count()
                serialized_data['leads_count'] = PropertyEnquiry.objects.filter(property_id=prop._id).count()
                enriched_properties.append(serialized_data)

            paginator_instance = self.pagination_class()
            return paginator_instance.get_paginated_response(enriched_properties, page_obj)

        except Exception as e:
            import traceback
            traceback.print_exc()
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class MyPropertiesSearchFilterAdmin(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')
        search_keyword = request.data.get('search_keyword', '').strip()
        show_featured = request.data.get('show_featured', False)

        # Filters
        property_category_type = request.data.get('property_category_type')
        city_name = request.data.get('city_name')
        address = request.data.get('address')
        property_type = request.data.get('property_type')
        min_price = request.data.get('min_price')
        max_price = request.data.get('max_price')
        sort_by = str(request.data.get('sort_by', 'latest')).strip().lower()
        furnish_type = request.data.get('furnish_type')  # Pipe-separated
        bhk_type = request.data.get('bhk_type')          # Pipe-separated

        page = int(request.data.get('page', 1))
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))

        try:
            queryset = Property.objects.filter(
                deleted_at__isnull=True,
                posted_by_admin="Yes"
            )

            if user_id:
                queryset = queryset.filter(user_id=user_id)

            if search_keyword:
                queryset = queryset.filter(
                    Q(property_name__icontains=search_keyword) |
                    Q(city_name__icontains=search_keyword) |
                    Q(address__icontains=search_keyword) |
                    Q(property_type__icontains=search_keyword) |
                    Q(building_type__icontains=search_keyword) |
                    Q(property_category_type__icontains=search_keyword) |
                    Q(furnished_type__icontains=search_keyword)
                )

            if show_featured in ['true', True, 'True', 1, '1']:
                queryset = queryset.filter(mark_as_featured='Yes')

            # Additional Filters
            if property_category_type:
                queryset = queryset.filter(property_category_type__icontains=property_category_type)
            if city_name:
                city_list = [c.strip() for c in city_name.split(',') if c.strip()]
                if city_list:
                    queryset = queryset.filter(city_name__in=city_list)
            if address:
                queryset = queryset.filter(address__icontains=address)
            if property_type:
                type_list = [t.strip() for t in property_type.split('|') if t.strip()]
                if type_list:
                    queryset = queryset.filter(property_type__in=type_list)
            if furnish_type:
                furnish_list = [x.strip() for x in furnish_type.split('|') if x.strip()]
                if furnish_list:
                    queryset = queryset.filter(furnished_type__in=furnish_list)
            if bhk_type:
                bhk_list = [x.strip() for x in bhk_type.split('|') if x.strip()]
                if bhk_list:
                    queryset = queryset.filter(bhk_type__in=bhk_list)

            # ---------- PRICE FILTER IN PYTHON ----------
            if min_price or max_price:
                filtered_ids = []
                for prop in queryset:
                    try:
                        price_val = float(prop.rent or 0) if prop.property_category_type == "Rent" else float(prop.property_price or 0)
                        if ((not min_price or price_val >= float(min_price)) and
                            (not max_price or price_val <= float(max_price))):
                            filtered_ids.append(prop._id)
                    except Exception:
                        continue
                queryset = queryset.filter(_id__in=filtered_ids)

            if not queryset.exists():
                return Response({"status": 0, "msg": "No properties found"}, status=status.HTTP_204_NO_CONTENT)

            properties = list(queryset)

            # ---------- SORTING IN PYTHON ----------
            if sort_by == 'oldest':
                properties.sort(key=lambda x: x.created_at)
            elif sort_by in ['newest', 'latest']:
                properties.sort(key=lambda x: x.created_at, reverse=True)
            elif sort_by in ['low_to_high', 'high_to_low']:
                for prop in properties:
                    try:
                        prop.effective_price = float(prop.rent or 0) if prop.property_category_type == "Rent" else float(prop.property_price or 0)
                    except Exception:
                        prop.effective_price = 0.0
                properties.sort(key=lambda x: x.effective_price, reverse=(sort_by == 'high_to_low'))
            else:
                properties.sort(key=lambda x: x.created_at, reverse=True)

            # ---------- PAGINATION ----------
            paginator = Paginator(properties, page_size)
            page_obj = paginator.get_page(page)

            enriched_properties = []
            for prop in page_obj:
                serialized_data = PropertyListSerializer(prop, context={'user_id': user_id}).data
                serialized_data['view_count'] = ViewProperty.objects.filter(property_id=prop._id).count()
                serialized_data['leads_count'] = PropertyEnquiry.objects.filter(property_id=prop._id).count()
                enriched_properties.append(serialized_data)

            paginator_instance = self.pagination_class()
            return paginator_instance.get_paginated_response(enriched_properties, page_obj)

        except Exception as e:
            import traceback
            traceback.print_exc()
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

# for My Projects -----------------------------------------------------------------
        
class MyProjectSearch(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id', None)
        search_keyword = request.data.get('search_keyword', '').strip()  # Ensure search_keyword is not None
        # Get pagination parameters
        page = int(request.data.get('page', 1))
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))


        try:
            if not search_keyword:
                return Response({"status": 0, "msg": "Search_keyword is required"}, status=status.HTTP_400_BAD_REQUEST)

            if user_id:
                property_objs = Project.objects.filter(
                    user_id=user_id,
                    deleted_at__isnull=True
                ).filter(
                    Q(project_name__icontains=search_keyword) |
                    Q(address__icontains=search_keyword) |
                    Q(city_name__icontains=search_keyword)
                )
            else:
                property_objs = Project.objects.filter(
                    deleted_at__isnull=True
                ).filter(
                    Q(project_name__icontains=search_keyword) |
                    Q(address__icontains=search_keyword) |
                    Q(city_name__icontains=search_keyword)
                )

            paginator = Paginator(property_objs, page_size)
            page_obj = paginator.get_page(page)

            # serializer = ProjectSerializer(page_obj, many=True, context={'user_id': user_id})

            enriched_projects = []
            for project in page_obj:
                serializer = ProjectSerializer(project, context={'user_id': user_id})
                leads_count = ProjectEnquiry.objects.filter(project_id=project._id).count()
                view_count = ViewProject.objects.filter(project_id=project._id).count()
                serializer.set_extra_fields({
                    'leads_count': leads_count,
                    'view_count': view_count
                })
                enriched_projects.append(serializer.data)

            paginator_instance=self.pagination_class()

            if page_obj:
               
               return paginator_instance.get_paginated_response(enriched_projects,page_obj)
            
            else:
                return Response({"status": 0, "msg": "No properties found"}, status=status.HTTP_204_NO_CONTENT)

        except Exception as e:
            # Log the actual error
            print(f"Error in MyPropertiesSearch API: {str(e)}")

            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# For search my Projects by filtering a multiple fields - 
class MyProjectFilter(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        # Get filter parameters from request
        user_id = request.data.get('user_id')
        city_name = request.data.get('city_name')
        address = request.data.get('address')
        project_type = request.data.get('project_type')
        min_price = request.data.get('min_price', None)
        max_price = request.data.get('max_price', None)
        sort_by = request.data.get('sort_by', None)
        # Get pagination parameters
        page = int(request.data.get('page', 1))
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))

        try:
            filters = Q(deleted_at__isnull=True)  # Exclude soft-deleted properties

            if user_id:
                filters &= Q(user_id=user_id)
            if city_name:
                filters &= Q(city_name__icontains=city_name)
            if address:
                filters &= Q(address__icontains=address)
            if project_type:
                filters &= Q(project_type__icontains=project_type)

            # Convert price values to integers if provided
            if min_price is not None:
                try:
                    min_price = int(min_price)
                except ValueError:
                    return Response({"status": 0, "msg": "Invalid min_price"}, status=status.HTTP_400_BAD_REQUEST)

            if max_price is not None:
                try:
                    max_price = int(max_price)
                except ValueError:
                    return Response({"status": 0, "msg": "Invalid max_price"}, status=status.HTTP_400_BAD_REQUEST)

            # Apply price filtering if values exist
            if min_price is not None and max_price is not None:
                filters &= Q(average_project_price__gte=min_price, average_project_price__lte=max_price)
            elif min_price is not None:
                filters &= Q(average_project_price__gte=min_price)
            elif max_price is not None:
                filters &= Q(average_project_price__lte=max_price)

            # Determine sorting
            if sort_by == 'low_to_high':
                order_by_field = 'property_price'
            elif sort_by == 'high_to_low':
                order_by_field = '-property_price'
            elif sort_by == 'newest':
                order_by_field = '-property_added_date'
            else:
                order_by_field = '-property_added_date'  # default fallback

            # Fetch and order properties
            property_objs = Project.objects.filter(filters).order_by(order_by_field)

            paginator = Paginator(property_objs, page_size)
            page_obj = paginator.get_page(page)

            serializer = ProjectSerializer(page_obj, many=True, context={'request': request, 'user_id': user_id})

            paginator_instance=self.pagination_class()

            if page_obj:
               return paginator_instance.get_paginated_response(serializer.data,page_obj)
            
            else:
                return Response({"status": 0, "msg": "No properties found"}, status=status.HTTP_204_NO_CONTENT)

        except Exception as e:
            import traceback
            print("Error in MyPropertiesFilter API:", str(e))
            traceback.print_exc()
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
class MyProjectSearchFilter(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')
        search_keyword = request.data.get('search_keyword', '').strip()
        city_name = request.data.get('city_name')
        address = request.data.get('address')
        project_type = request.data.get('project_type')
        min_price = request.data.get('min_price', None)
        max_price = request.data.get('max_price', None)
        sort_by = request.data.get('sort_by', None)
        bhk_type = request.data.get('bhk_type', None) 

        # Pagination params
        page = int(request.data.get('page', 1))
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))

        try:
            filters = Q(deleted_at__isnull=True)
            if user_id:
                filters &= Q(user_id=user_id)

            if search_keyword:
                filters &= (
                    Q(project_name__icontains=search_keyword) |
                    Q(city_name__icontains=search_keyword) |
                    Q(address__icontains=search_keyword) |
                    Q(project_type__icontains=search_keyword) |
                    Q(building_type__icontains=search_keyword)
                )

            if city_name:
                filters &= Q(city_name__icontains=city_name)
            if address:
                filters &= Q(address__icontains=address)
            if project_type:
                filters &= Q(project_type__icontains=project_type)

            project_property_qs = ProjectProperty.objects.all()

            if min_price is not None:
                try:
                    min_price = float(min_price)
                    project_property_qs = project_property_qs.filter(price__gte=min_price)
                except ValueError:
                    return Response({"status": 0, "msg": "Invalid min_price"}, status=status.HTTP_400_BAD_REQUEST)

            if max_price is not None:
                try:
                    max_price = float(max_price)
                    project_property_qs = project_property_qs.filter(price__lte=max_price)
                except ValueError:
                    return Response({"status": 0, "msg": "Invalid max_price"}, status=status.HTTP_400_BAD_REQUEST)

            if bhk_type:
                bhk_values = [b.strip() for b in str(bhk_type).split('|') if b.strip()]
                project_property_qs = project_property_qs.filter(bhk__in=bhk_values)



            # Get matching project IDs
            matching_project_ids = list(
                project_property_qs.values_list("project_id", flat=True).distinct()
            )
            filters &= Q(_id__in=matching_project_ids)

            # --- FIX: manual sorting instead of annotate ---
            if sort_by in ['low_to_high', 'high_to_low']:
                if sort_by == 'low_to_high':
                    sorted_props = project_property_qs.order_by('price')
                else:
                    sorted_props = project_property_qs.order_by('-price')

                # preserve unique projects in sorted order
                seen = set()
                sorted_project_ids = []
                for prop in sorted_props:
                    if prop.project_id not in seen:
                        seen.add(prop.project_id)
                        sorted_project_ids.append(prop.project_id)

                project_objs = list(Project.objects.filter(filters, _id__in=sorted_project_ids))
                # keep project order same as sorted_project_ids
                project_objs.sort(key=lambda p: sorted_project_ids.index(p._id))

            elif sort_by == 'newest':
                project_objs = Project.objects.filter(filters).order_by('-created_at')
            else:
                project_objs = Project.objects.filter(filters).order_by('created_at')

            # Pagination
            paginator = Paginator(project_objs, page_size)
            page_obj = paginator.get_page(page)

            enriched_projects = []
            for project in page_obj:
                serializer = ProjectSerializer(project, context={'request': request, 'user_id': user_id})
                leads_count = ProjectEnquiry.objects.filter(project_id=project._id).count()
                view_count = ViewProject.objects.filter(project_id=project._id).count()
                serializer.set_extra_fields({
                    'leads_count': leads_count,
                    'view_count': view_count
                })
                enriched_projects.append(serializer.data)

            paginator_instance = self.pagination_class()
            if page_obj:
                return paginator_instance.get_paginated_response(enriched_projects, page_obj)
            else:
                return Response({"status": 0, "msg": "No projects found"}, status=status.HTTP_204_NO_CONTENT)

        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            logger.error(f"MyProjectSearchFilter failed: {error_details}")
            return Response(
                {
                    "status": 0,
                    "msg": f"An error occurred: {str(e) or type(e).__name__}",
                    "details": error_details
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class MyProjectSearchFilterAdmin(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')
        search_keyword = request.data.get('search_keyword', '').strip()
        city_name = request.data.get('city_name')
        address = request.data.get('address')
        project_type = request.data.get('project_type')
        min_price = request.data.get('min_price', None)
        max_price = request.data.get('max_price', None)
        sort_by = request.data.get('sort_by', None)
        bhk_type = request.data.get('bhk_type', None) 

        # Pagination params
        page = int(request.data.get('page', 1))
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))

        try:
            filters = Q(deleted_at__isnull=True,posted_by_admin="Yes")
            if user_id:
                filters &= Q(user_id=user_id)

            if search_keyword:
                filters &= (
                    Q(project_name__icontains=search_keyword) |
                    Q(city_name__icontains=search_keyword) |
                    Q(address__icontains=search_keyword) |
                    Q(project_type__icontains=search_keyword) |
                    Q(building_type__icontains=search_keyword)
                )

            if city_name:
                filters &= Q(city_name__icontains=city_name)
            if address:
                filters &= Q(address__icontains=address)
            if project_type:
                filters &= Q(project_type__icontains=project_type)

            project_property_qs = ProjectProperty.objects.all()

            if min_price is not None:
                try:
                    min_price = float(min_price)
                    project_property_qs = project_property_qs.filter(price__gte=min_price)
                except ValueError:
                    return Response({"status": 0, "msg": "Invalid min_price"}, status=status.HTTP_400_BAD_REQUEST)

            if max_price is not None:
                try:
                    max_price = float(max_price)
                    project_property_qs = project_property_qs.filter(price__lte=max_price)
                except ValueError:
                    return Response({"status": 0, "msg": "Invalid max_price"}, status=status.HTTP_400_BAD_REQUEST)

            if bhk_type:
                bhk_values = [b.strip() for b in str(bhk_type).split('|') if b.strip()]
                project_property_qs = project_property_qs.filter(bhk__in=bhk_values)



            # Get matching project IDs
            matching_project_ids = list(
                project_property_qs.values_list("project_id", flat=True).distinct()
            )
            filters &= Q(_id__in=matching_project_ids)

            # --- FIX: manual sorting instead of annotate ---
            if sort_by in ['low_to_high', 'high_to_low']:
                if sort_by == 'low_to_high':
                    sorted_props = project_property_qs.order_by('price')
                else:
                    sorted_props = project_property_qs.order_by('-price')

                # preserve unique projects in sorted order
                seen = set()
                sorted_project_ids = []
                for prop in sorted_props:
                    if prop.project_id not in seen:
                        seen.add(prop.project_id)
                        sorted_project_ids.append(prop.project_id)

                project_objs = list(Project.objects.filter(filters, _id__in=sorted_project_ids))
                # keep project order same as sorted_project_ids
                project_objs.sort(key=lambda p: sorted_project_ids.index(p._id))

            elif sort_by == 'newest':
                project_objs = Project.objects.filter(filters).order_by('-created_at')
            else:
                project_objs = Project.objects.filter(filters).order_by('created_at')

            # Pagination
            paginator = Paginator(project_objs, page_size)
            page_obj = paginator.get_page(page)

            enriched_projects = []
            for project in page_obj:
                serializer = ProjectSerializer(project, context={'request': request, 'user_id': user_id})
                leads_count = ProjectEnquiry.objects.filter(project_id=project._id).count()
                view_count = ViewProject.objects.filter(project_id=project._id).count()
                serializer.set_extra_fields({
                    'leads_count': leads_count,
                    'view_count': view_count
                })
                enriched_projects.append(serializer.data)

            paginator_instance = self.pagination_class()
            if page_obj:
                return paginator_instance.get_paginated_response(enriched_projects, page_obj)
            else:
                return Response({"status": 0, "msg": "No projects found"}, status=status.HTTP_204_NO_CONTENT)

        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            logger.error(f"MyProjectSearchFilter failed: {error_details}")
            return Response(
                {
                    "status": 0,
                    "msg": f"An error occurred: {str(e) or type(e).__name__}",
                    "details": error_details
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class AddAdvertisementAPIView(APIView):
    def post(self, request):
        try:
            serializer = AdvertisementSerializer(data=request.data)
            if serializer.is_valid():
                serializer.save()
                return Response({
                    "status": 1,
                    "msg": " Advertisement added successfully",
                    "data": serializer.data
                }, status=status.HTTP_201_CREATED)
            return Response({
                "status": 0,
                "msg": "Failed to add data",
                "errors": serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
class GetAdvertisementAPIView(APIView):
    pagination_class = PropertyPagination

    def post(self, request):
        user_id = request.data.get('user_id')
        page = int(request.data.get('page', 1))  # Default to page 1
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))

        try:
            if not user_id:
                advertisement_searches = Advertisement.objects.filter(status='Approved',deleted_at__isnull=True).order_by('-_id')
            else:
                advertisement_searches = Advertisement.objects.filter(user_id=user_id,deleted_at__isnull=True).order_by('-_id')


            
            if not advertisement_searches.exists():
                return Response({
                    "status": 0,
                    "msg": "No data found",
                }, status=status.HTTP_204_NO_CONTENT)
            
            paginator = Paginator(advertisement_searches, page_size)
            page_obj = paginator.get_page(page)
            serializer = AdvertisementSerializer(page_obj, many=True)
            return self.pagination_class().get_paginated_response(serializer.data, page_obj)
            
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class DeleteAdvertisementAPIView(APIView):
    def delete(self, request, *args, **kwargs):
        # POST डेटा किंवा JSON मधून offer_auto_id प्राप्त करणे
        user_id = request.data.get('user_id')
        advertisement_id = request.data.get('advertisement_id')
        
        if not user_id:
            return Response({"status": 0, "detail": "User ID is required"}, status=status.HTTP_400_BAD_REQUEST)

        if not advertisement_id:
            return Response({"status": 0, "detail": "Advertisement ID is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        # MongoDB ObjectId चेक करणे
        try:
            if not ObjectId.is_valid(advertisement_id):
                raise ValueError
        except (ValueError, TypeError):
            return Response({"status": 0, "detail": "Advertisement ID is not valid"}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            ops_instance = Advertisement.objects.get(_id=ObjectId(advertisement_id),user_id=user_id ,deleted_at__isnull=True)
        except Advertisement.DoesNotExist:
            return Response({"status": 0, "detail": "Advertisement not found or already deleted"}, status=status.HTTP_404_NOT_FOUND)
        
        ops_instance.soft_delete()
        return Response({"status": 1, "detail": "Advertisement deleted successfully"}, status=status.HTTP_200_OK)

class UpdateAdvertisementAPIView(APIView):
    def post(self, request, *args, **kwargs):
        # Get user_id and offer_auto_id from request
        user_id = request.data.get('user_id')
        advertisement_id = request.data.get('advertisement_id')

        if not user_id:
            return Response({"status": 0, "detail": "User ID is required"}, status=status.HTTP_400_BAD_REQUEST)

        if not advertisement_id:
            return Response({"status": 0, "detail": "Advertisement ID is required"}, status=status.HTTP_400_BAD_REQUEST)

        # Validate offer_auto_id as MongoDB ObjectId
        try:
            if not ObjectId.is_valid(advertisement_id):
                raise ValueError
        except (ValueError, TypeError):
            return Response({"status": 0, "detail": "Advertisement ID is not valid"}, status=status.HTTP_400_BAD_REQUEST)

        # Find the offer
        try:
            advertisement_instance = Advertisement.objects.get(_id=ObjectId(advertisement_id), user_id=user_id, deleted_at__isnull=True)
        except Advertisement.DoesNotExist:
            return Response({"status": 0, "detail": "Advertisement not found or has been deleted"}, status=status.HTTP_404_NOT_FOUND)

        if 'adv_large_image' in request.FILES and advertisement_instance.adv_large_image:
            old_image_path = os.path.join(settings.MEDIA_ROOT, str(advertisement_instance.adv_large_image))
            if os.path.exists(old_image_path):
                os.remove(old_image_path)

        if 'adv_mobile_image' in request.FILES and advertisement_instance.adv_mobile_image:
            old_image_path = os.path.join(settings.MEDIA_ROOT, str(advertisement_instance.adv_mobile_image))
            if os.path.exists(old_image_path):
                os.remove(old_image_path)

        # Update the offer with the provided data
        serializer = AdvertisementSerializer(advertisement_instance, data=request.data, partial=True)  # Partial update

        if serializer.is_valid():
            serializer.save(updated_at=now())  
            return Response({
                "status": 1,
                "message": "Offer updated successfully",
                "data": serializer.data
            }, status=status.HTTP_200_OK)
        return Response({
            "status": 0,
            "detail": "Failed to update offer",
            "errors": serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)
    

AVAILABLE_STATUS_CHOICES = [
    ('Available', 'Available'),
    ('Sold', 'Sold'),
    # Add other status choices here as needed
]

class ChangePropertyStatus(APIView):
    def post(self, request, *args, **kwargs):
        _id = request.data.get('property_id')
        user_id= request.data.get('user_id')
        available_status = request.data.get('available_status')

        if not _id or not user_id or available_status is None:
            return Response({
                "status": 0,
                "error": "property_id, user_id, and available_status are required"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        if available_status not in dict(AVAILABLE_STATUS_CHOICES):
            return Response({
                "status": 0,
                "error": "Invalid available_status value"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            property_instance = Property.objects.get(
                _id=ObjectId(_id),
                user_id=user_id,
                deleted_at__isnull=True
            )
        except Property.DoesNotExist:
            return Response({
                "status": 0,
                "error": "Property not found for this user"
            }, status=status.HTTP_404_NOT_FOUND)

        property_instance.available_status = available_status
        property_instance.save()

        
        return Response({
            "status": 1,
            "msg": "Property status updated successfully!"
        }, status=status.HTTP_200_OK)
    
class ChangeProjectStatus(APIView):
    def post(self, request, *args, **kwargs):
        _id = request.data.get('Project_id')
        user_id= request.data.get('user_id')
        available_status = request.data.get('available_status')

        if not _id or not user_id or available_status is None:
            return Response({
                "status": 0,
                "error": "property_id, user_id, and available_status are required"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        if available_status not in dict(AVAILABLE_STATUS_CHOICES):
            return Response({
                "status": 0,
                "error": "Invalid available_status value"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            project_instance = Project.objects.get(
                _id=ObjectId(_id),
                user_id=user_id,
                deleted_at__isnull=True
            )
        except Project.DoesNotExist:
            return Response({
                "status": 0,
                "error": "Project not found for this user"
            }, status=status.HTTP_404_NOT_FOUND)

        project_instance.available_status = available_status
        project_instance.save()

        
        return Response({
            "status": 1,
            "msg": "Project status updated successfully!"
        }, status=status.HTTP_200_OK)
        


class GetAgentProjectListView(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id') 
        page = int(request.data.get('page', 1)) 
        page_size = request.data.get('page_size', self.pagination_class.page_size)

        # Base queryset
        Projects = Project.objects.filter(admin_approval__in=['Approved', 'Pending'], deleted_at__isnull=True, user_id=user_id).order_by('-_id')

        # Apply pagination
        paginator = Paginator(Projects, page_size)
        page_obj = paginator.get_page(page)

        serializer = ProjectListSerializer(page_obj, many=True, context={'request': request, 'user_id': user_id})

       # Pagination data
        total_count = page_obj.paginator.count
        total_pages = page_obj.paginator.num_pages
        current_page = page_obj.number
        next_page = page_obj.next_page_number() if page_obj.has_next() else 0
        previous_page = page_obj.previous_page_number() if page_obj.has_previous() else 0

        user_details = User.objects.filter(_id=ObjectId(user_id), deleted_at__isnull=True)
        user_details_data = UserSerializer(user_details, many=True, context={'request': request}).data

        return Response({
                "status": 1,
                "message": "Success",
                "data": serializer.data,
                "user_details": user_details_data,
                "total_count": total_count,
                "total_pages": total_pages,
                "current_page": current_page,
                "next_page": next_page,
                "previous_page": previous_page,
            }, status=status.HTTP_200_OK)


class GetAgentPropertyListView(APIView):
    pagination_class = PropertyPagination

    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id') 
        customer_id = request.data.get('customer_id') 
        page = int(request.data.get('page', 1))
        page_size = request.data.get('page_size', self.pagination_class.page_size)
        property_category_type = request.data.get('property_category_type')
        building_type = request.data.get('building_type')

        properties = Property.objects.filter(admin_approval__in=['Approved', 'Pending'], deleted_at__isnull=True, user_id=user_id).order_by('-_id')

        if property_category_type:
            properties = properties.filter(property_category_type=property_category_type)

        if building_type:
            properties = properties.filter(building_type=building_type)

        buy_count = Property.objects.filter(
            admin_approval__in=['Approved', 'Pending'],
            deleted_at__isnull=True,
            user_id=user_id,
            property_category_type='Buy'
        ).count()

        rent_count = Property.objects.filter(
            admin_approval__in=['Approved', 'Pending'],
            deleted_at__isnull=True,
            user_id=user_id,
            property_category_type='Rent'
        ).count()

        commercial_count = Property.objects.filter(
            admin_approval__in=['Approved', 'Pending'],
            deleted_at__isnull=True,
            user_id=user_id,
            building_type='Commercial'
        ).count()

        # Apply manual pagination using Django's Paginator
        paginator = Paginator(properties, page_size)
        page_obj = paginator.get_page(page)

        serializer = PropertyListSerializer(page_obj, many=True, context={'request': request, 'user_id': customer_id})

        # Pagination data
        total_count = page_obj.paginator.count
        total_pages = page_obj.paginator.num_pages
        current_page = page_obj.number
        next_page = page_obj.next_page_number() if page_obj.has_next() else 0
        previous_page = page_obj.previous_page_number() if page_obj.has_previous() else 0

        user_details = User.objects.filter(_id=ObjectId(user_id), deleted_at__isnull=True)
        user_details_data = UserSerializer(user_details, many=True, context={'request': request}).data
    
        return Response({
            "status": 1,
            "message": "Success",
            "data": serializer.data,
            "buy_count": buy_count,
            "rent_count": rent_count,
            "commercial_count": commercial_count,
            "user_details": user_details_data,
            "total_count": total_count,
            "total_pages": total_pages,
            "current_page": current_page,
            "next_page": next_page,
            "previous_page": previous_page,
        }, status=status.HTTP_200_OK)
    

class GetUserPropertyCountAPIView(APIView):
    def get(self, request):
        try:
            # Group by city_name and get the count of properties for each city
            owner_property_count = Property.objects.filter(admin_approval__in=['Approved', 'Pending'], user_type='Owner', deleted_at__isnull=True).count()
            agent_property_count = Property.objects.filter(admin_approval__in=['Approved', 'Pending'], user_type='Agent', deleted_at__isnull=True).count()
            builder_property_count = Property.objects.filter(admin_approval__in=['Approved', 'Pending'], user_type='Builder', deleted_at__isnull=True).count()

            data = [
                {"user_type": "Owner", "property_count": owner_property_count},
                {"user_type": "Agent", "property_count": agent_property_count},
                {"user_type": "Builder", "property_count": builder_property_count}
            ]

            return Response({
                "status": 1,
                "message": "Fetched successfully",
                "owner_property_count": owner_property_count,
                "agent_property_count": agent_property_count,
                "builder_property_count": builder_property_count,
                "data": data,
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        

# ------------------------------------------------------------------------------------------------
# --------------------------------- User Statistics api's --------------------------------- #
# ------------------------------------------------------------------------------------------------

class GetUserLeadsAPIView(APIView):
    def post(self, request, *args, **kwargs):
        india_tz = pytz.timezone('Asia/Kolkata')

        # Get query parameters
        user_id = request.data.get('user_id')
        start_date_str = request.data.get('start_date')
        end_date_str = request.data.get('end_date')

        if not user_id:
            return Response({"status": 0, "error": "user_id is required"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            if start_date_str and end_date_str:
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
            else:
                # Default: last 7 days
                end_date = datetime.now(india_tz).date()
                start_date = end_date - timedelta(days=6)
        except ValueError:
            return Response({"status": 0, "error": "Invalid date format. Use YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST)

        result = []
        current_date = start_date
        while current_date <= end_date:
            start_datetime = datetime.combine(current_date, datetime.min.time()).astimezone(india_tz)
            end_datetime = datetime.combine(current_date, datetime.max.time()).astimezone(india_tz)

            property_count = PropertyEnquiry.objects.filter(
                user_id=user_id, created_at__range=(start_datetime, end_datetime)
            ).count()

            project_count = ProjectEnquiry.objects.filter(
                user_id=user_id, created_at__range=(start_datetime, end_datetime)
            ).count()

            result.append({
                "date": current_date.strftime('%d/%m/%y'),
                "property_leads": property_count,
                "project_leads": project_count
            })

            current_date += timedelta(days=1)

        return Response({"status": 1, "data": result}, status=status.HTTP_200_OK)


class GetUserViewsAPIView(APIView):
    def post(self, request, *args, **kwargs):
        india_tz = pytz.timezone('Asia/Kolkata')

        user_id = request.data.get('user_id')
        start_date_str = request.data.get('start_date')  # Format: 'YYYY-MM-DD'
        end_date_str = request.data.get('end_date')      # Format: 'YYYY-MM-DD'

        if not user_id:
            return Response({"status": 0, "error": "user_id is required"}, status=status.HTTP_400_BAD_REQUEST)

        # Parse dates if provided, else default to last 7 days
        try:
            if start_date_str and end_date_str:
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
            else:
                today = datetime.now(india_tz).date()
                end_date = today
                start_date = today - timedelta(days=6)
        except ValueError:
            return Response({"status": 0, "error": "Invalid date format. Use YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST)

        result = []
        current_date = start_date

        while current_date <= end_date:
            start_datetime = datetime.combine(current_date, datetime.min.time()).astimezone(india_tz)
            end_datetime = datetime.combine(current_date, datetime.max.time()).astimezone(india_tz)

            view_count = ViewProperty.objects.filter(
                user_id=user_id,
                timestamp__range=(start_datetime, end_datetime)
            ).count()

            result.append({
                "date": current_date.strftime('%d/%m/%y'),
                "views": view_count
            })

            current_date += timedelta(days=1)

        return Response({
            "status": 1,
            "data": result
        }, status=status.HTTP_200_OK)
    

class GetUserToursAPIView(APIView):
    def post(self, request, *args, **kwargs):
        india_tz = pytz.timezone('Asia/Kolkata')

        user_id = request.data.get('user_id')
        start_date_str = request.data.get('start_date')
        end_date_str = request.data.get('end_date')

        if not user_id:
            return Response(
                {"status": 0, "error": "user_id is required"},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Parse dates or default to last 7 days
        try:
            if start_date_str and end_date_str:
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
            else:
                today = datetime.now(india_tz).date()
                end_date = today
                start_date = today - timedelta(days=6)
        except ValueError:
            return Response(
                {"status": 0, "error": "Invalid date format. Use YYYY-MM-DD."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Define UTC range once
        india_start = india_tz.localize(datetime.combine(start_date, datetime.min.time()))
        india_end = india_tz.localize(datetime.combine(end_date, datetime.max.time()))

        start_datetime = india_start.astimezone(pytz.UTC)
        end_datetime = india_end.astimezone(pytz.UTC)

        # Fetch all tours for this user in range
        tours = VirtualTour.objects.filter(
            user_id=user_id,
            timestamp__range=(start_datetime, end_datetime),
            deleted_at__isnull=True
        )

        # Group by IST date
        grouped = defaultdict(lambda: {"property_tours": 0, "project_tours": 0})

        for tour in tours:
            ist_date = tour.timestamp.astimezone(india_tz).date()
            if tour.tour_type.lower() == "property":
                grouped[ist_date]["property_tours"] += 1
            elif tour.tour_type.lower() == "project":
                grouped[ist_date]["project_tours"] += 1

        # Fill missing days with 0s
        result = []
        current_date = start_date
        while current_date <= end_date:
            stats = grouped.get(current_date, {"property_tours": 0, "project_tours": 0})
            result.append({
                "date": current_date.strftime('%d/%m/%y'),
                "property_tours": stats["property_tours"],
                "project_tours": stats["project_tours"]
            })
            current_date += timedelta(days=1)

        return Response({"status": 1, "data": result}, status=status.HTTP_200_OK)

class GetDashboardCombinedAPIView(APIView):
    pagination_class = PropertyPagination

    def post(self, request):
        user_id = request.data.get('user_id')

        if user_id == 'null':
            user_id = None
        city_name = request.data.get('city_name', '').strip()
        page = int(request.data.get('page', 1))
        page_size = int(request.data.get('page_size', self.pagination_class.page_size))

        response_data = {}

        try:
            # 1. City Property Count
            city_property_counts = Property.objects.filter(
                admin_approval__in=['Approved', 'Pending'], deleted_at__isnull=True
            ).values('city_name').annotate(property_count=Count('_id'))

            response_data['city_property_count'] = {
                "status": 1 if city_property_counts else 0,
                "message": "Fetched successfully" if city_property_counts else "No data found",
                "data": city_property_counts
            }

            # 2. Offer List
            offer_searches = Offer.objects.filter(
                status='Approved',
                deleted_at__isnull=True
            ).order_by('-_id')

            if offer_searches:
                property_ids = [ObjectId(offer.property_id) for offer in offer_searches if offer.property_id and ObjectId.is_valid(offer.property_id)]
                 # Apply city filter here
                property_filter = {"_id__in": property_ids, "deleted_at__isnull": True}
                if city_name:
                    property_filter["city_name__icontains"] = city_name
                properties = Property.objects.filter(**property_filter)
                property_map = {str(prop._id): prop for prop in properties}


                # --- NEW: Filter out offers if the user's Offers plan is expired ---
                shown_offers = promotions.live_ids()         # approved, in its validity window, active, homepage offers on
                valid_offers = []
                for offer in offer_searches:
                    if offer.property_id not in property_map or str(offer._id) not in shown_offers:
                        continue
                    prop = property_map[offer.property_id]

                    # Step 1: Check if user has an active Offers plan
                    active_plan = PlanPurchase.objects.filter(
                        user_id=str(prop.user_id),
                        category_type='Offers',
                        plan_status='Active',
                        plan_expiry_date__gte=timezone.now()  # make sure it's not expired
                    ).first()

                    if active_plan:
                        #   User has active plan → keep this offer
                        valid_offers.append(offer)

                filtered_offers = valid_offers

                # filtered_offers = [offer for offer in offer_searches if offer.property_id in property_map]

                paginator = Paginator(filtered_offers, page_size)
                page_obj = paginator.get_page(page)
                offer_serializer = OfferPropertySerializer(page_obj, many=True)
                serialized_offers = offer_serializer.data

                for offer in serialized_offers:
                    pid = offer.get('property_id')
                    offer['property_data'] = PropertySerializer(property_map.get(pid),context={'user_id': request.data.get('user_id')}).data if pid in property_map else None

                offer_data = self.pagination_class().get_paginated_response(serialized_offers, page_obj).data
                response_data['offers'] = offer_data
            else:
                response_data['offers'] = {
                    "status": 0,
                    "msg": "No data found"
                }

            # 3. Project List
            Projects_featured = Project.objects.filter(
                deleted_at__isnull=True,
                admin_approval__in=['Approved', 'Pending'],
                mark_as_featured='Yes',
                **({"city_name__icontains": city_name} if city_name else {})
            ).order_by('-created_at')

            Projects_non_featured = Project.objects.filter(
                deleted_at__isnull=True,
                admin_approval__in=['Approved', 'Pending'],
                **({"city_name__icontains": city_name} if city_name else {})
            ).exclude(mark_as_featured='Yes').order_by('-created_at')

            # Combine featured and non-featured
            all_projects = list(Projects_featured) + list(Projects_non_featured)

            # # Apply pagination
            # paginator = Paginator(all_projects, page_size)
            # page_obj = paginator.get_page(page)

            # # Serialize paginated data
            # serializer = ProjectListSerializer(page_obj, many=True, context={'request': request, 'user_id': user_id})
            # response_data['projects'] = self.pagination_class().get_paginated_response(serializer.data, page_obj).data

            
            # Apply pagination
            paginator = Paginator(all_projects, page_size)
            page_obj = paginator.get_page(page)

# Serialize projects with project properties
            serialized_projects = []

            for project in page_obj:
                serialized_data = ProjectListSerializer(
                    project,
                    context={
                        'request': request,
                        'user_id': user_id
                    }
                ).data
                # 'project_properties' (BHK / unit + price) is already produced by ProjectListSerializer.get_project_properties
                # with the same request context; re-querying and re-serializing it here returned identical data (perf audit 2026-11-24).

                serialized_projects.append(serialized_data)

            # Final response
            response_data['projects'] = self.pagination_class().get_paginated_response(
                serialized_projects,
                page_obj
            ).data

            # 4. Featured Properties
            __import__('RealEstateApp_Api.property_admin', fromlist=['x']).expire_featured()
            featured_property = Property.objects.filter(
                mark_as_featured='Yes',
                admin_approval__in=['Approved', 'Pending'],
                deleted_at__isnull=True,
                **({"city_name__icontains": city_name} if city_name else {})
            ).order_by('-_id')

            paginator = Paginator(featured_property, page_size)
            page_obj = paginator.get_page(page)
            featured_data = [PropertyListSerializer(p, context={'request': request, 'user_id': user_id}).data for p in page_obj]
            response_data['featured_properties'] = self.pagination_class().get_paginated_response(featured_data, page_obj).data
           
            # 5. Recommended Properties
            search_filters = Q()
            user_search = UserSearch.objects.filter(user_id=user_id).first()
            if user_search and user_search.search_keywords:
                for keyword in user_search.search_keywords.split(','):
                    keyword = keyword.strip()
                    if keyword:
                        search_filters |= Q(property_type__icontains=keyword) | Q(bhk_type__icontains=keyword) | Q(furnished_type__icontains=keyword) | Q(city_name__icontains=keyword) | Q(address__icontains=keyword) | Q(property_description__icontains=keyword) | Q(bathroom__icontains=keyword) | Q(property_name__icontains=keyword)

            recommended = Property.objects.filter(
                Q(city_name__icontains=city_name) & search_filters,
                admin_approval__in=['Approved', 'Pending'],
                deleted_at__isnull=True
            ).order_by('-_id')

            if not recommended:
                recommended = Property.objects.filter(admin_approval__in=['Approved', 'Pending'], deleted_at__isnull=True).order_by('-_id')

            paginator = Paginator(recommended, page_size)
            page_obj = paginator.get_page(page)
            rec_data = [PropertyListSerializer(p, context={'request': request, 'user_id': user_id}).data for p in page_obj]
            response_data['recommended_properties'] = self.pagination_class().get_paginated_response(rec_data, page_obj).data

            # 6. User Type Property Count
            owner_count = Property.objects.filter(admin_approval__in=['Approved', 'Pending'], user_type='Owner', deleted_at__isnull=True,**({"city_name__icontains": city_name} if city_name else {})).count()
            agent_count = Property.objects.filter(admin_approval__in=['Approved', 'Pending'], user_type='Agent', deleted_at__isnull=True,**({"city_name__icontains": city_name} if city_name else {})).count()
            builder_count = Property.objects.filter(admin_approval__in=['Approved', 'Pending'], user_type='Builder', deleted_at__isnull=True,**({"city_name__icontains": city_name} if city_name else {})).count()

            response_data['user_type_property_count'] = {
                "status": 1,
                "message": "Fetched successfully",
                "owner_property_count": owner_count,
                "agent_property_count": agent_count,
                "builder_property_count": builder_count,
                "data": [
                    {"user_type": "Owner", "property_count": owner_count},
                    {"user_type": "Agent", "property_count": agent_count},
                    {"user_type": "Builder", "property_count": builder_count},
                ]
            }

            return Response(response_data, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)



def check_and_expire_plan_if_needed(user_id, category_type):
    try:
        count_obj = Counts.objects.get(user_id=str(user_id))
    except Counts.DoesNotExist:
        return

    # Check the relevant count field
    is_expired = False
    if category_type == 'Post Properties' and count_obj.paid_post_count == 0:
        is_expired = True
    elif category_type == 'Contact Details' and count_obj.paid_view_count == 0:
        is_expired = True
    elif category_type == 'Offers' and count_obj.offer_count == 0:
        is_expired = True
    elif category_type == 'Featured Properties' and count_obj.feature_count == 0:
        is_expired = True
    elif category_type == 'Upcoming Projects' and count_obj.upcoming_project_count == 0:
        is_expired = True
    elif category_type == 'Top Developers' and count_obj.mark_as_developer_count == 0:
        is_expired = True

    if is_expired:
        # Expire the current active plan
        active_plan = PlanPurchase.objects.filter(
            user_id=str(user_id),
            category_type=category_type,
            plan_status='Active'
        ).first()

        if active_plan:
            active_plan.plan_status = 'Expired'
            active_plan.save()

        # Activate next pending plan
        next_plan = (
            PlanPurchase.objects
            .filter(user_id=str(user_id), plan_status='Pending', category_type=category_type)
            .order_by('plan_start_date')
            .first()
        )

        if next_plan:
            now = timezone.now()
            now_str = now.strftime('%Y-%m-%d')
            validity, unit = subscriptions.validity_for(next_plan._id)      # the agreed terms of that purchase

            # Calculate new expiry date
            start_date = now
            if unit == "Days":
                expiry_date = start_date + timedelta(days=validity)
            elif unit == "Month":
                expiry_date = start_date + relativedelta(months=validity)
            elif unit == "Year":
                expiry_date = start_date + relativedelta(years=validity)
            else:
                expiry_date = start_date + timedelta(days=validity)  # Fallback

            # Update plan
            next_plan.plan_status = 'Active'
            next_plan.plan_start_date = now_str
            next_plan.plan_expiry_date = expiry_date.strftime('%Y-%m-%d')
            next_plan.save()

            # Update counts
            no_of_units = int(next_plan.no_of_units)
            if category_type == 'Post Properties':
                count_obj.paid_post_count = no_of_units
            elif category_type == 'Contact Details':
                count_obj.paid_view_count = no_of_units
            elif category_type == 'Offers':
                count_obj.offer_count = no_of_units
            elif category_type == 'Featured Properties':
                count_obj.feature_count = no_of_units
            elif category_type == 'Upcoming Projects':
                count_obj.upcoming_project_count = no_of_units
            elif category_type == 'Top Developers':
                count_obj.mark_as_developer_count = no_of_units

            count_obj.save()
            subscriptions.grant_extras(next_plan._id)


#view project
class AddViewProjectAPIView(APIView):
    def post(self, request):
        project_id = request.data.get('project_id')
        customer_id = request.data.get('customer_id')
        user_id = request.data.get('user_id')

        try:
            # Check if the property has already been viewed by this user
            if ViewProject.objects.filter(project_id=project_id, customer_id=customer_id).exists():
                return Response({
                    'status': 0,
                    'message': 'This project has already been viewed'
                }, status=status.HTTP_400_BAD_REQUEST)

            serializer = ViewProjectSerializer(data=request.data)
            if serializer.is_valid():
                # Save the view property record
                view_project = serializer.save()

                try:
                    # Fetch the property owner
                    owner = User.objects.get(_id=ObjectId(user_id),deleted_at__isnull=True)

                    # Count the number of views for this property
                    view_count = ViewProject.objects.filter(project_id=project_id).count()

                    # Send push notification only if the view count is a multiple of 10
                    if view_count % 10 == 0:
                        if owner.token:  # Ensure the owner has a valid token
                            send_push_notification(
                                str(owner.token),
                                "Project  Viewed",
                                f"Your project has been viewed {view_count} times! Keep it updated to attract more interest."
                            )
                except Project.DoesNotExist:
                    return Response({
                        "status": 0,
                        "msg": "Project not found"
                    }, status=status.HTTP_404_NOT_FOUND)
                except User.DoesNotExist:
                    # If the property owner doesn't exist, skip the notification
                    pass

                return Response({
                    "status": 1,
                    "msg": "Added successfully",
                    "data": serializer.data
                }, status=status.HTTP_201_CREATED)

            return Response({
                "status": 0,
                "msg": "Failed to add data",
                "errors": serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)



# Get view project with dynamic pricing changes
class GetViewProjectAPIView(APIView):
    def post(self, request, *args, **kwargs):
        user_id = request.data.get('user_id')
        
        try:
            # Check if user_id is valid and cast to ObjectId if needed
            viewproject = ViewProject.objects.filter(user_id=user_id).values_list('project_id', flat=True)

            if not viewproject:
                return Response({
                    "status": 0,
                    "msg": "No data found"
                }, status=status.HTTP_404_NOT_FOUND)
            
            # Fetch all properties based on recent search property IDs
            vprojects = Project.objects.filter(_id__in=[ObjectId(prop_id) for prop_id in viewproject],deleted_at__isnull=True)
            
            adjusted_projects = []

            for project in vprojects:
                # Serialize the adjusted property
                serializer = ProjectListSerializer(project, context={'request': request})
                adjusted_projects.append(serializer.data)

            # Return response with adjusted properties
            if adjusted_projects:
                return Response({
                    "status": 1,
                    "msg": "Data fetched successfully",
                    "data": adjusted_projects
                }, status=status.HTTP_200_OK)
            else:
                return Response({
                    "status": 0,
                    "msg": "No data found"
                }, status=status.HTTP_204_NO_CONTENT)

        except ViewProject.DoesNotExist:
            return Response({
                "status": 0,
                "msg": "No view properties found for the given user ID"
            }, status=status.HTTP_404_NOT_FOUND)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class GetProfileByNumberAPIView(APIView):

        def post(self, request, *args, **kwargs):
            mobile_number = request.data.get('mobile_number')
            
            if not mobile_number:
                return Response({"status": 0, "error": "mobile number is required."}, status=status.HTTP_400_BAD_REQUEST)

            try:
                user_data = User.objects.get(mobile_number=mobile_number, deleted_at__isnull=True)
            except User.DoesNotExist:
                return Response({"status": 0, "msg": "User not found."}, status=status.HTTP_404_NOT_FOUND)

            serializer = UserSerializer(user_data, context={'request': request})
            user_type = getattr(user_data, 'user_type', '').strip().lower()

            
            return Response({
                "status": 1,
                "msg": "data",
                "data": serializer.data,
            }, status=status.HTTP_200_OK)


# CREATE LEAD API
class NRILeadCreateView(APIView):

    def post(self, request, *args, **kwargs):
        serializer = NRILeadSerializer(data=request.data)

        if serializer.is_valid():
            try:
                serializer.save()

                return Response(
                    {
                        "status": "success",
                        "message": "Thank you! Our experts will contact you shortly.",
                        "data": serializer.data
                    },
                    status=status.HTTP_201_CREATED
                )

            except Exception as e:
                logger.error(f"Error saving lead: {str(e)}")

                return Response(
                    {
                        "status": "error",
                        "message": "An internal server error occurred."
                    },
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )

        return Response(
            {
                "status": "error",
                "message": "Invalid data submitted.",
                "errors": serializer.errors
            },
            status=status.HTTP_400_BAD_REQUEST
        )


# GET ALL LEADS API
class NRILeadListView(APIView):

    def get(self, request, *args, **kwargs):
        try:
            leads = NRILeads.objects.all().order_by('-created_at')
            serializer = NRILeadSerializer(leads, many=True)

            return Response(
                {
                    "status": "success",
                    "message": "NRI leads fetched successfully.",
                    "count": leads.count(),
                    "data": serializer.data
                },
                status=status.HTTP_200_OK
            )

        except Exception as e:
            logger.error(f"Error fetching leads: {str(e)}")

            return Response(
                {
                    "status": "error",
                    "message": "An internal server error occurred."
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


# GET SINGLE LEAD DETAILS API
class NRILeadDetailView(APIView):

    def post(self, request, *args, **kwargs):
        try:
            lead_id = request.data.get("lead_id")

            if not lead_id:
                return Response(
                    {
                        "status": "error",
                        "message": "lead_id is required."
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            lead = NRILeads.objects.get(_id=ObjectId(lead_id))
            serializer = NRILeadSerializer(lead)

            return Response(
                {
                    "status": "success",
                    "message": "NRI lead details fetched successfully.",
                    "data": serializer.data
                },
                status=status.HTTP_200_OK
            )

        except NRILeads.DoesNotExist:
            return Response(
                {
                    "status": "error",
                    "message": "Lead not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        except Exception as e:
            logger.error(f"Error fetching lead details: {str(e)}")

            return Response(
                {
                    "status": "error",
                    "message": str(e)
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class NRILeadDeleteView(APIView):

    def post(self, request, *args, **kwargs):
        try:
            lead_id = request.data.get("lead_id")

            if not lead_id:
                return Response(
                    {
                        "status": "error",
                        "message": "lead_id is required."
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            lead = NRILeads.objects.get(_id=ObjectId(lead_id))
            lead.delete()

            return Response(
                {
                    "status": "success",
                    "message": "Lead deleted successfully."
                },
                status=status.HTTP_200_OK
            )

        except NRILeads.DoesNotExist:
            return Response(
                {
                    "status": "error",
                    "message": "Lead not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        except Exception as e:
            logger.error(f"Error deleting lead: {str(e)}")

            return Response(
                {
                    "status": "error",
                    "message": str(e)
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )



# ============================================================
# Dynamic Search Suggestions API
# ============================================================

class SearchSuggestionsAPIView(APIView):

    def post(self, request, *args, **kwargs):
        try:
            query = str(
                request.data.get("query", "")
            ).strip()

            if not query:
                return Response({
                    "status": 0,
                    "message": "Search query is required.",
                    "data": []
                }, status=status.HTTP_200_OK)

            # ------------------------------------------------
            # Base queryset
            # Keep existing customer-visible property logic
            # ------------------------------------------------
            queryset = Property.objects.filter(
                admin_approval__in=["Approved", "Pending"],
                deleted_at__isnull=True
            )

            # ------------------------------------------------
            # Search query
            # ------------------------------------------------
            search_text = query.lower()

            # ------------------------------------------------
            # Extract BHK
            # Examples:
            # 1 BHK
            # 2 BHK Apartment
            # 3 BHK Mumbai
            # ------------------------------------------------
            bhk_match = re.search(
                r'\b(\d+)\s*(?:bhk|bedroom|bedrooms)\b',
                search_text,
                re.IGNORECASE
            )

            bhk_number = None

            if bhk_match:
                bhk_number = bhk_match.group(1)

            # ------------------------------------------------
            # Detect common search keywords
            # ------------------------------------------------
            rent_match = re.search(
                r'\brent|rental|for rent\b',
                search_text,
                re.IGNORECASE
            )

            buy_match = re.search(
                r'\bbuy|sale|sell|for sale\b',
                search_text,
                re.IGNORECASE
            )

            pg_match = re.search(
                r'\bpg|co-living|coliving\b',
                search_text,
                re.IGNORECASE
            )

            commercial_match = re.search(
                r'\bcommercial\b',
                search_text,
                re.IGNORECASE
            )

            residential_match = re.search(
                r'\bresidential\b',
                search_text,
                re.IGNORECASE
            )

            # ------------------------------------------------
            # Remove common words before general text search
            # ------------------------------------------------
            cleaned_query = re.sub(
                r'\b\d+\s*(?:bhk|bedroom|bedrooms)\b',
                '',
                search_text,
                flags=re.IGNORECASE
            )

            cleaned_query = re.sub(
                r'\b(?:for|rent|rental|buy|sale|sell|pg|'
                r'co-living|coliving|commercial|residential|'
                r'apartment|flat)\b',
                '',
                cleaned_query,
                flags=re.IGNORECASE
            )

            cleaned_query = re.sub(
                r'\s+',
                ' ',
                cleaned_query
            ).strip()

            # ------------------------------------------------
            # Build database query
            # ------------------------------------------------
            search_filter = Q()

            if bhk_number:
                search_filter &= Q(
                    bhk_type__icontains=f"{bhk_number} BHK"
                )

            # ------------------------------------------------
            # Property category
            # ------------------------------------------------
            if rent_match:
                search_filter &= Q(
                    property_category_type__icontains="Rent"
                )

            elif buy_match:
                search_filter &= Q(
                    property_category_type__icontains="Buy"
                )

            elif pg_match:
                search_filter &= Q(
                    property_category_type__icontains="PG"
                )

            # ------------------------------------------------
            # Building type
            # ------------------------------------------------
            if commercial_match:
                search_filter &= Q(
                    building_type__icontains="Commercial"
                )

            elif residential_match:
                search_filter &= Q(
                    building_type__icontains="Residential"
                )

            # ------------------------------------------------
            # General text search
            # ------------------------------------------------
            if cleaned_query:

                words = [
                    word.strip()
                    for word in cleaned_query.split()
                    if len(word.strip()) >= 2
                ]

                for word in words:

                    word_filter = (
                        Q(property_name__icontains=word) |
                        Q(city_name__icontains=word) |
                        Q(address__icontains=word) |
                        Q(address_area__icontains=word) |
                        Q(property_type__icontains=word) |
                        Q(building_type__icontains=word) |
                        Q(property_category_type__icontains=word) |
                        Q(furnished_type__icontains=word) |
                        Q(area__icontains=word) |
                        Q(area_in__icontains=word)
                    )

                    search_filter &= word_filter

            # ------------------------------------------------
            # Apply query
            # ------------------------------------------------
            if search_filter:
                queryset = queryset.filter(
                    search_filter
                ).distinct()

            # ------------------------------------------------
            # Limit database results
            # ------------------------------------------------
            properties = queryset.order_by(
                "-_id"
            )[:30]

            suggestions = []
            seen = set()

            # ------------------------------------------------
            # Generate suggestions
            # ------------------------------------------------
            for property_obj in properties:

                property_name = getattr(
                    property_obj,
                    "property_name",
                    ""
                ) or ""

                property_type = getattr(
                    property_obj,
                    "property_type",
                    ""
                ) or ""

                bhk_type = getattr(
                    property_obj,
                    "bhk_type",
                    ""
                ) or ""

                city_name = getattr(
                    property_obj,
                    "city_name",
                    ""
                ) or ""

                property_category_type = getattr(
                    property_obj,
                    "property_category_type",
                    ""
                ) or ""

                building_type = getattr(
                    property_obj,
                    "building_type",
                    ""
                ) or ""

                # ------------------------------------------------
                # Create useful search labels
                # ------------------------------------------------

                generated_suggestions = []

                # Example:
                # 1 BHK Apartment For Rent
                if bhk_type and property_type and property_category_type:

                    generated_suggestions.append(
                        f"{bhk_type} "
                        f"{property_type} "
                        f"For {property_category_type}"
                    )

                # Example:
                # 1 BHK Apartment Mumbai
                if bhk_type and property_type and city_name:

                    generated_suggestions.append(
                        f"{bhk_type} "
                        f"{property_type} "
                        f"in {city_name}"
                    )

                # Property name
                if property_name:
                    generated_suggestions.append(
                        property_name
                    )

                # City
                if city_name and property_type:
                    generated_suggestions.append(
                        f"{property_type} in {city_name}"
                    )

                # Building type
                if building_type and city_name:
                    generated_suggestions.append(
                        f"{building_type} in {city_name}"
                    )

                # ------------------------------------------------
                # Add unique suggestions
                # ------------------------------------------------
                for text in generated_suggestions:

                    text = " ".join(
                        str(text).split()
                    ).strip()

                    if not text:
                        continue

                    key = text.lower()

                    if key in seen:
                        continue

                    seen.add(key)

                    suggestions.append({
                        "text": text,
                        "property_id": str(
                            property_obj._id
                        )
                    })

                    if len(suggestions) >= 10:
                        break

                if len(suggestions) >= 10:
                    break

            # ------------------------------------------------
            # Response
            # ------------------------------------------------
            return Response({
                "status": 1 if suggestions else 0,
                "message": (
                    "Suggestions fetched successfully."
                    if suggestions
                    else "No suggestions found."
                ),
                "data": suggestions
            }, status=status.HTTP_200_OK)

        except Exception as e:

            logger.exception(
                "Search suggestions API error"
            )

            return Response({
                "status": 0,
                "message": "Unable to fetch search suggestions.",
                "data": [],
                "error": str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# # ---------------------------------------------------------------
# # NEW: Predefined budget-label -> (min_price, max_price) mapping.
# # Values are in raw rupees (₹25 Lakh = 2500000, ₹1 Crore = 10000000).
# # This is a safety net in case the frontend ever sends the label
# # itself instead of computed numeric min_price/max_price.
# ---------------------------------------------------------------
BUDGET_RANGE_MAP = {
    "any budget": (None, None),
    "under ₹25 lakh": (0, 2500000),
    "₹25 lakh - ₹50 lakh": (2500000, 5000000),
    "₹50 lakh - ₹1 crore": (5000000, 10000000),
    "₹1 crore - ₹2 crore": (10000000, 20000000),
    "above ₹2 crore": (20000000, None),
}


# class FilterPropertyView(APIView):
#         pagination_class = PropertyPagination

#         def post(self, request, *args, **kwargs):
#             user_id = request.data.get('user_id')
#             customer_id = request.data.get('customer_id')
#             search_keyword = request.data.get('search_keyword', '').strip()

#             # ... (all your existing fields unchanged) ...

#             min_price = request.data.get('min_price')
#             max_price = request.data.get('max_price')

#             # ---------------------------------------------------------------
#             # NEW: Optional `budget` param support (fallback/safety net).
#             # If React sends a human-readable budget label instead of
#             # numeric min_price/max_price, map it here. Explicit
#             # min_price/max_price sent by the frontend always win.
#             # ---------------------------------------------------------------
#             budget = request.data.get('budget')
#             if budget:
#                 budget_key = str(budget).strip().lower()
#                 mapped_min, mapped_max = BUDGET_RANGE_MAP.get(budget_key, (None, None))
#                 if min_price in (None, ''):
#                     min_price = mapped_min
#                 if max_price in (None, ''):
#                     max_price = mapped_max

#             amenities = request.data.get('amenities')
#             # ... (rest of your existing fields unchanged) ...

#             try:
#                 queryset = Property.objects.filter(admin_approval__in=['Approved', 'Pending'], deleted_at__isnull=True)

#                 # ... (all your existing filter blocks unchanged — builder_name,
#                 # sub_sub_property_filter, office_type_filter, with_photo,
#                 # with_video, sharing_type, city_name, bhk_type, etc.) ...

#                 # ---------- PRICE FILTER IN PYTHON (UNCHANGED LOGIC) ----------
#                 if min_price or max_price:
#                     filtered_ids = []

#                     for prop in queryset:
#                         try:
#                             category = str(
#                                 prop.property_category_type or ""
#                             ).strip().lower()

#                             # Rent / PG / Co-Living properties use rent
#                             if (
#                                 category == "rent"
#                                 or "pg" in category
#                                 or "co-living" in category
#                                 or "coliving" in category
#                             ):
#                                 price_val = float(prop.rent or 0)
#                             else:
#                                 price_val = float(prop.property_price or 0)

#                             if (
#                                 (not min_price or price_val >= float(min_price))
#                                 and
#                                 (not max_price or price_val <= float(max_price))
#                             ):
#                                 filtered_ids.append(prop._id)

#                         except (TypeError, ValueError):
#                             continue

#                     queryset = queryset.filter(_id__in=filtered_ids)

#                 # ... (rest of view: sorting, pagination — UNCHANGED) ...

#             except Exception as e:
#                 logger.exception("Property filter API error")
#                 return Response({
#                     "status": 0,
#                     "message": "Unable to filter properties.",
#                     "data": [],
#                     "error": str(e),
#                 }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

# ------------------------------------------------------------------------------------------------
# Redis cache for the public offers list (additive; the original view code above is unchanged and
# is still what produces every response). Fail-open: no Redis = identical behaviour to before.
# ------------------------------------------------------------------------------------------------
from . import redis_cache as _rc
import json as _json
import os as _os

_orig_get_offer_post = GetOfferAPIView.post


def _cached_get_offer_post(self, request, *args, **kwargs):
    d = request.data
    # Cache only the anonymous/public listing; owner-specific lists (user_id) always hit the database.
    if d.get('user_id') or d.get('viewer_id'):
        return _orig_get_offer_post(self, request, *args, **kwargs)
    ttl = int(_os.environ.get('OFFERS_CACHE_TTL_SECONDS') or 30)
    key = 'ag:offers:list:v%s:%s' % (_rc.version('offers'), _json.dumps(
        [d.get('search') or '', str(d.get('page', 1)), str(d.get('page_size', '')), str(d.get('placement') or '')]))
    hit = _rc.get_json(key)
    if hit is not None:
        return Response(hit)
    resp = _orig_get_offer_post(self, request, *args, **kwargs)
    if resp.status_code == 200:
        _rc.set_json(key, resp.data, ttl)
    return resp


GetOfferAPIView.post = _cached_get_offer_post


def _bump_offers_after(fn):
    def wrapper(self, request, *args, **kwargs):
        resp = fn(self, request, *args, **kwargs)
        if getattr(resp, 'status_code', 500) < 400:
            _rc.bump('offers')
        return resp
    wrapper.__name__ = fn.__name__
    return wrapper


for _cls, _m in ((AddOfferAPIView, 'post'), (UpdateOfferAPIView, 'post'), (DeleteOfferAPIView, 'delete'), (DeletePropertyView, 'delete')):
    setattr(_cls, _m, _bump_offers_after(getattr(_cls, _m)))


# ------------------------------------------------------------------------------------------------
# Redis cache for the two slow public listing endpoints (get_home_data, filter_property).
# Perf audit 2026-11-24: each call issued 160 / 43 djongo queries (every ORM call is SQL->Mongo translated, ~15-35 ms each).
# Additive and fail-open like the offers cache above: the original view code still produces every response; no Redis = old behaviour.
#  * The key contains the whole request body (so user_id, city, page, filters are all part of it): one user never sees another's
#    is_favorite / recommendations, and nothing authorization-dependent is shared (these endpoints take user_id from the body).
#  * Only HTTP 200 responses are stored. Stored JSON is produced with DRF's own encoder, so a cache hit renders exactly like a miss.
#  * Invalidation: any save/delete of the models these responses are built from bumps the shared 'catalog' version (works across
#    every process that shares Redis); the TTL (CATALOG_CACHE_TTL_SECONDS, default 60) bounds anything written outside the ORM.
#  * Stampede guard: one worker computes a missing key while the others in that process wait, then read the stored value.
# ------------------------------------------------------------------------------------------------
import hashlib as _hashlib
import threading as _threading

from django.db.models.signals import post_delete as _post_delete, post_save as _post_save
from rest_framework.utils.encoders import JSONEncoder as _DRFJSONEncoder

_catalog_locks = {}
_catalog_locks_guard = _threading.Lock()


def _catalog_lock(key):
    with _catalog_locks_guard:
        if len(_catalog_locks) > 2000:
            _catalog_locks.clear()
        return _catalog_locks.setdefault(key, _threading.Lock())


def _catalog_cached(endpoint, original):
    def wrapper(self, request, *args, **kwargs):
        try:
            body = _json.dumps(request.data, sort_keys=True, default=str)
        except Exception:
            return original(self, request, *args, **kwargs)
        ttl = int(_os.environ.get('CATALOG_CACHE_TTL_SECONDS') or 60)
        key = 'ag:catalog:%s:v%s:%s' % (endpoint, _rc.version('catalog'), _hashlib.sha1(body.encode('utf-8')).hexdigest())
        hit = _rc.get_json(key)
        if hit is not None:
            return Response(hit)
        with _catalog_lock(key):
            hit = _rc.get_json(key)
            if hit is not None:
                return Response(hit)
            resp = original(self, request, *args, **kwargs)
            if resp.status_code == 200:
                try:
                    _rc.set_json(key, _json.loads(_json.dumps(resp.data, cls=_DRFJSONEncoder)), ttl)
                except Exception:
                    pass
            return resp
    wrapper.__name__ = original.__name__
    return wrapper


GetDashboardCombinedAPIView.post = _catalog_cached('home', GetDashboardCombinedAPIView.post)
FilterPropertyView.post = _catalog_cached('filter', FilterPropertyView.post)


def _bump_catalog(sender=None, **kwargs):
    _rc.bump('catalog')


for _m in (Property, Project, ProjectProperty, PropertyImage, ProjectImage, Offer, PlanPurchase, User,
           Favorite, FavoriteProjects, UserSearch):
    _post_save.connect(_bump_catalog, sender=_m, weak=False, dispatch_uid='ag_catalog_save_%s' % _m.__name__)
    _post_delete.connect(_bump_catalog, sender=_m, weak=False, dispatch_uid='ag_catalog_del_%s' % _m.__name__)
SearchLocationView.post = _catalog_cached('searchloc', SearchLocationView.post)
