# ================================================================
# STEP 1: Paste this class at the END of your Api/views.py
#         (all imports it needs are already at the top of that file)
# ================================================================

from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from Api.models import SubscriptionPlan


class AddSubscriptionPlanAPIView(APIView):
    # Required so request.FILES gets the plan image from FormData
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    REQUIRED_FIELDS = [
        "plan_name", "category_type", "features", "plan_price", "final_price",
        "validity", "validity_unit", "offer_percentage", "description",
        "no_of_units", "status",
    ]
    CATEGORIES = [
        "Post Properties", "Contact Details", "Top Developers", "Upcoming Projects",
        "Featured Properties", "Advertising", "Offers",
    ]
    VALIDITY_UNITS = ["Days", "Month", "Year"]   # same values PlanPurchaseAPIView uses
    STATUSES = ["Active", "Inactive"]

    def post(self, request, *args, **kwargs):
        data = request.data
        print("ADD PLAN DATA:", {k: data.get(k) for k in data.keys()})
        print("ADD PLAN FILES:", list(request.FILES.keys()))

        # 1. Required fields
        missing = [f for f in self.REQUIRED_FIELDS if not str(data.get(f, "")).strip()]
        plan_image = request.FILES.get("plan_image")
        if not plan_image:
            missing.append("plan_image")
        if missing:
            return Response(
                {"status": 0, "msg": f"Missing fields: {', '.join(missing)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 2. Dropdown values
        if data["category_type"] not in self.CATEGORIES:
            return Response({"status": 0, "msg": f"Invalid category_type: {data['category_type']}"}, status=400)
        if data["validity_unit"] not in self.VALIDITY_UNITS:
            return Response({"status": 0, "msg": f"Invalid validity_unit: {data['validity_unit']}"}, status=400)
        if data["status"] not in self.STATUSES:
            return Response({"status": 0, "msg": f"Invalid status: {data['status']}"}, status=400)

        # 3. Numbers
        try:
            plan_price = float(data["plan_price"])
            offer = float(data["offer_percentage"])
            validity = int(float(data["validity"]))
            no_of_units = int(float(data["no_of_units"]))
        except (TypeError, ValueError):
            return Response({"status": 0, "msg": "Price, offer, validity and units must be numbers"}, status=400)

        if plan_price < 0 or not (0 <= offer <= 100) or validity <= 0 or no_of_units <= 0:
            return Response({"status": 0, "msg": "Check price, offer (0-100), validity and units"}, status=400)

        # Recalculate on the server – never trust the browser's final price
        final_price = round(plan_price - (plan_price * offer / 100), 2)

        # 4. Save (strings are stored the same way the rest of your code reads them:
        #    int(subscription_plan.validity), float(subscription_plan.final_price))
        try:
            plan = SubscriptionPlan.objects.create(
                plan_image=plan_image,
                plan_name=data["plan_name"].strip(),
                category_type=data["category_type"],
                features=data["features"].strip(),
                plan_price=str(plan_price),
                final_price=f"{final_price:.2f}",
                validity=str(validity),
                validity_unit=data["validity_unit"],
                offer_percentage=str(offer),
                description=data["description"].strip(),
                no_of_units=str(no_of_units),
                status=data["status"],
            )
        except Exception as e:
            import traceback
            traceback.print_exc()   # full error in the runserver terminal
            return Response(
                {"status": 0, "msg": f"Could not save plan: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {"status": 1, "msg": "Plan added successfully", "plan_id": str(plan._id)},
            status=status.HTTP_201_CREATED,
        )


# ================================================================
# STEP 2: In the urls.py that contains  path('api/add_plan', ...)
#         (search the backend for "add_plan" with Ctrl+Shift+F)
#         replace that ONE line with:
# ================================================================
#
#   from Api.views import AddSubscriptionPlanAPIView
#
#   path('api/add_plan', AddSubscriptionPlanAPIView.as_view(), name='add_plan'),
#
# Then restart:  python manage.py runserver