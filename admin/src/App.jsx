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
import RazorpaySettings from "./components/Admin/RazorpaySettings";
import ReceiptSettings from "./components/Admin/ReceiptSettings";
import OtpSettings from "./components/Admin/OtpSettings";
import EmailSettings from "./components/Admin/EmailSettings";
import AiSettings from "./components/Admin/AiSettings";
import Description from "./components/Admin/Description";
import DynamicPricing from "./components/Admin/DynamicPricing";
import TimeSlot from "./components/Admin/TimeSlot";
import VirtualTourManagement from "./components/VirtualTours/VirtualTourManagement";

// Legals
import LegalOverview from "./components/Legals/LegalOverview";
import LegalDocumentEditor from "./components/Legals/LegalDocumentEditor";
import FaqManager from "./components/Legals/FaqManager";
import VersionHistory from "./components/Legals/VersionHistory";
import { LegalSettings, PolicyAcceptance } from "./components/Legals/AcceptancesAndSettings";
import { PAGES as LEGAL_PAGES } from "./components/Legals/legalKit";

// Properties admin
import Properties from "./components/AdminProperties/Properties";
import Projects from "./components/AdminProperties/Projects";
import AdminAccounts from "./components/Admin/AdminAccounts";
import AuditLogs from "./components/Admin/AuditLogs";
import { NavAccessProvider, RequireModule } from "./NavAccess";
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
import OffersManagement from "./components/Offers/OffersManagement";

// Enquiries
import InquiriesList from "./components/Enquiry/InquiriesList";
import FeedbackManagement from "./components/Feedback/FeedbackManagement";
import GeneralSetting from "./components/General/GeneralSettings";

// Notification for customers
import NotificationManagement from "./components/NotificationCenter/NotificationManagement";
import AppLaunchRegistrations from "./components/NotificationCenter/AppLaunchRegistrations";

// Plans Purchase and History
import SubscriptionManagement from "./components/Subscriptions/SubscriptionManagement";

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

const legal = (page) => <RequireModule module="legal">{page}</RequireModule>;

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
    <NavAccessProvider>
      <Sidebar />
      <Routes>
        {/* Admin routes */}
        <Route path="/profile" element={<Profile />} />
        <Route path="/admin" element={<Dashboard />} />
        <Route path="/change-password" element={<ChangePasswordForm />} />
        <Route path="/admin-settings" element={<Settings />} />
        <Route path="/admin-settings/general-setting" element={<GeneralSetting />} />
        <Route path="/admin-settings/razorpay-setting" element={<RazorpaySettings />} />
        <Route path="/admin-settings/receipt-setting" element={<ReceiptSettings />} />
        <Route path="/admin-settings/otp-setting" element={<OtpSettings />} />
        <Route path="/admin-settings/email-setting" element={<EmailSettings />} />
        <Route path="/admin-settings/ai-api-key-setting" element={<AiSettings />} />
        {/* <Route path="/admin-settings/descriptions" element={<Description />} /> */}
        <Route path="/admin-settings/dynamic-price" element={<DynamicPricing />} />


        {/* Legals */}
        {LEGAL_PAGES.map((p) => <Route key={p.type} path={p.path} element={legal(<LegalDocumentEditor key={p.type} type={p.type} />)} />)}
        <Route path="/legal" element={legal(<LegalOverview />)} />
        <Route path="/legal/document/:id" element={legal(<LegalDocumentEditor key="custom" />)} />
        <Route path="/faq" element={legal(<FaqManager />)} />
        <Route path="/legal/versions" element={legal(<VersionHistory />)} />
        <Route path="/legal/acceptance" element={legal(<PolicyAcceptance />)} />
        <Route path="/legal/settings" element={legal(<LegalSettings />)} />

        {/* Customer routes  */}
        <Route path="/customers" element={<CustomerList />} />
        <Route path="/developers" element={<DeveloperList />} />
        <Route path="/offers" element={<OffersManagement />} />
        <Route path="/virtual-tour-all" element={<VirtualTourManagement />} />
        <Route path="/virtual-tour-my" element={<VirtualTourManagement />} />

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
        <Route path="/notification" element={<NotificationManagement />} />
        <Route path="/notificationsList" element={<NotificationManagement />} />
        <Route path="/app-launch-registrations" element={<AppLaunchRegistrations />} />
        {/* Enquiry */}
        <Route path="/inquiry" element={<InquiriesList />} />
        <Route path="/feedbacks" element={<FeedbackManagement />} />

        {/* Plans Purchase */}
        <Route path="/plans-purchase" element={<SubscriptionManagement />} />
        <Route path="/add-plan" element={<SubscriptionManagement />} />
        <Route path="/update-plan/:plan_id" element={<SubscriptionManagement />} />
        <Route path="/plans-purchase-history" element={<SubscriptionManagement />} />

        {/* System management (superuser only: the pages are guarded here and their APIs refuse everyone else) */}
        <Route path="/admin-accounts" element={<RequireModule module="admin_accounts"><AdminAccounts /></RequireModule>} />
        <Route path="/audit-logs" element={<RequireModule module="audit_logs"><AuditLogs /></RequireModule>} />
      </Routes>
      {/* </div> */}
    </NavAccessProvider>
  );
};

export default App;
