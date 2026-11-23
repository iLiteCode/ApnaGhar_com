import React, { createContext, useContext, useState, useEffect } from "react";
import {
  BrowserRouter,
  Route,
  Routes,
  Navigate,
  useLocation,
} from "react-router-dom";
import Sidebar from "./components/Sidebar";


// Admin
import Dashboard from "./components/Admin/Dashboard";
import LoginForm from "./components/Admin/LoginForm";
import Profile from "./components/Admin/Profile";
import ChangePasswordForm from "./components/Admin/ChangePasswordForm";
import Settings from "./components/Admin/Settings";
import GeneralSetting  from "./components/Admin/GeneralSetting";
import RazorpaySettings from "./components/Admin/RazorpaySettings";
import OtpSettings from "./components/Admin/OtpSettings";
import AiSettings from "./components/Admin/AiSettings";
import Description from "./components/Admin/Description";
import DynamicPricing from "./components/Admin/DynamicPricing";
import TimeSlot from "./components/Admin/TimeSlot";
import AllSchedules from "./components/Admin/AllSchedules";
import MySchedules from "./components/Admin/MySchedules";

// Legals
import AboutUsForm from "./components/Legals/AboutUsForm";
import PrivacyForm from "./components/Legals/PrivacyForm";
import TermsForm from "./components/Legals/TermsForm";
import FaqForm from "./components/Legals/FaqForm";

// Properties admin
import Properties from "./components/AdminProperties/Properties";
import Projects from "./components/AdminProperties/Projects";
import AddProperty from "./components/AdminProperties/AddProperty";
import AddProject from "./components/AdminProperties/AddProject";
import UpdateProperty from "./components/AdminProperties/UpdateProperty";
import UpdateProject from "./components/AdminProperties/UpdateProject";
import CustomerReviews from "./components/AdminProperties/CustomerReviews";
import PropertyImages from "./components/AdminProperties/PropertyImages";
import Amenities from "./components/AdminProperties/Amenities";
import AddAmenity from "./components/AdminProperties/AddAmenity";

// Properties customers
import PropertyCategoriesUsers from "./components/CustomerProperties/PropertyCategoriesUsers";
import PropertiesAddedBy from "./components/CustomerProperties/PropertiesAddedBy";
import CategoryUsersList from "./components/CustomerProperties/CategoryUsersList";
import PropertyDetails from "./components/CustomerProperties/PropertyDetail";
import ProjectDetail from "./components/CustomerProperties/ProjectDetail";
import RecentProperties from "./components/CustomerProperties/RecentProperties";

// Customers
import CustomerList from "./components/Customers/CustomerList";
import DeveloperList from "./components/Customers/DeveloperList";
import Offers from "./components/Customers/Offers";

// Enquiries
import InquiriesList from "./components/Enquiry/InquiriesList";
import FeedbackList from "./components/Enquiry/FeedbackList";

// Notification for customers
import NotificationForm from "./components/Notifications/NotificationForm";
import NotificationList from "./components/Notifications/NotificationList";

// Plans Purchase and History
import PlansPurchase from "./components/PlansPurchase/PlansPurchase";
import AddPlan from "./components/PlansPurchase/AddPlan";
import UpdatePlan from "./components/PlansPurchase/UpdatePlan";
import PlansPurchaseHistory from "./components/PlansPurchase/PlansPurchaseHistory"; 

import RecentProjects from "./components/CustomerProperties/RecentProjects"

export const MyContext = createContext();




const App = () => {
  const [isSidebarOpen, setIsSidebarOpen] = useState(true);
  const [isAuthenticated, setIsAuthenticated] = useState(!!sessionStorage.getItem("token"));

  useEffect(() => {
    const handleStorageChange = () => {
      const token = sessionStorage.getItem("token");
      setIsAuthenticated(!!token);
    };

    // Update the authentication status on mount and when `sessionStorage` changes
    handleStorageChange();

    // Add event listener for `storage` changes
    window.addEventListener('storage', handleStorageChange);

    return () => {
      window.removeEventListener('storage', handleStorageChange);
    };
  }, []);

  return (
    <BrowserRouter basename="/admin">
      <MyContext.Provider value={{ isAuthenticated, isSidebarOpen, setIsAuthenticated, setIsSidebarOpen }}>
        <section className="flex h-screen">
          <ConditionalContent />
        </section>
      </MyContext.Provider>
    </BrowserRouter>
  );
};

