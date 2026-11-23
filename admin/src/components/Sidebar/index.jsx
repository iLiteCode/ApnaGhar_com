import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  LayoutDashboard, Warehouse, Users, FolderKanban, Bell, Menu, LogOut, User, CreditCard, MessageSquare,
  Gift, History, Settings, Info, Lock, Shield, HelpCircle, Video, Inbox, ChevronDown, PanelLeftClose, PanelLeftOpen,
} from "lucide-react";
import { FaUserCircle } from "react-icons/fa";
import axios from 'axios';
import "./style.css";
import houzzaLogo from "./nowaybroker.png";

// Sidebar items configuration (names and routes are unchanged)
const SIDEBAR_ITEMS = [
  { name: "ADMIN", icon: LayoutDashboard, href: "/admin" },
  { name: "MY INVENTORY", icon: Warehouse, href: "/properties" },
  { name: "PROJECTS", icon: FolderKanban, href: "/projects" },
  { name: "USERS", icon: Users, href: "/customers" },
  { name: "NOTIFICATIONS", icon: Bell, href: "/notificationsList" },
  { name: "PLANS", icon: CreditCard, href: "/plans-purchase" },
  { name: "INQUIRIES", icon: Inbox, href: "/inquiry" },
  { name: "VIRTUAL TOUR", icon: Video, href: "/virtual-tour-all" },
  { name: "FEEDBACK", icon: MessageSquare, href: "/feedbacks" },
  { name: "OFFERS", icon: Gift, href: "/offers" },
  { name: "PLAN HISTORY", icon: History, href: "/plans-purchase-history" },
  { name: "SETTING", icon: Settings, href: "/admin-settings" },
  {
    name: "LEGAL",
    icon: Shield,
    href: null,
    submenu: [
      { name: "ABOUT US", icon: Info, href: "/about-us" },
      { name: "PRIVACY", icon: Lock, href: "/privacy" },
      { name: "TERMS", icon: Shield, href: "/terms" },
      { name: "FAQ", icon: HelpCircle, href: "/faq" }
    ]
  }
];

const isMobile = () => typeof window !== "undefined" && window.innerWidth < 768;

