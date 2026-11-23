from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from django.contrib.auth import authenticate
from .serializers import AreaSerializer, CustomerSerializer, FeedbackSerializer, LoginSerializer, PropertySerializer1,InquirySerializer, NotificationSerializer, PropertySerializer2, PropertySerializer3, PropertyTransactionSerializer
from .models import Area, Feedback, LoginRecord, City, Property1, PropertyDetail,Inquiry, Notification
from .serializers import UserProfileSerializer, ChangePasswordSerializer, CitySerializer
from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework import status
from django.contrib.auth import update_session_auth_hash
import logging
from bson import ObjectId
from rest_framework.exceptions import NotFound
from rest_framework.decorators import action
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.views import View
from xhtml2pdf import pisa
from .models import PropertyTransaction
from rest_framework.views import APIView
from datetime import datetime, timedelta,time,date
from collections import Counter
from django.db.models import Count
from django.utils.dateparse import parse_date
from dateutil.relativedelta import relativedelta
from django.db.models import Q

from dateutil.parser import parse


# firebase notification 
from .firebase_helper import send_push_notification

# Plans model and serializer
from RealEstateApp_Api.serializers import PlansSerializer
from RealEstateApp_Api.models import SubscriptionPlan

# Users model and serializer
from RealEstateApp_Api.serializers import UserSerializer
from RealEstateApp_Api.models import User as Customer

# Developer model and serializer
from RealEstateApp_Api.serializers import DevelopersSerializer
from RealEstateApp_Api.models import TopDevelopers

# Notifications model and serializer
from RealEstateApp_Api.serializers import NotificationsSerializer
from RealEstateApp_Api.models import Notifications

# enquiry model and serializer
from RealEstateApp_Api.serializers import PropertyEnquirySerializer
from RealEstateApp_Api.models import PropertyEnquiry

# feedback model and serializer
from RealEstateApp_Api.serializers import FeedbackSerializer
from RealEstateApp_Api.models import Feedback

# plan model and serializer
from RealEstateApp_Api.serializers import PlanPurchaseSerializer
from RealEstateApp_Api.models import PlanPurchase

# property model and serializer
from RealEstateApp_Api.models import Property

# property model and serializer
from RealEstateApp_Api.models import Project
from RealEstateApp_Api.serializers import ProjectSerializer

# activity model and serializer
from RealEstateApp_Api.serializers import ActivitySerializer
from RealEstateApp_Api.models import Activity

# Offer model and serializer
from RealEstateApp_Api.serializers import OfferPropertySerializer
from RealEstateApp_Api.serializers import PropertySerializer
from RealEstateApp_Api.models import Offer

# Dynamic Pricing Keys
from .serializers import DynamicPricingKeysSerializer
from .models import DynamicPricingKeys

# Legals model and serializer
from RealEstateApp_Api.serializers import AboutUsSerializer, TermConditionSerializer, PrivacyPolicySerializer, FAQSerializer
from RealEstateApp_Api.models import AboutUs, PrivacyPolicy, TermCondition, FAQ


class LoginView(generics.GenericAPIView):
    # permission_classes = [AllowAny]
    serializer_class = LoginSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        username = serializer.validated_data['username']
        password = serializer.validated_data['password']
        
        # Authenticate user
        user = authenticate(username=username, password=password)

        if user:
            # Create or get token
            token, created = Token.objects.get_or_create(user=user)

            # Record the login
            ip_address = request.META.get('REMOTE_ADDR')
            LoginRecord.objects.create(user=user, login_time=timezone.now(), ip_address=ip_address)

            return Response({"token": token.key})

        return Response({"error": "Invalid Credentials"}, status=status.HTTP_400_BAD_REQUEST)

logger = logging.getLogger(__name__)

class UserProfileView(generics.RetrieveUpdateAPIView):
    queryset = User.objects.all()
    serializer_class = UserProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user

    def put(self, request, *args, **kwargs):
        logger.debug('User Profile Update Request: %s', request.data)
        return super().put(request, *args, **kwargs)

class LogoutView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        request.user.auth_token.delete()  # Delete the user's token
        return Response({"message": "Logged out successfully"}, status=200)

class ChangePasswordView(generics.UpdateAPIView):
    serializer_class = ChangePasswordSerializer
    model = User
    permission_classes = (IsAuthenticated,)

    def get_object(self, queryset=None):
        return self.request.user

    def update(self, request, *args, **kwargs):
        self.object = self.get_object()
        serializer = self.get_serializer(data=request.data)

        if serializer.is_valid():
            # Check old password
            if not self.object.check_password(serializer.data.get("old_password")):
                return Response({"old_password": ["Wrong password."]}, status=status.HTTP_400_BAD_REQUEST)
            
            # set_password also hashes the password that the user will get
            self.object.set_password(serializer.data.get("new_password"))
            self.object.save()

            update_session_auth_hash(request, self.object)  # Important!

            return Response({"detail": "Password has been changed successfully"}, status=status.HTTP_200_OK)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)