const ConditionalContent = () => {
  const location = useLocation();
  const { isAuthenticated,isSidebarOpen } = useContext(MyContext);

  // If the user is on the login page, only show the login form
  if (location.pathname === "/") {
    return (
      <div className="container-fluid w-100">
        <Routes>
          <Route path="/" element={<LoginForm />} />
        </Routes>
      </div>
    );
  }
  if (!isAuthenticated) {
    return <Navigate to="/" replace />;
  }

  // For all other pages, show the sidebar and the content
  return (
    <>
      <Sidebar />
      <Routes>
        {/* Admin routes */}
        <Route path="/profile" element={<Profile />} />
        <Route path="/admin" element={<Dashboard />} />
        <Route path="/change-password" element={<ChangePasswordForm />} />
        <Route path="/admin-settings" element={<Settings />} />
        <Route path="/admin-settings/general-setting" element={<GeneralSetting />} />
        <Route path="/admin-settings/razorpay-setting" element={<RazorpaySettings />} />
        <Route path="/admin-settings/otp-setting" element={<OtpSettings />} />
        <Route path="/admin-settings/ai-api-key-setting" element={<AiSettings />} />
        {/* <Route path="/admin-settings/descriptions" element={<Description />} /> */}
        <Route path="/admin-settings/dynamic-price" element={<DynamicPricing />} />


        {/* Legals */}
        <Route path="/about-us" element={<AboutUsForm />} />
        <Route path="/privacy" element={<PrivacyForm />} />
        <Route path="/terms" element={<TermsForm />} />
        <Route path="/faq" element={<FaqForm />} />

        {/* Customer routes  */}
        <Route path="/customers" element={<CustomerList />} />
        <Route path="/developers" element={<DeveloperList />} />
        <Route path="/offers" element={<Offers />} />
        <Route path="/virtual-tour-all" element={<AllSchedules />} />
        <Route path="/virtual-tour-my" element={<MySchedules />} />

        {/* Customer Properties */}
        <Route path="/recent-properties" element={<RecentProperties />} />
        <Route path="/properties-added-by" element={<PropertyCategoriesUsers />} />
        <Route path="/user-type/:user" element={<CategoryUsersList />} />
        <Route path="/properties/:user_id" element={<PropertiesAddedBy />} />
        <Route path="/property-details/:id" element={<PropertyDetails />} />
        <Route path="/project-details/:id" element={<ProjectDetail />} />

        <Route path="/recent-project" element={<RecentProjects />} />

        {/* Admin properties  */}
        <Route path="/properties" element={<Properties />} />
        <Route path="/projects" element={<Projects />} />
        <Route path="/update-property/:id" element={<UpdateProperty />} />
        <Route path="/update-project/:id" element={<UpdateProject />} />
        <Route path="/add-property" element={<AddProperty isSidebarOpen={isSidebarOpen}  />} /> 
        <Route path="/add-project" element={<AddProject   />} />
        <Route path="/amenities" element={<Amenities />} />
        <Route path="/add-amenity" element={<AddAmenity />} />
        <Route path="/property-images/:propertyId" element={<PropertyImages />} />
        <Route path="/activities" element={<CustomerReviews />} />

        {/* Notifications */}
        <Route path="/notification" element={<NotificationForm />} />
        <Route path="/notificationsList" element={<NotificationList />} />
        {/* Enquiry */}
        <Route path="/inquiry" element={<InquiriesList />} />
        <Route path="/feedbacks" element={<FeedbackList />} />

        {/* Plans Purchase */}
        <Route path="/plans-purchase" element={<PlansPurchase />} />
        <Route path="/add-plan" element={<AddPlan />} />
        <Route path="/update-plan/:plan_id" element={<UpdatePlan />} />
        <Route path="/plans-purchase-history" element={<PlansPurchaseHistory />} />

      </Routes>
      {/* </div> */}
    </>
  );
};

export default App;