const Sidebar = ({ isSidebarOpen, toggleSidebar, mobile }) => {
  const [isLegalsOpen, setIsLegalsOpen] = useState(false);
  const location = useLocation();

  const toggleLegals = () => setIsLegalsOpen((prev) => !prev);
  const isActive = (path) => location.pathname === path;
  // a section is also "current" on its sub pages (e.g. /admin-settings/razorpay-setting)
  const isCurrent = (path) => !!path && (location.pathname === path || (path !== "/admin" && location.pathname.startsWith(path + "/")));
  const legalActive = SIDEBAR_ITEMS.find((i) => i.submenu).submenu.some((s) => isActive(s.href));

  const widthCls = mobile ? (isSidebarOpen ? "w-64 translate-x-0" : "w-64 -translate-x-full") : isSidebarOpen ? "w-64" : "w-24";

  return (
    <aside className={`agd-side ${widthCls} ${isSidebarOpen ? "agd-side-open" : "agd-side-closed"}`} aria-label="Main navigation">
      <div className="agd-side-inner">
        <div className="agd-side-top">
          <div className="agd-brand">
            <img src={houzzaLogo} alt="ApnaGhar Logo" className="agd-logo" />
            {isSidebarOpen && <span className="agd-brand-text">ApnaGhar</span>}
          </div>
          <button
            onClick={toggleSidebar}
            className="agd-collapse"
            aria-label={isSidebarOpen ? "Collapse sidebar" : "Expand sidebar"}
            title={isSidebarOpen ? "Collapse sidebar" : "Expand sidebar"}
          >
            {isSidebarOpen ? <PanelLeftClose size={20} /> : <PanelLeftOpen size={20} />}
          </button>
        </div>

        <nav className="agd-menu">
          {SIDEBAR_ITEMS.map((item) => {
            const active = item.submenu ? legalActive : isCurrent(item.href);
            const inner = (
              <>
                <item.icon size={20} className="agd-ico" />
                {isSidebarOpen && <span className="agd-label">{item.name}</span>}
                {item.submenu && isSidebarOpen && <ChevronDown size={16} className={`agd-chev ${isLegalsOpen ? "agd-chev-open" : ""}`} />}
              </>
            );
            return (
              <div key={item.name}>
                {item.submenu ? (
                  <button
                    type="button"
                    onClick={toggleLegals}
                    className={`agd-link ${active ? "agd-link-active" : ""}`}
                    title={!isSidebarOpen ? item.name : ""}
                    aria-expanded={isLegalsOpen}
                  >
                    {inner}
                  </button>
                ) : (
                  <Link
                    to={item.href}
                    className={`agd-link ${active ? "agd-link-active" : ""}`}
                    title={!isSidebarOpen ? item.name : ""}
                    aria-current={active ? "page" : undefined}
                  >
                    {inner}
                  </Link>
                )}

                {item.submenu && (
                  <div className={`agd-sub ${isLegalsOpen ? "agd-sub-open" : ""}`}>
                    <div className="agd-sub-inner">
                      {item.submenu.map((submenuItem) => (
                        <Link
                          key={submenuItem.href}
                          to={submenuItem.href}
                          className={`agd-link agd-link-sub ${isActive(submenuItem.href) ? "agd-link-active" : ""}`}
                          title={!isSidebarOpen ? submenuItem.name : ""}
                          tabIndex={isLegalsOpen ? 0 : -1}
                        >
                          <submenuItem.icon size={17} className="agd-ico" />
                          {isSidebarOpen && <span className="agd-label">{submenuItem.name}</span>}
                        </Link>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </nav>
      </div>
    </aside>
  );
};

const App = () => {
  const [mobile, setMobile] = useState(isMobile());
  const [isSidebarOpen, setIsSidebarOpen] = useState(!isMobile());
  const [isUserMenuOpen, setIsUserMenuOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const menuRef = useRef(null);

  const toggleSidebar = () => setIsSidebarOpen((prev) => !prev);
  const toggleUserMenu = () => setIsUserMenuOpen((prev) => !prev);

  // phones: the sidebar is a slide-over; close it after navigating. Desktop keeps the user's choice.
  useEffect(() => {
    const onResize = () => {
      const m = isMobile();
      setMobile((prev) => {
        if (prev !== m) setIsSidebarOpen(!m);
        return m;
      });
    };
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  useEffect(() => {
    if (isMobile()) setIsSidebarOpen(false);
    setIsUserMenuOpen(false);
  }, [location.pathname]);

  // close the profile menu on outside click / Escape
  useEffect(() => {
    if (!isUserMenuOpen) return undefined;
    const onDown = (e) => menuRef.current && !menuRef.current.contains(e.target) && setIsUserMenuOpen(false);
    const onKey = (e) => e.key === "Escape" && setIsUserMenuOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [isUserMenuOpen]);

  const handleLogout = async () => {
    const token = sessionStorage.getItem("token");
    if (!token) {
      console.error("Token not found");
      navigate("/");
      return;
    }

    try {
      await axios.post(
        `${process.env.REACT_APP_API_BASE_URL}/api/logout/`,
        {},
        {
          headers: {
            Authorization: `Token ${token}`,
          },
        }
      );

      sessionStorage.removeItem("token");

    } catch (error) {
      console.error("Logout error:", error);
    }
  };

  return (
    <div className="flex h-screen">
      <Sidebar isSidebarOpen={isSidebarOpen} toggleSidebar={toggleSidebar} mobile={mobile} />
      {mobile && isSidebarOpen && <div className="agd-backdrop" onClick={toggleSidebar} aria-hidden="true" />}

      <div
        className={`transition-all duration-300 ease-in-out ${mobile ? "ml-0" : isSidebarOpen ? "ml-64" : "ml-24"
          } flex-grow bg-gray-800 pt-16`}
      >
        {/* Navbar */}

        <nav className={`agd-nav ${mobile ? "agd-nav-m" : isSidebarOpen ? "agd-nav-open" : "agd-nav-closed"}`}>
          <button
            onClick={toggleSidebar}
            className="agd-nav-btn md:hidden"
            aria-label="Open menu"
          >
            <Menu size={22} />
          </button>

          <div className="agd-nav-right">
            <Link to="/notificationsList" className="agd-nav-btn" aria-label="Notifications" title="Notifications">
              <Bell size={20} />
            </Link>

            {/* User icon and menu */}
            <div className="agd-profile" ref={menuRef}>
              <button
                onClick={toggleUserMenu}
                className="agd-avatar"
                aria-haspopup="menu"
                aria-expanded={isUserMenuOpen}
                aria-label="Profile menu"
              >
                <User size={20} />
                <ChevronDown size={14} className={`agd-chev ${isUserMenuOpen ? "agd-chev-open" : ""}`} />
              </button>
              <div className={`agd-dropdown ${isUserMenuOpen ? "agd-dropdown-open" : ""}`} role="menu">
                <ul>
                  <li>
                    <Link to="/profile" role="menuitem" tabIndex={isUserMenuOpen ? 0 : -1}>
                      <FaUserCircle size={18} />
                      Profile
                    </Link>
                  </li>
                  <li>
                    <Link to="/change-password" role="menuitem" tabIndex={isUserMenuOpen ? 0 : -1}>
                      <Lock size={16} />
                      Change Password
                    </Link>
                  </li>
                  <li>
                    <button type="button" role="menuitem" onClick={handleLogout} tabIndex={isUserMenuOpen ? 0 : -1}>
                      <LogOut size={16} />
                      Logout
                    </button>
                  </li>
                </ul>
              </div>
            </div>
          </div>
        </nav>

        {/* Main content */}
        <div className="pt-16">
          {/* Add your routes and components here */}
        </div>
      </div>
    </div>
  );
};


export default App;