class PropertyAddViewSet(viewsets.ModelViewSet):
    queryset = Property.objects.all()
    serializer_class = PropertySerializer
    permission_classes = [permissions.AllowAny]

    def retrieve(self, request, pk=None):
        try:
            plan = Property.objects.get(pk=ObjectId(pk))
        except Property.DoesNotExist:
            return Response({"detail": "No Property matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(plan)
        return Response(serializer.data)

    def update(self, request, pk=None):
        try:
            plan = Property.objects.get(pk=ObjectId(pk))
        except Property.DoesNotExist:
            return Response({"detail": "No Property matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(plan, data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def partial_update(self, request, pk=None):
        try:
            plan = Property.objects.get(pk=ObjectId(pk))
        except Property.DoesNotExist:
            return Response({"detail": "No Property matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(plan, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def destroy(self, request, pk=None):
        try:
            plan = Property.objects.get(pk=ObjectId(pk))
            plan.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Property.DoesNotExist:
            return Response({"detail": "No Property matches the given query."}, status=status.HTTP_404_NOT_FOUND)

class CityViewSet(viewsets.ModelViewSet):
    queryset = City.objects.all()
    serializer_class = CitySerializer
    permission_classes = [permissions.AllowAny]

    def retrieve(self, request, pk=None):
        try:
            city_instance = City.objects.get(pk=ObjectId(pk))
        except City.DoesNotExist:
            return Response({"detail": "No City matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(city_instance)
        return Response(serializer.data)

    def update(self, request, pk=None):
        try:
            city_instance = City.objects.get(pk=ObjectId(pk))
        except City.DoesNotExist:
            return Response({"detail": "No City matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(city_instance, data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def partial_update(self, request, pk=None):
        try:
            city_instance = City.objects.get(pk=ObjectId(pk))
        except City.DoesNotExist:
            return Response({"detail": "No City matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(city_instance, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def destroy(self, request, pk=None):
        try:
            city_instance = City.objects.get(pk=ObjectId(pk))
            city_instance.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        except City.DoesNotExist:
            return Response({"detail": "No City matches the given query."}, status=status.HTTP_404_NOT_FOUND)



class PropertyViewSet(viewsets.ModelViewSet):
    queryset = PropertyDetail.objects.all()
    serializer_class = PropertySerializer1
    permission_classes = [permissions.AllowAny]

    def retrieve(self, request, pk=None):
        
        try:
            
            plan = PropertyDetail.objects.get(_id=ObjectId(pk))
        except PropertyDetail.DoesNotExist:
           
            return Response({"detail": "No Property matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(plan)
        return Response(serializer.data)

    def update(self, request, pk=None):
       
        try:
            plan = PropertyDetail.objects.get(_id=ObjectId(pk))
        except PropertyDetail.DoesNotExist:
            
            return Response({"detail": "No Property matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(plan, data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def partial_update(self, request, pk=None):
        
        try:
            plan = PropertyDetail.objects.get(_id=ObjectId(pk))
        except PropertyDetail.DoesNotExist:
            
            return Response({"detail": "No Property matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(plan, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def destroy(self, request, pk=None):
        
        try:
            plan = PropertyDetail.objects.get(_id=ObjectId(pk))
            plan.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        except PropertyDetail.DoesNotExist:
            
            return Response({"detail": "No Property matches the given query."}, status=status.HTTP_404_NOT_FOUND)









class CustomerViewSet(viewsets.ModelViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
    permission_classes = [permissions.AllowAny]

    def retrieve(self, request, pk=None):
        try:
            customer = Customer.objects.get(pk=ObjectId(pk))
        except Customer.DoesNotExist:
            return Response({"detail": "No Customer matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(customer)
        return Response(serializer.data)

    def update(self, request, pk=None):
        try:
            customer = Customer.objects.get(pk=ObjectId(pk))
        except Customer.DoesNotExist:
            return Response({"detail": "No Customer matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(customer, data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def partial_update(self, request, pk=None):
        try:
            customer = Customer.objects.get(pk=ObjectId(pk))
        except Customer.DoesNotExist:
            return Response({"detail": "No Customer matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(customer, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def destroy(self, request, pk=None):
        try:
            customer = Customer.objects.get(pk=ObjectId(pk))
            customer.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Customer.DoesNotExist:
            return Response({"detail": "No Customer matches the given query."}, status=status.HTTP_404_NOT_FOUND)   






class InquiryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Inquiry.objects.all()
    serializer_class = InquirySerializer
    permission_classes = [permissions.AllowAny]  # Adjust permissions as needed

    def retrieve(self, request, pk=None):
        try:
            inquiry = Inquiry.objects.get(pk=pk)
        except Inquiry.DoesNotExist:
            return Response({"detail": "No Inquiry matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(inquiry)
        return Response(serializer.data)            
    






class NotificationViewSet(viewsets.ModelViewSet):
    queryset = Notification.objects.all()
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    @action(detail=False, methods=['get'])
    def list_notifications(self, request):
        queryset = self.get_queryset()
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def retrieve_notification(self, request, pk=None):
        notification = self.get_object()
        serializer = self.get_serializer(notification)
        return Response(serializer.data)

    @action(detail=False, methods=['post'])
    def create_notification(self, request):
        serializer = self.get_serializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=201)
        return Response(serializer.errors, status=400)







class TopPropertyViewSet(viewsets.ModelViewSet):
    queryset = PropertyDetail.objects.all()
    serializer_class = PropertySerializer2
    permission_classes = [permissions.IsAuthenticated]  # Adjust permissions as needed

    def retrieve(self, request, pk=None):
        try:
            plan = PropertyDetail.objects.get(pk=ObjectId(pk))
        except PropertyDetail.DoesNotExist:
            return Response({"detail": "No Property matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(plan)
        return Response(serializer.data)

    def update(self, request, pk=None):
        try:
            plan = PropertyDetail.objects.get(pk=ObjectId(pk))
        except PropertyDetail.DoesNotExist:
            return Response({"detail": "No Property matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(plan, data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def partial_update(self, request, pk=None):
        try:
            plan = PropertyDetail.objects.get(pk=ObjectId(pk))
        except PropertyDetail.DoesNotExist:
            return Response({"detail": "No Property matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(plan, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def destroy(self, request, pk=None):
        try:
            plan = PropertyDetail.objects.get(pk=ObjectId(pk))
            plan.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        except PropertyDetail.DoesNotExist:
            return Response({"detail": "No Property matches the given query."}, status=status.HTTP_404_NOT_FOUND)




class AreaViewSet(viewsets.ViewSet):
    """
    A simple ViewSet for CRUD operations on Areas.
    """

    def list(self, request):
        areas = Area.objects.all()
        serializer = AreaSerializer(areas, many=True)
        return Response(serializer.data)

    def create(self, request):
        serializer = AreaSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def retrieve(self, request, pk=None):
        area = get_object_or_404(Area, _id=ObjectId(pk))
        serializer = AreaSerializer(area)
        return Response(serializer.data)

    def update(self, request, pk=None):
        area = get_object_or_404(Area, _id=ObjectId(pk))
        serializer = AreaSerializer(area, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def destroy(self, request, pk=None):
        area = get_object_or_404(Area, _id=ObjectId(pk))
        area.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)



class TopPropertyViewSet1(viewsets.ReadOnlyModelViewSet):
    queryset = PropertyDetail.objects.filter(available_status='Sold')
    serializer_class = PropertySerializer2


class FeedbackViewSet(viewsets.ModelViewSet):
    queryset = Feedback.objects.all()
    serializer_class = FeedbackSerializer
    permission_classes = [permissions.IsAuthenticated]  # Adjust permissions as needed

    def retrieve(self, request, pk=None):
        try:
            feedback_instance = Feedback.objects.get(pk=ObjectId(pk))
        except Feedback.DoesNotExist:
            return Response({"detail": "No Feedback matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(feedback_instance)
        return Response(serializer.data)

    def update(self, request, pk=None):
        try:
            feedback_instance = Feedback.objects.get(pk=ObjectId(pk))
        except Feedback.DoesNotExist:
            return Response({"detail": "No Feedback matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(feedback_instance, data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def partial_update(self, request, pk=None):
        try:
            feedback_instance = Feedback.objects.get(pk=ObjectId(pk))
        except Feedback.DoesNotExist:
            return Response({"detail": "No Feedback matches the given query."}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(feedback_instance, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def destroy(self, request, pk=None):
        try:
            feedback_instance = Feedback.objects.get(pk=ObjectId(pk))
            feedback_instance.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Feedback.DoesNotExist:
            return Response({"detail": "No Feedback matches the given query."}, status=status.HTTP_404_NOT_FOUND)


class GenerateInvoiceView(viewsets.ModelViewSet):
    queryset = PropertyTransaction.objects.all()
    serializer_class = PropertyTransactionSerializer

    @action(detail=True, methods=['get'], url_path='generate_pdf')
    def generate_pdf(self, request, *args, **kwargs):
        _id = kwargs.get('_id')  # URL kwargs ?? ID ??????? ????

        
        try:
            transaction = PropertyTransaction.objects.get(pk=_id)  # Use 'pk' to get the transaction
        except PropertyTransaction.DoesNotExist:
            return HttpResponse('Transaction not found', status=404)

        context = {'transaction': transaction}
        html = render_to_string('invoice_template.html', context)

        response = HttpResponse(content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename=invoice_{_id}.pdf'

        pisa_status = pisa.CreatePDF(html, dest=response)
        if pisa_status.err:
            return HttpResponse(f'We had some errors <pre>{html}</pre>')
        return response
    

class PropertyViewSet3(viewsets.ModelViewSet):
    queryset = Property1.objects.all()
    serializer_class = PropertySerializer3 


# ------------------------------------------------------------------------------------------------
# --------------------------------- Subscription plans api's --------------------------------- #
# ------------------------------------------------------------------------------------------------

# Add plan 
class AddSubscriptionPlan(generics.CreateAPIView):
    
    serializer_class = PlansSerializer
 
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data = request.data)
        if serializer.is_valid():
            serializer.save()

            return Response({
                'status': '1', 
                'msg': 'Plan added successfully!', 
                'data': serializer.data
            }, status=status.HTTP_201_CREATED)

        # If not found any data
        return Response({
            'status': '0', 
            'msg': 'Error while adding plan', 
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST) 



# Get plan details
class GetSubscriptionPlanDetails(APIView):

    def post(self, request):
        plan_id = request.data.get('plan_id')
        
        if not plan_id:

            return Response({
                "status": 0, 
                "msg": "Plan ID is required"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # MongoDB ObjectId
        try:

            if not ObjectId.is_valid(plan_id):
                raise ValueError

        except (ValueError, TypeError):

            return Response({
                "status": 0, 
                "msg": "Plan ID is not valid"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:

            plan = SubscriptionPlan.objects.get(_id = ObjectId(plan_id))

        except SubscriptionPlan.DoesNotExist:

            return Response({
                "status": 0, 
                "msg": "Plan not found"
            }, status=status.HTTP_404_NOT_FOUND)

        # Serialize the plan object
        serializer = PlansSerializer(plan)

        return Response({
            "status": 1, 
            "msg": "Plan details fetched successfully!", 
            "data": serializer.data
        }, status=status.HTTP_200_OK)



# Get plans
class GetSubscriptionPlans(APIView):
    def get(self, request):
        try:
            plans = SubscriptionPlan.objects.all() 

            # Serialize the plan object
            serializer = PlansSerializer(plans, many = True)

            if plans:

                return Response({
                    "status": 1, 
                    "msg": "Plans fetched successfully!", 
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



# Update plan
class UpdateSubscriptionPlan(APIView):

    def post(self, request):
        plan_id = request.data.get('plan_id')
        
        if not plan_id:

            return Response({
                "status": 0, 
                "msg": "Plan ID is required"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # MongoDB ObjectId
        try:
            if not ObjectId.is_valid(plan_id):
                raise ValueError

        except (ValueError, TypeError):

            return Response({
                "status": 0, 
                "msg": "Plan ID is not valid"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            plan = SubscriptionPlan.objects.get(_id = ObjectId(plan_id))
        except SubscriptionPlan.DoesNotExist:

            return Response({
                "status": 0, 
                "msg": "Plan not found"
            }, status=status.HTTP_404_NOT_FOUND)

        # Update fields
        if 'plan_image' in request.FILES:
            plan.plan_image = request.FILES['plan_image']

        plan.plan_name = request.data.get('plan_name', plan.plan_name)
        plan.category_type = request.data.get('category_type', plan.category_type)
        plan.features = request.data.get('features', plan.features)
                # Price and offer
        plan_price = request.data.get('plan_price')
        offer_percentage = request.data.get('offer_percentage')

        if plan_price is not None:
            try:
                plan.plan_price = float(plan_price)
            except ValueError:
                return Response({
                    "status": 0,
                    "msg": "Invalid plan_price format"
                }, status=status.HTTP_400_BAD_REQUEST)

        if offer_percentage is not None:
            try:
                plan.offer_percentage = float(offer_percentage)
            except ValueError:
                return Response({
                    "status": 0,
                    "msg": "Invalid offer_percentage format"
                }, status=status.HTTP_400_BAD_REQUEST)

        # Calculate final_price if either changed
        if plan_price is not None or offer_percentage is not None:
            discount = plan.plan_price * (plan.offer_percentage / 100)
            plan.final_price = round(plan.plan_price - discount, 2)

        plan.validity = request.data.get('validity', plan.validity)
        plan.validity_unit = request.data.get('validity_unit', plan.validity_unit)
        plan.description = request.data.get('description', plan.description)
        plan.no_of_units = request.data.get('no_of_units', plan.no_of_units)
        plan.status = request.data.get('status', plan.status)
      
        # Save the updated plan
        plan.save()

        return Response({
            "status": 1,
            "msg": "Plan updated successfully!"
        }, status = status.HTTP_200_OK)



# Delete plan
class DeleteSubscriptionPlan(APIView):
    def delete(self, request, *args, **kwargs):
        plan_id = request.data.get('plan_id')
        
        if not plan_id:

            return Response({
                "status": 0, 
                "msg": "Plan ID is required"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # MongoDB ObjectId
        try:
            if not ObjectId.is_valid(plan_id):
                raise ValueError

        except (ValueError, TypeError):

            return Response({
                "status": 0, 
                "msg": "Plan ID is not valid"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            plan = SubscriptionPlan.objects.get(_id = ObjectId(plan_id))

        except SubscriptionPlan.DoesNotExist:

            return Response({
                "status": 0, 
                "msg": "Plan not found"
            }, status=status.HTTP_404_NOT_FOUND)

        # Check if there are active plans associated with this plan_id
        active_plan_count = PlanPurchase.objects.filter(plan_auto_id=ObjectId(plan_id), plan_status='Active').count()
        if active_plan_count > 0:
            return Response({
                "status": 0,
                "msg": "Cannot delete the plan as it has associated active purchases."
            }, status=status.HTTP_400_BAD_REQUEST)
        
        plan.delete()

        return Response({
            "status": 1, 
            "msg": "Plan deleted successfully!"
        }, status=status.HTTP_200_OK)


# ------------------------------------------------------------------------------------------------
# --------------------------------- Customer details api's --------------------------------- #
# ------------------------------------------------------------------------------------------------


# Get Users
class GetUsers(APIView):
    def post(self, request):
        user_type = request.data.get('user_type')
        filter_by_status = request.data.get('filter_by_status')  # NEW LINE

        try:
            if user_type:
                users = Customer.objects.filter(user_type=user_type).filter(
                    Q(status='Active') | Q(status='Verified')
                ).order_by('-_id')
            else:
                users = Customer.objects.all().order_by('-_id')

            # Apply filter_by_status if provided
            if filter_by_status:
                status_value = filter_by_status.lower()
                if status_value == "verified":
                    users = users.filter(status__iexact="Verified")
                elif status_value == "unverified":
                    users = users.filter(status__iexact="Unverified")
                elif status_value == "blocked":
                    users = users.filter(Q(status__iexact="Blocked") | Q(status__iexact="Block"))
                else:
                    return Response({
                        "status": 0,
                        "msg": "Invalid filter_by_status value"
                    }, status=status.HTTP_400_BAD_REQUEST)

            # Serialize the user object
            serializer = UserSerializer(users, many=True)
            if users:
                return Response({
                    "status": 1,
                    "msg": "Users fetched successfully!",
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


# Update User status
class UpdateUserStatus(APIView):

    def post(self, request):
        user_id = request.data.get('user_id')
        
        if not user_id:

            return Response({
                "status": 0, 
                "msg": "User ID is required"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # MongoDB ObjectId
        try:
            if not ObjectId.is_valid(user_id):
                raise ValueError

        except (ValueError, TypeError):

            return Response({
                "status": 0, 
                "msg": "User ID is not valid"
            }, status = status.HTTP_400_BAD_REQUEST)
        
        try:
            user = Customer.objects.get(_id = ObjectId(user_id))
        except Customer.DoesNotExist:

            return Response({
                "status": 0, 
                "msg": "User not found"
            }, status = status.HTTP_404_NOT_FOUND)

        # Update fields
        user.status = request.data.get('status', user.status)
      
        # Save the updated plan
        user.save()

        return Response({
            "status": 1,
            "msg": "User status updated successfully!"
        }, status = status.HTTP_200_OK)


# ------------------------------------------------------------------------------------------------
# --------------------------------- Legals api's --------------------------------- #
# ------------------------------------------------------------------------------------------------

# Add About Us 
class AddAboutUs(generics.CreateAPIView):
    
    serializer_class = AboutUsSerializer
 
    def post(self, request, *args, **kwargs):

        about_id = request.data.get('about_id')
        serializer = self.get_serializer(data = request.data)

        if about_id:

            # MongoDB ObjectId
            try:
                if not ObjectId.is_valid(about_id):
                    raise ValueError

            except (ValueError, TypeError):

                return Response({
                    "status": 0, 
                    "msg": "The provided ID is not valid"
                }, status=status.HTTP_400_BAD_REQUEST)

            try:
                aboutObj = AboutUs.objects.get(_id = ObjectId(about_id))

            except AboutUs.DoesNotExist:

                return Response({
                    "status": 0, 
                    "msg": "Something went wrong!"
                }, status=status.HTTP_404_NOT_FOUND)

            # Update fields
            aboutObj.content = request.data.get('content', aboutObj.content)
        
            # Save the updated about
            aboutObj.save()

            return Response({
                "status": 1,
                "msg": "About us updated successfully!"
            }, status = status.HTTP_200_OK)
            
        # Add new if not exist
        if serializer.is_valid():
            
            aboutObj = AboutUs() 
            aboutObj.content = request.data.get('content', aboutObj.content)

            # Save the AboutUs object
            aboutObj.save()

            # Serialize the saved object to ensure correct response
            response_serializer = self.get_serializer(aboutObj)

            # Return the successful response with serialized data
            return Response({
                'status': '1',
                'msg': 'About Us added successfully!',
                'data': response_serializer.data 
            }, status=status.HTTP_201_CREATED)
        
        # If data is not valid, return the error response
        return Response({
            'status': '0',
            'msg': 'Error while adding About Us',
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)



# Add Terms and Conditions
class AddTermCondition(generics.CreateAPIView):
    
    serializer_class = TermConditionSerializer
 
    def post(self, request, *args, **kwargs):

        term_id = request.data.get('term_id')
        serializer = self.get_serializer(data = request.data)

        if term_id:

            # MongoDB ObjectId
            try:
                if not ObjectId.is_valid(term_id):
                    raise ValueError

            except (ValueError, TypeError):

                return Response({
                    "status": 0, 
                    "msg": "The provided ID is not valid"
                }, status=status.HTTP_400_BAD_REQUEST)

            try:
                termObj = TermCondition.objects.get(_id = ObjectId(term_id))

            except TermCondition.DoesNotExist:

                return Response({
                    "status": 0, 
                    "msg": "Something went wrong!"
                }, status=status.HTTP_404_NOT_FOUND)

            # Update fields
            termObj.content = request.data.get('content', termObj.content)
        
            # Save the updated term
            termObj.save()

            return Response({
                "status": 1,
                "msg": "Terms and Conditions updated successfully!"
            }, status = status.HTTP_200_OK)
            
        # Add new if not exist
        if serializer.is_valid():
            
            termObj = TermCondition() 
            termObj.content = request.data.get('content', termObj.content)

            # Save the termObj object
            termObj.save()

            # Serialize the saved object to ensure correct response
            response_serializer = self.get_serializer(termObj)

            # Return the successful response with serialized data
            return Response({
                'status': '1',
                'msg': 'Terms and Conditions added successfully!',
                'data': response_serializer.data 
            }, status=status.HTTP_201_CREATED)
        
        # If data is not valid, return the error response
        return Response({
            'status': '0',
            'msg': 'Error while adding Terms and Conditions',
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)



# Add Privacy and Policies
class AddPrivacyPolicy(generics.CreateAPIView):
    
    serializer_class = PrivacyPolicySerializer
 
    def post(self, request, *args, **kwargs):

        privacy_id = request.data.get('privacy_id')
        serializer = self.get_serializer(data = request.data)

        if privacy_id:

            # MongoDB ObjectId
            try:
                if not ObjectId.is_valid(privacy_id):
                    raise ValueError

            except (ValueError, TypeError):

                return Response({
                    "status": 0, 
                    "msg": "The provided ID is not valid"
                }, status=status.HTTP_400_BAD_REQUEST)

            try:
                privacyObj = PrivacyPolicy.objects.get(_id = ObjectId(privacy_id))

            except PrivacyPolicy.DoesNotExist:

                return Response({
                    "status": 0, 
                    "msg": "Something went wrong!"
                }, status=status.HTTP_404_NOT_FOUND)

            # Update fields
            privacyObj.content = request.data.get('content', privacyObj.content)
        
            # Save the updated privacy
            privacyObj.save()

            return Response({
                "status": 1,
                "msg": "Privacy updated successfully!"
            }, status = status.HTTP_200_OK)
            
        # Add new if not exist
        if serializer.is_valid():
            
            privacyObj = PrivacyPolicy() 
            privacyObj.content = request.data.get('content', privacyObj.content)

            # Save the privacyObj object
            privacyObj.save()

            # Serialize the saved object to ensure correct response
            response_serializer = self.get_serializer(privacyObj)

            # Return the successful response with serialized data
            return Response({
                'status': '1',
                'msg': 'Privacy added successfully!',
                'data': response_serializer.data 
            }, status=status.HTTP_201_CREATED)
        
        # If data is not valid, return the error response
        return Response({
            'status': '0',
            'msg': 'Error while adding Privacy',
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)



# Add FAQ's
class AddFaqs(generics.CreateAPIView):
    
    serializer_class = FAQSerializer
 
    def post(self, request, *args, **kwargs):

        faq_id = request.data.get('faq_id')
        serializer = self.get_serializer(data = request.data)

        if faq_id:

            # MongoDB ObjectId
            try:
                if not ObjectId.is_valid(faq_id):
                    raise ValueError

            except (ValueError, TypeError):

                return Response({
                    "status": 0, 
                    "msg": "The provided ID is not valid"
                }, status=status.HTTP_400_BAD_REQUEST)

            try:
                faqObj = FAQ.objects.get(_id = ObjectId(faq_id))

            except FAQ.DoesNotExist:

                return Response({
                    "status": 0, 
                    "msg": "Something went wrong!"
                }, status=status.HTTP_404_NOT_FOUND)

            # Update fields
            faqObj.content = request.data.get('content', faqObj.content)
        
            # Save the updated faq
            faqObj.save()

            return Response({
                "status": 1,
                "msg": "FAQ's updated successfully!"
            }, status = status.HTTP_200_OK)
            
        # Add new if not exist
        if serializer.is_valid():
            
            faqObj = FAQ() 
            faqObj.content = request.data.get('content', faqObj.content)

            # Save the faqObj object
            faqObj.save()

            # Serialize the saved object to ensure correct response
            response_serializer = self.get_serializer(faqObj)

            # Return the successful response with serialized data
            return Response({
                'status': '1',
                'msg': 'FAQ\'s added successfully!',
                'data': response_serializer.data 
            }, status=status.HTTP_201_CREATED)
        
        # If data is not valid, return the error response
        return Response({
            'status': '0',
            'msg': 'Error while adding FAQ\'s',
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)


# Get Developers
class GetDevelopers(APIView):
    def get(self, request):

        try:

            developer = TopDevelopers.objects.all().order_by('-_id')

            # Serialize the developer object
            serializer = DevelopersSerializer(developer, many = True)
            if developer:

                return Response({
                    "status": 1, 
                    "msg": "data fetched successfully!", 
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



# Update Developer status
class UpdateDeveloperStatus(APIView):

    def post(self, request):
        user_id = request.data.get('user_id')
        
        if not user_id:
            return Response({
                "status": 0, 
                "msg": "Developer ID is required"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            if not ObjectId.is_valid(user_id):
                raise ValueError
        except (ValueError, TypeError):
            return Response({
                "status": 0, 
                "msg": "Developer ID is not valid"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            developer = TopDevelopers.objects.get(_id=ObjectId(user_id))
        except TopDevelopers.DoesNotExist:
            return Response({
                "status": 0, 
                "msg": "Developer not found"
            }, status=status.HTTP_404_NOT_FOUND)

        # Update fields
        approval_status = request.data.get('approval_status', developer.approval_status)
        developer.approval_status = approval_status
        developer.priority_count = request.data.get('priority_count', developer.priority_count)
        developer.save()

        # Send notifications
        if approval_status == "Approved":
            try:
                user = Customer.objects.get(_id=ObjectId(developer.user_id))
                user_city = user.city

                users_in_same_city = Customer.objects.filter(city=user_city)

                for user_in_city in users_in_same_city:
                    if user_in_city.token:
                        try:
                            send_push_notification(
                                str(user_in_city.token),
                                "New Developer Alert!",
                                "A top developer is now available in your city. Explore their profile and services today!"
                            )
                        except OSError as e:
                            print(f"Push notification failed for {user_in_city.id}: {e}")
                        except Exception as e:
                            print(f"Push notification error for {user_in_city.id}: {e}")

            except Customer.DoesNotExist:
                return Response({
                    "status": 0,
                    "msg": "User associated with the developer not found"
                }, status=status.HTTP_404_NOT_FOUND)

        elif approval_status == "Disapproved":
            try:
                developer_user = Customer.objects.get(_id=ObjectId(developer.user_id))
                if developer_user.token:
                    try:
                        send_push_notification(
                            str(developer_user.token),
                            "Developer Profile Disapproved",
                            "Unfortunately, your developer profile has been disapproved. Please contact support for more details."
                        )
                    except OSError as e:
                        return Response({
                            "status": 0,
                            "msg": f"Push notification failed: {str(e)}"
                        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
                    except Exception as e:
                        return Response({
                            "status": 0,
                            "msg": f"Push notification failed: {str(e)}"
                        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            except Customer.DoesNotExist:
                return Response({
                    "status": 0,
                    "msg": "User associated with the developer not found"
                }, status=status.HTTP_404_NOT_FOUND)

        return Response({
            "status": 1,
            "msg": "Status updated successfully!"
        }, status=status.HTTP_200_OK)


#notifications
class SendNotifications(APIView):
    def post(self, request):
        try:
            serializer = NotificationsSerializer(data=request.data)
            if serializer.is_valid():
                notification = serializer.save()

                # Split the `send_to` field into a list of values
                send_to_values = notification.send_to.split('|')

                # Fetch users whose `user_type` matches any of the `send_to` values
                target_users = Customer.objects.filter(user_type__in=send_to_values)

                if not target_users:
                    return Response({
                        "status": 0,
                        "msg": "No users found with the specified user_type",
                    }, status=status.HTTP_404_NOT_FOUND)

                # Initialize an empty list to store notification results
                notification_results = []

                # Send notifications to each user's token
                for user in target_users:
                    try:
                        if user.token:  # Ensure the user has a valid token
                            notify = send_push_notification(
                                str(user.token),
                                notification.notification_title,
                                notification.message
                            )
                    except Exception as e:
                        pass

                return Response({
                    "status": 1,
                    "msg": "Notifications sent successfully",
                    # "results": notification_results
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


class GetNotifications(APIView):
    def get(self, request):
        try:
            notify = Notifications.objects.all().order_by('-_id')
            serializer = NotificationsSerializer(notify, many=True)
            if notify:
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


class GetPropertyEnquiry(APIView):
    def post(self, request):
        user_id = request.data.get('user_id')
        try:
            penquiry = PropertyEnquiry.objects.filter(user_id=user_id).order_by('-_id')
            serializer = PropertyEnquirySerializer(penquiry, many=True)
            if penquiry:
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


class GetFeedback(APIView):
    def get(self, request):
        try:
            notify = Feedback.objects.all().order_by('-_id')
            serializer = FeedbackSerializer(notify, many=True)
            if notify:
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


class GetPlanPurchasedHistory(APIView):
    def get(self, request):
        try:
            planPurchase = PlanPurchase.objects.all().order_by('-_id')

            # Get the current date for comparison
            current_date = datetime.now().date()

            # Update the plan_status if the plan_expiry_date is less than the current date
            for plan in planPurchase:
                plan_expiry_date = datetime.strptime(plan.plan_expiry_date, "%Y-%m-%d").date()

                if plan_expiry_date < current_date:
                    plan.plan_status = "Expired"
                    plan.save()  # Save the updated status to the database

            serializer = PlanPurchaseSerializer(planPurchase, many=True)
            if planPurchase:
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


class RecentlyPostedProperty(APIView):
    def get(self, request):
        try:
            properties = Property.objects.filter(deleted_at__isnull=True).order_by('-_id')[:10]
            serializer = PropertySerializer(properties, many=True)
            if properties:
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
        
class RecentlyPostedProject(APIView):
    def get(self, request):
        try:
            projects = Project.objects.filter(deleted_at__isnull=True).order_by('-_id')[:10]
            serializer = ProjectSerializer(projects, many=True)
            if projects:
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


class GetActivities(APIView):
    def get(self, request):
        try:
            # Fetching the latest 10 Customer and Property records in descending order by 'id'
            users = Activity.objects.all().order_by('-_id')[:10]

            # Serializing the fetched data
            user_serializer = ActivitySerializer(users, many=True)

            # Checking if both datasets are available
            if users:
                return Response({
                    "status": 1,
                    "message": "fetched successfully",
                    "data": user_serializer.data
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



class UpdatePropertyStatus(APIView):

    def post(self, request):
        property_id = request.data.get('property_id')
        admin_approval = request.data.get('admin_approval')

        if not property_id:
            return Response({
                "status": 0,
                "msg": "Property ID is required"
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            p_instance = Property.objects.get(_id=ObjectId(property_id))
        except Property.DoesNotExist:
            return Response({
                "status": 0,
                "error": "Property not found"
            }, status=status.HTTP_404_NOT_FOUND)

        # Update admin_approval field
        p_instance.admin_approval = admin_approval
        p_instance.save()

        # Send notification to the property owner
        try:
            property_owner = Customer.objects.get(_id=ObjectId(p_instance.user_id))
            if property_owner.token: 
                try:
                    if admin_approval == "Approved":
                        send_push_notification(
                            str(property_owner.token),
                            "Property Approved",
                            "Your property has been approved and is now live on the platform!"
                        )
                    elif admin_approval == "Disapproved":
                        send_push_notification(
                            str(property_owner.token),
                            "Property Disapproved",
                            "Your property has been disapproved. Please contact support for further assistance."
                        )
                except OSError as e:
                    # Return a clear response if the push fails with I/O error
                    pass
                except Exception as e:
                    # Catch any other push errors too
                    pass

        except Customer.DoesNotExist:
            return Response({
                "status": 0,
                "msg": "Property owner not found"
            }, status=status.HTTP_404_NOT_FOUND)

        return Response({
            "status": 1,
            "msg": "Property status updated successfully!"
        }, status=status.HTTP_200_OK)


class UpdateProjectStatus(APIView):

    def post(self, request):
        project_id = request.data.get('project_id')
        admin_approval = request.data.get('admin_approval')

        if not project_id:
            return Response({
                "status": 0,
                "msg": "Project ID is required"
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            p_instance = Project.objects.get(_id=ObjectId(project_id))
        except Project.DoesNotExist:
            return Response({
                "status": 0,
                "error": "Project not found"
            }, status=status.HTTP_404_NOT_FOUND)

        # Update admin_approval field
        p_instance.admin_approval = admin_approval
        p_instance.save()

       # Send push notification to the project owner
        # try:
        #     project_owner = Customer.objects.get(_id=ObjectId(p_instance.user_id))
        #     if project_owner.token:
        #         try:
        #             if admin_approval == "Approved":
        #                 send_push_notification(
        #                     str(project_owner.token),
        #                     "Project Approved",
        #                     "Your project has been approved and is now live on the platform!"
        #                 )
        #             elif admin_approval == "Disapproved":
        #                 send_push_notification(
        #                     str(project_owner.token),
        #                     "Project Disapproved",
        #                     "Your project has been disapproved. Please contact support for further assistance."
        #                 )
        #         except Exception as e:
        #             # Log the push notification failure but don't crash the API
        #             print(f"Push notification error: {e}")
        # except Customer.DoesNotExist:
        #     return Response({
        #         "status": 0,
        #         "msg": "Project owner not found"
        #     }, status=status.HTTP_404_NOT_FOUND)

        return Response({
            "status": 1,
            "msg": "Project status updated successfully!"
        }, status=status.HTTP_200_OK)



class GetPropertyEnquiries(APIView):
    def get(self, request):
        try:
            # Fetch all enquiries
            penq = PropertyEnquiry.objects.all().order_by('-_id')

            # Filter out invalid property_ids
            penq = [enq for enq in penq if enq.property_id and ObjectId.is_valid(str(enq.property_id))]

            # Serialize
            user_serializer = PropertyEnquirySerializer(penq, many=True)

            if penq:
                return Response({
                    "status": 1,
                    "message": "Fetched successfully",
                    "data": user_serializer.data
                }, status=status.HTTP_200_OK)
            else:
                return Response({
                    "status": 0,
                    "msg": "No data found"
                }, status=status.HTTP_204_NO_CONTENT)

        except Exception as e:
            return Response({
                "status": 0,
                "msg": f"An error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)



class GetOffers(APIView):
    def get(self, request):
        try:
            # Fetching the latest 10 Customer and Property records in descending order by 'id'
            offers = Offer.objects.all().order_by('-_id')

            # Serializing the fetched data
            user_serializer = OfferPropertySerializer(offers, many=True)

            # Checking if both datasets are available
            if offers:
                return Response({
                    "status": 1,
                    "message": "fetched successfully",
                    "data": user_serializer.data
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


class UpdateOfferStatus(APIView):
    def post(self, request):
        offer_id = request.data.get('offer_id')
        
        if not offer_id:
            return Response({
                "status": 0, 
                "msg": "Offer ID is required"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Validate MongoDB ObjectId
        try:
            if not ObjectId.is_valid(offer_id):
                raise ValueError
        except (ValueError, TypeError):
            return Response({
                "status": 0, 
                "msg": "Offer ID is not valid"
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            offer = Offer.objects.get(_id=ObjectId(offer_id))
        except Offer.DoesNotExist:
            return Response({
                "status": 0, 
                "msg": "Offer not found"
            }, status=status.HTTP_404_NOT_FOUND)
        
        # Update the status of the offer
        new_status = request.data.get('status', offer.status)
        if new_status == "Disapproved":
            reason = request.data.get('reason')
            if not reason:
                return Response({
                    "status": 0,
                    "msg": "Reason is required when disapproving an offer"
                }, status=status.HTTP_400_BAD_REQUEST)
            offer.reason = reason  
        offer.status = new_status
        offer.save()

        # Send notifications based on the status
        # if new_status == "Approved":
        #     # Fetch the comma-separated list of property_ids
        #     property_ids = offer.property_id.split(',')

        #     # Notify users in the cities associated with the properties
        #     for property_id in property_ids:
        #         try:
        #             property_obj = Property.objects.get(_id=ObjectId(property_id))
        #             property_city = property_obj.city_name
        #         except Property.DoesNotExist:
        #             return Response({
        #                 "status": 0,
        #                 "msg": f"Property with ID {property_id} not found"
        #             }, status=status.HTTP_404_NOT_FOUND)

        #         # Fetch users whose city matches the property city
        #         users_in_city = Customer.objects.filter(city=property_city)

        #         # Send notifications to all users in the same city
        #         for user in users_in_city:
        #             if user.token:  # Ensure the user has a valid token
        #                 send_push_notification(
        #                     str(user.token),
        #                     "Exclusive Offer Available!",
        #                     "Don't miss out! A special offer is now available for properties in your city. Check it out before it's gone!"
        #                 )

        # elif new_status == "Disapproved":
        #     try:
        #         # Notify the offer's creator
        #         offer_creator = Customer.objects.get(_id=ObjectId(offer.user_id))
        #         if offer_creator.token:
        #             send_push_notification(
        #                 str(offer_creator.token),
        #                 "Offer Disapproved",
        #                 "Your offer has been disapproved. Please contact support for further details."
        #             )
        #     except Customer.DoesNotExist:
        #         return Response({
        #             "status": 0,
        #             "msg": "Offer creator not found"
        #         }, status=status.HTTP_404_NOT_FOUND)

        return Response({
            "status": 1,
            "msg": "Status updated successfully!"
        }, status=status.HTTP_200_OK)



class DashboardView(APIView):
    def post(self, request, *args, **kwargs):
        # Get query parameters for from_date and to_date
        from_date = request.data.get('from_date')
        to_date = request.data.get('to_date')

        # Set default dates for the current month and the previous five months if not provided
        if not from_date and not to_date:
            today = datetime.today()
            to_date = today.replace(day=1) - timedelta(days=1) 
            from_date = (to_date - relativedelta(months=5)).replace(day=1)  

            from_date = from_date.strftime("%Y-%m-%d")
            to_date = to_date.strftime("%Y-%m-%d")

        # Parse the date strings into datetime objects
        from_date = parse_date(from_date)
        to_date = parse_date(to_date)

        # Filter properties based on from_date and to_date
        properties_queryset = Property.objects.filter(
            created_at__range=(
                datetime.combine(from_date, time.min),
                datetime.combine(to_date, time.max)
            ),
            deleted_at__isnull=True
        )

        # Calculate total properties in the filtered queryset
        total_properties = properties_queryset.count()

        # Calculate properties added by different ownership and added_by types
        if total_properties > 0:
            properties_added_by_percent = (
                properties_queryset
                .values('user_type')
                .annotate(count=Count('_id'))
            )

            # Calculate percentage for each combination of user_type and added_by_type
            percent_data = {}
            for entry in properties_added_by_percent:
                user_type = entry['user_type']
                count = entry['count']
                key = f"{user_type}"
                percent_data[key] = (count / total_properties) * 100
        else:
            percent_data = {
                "Owner": 0,
                "Agent": 0,
                "Builder": 0
            }

        # Calculate properties count based on property_category_type (Buy, Rent, PG)
        properties_for_count_data = (
            properties_queryset
            .values('property_category_type')
            .annotate(count=Count('_id'))
        )

        properties_for_count = {}
        if total_properties > 0:
            for entry in properties_for_count_data:
                category_type = entry['property_category_type']
                count = entry['count']
                properties_for_count[category_type] = (count / total_properties) * 100
        else:
            properties_for_count = {
                "Buy": 0,
                "Rent": 0,
                "PG": 0
            }

        # Calculate properties_percent based on admin_approval status
        properties_approval_data = (
            properties_queryset
            .values('admin_approval')
            .annotate(count=Count('_id'))
        )

        properties_percent = {}
        if total_properties > 0:
            for entry in properties_approval_data:
                approval_status = entry['admin_approval']
                count = entry['count']
                properties_percent[approval_status] = (count / total_properties) * 100
        else:
            properties_percent = {
                "Pending": 0,
                "Approved": 0,
                "Disapproved": 0
            }

        # Last six months data for available_status (Available, Sold)
        overview_for_percent = {"Available": {"title": [], "value": []}, "Sold": {"title": [], "value": []}}
        current_date = from_date.replace(day=1)
        while current_date <= to_date:
            month_name = current_date.strftime("%B")
            # Calculate last day of current month
            month_end = (current_date + relativedelta(months=1)) - timedelta(days=1)

            monthly_queryset = Property.objects.filter(
                created_at__range=(datetime.combine(current_date, time.min), datetime.combine(month_end, time.max)),
                deleted_at__isnull=True
            )

            monthly_status_data = monthly_queryset.values('available_status').annotate(count=Count('_id'))
            available_count = next((item['count'] for item in monthly_status_data if item['available_status'] == 'Available'), 0)
            sold_count = next((item['count'] for item in monthly_status_data if item['available_status'] == 'Sold'), 0)

            overview_for_percent["Available"]["title"].append(month_name)
            overview_for_percent["Available"]["value"].append(available_count)
            overview_for_percent["Sold"]["title"].append(month_name)
            overview_for_percent["Sold"]["value"].append(sold_count)

            # Move to first day of next month
            current_date = (current_date + relativedelta(months=1)).replace(day=1)

        # overview_for_percent = {
        #     "Available": {"title": [], "value": []},
        #     "Sold": {"title": [], "value": []}
        # }

        # current_date = from_date
        # while current_date <= to_date:
        #     month_name = current_date.strftime("%B")
        #     month_end = (current_date + relativedelta(months=1)).replace(day=1) - timedelta(days=1)
            
        #     # Filter properties for the specific month
        #     monthly_queryset = Property.objects.filter(
        #         created_at__range=(
        #             datetime.combine(current_date, time.min),
        #             datetime.combine(month_end, time.max)
        #         ),
        #         deleted_at__isnull=True

        #     )

        #     # Count properties based on available_status for each month
        #     monthly_status_data = monthly_queryset.values('available_status').annotate(count=Count('_id'))

        #     available_count = next((item['count'] for item in monthly_status_data if item['available_status'] == 'Available'), 0)
        #     sold_count = next((item['count'] for item in monthly_status_data if item['available_status'] == 'Sold'), 0)

        #     # Append month data to the overview_for_percent structure
        #     overview_for_percent["Available"]["title"].append(month_name)
        #     overview_for_percent["Available"]["value"].append(available_count)

        #     overview_for_percent["Sold"]["title"].append(month_name)
        #     overview_for_percent["Sold"]["value"].append(sold_count)

        #     # Move to the next month
        #     current_date += relativedelta(months=1)

        # Calculate revenue_percent based on category_type from PlanPurchase
        plan_purchase_queryset = PlanPurchase.objects.filter(
            plan_purchase_date__range=(from_date, to_date)
        )

        total_plan_purchases = plan_purchase_queryset.count()

        revenue_data = (
            plan_purchase_queryset
            .values('category_type')
            .annotate(count=Count('_id'))
        )

        revenue_percent = {}
        if total_plan_purchases > 0:
            for entry in revenue_data:
                category_type = entry['category_type']
                count = entry['count']
                revenue_percent[category_type] = (count / total_plan_purchases) * 100
        else:
            revenue_percent = {
                "Post Properties": 0,
                "Top Developers": 0,
                "Upcoming Projects": 0,
                "Featured Properties": 0,
                "Offers": 0,
                "Contact Details": 0
            }

        # Mock data for other sections (Replace with actual database queries)
        recent_properties = 10
        activities = 10
        properties_count = total_properties

        summary = {
            "property_percent": 70,
            "user_percent": 20,
            "plan_purchase_percent": 10
        }

        # Compile all data into a response dictionary
        data = {
            "from_date": from_date.strftime("%Y-%m-%d"),
            "to_date": to_date.strftime("%Y-%m-%d"),
            "properties_added_by_percent": percent_data,
            "properties_for_count": properties_for_count,
            "recent_properties": recent_properties,
            "activities": activities,
            "properties_count": properties_count,
            "properties_percent": properties_percent,
            "overview_for_percent": overview_for_percent,
            "summary": summary,
            "revenue_percent": revenue_percent
        }

        return Response({"status": 1, "msg": "fetched successfully!", "data": data})

# ------------------------------------------------------------------------------------------------
# --------------------------------- Dynamic Pricing Keys --------------------------------- #
# ------------------------------------------------------------------------------------------------

# Dynamic Pricing Keys
class DynamicPricingKeysView(generics.CreateAPIView):
    
    serializer_class = DynamicPricingKeysSerializer

    def post(self, request, *args, **kwargs):

        key_id = request.data.get('key_id')
        new_key = request.data.get('keys')
        serializer = self.get_serializer(data=request.data)

        if key_id:
            # Validate MongoDB ObjectId
            if not ObjectId.is_valid(key_id):
                return Response({
                    "status": 0, 
                    "msg": "The provided ID is not valid"
                }, status=status.HTTP_400_BAD_REQUEST)

            try:
                # Fetch the existing object from the database using mongo engine
                pricingKeysObj = DynamicPricingKeys.objects.get(_id=ObjectId(key_id))

                # Update fields
                pricingKeysObj.keys = request.data.get('keys', pricingKeysObj.keys)
            
                # Save the updated keys
                pricingKeysObj.save()

                return Response({
                    "status": 1,
                    "msg": "Dynamic pricing key's updated successfully!"
                }, status=status.HTTP_200_OK)

            except DynamicPricingKeys.DoesNotExist:
                return Response({
                    "status": 0, 
                    "msg": "Dynamic pricing key not found!"
                }, status=status.HTTP_404_NOT_FOUND)

        else:
            # If no key_id is provided, create a new entry
            if serializer.is_valid():

                pricingKeysObj = DynamicPricingKeys() 

                pricingKeysObj.keys = request.data.get('keys', pricingKeysObj.keys)                
                # Save the new pricingKeysObj object
                pricingKeysObj.save()

                # Serialize the saved object to return the response
                response_serializer = self.get_serializer(pricingKeysObj)

                return Response({
                    'status': '1',
                    'msg': 'Pricing key\'s added successfully!',
                    'data': response_serializer.data 
                }, status=status.HTTP_201_CREATED)

            return Response({
                'status': '0',
                'msg': 'Error while adding pricing key\'s',
                'errors': serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)


# Get dynamic pricing keys
class GetDynamicPricingKeysView(APIView):
    def get(self, request):
        try:
            keys = DynamicPricingKeys.objects.all().order_by('-_id')
            serializer = DynamicPricingKeysSerializer(keys, many=True)
            if keys:
                return Response({"status": 1, "message": "Fetched successfully", "data": serializer.data }, status=status.HTTP_200_OK)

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