// import React, { useState, useEffect, useRef } from "react";
// import { createPortal } from "react-dom";
// import { IoClose } from "react-icons/io5";
// import { MapContainer, TileLayer, Marker, Popup, useMap } from "react-leaflet";
// import "leaflet/dist/leaflet.css";
// import L from "leaflet";
// import { FaRegHeart, FaHeart } from "react-icons/fa";
// import { BiRupee } from "react-icons/bi";
// import { AiOutlineInfo } from "react-icons/ai";
// import axios from "axios";
// import { useLocation } from "react-router-dom";
// import { Link } from "react-router-dom";
// import { RiArrowDropDownLine, RiRuler2Line } from "react-icons/ri";
// import { MdOutlineNavigateBefore, MdOutlineNavigateNext, MdApartment } from "react-icons/md";
// import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
// import { faShareNodes, faUserCircle } from "@fortawesome/free-solid-svg-icons";
// import { AiOutlineUser, AiOutlineClockCircle } from "react-icons/ai";
// import { MdOutlineBedroomParent } from "react-icons/md";
// import { FaMapMarkerAlt } from "react-icons/fa";
// import { BiArea } from "react-icons/bi";
// import { FaRupeeSign, FaBath, FaUser, FaWhatsapp, FaPhone } from "react-icons/fa";
// import { faChair } from "@fortawesome/free-solid-svg-icons";
// import { PiShareNetworkLight } from "react-icons/pi";
// import { ShareNetwork } from "@phosphor-icons/react";
// import { PiCubeFocus } from "react-icons/pi";
// import ShareModal from "../containers/ShareModal";
// import Slider from "react-slick";
// import { Heart, Building2 } from "lucide-react";
// import { toast } from "react-toastify";
// import { useCity } from "./SearchContext";
// import Login1 from "../auth/Login1";
// import SignUp1 from "../auth/SignUp1";
// import ContactDetails from "../containers/ContactDetails";
// import { FaPhoneAlt } from "react-icons/fa";
// import { getResultsTitle } from "./getResultsTitle";
// const userLocation = JSON.parse(sessionStorage.getItem("userLocation"));
// function calculateDistance(lat1, lon1, lat2, lon2) {
//   const R = 6371;
//   const dLat = (lat2 - lat1) * (Math.PI / 180);
//   const dLon = (lon2 - lon1) * (Math.PI / 180);
//   const a =
//     Math.sin(dLat / 2) * Math.sin(dLat / 2) +
//     Math.cos(lat1 * (Math.PI / 180)) *
//     Math.cos(lat2 * (Math.PI / 180)) *
//     Math.sin(dLon / 2) *
//     Math.sin(dLon / 2);
//   const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
//   return R * c;
// }

// /**
//  * Enables Leaflet's scroll-wheel zoom ONLY while the cursor is over the
//  * map container, and disables it as soon as the cursor leaves — so the
//  * page scrolls normally everywhere else. No UI/markers/popups/controls
//  * are affected; this only toggles the wheel-zoom interaction handler.
//  */
// function ScrollWheelZoomOnHover() {
//   const map = useMap();

//   useEffect(() => {
//     if (!map) return;

//     // Start disabled so page scroll works by default
//     map.scrollWheelZoom.disable();

//     const container = map.getContainer();

//     const enableZoom = () => map.scrollWheelZoom.enable();
//     const disableZoom = () => map.scrollWheelZoom.disable();

//     container.addEventListener("mouseenter", enableZoom);
//     container.addEventListener("mouseleave", disableZoom);

//     return () => {
//       container.removeEventListener("mouseenter", enableZoom);
//       container.removeEventListener("mouseleave", disableZoom);
//       map.scrollWheelZoom.disable();
//     };
//   }, [map]);

//   return null;
// }

// const AdvisorDashboard = () => {
//   const [hoveredPropertyId, setHoveredPropertyId] = useState(null);
//   const [squareFtDropdownOpen, setSquareFtDropdownOpen] = useState(false);
//   const [sortBy, setSortBy] = useState("");
//   const [verifiedOnly, setVerifiedOnly] = useState(false);
//   const [appliedSortBy, setAppliedSortBy] = useState("");
//   const [appliedVerifiedOnly, setAppliedVerifiedOnly] = useState(false);
//   const location = useLocation();
//   const [properties, setProperties] = useState([]);
//   const [loading, setLoading] = useState(true);
//   const [error, setError] = useState(null);
//   const [isFavorited, setIsFavorited] = useState(false);
//   const queryParams = new URLSearchParams(location.search);
//   const cityFromState = location.state?.cityName || "";
//   const label = queryParams.get("label");
//   const [search, setSearch] = useState("");
//   const [propertyType, setPropertyType] = useState("");
//   const [bhkType, setBhkType] = useState("");
//   const [furnishedStatus, setFurnishedStatus] = useState("");
//   const [minSquareFt, setMinSquareFt] = useState("");
//   const [maxSquareFt, setMaxSquareFt] = useState("");
//   const [filtersApplied, setFiltersApplied] = useState(false);
//   const [activePropertyId, setActivePropertyId] = useState(null);
//   const [currentShareUrl, setCurrentShareUrl] = useState("");
//   const [isShareModalOpen, setIsShareModalOpen] = useState(false);
//   const [activeShareId, setActiveShareId] = useState(null);
//   const accessToken = sessionStorage.getItem("accessToken");
//   const [activeIndexes, setActiveIndexes] = useState({});
//   const { searchCity, setSearchCity } = useCity();
//   const [currentPage, setCurrentPage] = useState(1);
//   const [totalPages, setTotalPages] = useState(1);
//   const [totalResults, setTotalResults] = useState(0);
//   const itemsPerPage = 10;
//   const [priceDropdownOpen, setPriceDropdownOpen] = useState(false);
//   const [minPrice, setMinPrice] = useState("");
//   const [maxPrice, setMaxPrice] = useState("");
//   const [currentIndex, setCurrentIndex] = useState(0);
//   const [propertyImages, setPropertyImages] = useState([]);
//   // Modal open states
//   const [postedBy, setPostedBy] = useState("");
//   const [isLoginModalOpen, setIsLoginModalOpen] = useState(false);
//   const [isSignUpModalOpen, setIsSignUpModalOpen] = useState(false);
//   const toggleSquareFtDropdown = () => {
//     setSquareFtDropdownOpen((prev) => !prev);
//   };

//   const [constructionStatus, setConstructionStatus] = useState([]);
//   const [constructionOpen, setConstructionOpen] = useState(false);
//   const [amenitiesList, setAmenitiesList] = useState([]);
//   const [selectedAmenities, setSelectedAmenities] = useState([]);
//   const [amenitiesOpen, setAmenitiesOpen] = useState(false);
//   const [bathrooms, setBathrooms] = useState("");
//   const [facing, setFacing] = useState("");
//   const [withPhoto, setWithPhoto] = useState("");
//   const [withVideos, setWithVideos] = useState("");
//   const [areaIn, setAreaIn] = useState("sq.ft");
//   const [sharingType, setSharingType] = useState([]);
//   const [availableFrom, setAvailableFrom] = useState([]);

//   const [sharingTypeOpen, setSharingTypeOpen] = useState(false);
//   const [availableFromOpen, setAvailableFromOpen] = useState(false);
//   const [availableFor, setAvailableFor] = useState([]);
//   const [availableForOpen, setAvailableForOpen] = useState(false);
//   const [capacity, setCapacity] = useState([]);
//   const [capacityOpen, setCapacityOpen] = useState(false);
//   const [investmentOptions, setInvestmentOptions] = useState([]);
//   const [purchaseType, setPurchaseType] = useState("");
//   const [investmentOpen, setInvestmentOpen] = useState(false);

//   const [plotLandTypes, setPlotLandTypes] = useState([]);
//   const [plotLandOpen, setPlotLandOpen] = useState(false);

//   const [officeType, setOfficeType] = useState([]);
//   const [retailType, setRetailType] = useState([]);
//   const [otherCommercialType, setOtherCommercialType] = useState([]);

//   const [officeTypeOpen, setOfficeTypeOpen] = useState(false);
//   const [retailTypeOpen, setRetailTypeOpen] = useState(false);
//   const [otherCommercialOpen, setOtherCommercialOpen] = useState(false);

//   const [selectedProperty, setSelectedProperty] = useState(null);
//   const [isContactModalOpen, setIsContactModalOpen] = useState(false);

//   const [buildingType, setBuildingType] = useState("");
//   const [propertyType2, setPropertyType2] = useState([]);
//   const [mode, setMode] = useState("search");
//   const [propertyTypeOpen, setPropertyTypeOpen] = useState(false);
//   const propertyTypeButtonRef = useRef(null);
//   //Property Portal
//   const [propertyTypeDropdownPos, setPropertyTypeDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   // Budget Portal
//   const budgetButtonRef = useRef(null);

//   const [budgetDropdownPos, setBudgetDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Construction Portal
//   const constructionButtonRef = useRef(null);

//   const [constructionDropdownPos, setConstructionDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Amenities Portal
//   const amenitiesButtonRef = useRef(null);
//   const [amenitiesDropdownPos, setAmenitiesDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Area Portal
//   const areaButtonRef = useRef(null);
//   const [areaDropdownPos, setAreaDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Sharing Type Portal
//   const sharingTypeButtonRef = useRef(null);
//   const [sharingTypeDropdownPos, setSharingTypeDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Available Portal
//   const availableFromButtonRef = useRef(null);
//   const [availableFromDropdownPos, setAvailableFromDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Available for Portal
//   const availableForButtonRef = useRef(null);
//   const [availableForDropdownPos, setAvailableForDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Capacity Portal
//   const capacityButtonRef = useRef(null);
//   const [capacityDropdownPos, setCapacityDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Invesment Portal
//   const investmentButtonRef = useRef(null);
//   const [investmentDropdownPos, setInvestmentDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Plot Land Type
//   const plotLandButtonRef = useRef(null);
//   const [plotLandDropdownPos, setPlotLandDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 0,
//   });
//   //Office Type
//   const officeTypeButtonRef = useRef(null);
//   const [officeTypeDropdownPos, setOfficeTypeDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 0,
//   });
//   //Retail Type
//   const retailTypeButtonRef = useRef(null);
//   const [retailTypeDropdownPos, setRetailTypeDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 0,
//   });
//   //Other Commercial Type
//   const otherCommercialButtonRef = useRef(null);
//   const [otherCommercialDropdownPos, setOtherCommercialDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 0,
//   });

//   const [freeViewCount, setFreeViewCount] = useState(0);
//   const [paidViewCount, setPaidViewCount] = useState(0);
//   const [showUpgradePrompt, setShowUpgradePrompt] = useState(false);

//   const officeTypeOptions = [
//     "Ready to move office space",
//     "Bare shell office space",
//     "Co-working office space",
//   ];

//   const retailTypeOptions = [
//     "Mall",
//     "Commercial Project",
//     "Residential Project",
//     "Retail Complex/Building",
//     "Market/High Street",
//   ];

//   const otherCommercialOptions = [
//     "Factory",
//     "Ware House",
//     "Hotel Resorts",
//     "Guest-House/Banquet-Halls",
//     "Cold Storage",
//     "Manufacturing",
//     "Others",
//   ];

//   const commercialPropertyOptions = [
//     "Ready to move office space",
//     "Bare shell office space",
//     "Ware House",
//     "Factory",
//     "Hotel/Resorts",
//     "Others",
//     "Plot/Land",
//     "Cold Storage",
//     "Manufacturing",
//     "Guest-House/Banquet-Halls",
//     "Retail", // important
//   ];

//   const plotLandOptions = [
//     "Commercial Land/Inst. Land",
//     "Industrial Lands/Plots",
//     "Agricultural/Farm Land",
//   ];

//   const investmentOptionsList = [
//     "Pre-leased Spaces",
//     "Restaurants",
//     "SCO Plots",
//     "Business Center",
//     "Food Court",
//     "Multiplex",
//     "Co-working",
//     "Corner Shop",
//     "Main Road Shop"
//   ];

//   const purchaseTypeOptions = ["Resale", "New bookings"];

//   const priceOptions = [
//     500000,
//     1000000,
//     1500000,
//     2000000,
//     2500000,
//     3000000,
//     3500000,
//     4000000,
//     4500000,
//     5000000,
//     5500000,
//     6000000,
//     6500000,
//     7000000,
//     7500000,
//     8000000,
//     8500000,
//     9000000,
//     9500000,
//     10000000,
//     12500000,
//     15000000,
//     17500000,
//     20000000,
//     25000000,
//     30000000,
//     40000000,
//     50000000,
//     75000000,
//     100000000,
//     150000000,
//     200000000,
//     250000000,
//     300000000,
//     400000000,
//     500000000,
//     600000000,
//     700000000,
//     750000000,
//     900000000,
//     1000000000,
//     1500000000,
//     2000000000,
//     2500000000,
//     3000000000,
//     4000000000,
//     5000000000,
//     6000000000,
//     7000000000,
//     7500000000,
//     9000000000,
//     10000000000,
//   ];

//   const rentPriceOptions = [
//     5000,
//     6000,
//     7000,
//     8000,
//     9000,
//     10000,
//     15000,
//     20000,
//     25000,
//     30000,
//     40000,
//     50000,
//     60000,
//     70000,
//     80000,
//     90000,
//     100000,
//     200000,
//     300000,
//     400000,
//     500000,
//     600000,
//     700000,
//     800000,
//     900000,
//     1000000,
//   ];

//   const pgPriceOptions = [
//     5000,
//     6000,
//     7000,
//     8000,
//     9000,
//     10000,
//     15000,
//     20000,
//     25000,
//     30000,
//     40000,
//     50000,
//     60000,
//     70000,
//     80000,
//     90000,
//     100000,
//     200000,
//     300000,
//     400000,
//     500000,
//     600000,
//     700000,
//     800000,
//     900000,
//     1000000,
//   ];

//   const budgetOptions =
//     propertyType === "Rent"
//       ? rentPriceOptions
//       : propertyType === "PG/Co-living"
//         ? pgPriceOptions
//         : priceOptions;


//   const areaUnits = [
//     "sq.ft",
//     "sq.yards",
//     "sq.m",
//     "acre",
//     "marla",
//     "cents",
//     "bigha",
//     "kottah",
//     "kanal",
//     "grounds",
//     "ares",
//     "biswa",
//     "guntha",
//     "aankadam",
//     "hectares",
//     "rood",
//     "chataks",
//     "perch",
//   ];

//   const getTimeAgo = (dateString) => {
//     if (!dateString) return "";

//     const now = new Date();
//     const created = new Date(dateString);

//     const diffMs = now - created;

//     const minutes = Math.floor(diffMs / (1000 * 60));
//     const hours = Math.floor(diffMs / (1000 * 60 * 60));
//     const days = Math.floor(diffMs / (1000 * 60 * 60 * 24));

//     if (minutes < 60) {
//       return `${minutes} min ago`;
//     }

//     if (hours < 24) {
//       return `${hours} hr${hours > 1 ? "s" : ""} ago`;
//     }

//     if (days < 30) {
//       return `${days} day${days > 1 ? "s" : ""} ago`;
//     }

//     const months = Math.floor(days / 30);

//     if (months < 12) {
//       return `${months} month${months > 1 ? "s" : ""} ago`;
//     }

//     const years = Math.floor(months / 12);

//     return `${years} year${years > 1 ? "s" : ""} ago`;
//   };
//   const getCategoryBadge = (property) => {
//     const category = (property.property_category_type || "")
//       .trim()
//       .toLowerCase();

//     const building = (property.building_type || "")
//       .trim()
//       .toLowerCase();

//     let badgeText = "";
//     const badgeColor = "bg-[#8B1E3F]";

//     // Commercial Buy
//     if (
//       building.includes("commercial") &&
//       (category.includes("buy") || category.includes("sale"))
//     ) {
//       badgeText = "COMMERCIAL BUY";
//     }

//     // Commercial Lease
//     else if (
//       building.includes("commercial") &&
//       (category.includes("rent") || category.includes("lease"))
//     ) {
//       badgeText = "COMMERCIAL LEASE";
//     }

//     // Residential Buy
//     else if (
//       building.includes("residential") &&
//       (category.includes("buy") || category.includes("sale"))
//     ) {
//       badgeText = "FOR BUY";
//     }

//     // Residential Rent
//     else if (
//       building.includes("residential") &&
//       (category.includes("rent") || category.includes("lease"))
//     ) {
//       badgeText = "FOR RENT";
//     }

//     // PG / Co-Living
//     else if (
//       category.includes("pg") ||
//       category.includes("co-living") ||
//       category.includes("co living") ||
//       category.includes("coliving")
//     ) {
//       badgeText = "PG / CO-LIVING";
//     }

//     return {
//       badgeText,
//       badgeColor,
//     };
//   };
//   const DEFAULT_CENTER = [18.5204, 73.8567];
//   const getMapCenter = () => {
//     const firstValid = properties.find((property) => {
//       const lat = Number(property.latitude);
//       const lng = Number(property.longitude);

//       return Number.isFinite(lat) && Number.isFinite(lng);
//     });

//     if (firstValid) {
//       return [Number(firstValid.latitude), Number(firstValid.longitude)];
//     }

//     return DEFAULT_CENTER;
//   };

//   const formatPriceMinMax = (value) => {
//     const num = Number(value);
//     if (num >= 10000000)
//       return (num / 10000000).toFixed(1).replace(/\.0$/, "") + " Cr";
//     if (num >= 100000)
//       return (num / 100000).toFixed(1).replace(/\.0$/, "") + " L";
//     if (num >= 1000) return (num / 1000).toFixed(1).replace(/\.0$/, "") + " K";
//     return num;
//   };

//   //  Add to favorites
//   const addToFavorites = async (PropertyId) => {
//     if (!accessToken) {
//       toast.error("You must be logged in to perform this action");
//       return;
//     }

//     try {
//       const response = await axios.post(
//         `${process.env.REACT_APP_API_URL}/cust_api/add_to_favorite`,
//         {
//           user_id: accessToken,
//           property_id: PropertyId,
//         },
//       );
//       loadProperties();
//     } catch (error) {
//       loadProperties();
//       console.error("Error adding property to favorites:", error);
//     }
//   };

//   //  Remove to favorites
//   const removeFromFavorites = async (favoriteId) => {
//     const formData = new FormData();
//     formData.append("favorite_id", favoriteId);

//     try {
//       const response = await axios.delete(
//         `${process.env.REACT_APP_API_URL}/cust_api/remove_from_favorite`,
//         { data: formData },
//       );

//       if (response.data.status === 1) {
//         loadProperties();
//       } else {
//         loadProperties();
//         console.error("Failed to remove:", response.data.message);
//       }
//     } catch (error) {
//       console.error("Error unfavoriting:", error);
//     }
//   };

//   const togglePriceDropdown = () => {
//     setPriceDropdownOpen((prev) => !prev);
//   };

//   const handlePrev = () => {
//     setCurrentIndex((prev) =>
//       prev === 0 ? propertyImages.length - 1 : prev - 1,
//     );
//   };

//   const handleNext = () => {
//     setCurrentIndex((prev) =>
//       prev === propertyImages.length - 1 ? 0 : prev + 1,
//     );
//   };

//   const fetchAmenities = async () => {
//     try {
//       const formData = new FormData();

//       const response = await axios.post(
//         "https://api.nowaybroker.com/cust_api/get_amenities",
//         formData,
//       );

//       if (response.data.status === 1) {
//         setAmenitiesList(response.data.data);
//       }
//     } catch (error) {
//       console.log("Amenities fetch failed", error);
//     }
//   };

//   const toggleAmenity = (id) => {
//     const value = String(id);

//     setSelectedAmenities((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   const togglePropertyType = (type) => {
//     if (propertyType === "Commercial Lease" && buildingType === "Commercial") {
//       // Single select behavior
//       setPropertyType2([type]);
//     } else {
//       // Existing multi-select behavior
//       setPropertyType2((prev) =>
//         prev.includes(type)
//           ? prev.filter((item) => item !== type)
//           : [...prev, type],
//       );
//     }
//   };

//   const incrementBathrooms = () => {
//     setBathrooms((prev) => {
//       const current = parseInt(prev) || 0;
//       return current < 20 ? String(current + 1) : prev;
//     });
//   };

//   const decrementBathrooms = () => {
//     setBathrooms((prev) => {
//       const current = parseInt(prev) || 0;
//       return current > 0 ? String(current - 1) : "";
//     });
//   };

//   const handleBathroomInput = (e) => {
//     const value = e.target.value;

//     if (value === "") {
//       setBathrooms("");
//       return;
//     }

//     const numericValue = parseInt(value);

//     if (!isNaN(numericValue) && numericValue >= 0 && numericValue <= 20) {
//       setBathrooms(String(numericValue));
//     }
//   };

//   useEffect(() => {
//     if (label) {
//       setPostedBy(label);
//     }
//   }, [label]);

//   useEffect(() => {
//     fetchAmenities();
//   }, []);

//   useEffect(() => {
//     if (!label) return;

//     if (label === "Buy" || label === "Rent") {
//       setPropertyType(label);
//       setBuildingType("Residential");
//     } else if (label === "Commercial Buy" || label === "Commercial Lease") {
//       setPropertyType(label);
//       setBuildingType("Commercial");
//     } else {
//       setPropertyType(label);
//     }
//   }, [label]);
//   useEffect(() => {
//     setError(null);
//     const style = document.createElement("style");
//     style.innerHTML = `
//       .leaflet-popup-content-wrapper {
//         margin-bottom: 50px !important;
//         padding: 0 !important;
//       }

//       .leaflet-popup-content {
//         margin: 0 !important;
//         padding: 0 !important;
//       }

//       .leaflet-container a.leaflet-popup-close-button {
//         z-index: 1000;
//         top: 5px !important;
//         left: 10px;
//         border: none;
//         background-color: rgba(0, 0, 0, 0.6);
//         color: white;
//         cursor: pointer;
//         border-radius: 50%;
//       }

//       .leaflet-container a.leaflet-popup-close-button:hover {
//         background-color: rgba(0, 0, 0, 0.9);
//         color: white;
//       }

//       .leaflet-container .leaflet-popup-heart-button {
//         z-index: 1000;
//         position: absolute;
//         top: 5px;
//         right: 10px;
//         width: 26px;
//         height: 24px;
//         border: none;
//         background-color: rgba(0, 0, 0, 0.6);
//         color: white;
//         cursor: pointer;
//         border-radius: 20%;
//         display: flex;
//         align-items: center;
//         justify-content: center;
//         padding: 1px;
//       }

//       .leaflet-container .leaflet-popup-heart-button:hover {
//         background-color: rgba(0, 0, 0, 0.9);
//         color: white;
//       }

//       .custom-marker.active .marker-wrapper .price-tooltip{
//          background-color: green;
//       }

//       .marker-wrapper {
//         position: relative;
//         display: flex;
//         justify-content: center;
//         align-items: center;
//       }

//       .price-tooltip {
//   background: white;
//   color: black;
//   padding: 8px 12px;
//   border-radius: 18px;
//   font-weight: bold;
//   font-size: 1.1rem;
//   box-shadow: 0 2px 6px rgba(0, 0, 0, 0.15);
//   position: relative;
//   text-align: center;
//   white-space: nowrap;
//   z-index: 10;
// }


//       .price-tooltip:hover {
//         background-color: gray;
//         color: white;
//       }

//       .price-tooltip .pointer {
//         position: absolute;
//         bottom: -8px;
//         left: 50%;
//         transform: translateX(-50%);
//         width: 0;
//         height: 0;
//         border-left: 8px solid transparent;
//         border-right: 8px solid transparent;
//         border-top: 8px solid white;
//         background-color: lightgray;
//       }


//       .custom-marker {
//         display: flex;
//         align-items: center;
//         justify-content: center;
//       }
//       input[type="number"]::-webkit-outer-spin-button,
//       input[type="number"]::-webkit-inner-spin-button {
//         -webkit-appearance: none;
//         margin: 0;
//       }

//       input[type="number"] {
//         -moz-appearance: textfield;
//       }

//       .custom-button {
//         font-family: "Arial", sans-serif;
//         font-size: 1.5rem;
//         background-color: #fff;
//         padding: 0.5rem;
//         text-align: center;
//         cursor: pointer;
//       }

//       .custom-button:hover {
//         background-color: #f0f0f0;
//         color: #333;
//       }
//     `;
//     document.head.appendChild(style);
//   }, []);

//   const loadProperties = async () => {
//     try {
//       setLoading(true);

//       const formData = new FormData();

//       formData.append("page", currentPage);
//       formData.append("page_size", itemsPerPage);


//       // Use selected Property Category when filters are applied.
//       // Otherwise use the dashboard label.
//       const selectedCategory = filtersApplied ? propertyType : label;

//       if (selectedCategory === "Commercial Buy") {
//         formData.append("property_category_type", "Buy");
//         formData.append("building_type", "Commercial");
//       } else if (selectedCategory === "Commercial Lease") {
//         formData.append("property_category_type", "Rent");
//         formData.append("building_type", "Commercial");
//       } else if (selectedCategory === "Buy") {
//         formData.append("property_category_type", "Buy");
//         formData.append("building_type", "Residential");
//       } else if (selectedCategory === "Rent") {
//         formData.append("property_category_type", "Rent");
//         formData.append("building_type", "Residential");
//       } else if (selectedCategory === "PG/Co-living") {
//         formData.append("property_category_type", "PG/Co-living");
//       } else if (!filtersApplied && (postedBy || label)) {
//         formData.append("user_type", postedBy || label);
//       }

//       const cityFromSession = sessionStorage.getItem("cityName");

//       const cityToUse =
//         searchCity && searchCity.trim() !== ""
//           ? searchCity.trim()
//           : cityFromState || cityFromSession || "";

//       if (cityToUse) {
//         formData.append("city_name", cityToUse);
//       }
//       if (appliedSortBy) {
//         formData.append("sort_by", appliedSortBy); // newest | oldest | price_low | price_high
//       }
//       if (appliedVerifiedOnly) {
//         formData.append("verified", true);
//       }

//       if (filtersApplied) {
//         if (search) {
//           formData.append("search_keyword", search);
//         }

//         if (buildingType) {
//           formData.append("building_type", buildingType);
//         }

//         if (
//           propertyType === "Commercial Lease" &&
//           buildingType === "Commercial"
//         ) {
//           const mapped = mapCommercialLeaseTypes({
//             propertyType2,
//             officeType,
//             retailType,
//             otherCommercialType,
//             plotLandTypes,
//           });

//           if (mapped.property_type.length > 0) {
//             formData.append("property_type", mapped.property_type.join(","));
//           }

//           if (mapped.office_type.length > 0) {
//             formData.append("office_type", mapped.office_type.join(","));
//           }

//           if (mapped.sub_sub_property_type.length > 0) {
//             formData.append(
//               "sub_sub_property_type",
//               mapped.sub_sub_property_type.join(","),
//             );
//           }
//         }
//         else if (propertyType === "Commercial Buy") {
//           const mapped = mapCommercialTypes(propertyType2);

//           if (mapped.property_type.length > 0) {
//             formData.append("property_type", mapped.property_type.join(","));
//           }

//           if (mapped.office_type.length > 0) {
//             formData.append("office_type", mapped.office_type.join(","));
//           }

//           if (mapped.sub_sub_property_type.length > 0) {
//             formData.append(
//               "sub_sub_property_type",
//               mapped.sub_sub_property_type.join(","),
//             );
//           }
//         }
//         else {
//           if (propertyType2.length > 0) {
//             formData.append("property_type", propertyType2.join(","));
//           }
//         }

//         if (bhkType) {
//           formData.append("bhk_type", bhkType);
//         }

//         if (furnishedStatus) {
//           formData.append("furnished_type", furnishedStatus);
//         }

//         if (minPrice) {
//           formData.append("min_price", minPrice);
//         }

//         if (maxPrice) {
//           formData.append("max_price", maxPrice);
//         }

//         if (minSquareFt) {
//           formData.append("min_area", minSquareFt);
//         }

//         if (maxSquareFt) {
//           formData.append("max_area", maxSquareFt);
//         }

//         if ((minSquareFt || maxSquareFt) && areaIn) {
//           formData.append("area_in", areaIn);
//         }

//         if (constructionStatus.length > 0) {
//           formData.append("construction_status", constructionStatus.join(","));
//         }

//         if (selectedAmenities.length > 0) {
//           formData.append("amenities", selectedAmenities.join(","));
//         }

//         if (bathrooms) {
//           formData.append("number_of_minimum_bathrooms", bathrooms);
//         }

//         if (facing) {
//           formData.append("facing", facing);
//         }

//         if (withPhoto) {
//           formData.append("with_photo", withPhoto);
//         }

//         if (withVideos) {
//           formData.append("with_videos", withVideos);
//         }

//         if (availableFor.length > 0) {
//           formData.append("available_for", availableFor.join(","));
//         }

//         if (sharingType.length > 0) {
//           formData.append("sharing_type", sharingType.join(","));
//         }

//         if (availableFrom.length > 0) {
//           formData.append("available_from", availableFrom.join(","));
//         }

//         if (capacity.length > 0) {
//           formData.append("available_beds", mapCapacityToBeds(capacity));
//         }

//         if (investmentOptions.length > 0) {
//           formData.append("investment_options", investmentOptions.join(","));
//         }

//         if (purchaseType) {
//           formData.append("purchase_type", purchaseType);
//         }
//       }

//       const response = await axios.post(
//         `${process.env.REACT_APP_API_URL}/cust_api/filter_property`,
//         formData,
//         {
//           headers: {
//             "Content-Type": "multipart/form-data",
//           },
//         },
//       );

//       if (response.status === 200 && response.data.status === 1) {
//         setProperties(response.data.data || []);
//         setTotalPages(response.data.total_pages || 1);
//         setTotalResults(response.data.total_count || 0);
//         setError(null);
//       }
//       else {
//         setProperties([]);
//         setTotalPages(1);
//         setTotalResults(0);
//         setError("No properties available");
//       }
//     } catch (error) {
//       console.error("Load Properties Error:", error);

//       setProperties([]);
//       setTotalPages(1);
//       setTotalResults(0);
//       setError("Failed to load properties.");
//     } finally {
//       setLoading(false);
//     }
//   };
//   useEffect(() => {
//     loadProperties();
//   }, [label, currentPage, searchCity, filtersApplied, appliedSortBy, appliedVerifiedOnly]);

//   const formatPrice = (price) => {
//     if (price === null || price === undefined || price === "") return "";

//     price = Number(price);

//     const formatNumber = (num) => {
//       return num % 1 === 0
//         ? num.toFixed(0)
//         : num.toFixed(2).replace(/\.?0+$/, "");
//     };

//     if (price >= 10000000) {
//       return `₹ ${formatNumber(price / 10000000)} Cr`;
//     } else if (price >= 100000) {
//       return `₹ ${formatNumber(price / 100000)} L`;
//     } else if (price >= 1000) {
//       return `₹ ${formatNumber(price / 1000)} K`;
//     } else {
//       return `₹ ${price}`;
//     }
//   };

//   const createCustomIcon = (property, isActive = false) => {
//     let displayValue = "";
//     if (property.property_category_type === "Buy" && property.property_price) {
//       displayValue = formatPrice(property.property_price);
//     } else if (property.property_category_type === "Rent" && property.rent) {
//       displayValue = formatPrice(property.rent);
//     }

//     return L.divIcon({
//       className: `custom-marker ${isActive ? "active" : ""}`,
//       html: `
//         <div class="marker-wrapper">
//           <div class="price-tooltip">
//             ${displayValue}
//             <div class="pointer"></div>
//           </div>
//         </div>
//       `,
//       iconSize: [50, 60],
//       iconAnchor: [25, 60],
//     });
//   };

//   const handleButtonClick = async () => {
//     if (filtersApplied) {
//       setPropertyType("");
//       setBuildingType("");
//       setBhkType("");
//       setFurnishedStatus("");
//       setMinPrice("");
//       setMaxPrice("");
//       setMinSquareFt("");
//       setMaxSquareFt("");
//       setPostedBy("");
//       setConstructionStatus([]);
//       setSelectedAmenities([]);
//       setBathrooms("");
//       setFacing("");
//       setWithPhoto("");
//       setWithVideos("");
//       setPropertyType2([]);
//       setAvailableFor([]);
//       setSharingType([]);
//       setAvailableFrom([]);
//       setCapacity([]);
//       setInvestmentOptions([]);
//       setPurchaseType("");

//       setPlotLandTypes([]);

//       // Reset Sort By & Verified (both selected and applied state)
//       setSortBy("");
//       setVerifiedOnly(false);
//       setAppliedSortBy("");
//       setAppliedVerifiedOnly(false);

//       setPriceDropdownOpen(false);
//       setSquareFtDropdownOpen(false);
//       setAmenitiesOpen(false);

//       setFiltersApplied(false);
//       setMode("search");
//       setCurrentPage(1);

//       loadProperties();
//     } else {
//       // Lock in the currently selected Sort By & Verified values
//       setAppliedSortBy(sortBy);
//       setAppliedVerifiedOnly(verifiedOnly);

//       setFiltersApplied(true);
//       setMode("filter");
//       setCurrentPage(1);

//       loadProperties();
//       setAreaIn("sq.ft");
//     }
//   };

//   const toggleFavorite = async (propertyId) => {
//     const userId = sessionStorage.getItem("accessToken");
//     if (!userId) {
//       alert("Please log in to save properties to your favorites.");
//       return;
//     }

//     const data = { user_id: userId, property_id: propertyId };

//     try {
//       if (!isFavorited) {
//         await axios.post(
//           `${process.env.REACT_APP_API_URL}/cust_api/add_to_favorite`,
//           data,
//         );
//         setIsFavorited(true);
//         alert("Property has been saved to your favorites!");
//       } else {
//         await axios.post(
//           `${process.env.REACT_APP_API_URL}/cust_api/remove_from_favorite`,
//           data,
//         );
//         setIsFavorited(false);
//         alert("Property has been removed from your favorites!");
//       }
//     } catch (error) {
//       alert("Failed to update the property. Please try again.");
//     }
//   };

//   useEffect(() => {
//     window.scrollTo({ top: 0, behavior: "smooth" });
//   }, [currentPage]);

//   const openShareModal1 = (url, propertyId) => {
//     setCurrentShareUrl(url);
//     setActiveShareId(propertyId);
//     setIsShareModalOpen(true);
//   };

//   const handleCloseShareModal = () => {
//     setIsShareModalOpen(false);
//     setActiveShareId(null);
//   };

//   const handleSaveSearch = async () => {
//     if (!accessToken) {
//       toast.error("Please login first to save search.");
//       setIsLoginModalOpen(true);
//       return;
//     }

//     try {
//       const propertyIds = [];
//       const propertyNames = [];
//       const propertyCategories = [];
//       const buildingTypes = [];

//       properties.forEach((prop) => {
//         propertyIds.push(prop._id || "");
//         propertyNames.push(prop.property_name || "");
//         propertyCategories.push(prop.property_category_type || "");
//         buildingTypes.push(prop.building_type || "");
//       });

//       const formData = new FormData();

//       formData.append("user_id", accessToken);
//       formData.append("property_id", propertyIds.join("|"));
//       formData.append("property_name", propertyNames.join("|"));
//       formData.append("property_category_type", propertyCategories.join("|"));
//       formData.append("building_type", buildingTypes.join("|"));

//       const cityFromSession = sessionStorage.getItem("cityName");

//       formData.append("city_name", searchCity || cityFromSession || "");
//       formData.append("search_keyword", search || "");

//       if (
//         propertyType === "Commercial Lease" &&
//         buildingType === "Commercial"
//       ) {
//         const mapped = mapCommercialLeaseTypes({
//           propertyType2,
//           officeType,
//           retailType,
//           otherCommercialType,
//           plotLandTypes,
//         });

//         if (mapped.property_type.length)
//           formData.append("property_type", mapped.property_type.join(","));

//         if (mapped.office_type.length)
//           formData.append("office_type", mapped.office_type.join(","));

//         if (mapped.sub_sub_property_type.length)
//           formData.append(
//             "sub_sub_property_type",
//             mapped.sub_sub_property_type.join(","),
//           );
//       } else if (propertyType === "Commercial Buy") {
//         const mapped = mapCommercialTypes(propertyType2);

//         if (mapped.property_type.length)
//           formData.append("property_type", mapped.property_type.join(","));

//         if (mapped.office_type.length)
//           formData.append("office_type", mapped.office_type.join(","));

//         if (mapped.sub_sub_property_type.length)
//           formData.append(
//             "sub_sub_property_type",
//             mapped.sub_sub_property_type.join(","),
//           );
//       } else {
//         if (propertyType2.length > 0) {
//           formData.append("property_type", propertyType2.join(","));
//         }
//       }

//       if (bhkType) formData.append("bhk_type", bhkType);
//       if (furnishedStatus) formData.append("furnished_type", furnishedStatus);
//       if (minPrice) formData.append("min_price", minPrice);
//       if (maxPrice) formData.append("max_price", maxPrice);
//       if (minSquareFt) formData.append("min_area", minSquareFt);
//       if (maxSquareFt) formData.append("max_area", maxSquareFt);
//       if (areaIn) formData.append("area_in", areaIn);
//       if (postedBy) formData.append("user_type", postedBy);

//       if (constructionStatus.length > 0) {
//         formData.append("construction_status", constructionStatus.join(","));
//       }

//       if (selectedAmenities.length > 0) {
//         formData.append("amenities", selectedAmenities.join(","));
//       }

//       if (bathrooms) formData.append("no_of_bathrooms", bathrooms);
//       if (facing) formData.append("facing", facing);
//       if (withPhoto) formData.append("with_photo", withPhoto);
//       if (withVideos) formData.append("with_videos", withVideos);

//       if (availableFor.length > 0) {
//         formData.append("available_for", availableFor.join(","));
//       }

//       if (sharingType.length > 0) {
//         formData.append("sharing_type", sharingType.join(","));
//       }

//       if (availableFrom.length > 0) {
//         formData.append("available_from", availableFrom.join(","));
//       }

//       if (capacity.length > 0) {
//         formData.append("available_beds", mapCapacityToBeds(capacity));
//       }

//       if (investmentOptions.length > 0) {
//         formData.append("investment_options", investmentOptions.join(","));
//       }

//       if (purchaseType) {
//         formData.append("purchase_type", purchaseType);
//       }

//       const response = await fetch(
//         `${process.env.REACT_APP_API_URL}/cust_api/add_save_search_property`,
//         {
//           method: "POST",
//           body: formData,
//         },
//       );

//       const result = await response.json();

//       if (response.ok && result.status === 1) {
//         toast.success("Search saved successfully!");
//       } else {
//         toast.error(result.message || "Failed to save search.");
//       }
//     } catch (error) {
//       console.error("Save Search Error:", error);
//       toast.error("Something went wrong.");
//     }
//   };

//   const shouldShowFacingFilter = () => {
//     return propertyType2.includes("Plot/Land");
//   };

//   const getFilteredPropertyTypes = () => {
//     if (propertyType === "Commercial Lease" && buildingType === "Commercial") {
//       return [
//         "Office Space",
//         "Retail Shops/Showrooms",
//         "Other Commercial spaces",
//         "Plot/Land",
//       ];
//     }
//     if (propertyType === "Commercial Buy" || buildingType === "Commercial") {
//       return commercialPropertyOptions;
//     }

//     if (propertyType === "Buy") {
//       return [
//         "Flat/Apartment",
//         "Home/Villa",
//         "Service Apartment",
//         "Farmhouse",
//         "Plot/Land",
//         "Builder Floor",
//         "1RK/Studio Apartment",
//       ];
//     }

//     if (propertyType === "Rent") {
//       return [
//         "Flat/Apartment",
//         "Builder Floor",
//         "1RK/Studio Apartment",
//         "Independent House/Villa",
//         "Service Apartment",
//         "Farmhouse",
//       ];
//     }

//     if (propertyType === "PG/Co-living") {
//       return [
//         "Flat/Apartment",
//         "Builder Floor",
//         "1RK/Studio Apartment",
//         "Independent House/Villa",
//         "Service Apartment",
//       ];
//     }

//     return [
//       "Apartment",
//       "Flat/Apartment",
//       "Builder Floor",
//       "Independent House/Villa",
//       "Independent/Builder Floor",
//       "1RK/Studio Apartment",
//       "Service Apartment",
//       "Farmhouse",
//       "Office",
//       "Retail",
//       "Plot/Land",
//       "Storage",
//       "Industry",
//       "Hospitality",
//       "Other",
//       "Home/Villa",
//     ];
//   };

//   const toggleAvailableFor = (value) => {
//     setAvailableFor((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   const getAvailableForOptions = () => {
//     if (propertyType === "Rent") {
//       return ["Family", "Single Women", "Single Men", "Company Guest House"];
//     }

//     if (propertyType === "PG/Co-living") {
//       return ["Boys", "Girls", "Working"];
//     }

//     return [];
//   };

//   const toggleSharingType = (value) => {
//     setSharingType((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   const toggleAvailableFrom = (value) => {
//     setAvailableFrom((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   const toggleCapacity = (value) => {
//     setCapacity((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   const mapCapacityToBeds = (capacityArr) => {
//     const mapping = {
//       "1-2 guest": "1-2",
//       "2-4 guest": "2-4",
//       "4-10 guest": "4-10",
//       "10+ guest": "10+",
//     };

//     return capacityArr.map((item) => mapping[item]).join(",");
//   };

//   const toggleInvestmentOption = (value) => {
//     setInvestmentOptions((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   const togglePlotLandType = (value) => {
//     setPlotLandTypes((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   const toggleConstructionStatus = (value) => {
//     setConstructionStatus((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   useEffect(() => {
//     if (!propertyType2.includes("Plot/Land")) {
//       setPlotLandTypes([]);
//     }
//   }, [propertyType2]);

//   const mapCommercialTypes = (selectedTypes) => {
//     const property_type = [];
//     const office_type = [];
//     const sub_sub_property_type = [];

//     selectedTypes.forEach((item) => {
//       const val = item.trim();

//       if (val === "Plot/Land") {
//         property_type.push("Plot/Land");

//         if (plotLandTypes.length > 0) {
//           office_type.push(...plotLandTypes);
//         }
//       } else if (val === "Retail") {
//         property_type.push("Retail");
//       } else if (val === "Others") {
//         sub_sub_property_type.push("Others");
//       } else {
//         office_type.push(val);
//       }
//     });

//     return { property_type, office_type, sub_sub_property_type };
//   };

//   const mapCommercialLeaseTypes = ({
//     propertyType2,
//     officeType,
//     retailType,
//     otherCommercialType,
//     plotLandTypes,
//   }) => {
//     let property_type = [];
//     let office_type = [];
//     let sub_sub_property_type = [];

//     propertyType2.forEach((type) => {
//       if (type === "Office Space") {
//         property_type.push("Office");
//         office_type.push(...officeType);
//       }
//       else if (type === "Retail Shops/Showrooms") {
//         property_type.push("Retail");
//         sub_sub_property_type.push(...retailType);
//       }
//       else if (type === "Other Commercial spaces") {
//         otherCommercialType.forEach((item) => {
//           if (item === "Others") {
//             sub_sub_property_type.push("Others");
//           } else {
//             office_type.push(item);
//           }
//         });
//       }
//       else if (type === "Plot/Land") {
//         property_type.push("Plot/Land");

//         if (plotLandTypes.length > 0) {
//           office_type.push(...plotLandTypes);
//         }
//       }
//     });

//     return {
//       property_type,
//       office_type,
//       sub_sub_property_type,
//       plotLandTypes,
//     };
//   };

//   const getPaginationRange = () => {
//     const range = [];
//     const groupSize = 3;
//     const groupStart =
//       Math.floor((currentPage - 1) / groupSize) * groupSize + 1;
//     const groupEnd = Math.min(groupStart + groupSize - 1, totalPages);

//     for (let i = groupStart; i <= groupEnd; i++) {
//       range.push(i);
//     }

//     if (groupEnd < totalPages) {
//       range.push("...");
//       range.push(totalPages);
//     }

//     return range;
//   };
//   const getDisplayProperties = () => {
//     let list = [...properties];

//     if (appliedVerifiedOnly) {
//       list = list.filter(
//         (property) =>
//           property.admin_approval === "Approved" || property.isVerified === true,
//       );
//     }

//     if (appliedSortBy) {
//       list.sort((a, b) => {
//         if (appliedSortBy === "newest") {
//           return new Date(b.created_at) - new Date(a.created_at);
//         }
//         if (appliedSortBy === "oldest") {
//           return new Date(a.created_at) - new Date(b.created_at);
//         }
//         const priceA = Number(a.property_price ?? a.rent ?? 0);
//         const priceB = Number(b.property_price ?? b.rent ?? 0);
//         return appliedSortBy === "price_low" ? priceA - priceB : priceB - priceA;
//       });
//     }

//     return list;
//   };
//   const checkPostLimits = async () => {
//     try {
//       const profileForm = new FormData();
//       profileForm.append("user_id", accessToken);

//       const profileResponse = await axios.post(
//         `${process.env.REACT_APP_API_URL}/cust_api/get_profile`,
//         profileForm,
//         {
//           headers: {
//             "Content-Type": "multipart/form-data",
//           },
//         },
//       );

//       const countData = profileResponse?.data?.count_data;

//       if (countData) {
//         setFreeViewCount(countData.free_view_count || 0);
//         setPaidViewCount(countData.paid_view_count || 0);
//       }
//     } catch (error) {
//       console.error("Error checking post limits:", error);
//     }
//   };

//   useEffect(() => {
//     if (accessToken) {
//       checkPostLimits();
//     }
//   }, [accessToken]);

//   const handleAddCount = async (updatedCount) => {
//     try {
//       const addCountFormData = new FormData();

//       if (freeViewCount > 0) {
//         addCountFormData.append("free_view_count", -1);
//       } else {
//         addCountFormData.append("paid_view_count", -1);
//       }

//       addCountFormData.append("user_id", accessToken);

//       const response = await fetch(
//         `${process.env.REACT_APP_API_URL}/cust_api/add_count`,
//         {
//           method: "POST",
//           body: addCountFormData,
//         },
//       );

//       const data = await response.json();

//       if (response.ok) {
//         checkPostLimits();
//       } else {
//         console.error("Failed to update count:", data.message);
//       }
//     } catch (error) {
//       console.error("API error:", error);
//     }
//   };

//   const handleContactClick = async (property) => {
//     if (!accessToken) {
//       setIsLoginModalOpen(true);
//       return;
//     }

//     setSelectedProperty(property);

//     if (freeViewCount > 0) {
//       await handleAddCount(freeViewCount);

//       setShowUpgradePrompt(false);
//       setIsContactModalOpen(true);
//       return;
//     }

//     if (paidViewCount > 0) {
//       await handleAddCount(paidViewCount);

//       setShowUpgradePrompt(false);
//       setIsContactModalOpen(true);
//       return;
//     }

//     setShowUpgradePrompt(true);
//     setIsContactModalOpen(true);
//   };

//   const closeAllDropdowns = () => {
//     setPropertyTypeOpen(false);
//     setAmenitiesOpen(false);
//     setConstructionOpen(false);
//     setAvailableForOpen(false);
//     setAvailableFromOpen(false);
//     setCapacityOpen(false);
//     setInvestmentOpen(false);
//     setSharingTypeOpen(false);
//     setPriceDropdownOpen(false);
//     setSquareFtDropdownOpen(false);
//     setPlotLandOpen(false);
//     setOfficeTypeOpen(false);
//     setRetailTypeOpen(false);
//     setOtherCommercialOpen(false);
//   };

//   useEffect(() => {
//     const handleScroll = () => {
//       closeAllDropdowns();
//     };

//     window.addEventListener("scroll", handleScroll);

//     return () => {
//       window.removeEventListener("scroll", handleScroll);
//     };
//   }, []);

//   const FILTER_WIDTH = "w-[220px]";
//   const DROPDOWN_WIDTH = 320;
//   return (
//     <>
//       <div className="flex flex-col p-1 space-y-4 sm:p-6 bg-rose-50 rounded-xl">
//         <div className="relative">
//           <div
//             className="flex gap-2 overflow-x-auto pb-2 whitespace-nowrap"
//             onScroll={closeAllDropdowns}
//           >
//             {/* Sort By Dropdown */}
//             <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//               <select
//                 value={sortBy}
//                 onChange={(e) => setSortBy(e.target.value)}
//                 className="w-full h-16 p-2 border-2 border-gray-300 rounded-md appearance-none focus:outline-none hover:bg-gray-300"
//               >
//                 <option value="">Sort By</option>
//                 <option value="newest">Newest</option>
//                 <option value="price_low">Price Low to High</option>
//                 <option value="price_high">Price High to Low</option>
//                 <option value="oldest">Oldest</option>
//               </select>
//               <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//             </div>

//             {/* Verified Filter Dropdown */}
//             <div className={`relative z-50 ${FILTER_WIDTH} flex-shrink-0`}>
//               <select
//                 value="verified"
//                 onChange={() => { }}
//                 onMouseDown={(e) => {
//                   e.preventDefault();
//                   setVerifiedOnly((prev) => !prev);
//                 }}
//                 className={`relative z-50 w-full h-16 p-2 border-2 rounded-md appearance-none focus:outline-none cursor-pointer ${verifiedOnly
//                   ? "border-[#8B1E3F] bg-[#8B1E3F] text-white"
//                   : "border-gray-300 bg-white hover:bg-gray-300"
//                   }`}
//               >
//                 <option value="verified">Verified Properties</option>
//               </select>
//               <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//             </div>

//             {/* Property Category Dropdown */}
//             <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//               <select
//                 value={propertyType}
//                 onChange={(e) => {
//                   const val = e.target.value;

//                   setPropertyType(val);

//                   setPropertyType2([]);
//                   setOfficeType([]);
//                   setRetailType([]);
//                   setOtherCommercialType([]);
//                   setPlotLandTypes([]);
//                   setAvailableFor([]);
//                   setSharingType([]);
//                   setAvailableFrom([]);
//                   setCapacity([]);
//                   setInvestmentOptions([]);
//                   setPurchaseType("");

//                   if (val === "Commercial Buy" || val === "Commercial Lease") {
//                     setBuildingType("Commercial");
//                   } else if (val === "Buy" || val === "Rent") {
//                     setBuildingType("Residential");
//                   } else {
//                     setBuildingType("");
//                   }
//                 }}
//                 className="w-full h-16 p-2 border-2 border-gray-300 rounded-md appearance-none"
//               >
//                 <option value="">Property Category</option>
//                 <option value="Buy">Buy</option>
//                 <option value="Rent">Rent</option>
//                 <option value="Commercial Buy">Commercial Buy</option>
//                 <option value="Commercial Lease">Commercial Lease</option>
//                 <option value="PG/Co-living">PG/Co-living</option>
//               </select>
//               <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//             </div>

//             {/* Building Type Dropdown */}
//             <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//               <select
//                 value={buildingType}
//                 onChange={(e) => setBuildingType(e.target.value)}
//                 disabled={
//                   propertyType === "Buy" ||
//                   propertyType === "Rent" ||
//                   propertyType === "Commercial Buy" ||
//                   propertyType === "Commercial Lease"
//                 }
//                 className="w-full h-16 p-2 border-2 border-gray-300 rounded-md focus:outline-none hover:bg-gray-300 appearance-none"
//               >
//                 <option value="">Building Type</option>
//                 <option value="Commercial">Commercial</option>
//                 <option value="Residential">Residential</option>
//               </select>
//               <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//             </div>

//             {/*Property Type*/}
//             <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//               <button
//                 ref={propertyTypeButtonRef}
//                 type="button"
//                 onClick={() => {
//                   const rect =
//                     propertyTypeButtonRef.current.getBoundingClientRect();

//                   setPropertyTypeDropdownPos({
//                     top: rect.bottom + 4,
//                     left: rect.left,
//                     width: rect.width,
//                   });
//                   const wasOpen = propertyTypeOpen;
//                   closeAllDropdowns();
//                   setTimeout(() => {
//                     setPropertyTypeOpen(!wasOpen);
//                   }, 0);
//                 }}
//                 className="relative flex items-center w-full h-16 p-2 bg-white border-2 border-gray-300 rounded-md text-left"
//               >
//                 <span className="block pr-8 truncate text-left">
//                   {propertyType2.length > 0
//                     ? propertyType2.join(", ")
//                     : "Property Type"}
//                 </span>

//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//               </button>

//               {propertyTypeOpen &&
//                 createPortal(
//                   <div
//                     className="fixed z-[99999] bg-white border rounded-md shadow-lg max-h-72 overflow-y-auto"
//                     style={{
//                       top: propertyTypeDropdownPos.top,
//                       left: propertyTypeDropdownPos.left,
//                       width: DROPDOWN_WIDTH,
//                     }}
//                   >
//                     <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                       <button
//                         onClick={() => setPropertyTypeOpen(false)}
//                         className="p-1 rounded hover:bg-gray-100"
//                       >
//                         <IoClose size={20} />
//                       </button>
//                     </div>
//                     {getFilteredPropertyTypes().map((type) => (
//                       <label
//                         key={type}
//                         className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                       >
//                         <input
//                           type={
//                             propertyType === "Commercial Lease" &&
//                               buildingType === "Commercial"
//                               ? "radio"
//                               : "checkbox"
//                           }
//                           name="propertyType"
//                           checked={propertyType2.includes(type)}
//                           onChange={() => togglePropertyType(type)}
//                         />

//                         <span>{type}</span>
//                       </label>
//                     ))}

//                     <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                       <button
//                         onClick={() => setPropertyType2([])}
//                         className="w-1/2 py-2 border rounded-md"
//                       >
//                         Clear
//                       </button>

//                       <button
//                         onClick={() => setPropertyTypeOpen(false)}
//                         className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                       >
//                         Done
//                       </button>
//                     </div>
//                   </div>,
//                   document.body,
//                 )}
//             </div>

//             {/* Budget Dropdown */}
//             <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//               <button
//                 ref={budgetButtonRef}
//                 onClick={() => {
//                   const rect = budgetButtonRef.current.getBoundingClientRect();
//                   setBudgetDropdownPos({
//                     top: rect.bottom + 4,
//                     left: rect.left,
//                     width: rect.width,
//                   });
//                   const wasOpen = priceDropdownOpen;
//                   closeAllDropdowns();
//                   setTimeout(() => {
//                     setPriceDropdownOpen(!wasOpen);
//                   }, 0);
//                 }}
//                 className="relative flex items-center w-full h-16 p-2 bg-white border-2 border-gray-300 rounded-md text-left"
//               >
//                 <span className="block pr-8 truncate">
//                   {minPrice && maxPrice
//                     ? `${formatPriceMinMax(minPrice)} - ${formatPriceMinMax(maxPrice)}`
//                     : minPrice
//                       ? `Above ${formatPriceMinMax(minPrice)}`
//                       : maxPrice
//                         ? `Below ${formatPriceMinMax(maxPrice)}`
//                         : "Budget"}
//                 </span>

//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//               </button>

//               {priceDropdownOpen &&
//                 createPortal(
//                   <div
//                     className="fixed p-4 bg-white border-2 border-gray-300 rounded-md shadow-lg z-[99999]"
//                     style={{
//                       top: budgetDropdownPos.top,
//                       left: budgetDropdownPos.left,
//                       width: DROPDOWN_WIDTH,
//                     }}
//                   >
//                     <div className="flex justify-end mb-2">
//                       <button
//                         onClick={() => setPriceDropdownOpen(false)}
//                         className="p-1 rounded hover:bg-gray-100"
//                       >
//                         <IoClose size={20} />
//                       </button>
//                     </div>
//                     <div className="flex flex-col gap-2">
//                       <label className="text-sm text-gray-600">Min Price</label>
//                       <select
//                         value={minPrice}
//                         onChange={(e) => setMinPrice(e.target.value)}
//                         className="p-2 border-2 border-gray-300 rounded-md focus:outline-none"
//                       >
//                         <option value="">Min</option>
//                         {budgetOptions
//                           .filter((price) => !maxPrice || price < Number(maxPrice))
//                           .map((price) => (
//                             <option key={price} value={price}>
//                               {formatPriceMinMax(price)}
//                             </option>
//                           ))}
//                       </select>

//                       <label className="text-sm text-gray-600">Max Price</label>
//                       <select
//                         value={maxPrice}
//                         onChange={(e) => setMaxPrice(e.target.value)}
//                         className="p-2 border-2 border-gray-300 rounded-md focus:outline-none"
//                       >
//                         <option value="">Max</option>
//                         {budgetOptions
//                           .filter((price) => !minPrice || price > Number(minPrice))
//                           .map((price) => (
//                             <option key={price} value={price}>
//                               {formatPriceMinMax(price)}
//                             </option>
//                           ))}
//                       </select>
//                     </div>
//                   </div>,
//                   document.body,
//                 )}
//             </div>

//             {/* Furnished Status Dropdown */}
//             <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//               <select
//                 value={furnishedStatus}
//                 onChange={(e) => setFurnishedStatus(e.target.value)}
//                 className="w-full h-16 p-2 border-2 border-gray-300 rounded-md focus:outline-none hover:bg-gray-300 appearance-none"
//               >
//                 <option value="">Select Furnished</option>
//                 <option value="Furnished">Furnished</option>
//                 <option value="Semi-Furnished">Semi-Furnished</option>
//                 <option value="Unfurnished">Unfurnished</option>
//               </select>
//               <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//             </div>

//             {/* BHK Type Dropdown */}
//             <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//               <select
//                 value={bhkType}
//                 onChange={(e) => setBhkType(e.target.value)}
//                 className="w-full h-16 p-2 border-2 border-gray-300 rounded-md focus:outline-none hover:bg-gray-300 appearance-none"
//               >
//                 <option value="">Select BHK</option>
//                 <option value="Studio">Studio/Single Room</option>
//                 <option value="1 RK">1 RK</option>
//                 <option value="1 BHK">1 BHK</option>
//                 <option value="1.5 BHK">1.5 BHK</option>
//                 <option value="2 BHK">2 BHK</option>
//                 <option value="2.5 BHK">2.5 BHK</option>
//                 <option value="3 BHK">3 BHK</option>
//                 <option value="3.5 BHK">3.5 BHK</option>
//                 <option value="4 BHK">4 BHK</option>
//                 <option value="5 BHK">5 BHK</option>
//                 <option value="6+ BHK">6+ BHK</option>
//               </select>
//               <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//             </div>

//             {/* Posted By Dropdown */}
//             <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//               <select
//                 value={postedBy}
//                 onChange={(e) => setPostedBy(e.target.value)}
//                 className="w-full h-16 p-2 border-2 border-gray-300 rounded-md focus:outline-none hover:bg-gray-300 appearance-none"
//               >
//                 <option value="">Posted By</option>
//                 <option value="Owner">Owner</option>
//                 <option value="Builder">Builder</option>
//               </select>
//               <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//             </div>

//             {/* Construction Status */}
//             <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//               <button
//                 ref={constructionButtonRef}
//                 type="button"
//                 onClick={() => {
//                   const rect =
//                     constructionButtonRef.current.getBoundingClientRect();
//                   setConstructionDropdownPos({
//                     top: rect.bottom + 4,
//                     left: rect.left,
//                     width: rect.width,
//                   });
//                   const wasOpen = constructionOpen;
//                   closeAllDropdowns();
//                   setTimeout(() => {
//                     setConstructionOpen(!wasOpen);
//                   }, 0);
//                 }}
//                 className="relative flex items-center w-full h-16 p-2 bg-white border-2 border-gray-300 rounded-md text-left"
//               >
//                 <span className="block pr-8 truncate text-left">
//                   {constructionStatus.length > 0
//                     ? constructionStatus.join(", ")
//                     : "Construction Status"}
//                 </span>

//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//               </button>

//               {constructionOpen &&
//                 createPortal(
//                   <div
//                     className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                     style={{
//                       top: constructionDropdownPos.top,
//                       left: constructionDropdownPos.left,
//                       width: DROPDOWN_WIDTH,
//                     }}
//                   >
//                     <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                       <button
//                         onClick={() => setConstructionOpen(false)}
//                         className="p-1 rounded hover:bg-gray-100"
//                       >
//                         <IoClose size={20} />
//                       </button>
//                     </div>
//                     {["Ready To Move", "New Launch", "Under Construction"].map(
//                       (option) => (
//                         <label
//                           key={option}
//                           className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                         >
//                           <input
//                             type="checkbox"
//                             checked={constructionStatus.includes(option)}
//                             onChange={() => toggleConstructionStatus(option)}
//                           />
//                           <span>{option}</span>
//                         </label>
//                       ),
//                     )}

//                     <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                       <button
//                         onClick={() => setConstructionStatus([])}
//                         className="w-1/2 py-2 border rounded-md"
//                       >
//                         Clear
//                       </button>

//                       <button
//                         onClick={() => setConstructionOpen(false)}
//                         className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                       >
//                         Done
//                       </button>
//                     </div>
//                   </div>,
//                   document.body,
//                 )}
//             </div>

//             {/*Amenities */}
//             <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//               <button
//                 ref={amenitiesButtonRef}
//                 type="button"
//                 onClick={() => {
//                   const rect =
//                     amenitiesButtonRef.current.getBoundingClientRect();

//                   setAmenitiesDropdownPos({
//                     top: rect.bottom + 4,
//                     left: rect.left,
//                     width: rect.width,
//                   });
//                   const wasOpen = amenitiesOpen;
//                   closeAllDropdowns();
//                   setTimeout(() => {
//                     setAmenitiesOpen(!wasOpen);
//                   }, 0);
//                 }}
//                 className="relative flex items-center w-full h-16 p-2 bg-white border-2 border-gray-300 rounded-md text-left"
//               >
//                 <span className="block pr-8 truncate text-left">
//                   {selectedAmenities.length > 0
//                     ? amenitiesList
//                       .filter((item) =>
//                         selectedAmenities.includes(String(item._id)),
//                       )
//                       .map((item) => item.amenity_name)
//                       .join(", ")
//                     : "Amenities"}
//                 </span>

//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//               </button>

//               {amenitiesOpen &&
//                 createPortal(
//                   <div
//                     className="fixed z-[99999] bg-white border rounded-md shadow-lg max-h-72 overflow-y-auto"
//                     style={{
//                       top: amenitiesDropdownPos.top,
//                       left: amenitiesDropdownPos.left,
//                       width: DROPDOWN_WIDTH,
//                     }}
//                   >
//                     <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                       <button
//                         onClick={() => setAmenitiesOpen(false)}
//                         className="p-1 rounded hover:bg-gray-100"
//                       >
//                         <IoClose size={20} />
//                       </button>
//                     </div>
//                     {amenitiesList.map((item) => (
//                       <label
//                         key={item._id}
//                         className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                       >
//                         <input
//                           type="checkbox"
//                           checked={selectedAmenities.includes(String(item._id))}
//                           onChange={() => toggleAmenity(item._id)}
//                         />

//                         <span>{item.amenity_name}</span>
//                       </label>
//                     ))}

//                     <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                       <button
//                         onClick={() => setSelectedAmenities([])}
//                         className="w-1/2 py-2 border rounded-md"
//                       >
//                         Clear
//                       </button>

//                       <button
//                         onClick={() => setAmenitiesOpen(false)}
//                         className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                       >
//                         Done
//                       </button>
//                     </div>
//                   </div>,
//                   document.body,
//                 )}
//             </div>

//             {/*Bathroom*/}
//             <div className={`${FILTER_WIDTH} flex-shrink-0`}>
//               <div className="flex items-center h-16 overflow-hidden bg-white border-2 border-gray-300 rounded-md">
//                 <button
//                   type="button"
//                   onClick={decrementBathrooms}
//                   className="flex items-center justify-center w-14 h-full text-2xl font-bold border-r hover:bg-gray-200"
//                 >
//                   -
//                 </button>

//                 <input
//                   type="number"
//                   min="0"
//                   max="20"
//                   value={bathrooms}
//                   onChange={handleBathroomInput}
//                   placeholder="Bathrooms"
//                   className="w-full h-full text-center focus:outline-none"
//                 />

//                 <button
//                   type="button"
//                   onClick={incrementBathrooms}
//                   className="flex items-center justify-center w-14 h-full text-2xl font-bold border-l hover:bg-gray-200"
//                 >
//                   +
//                 </button>
//               </div>
//             </div>

//             {/* Facing */}
//             {shouldShowFacingFilter() && (
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <select
//                   value={facing}
//                   onChange={(e) => setFacing(e.target.value)}
//                   className="w-full h-16 p-2 border-2 border-gray-300 rounded-md focus:outline-none hover:bg-gray-300 appearance-none"
//                 >
//                   <option value="">Facing</option>
//                   <option value="North">North</option>
//                   <option value="East">East</option>
//                   <option value="North-East">North-East</option>
//                   <option value="South-East">South-East</option>
//                   <option value="North-West">North-West</option>
//                   <option value="West">West</option>
//                   <option value="South">South</option>
//                   <option value="South-West">South-West</option>
//                 </select>

//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//               </div>
//             )}

//             {/*Set Photos*/}
//             <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//               <select
//                 value={withPhoto}
//                 onChange={(e) => setWithPhoto(e.target.value)}
//                 className="w-full h-16 p-2 border-2 border-gray-300 rounded-md focus:outline-none hover:bg-gray-300 appearance-none"
//               >
//                 <option value="">With Photo</option>
//                 <option value="Yes">Yes</option>
//                 <option value="No">No</option>
//               </select>
//               <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//             </div>

//             {/*Set Video*/}
//             <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//               <select
//                 value={withVideos}
//                 onChange={(e) => setWithVideos(e.target.value)}
//                 className="w-full h-16 p-2 border-2 border-gray-300 rounded-md focus:outline-none hover:bg-gray-300 appearance-none"
//               >
//                 <option value="">With Video</option>
//                 <option value="Yes">Yes</option>
//                 <option value="No">No</option>
//               </select>
//               <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//             </div>

//             {/* Sq. Ft Range Dropdown */}
//             <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//               <button
//                 ref={areaButtonRef}
//                 onClick={() => {
//                   const rect = areaButtonRef.current.getBoundingClientRect();
//                   let left = rect.left;
//                   const overflow =
//                     rect.left + DROPDOWN_WIDTH - window.innerWidth;
//                   if (overflow > 0) {
//                     left = rect.left - overflow - 10;
//                   }
//                   setAreaDropdownPos({
//                     top: rect.bottom + 4,
//                     left,
//                     width: rect.width,
//                   });

//                   const wasOpen = squareFtDropdownOpen;
//                   closeAllDropdowns();
//                   setTimeout(() => {
//                     setSquareFtDropdownOpen(!wasOpen);
//                   }, 0);
//                 }}
//                 className="relative flex items-center w-full h-16 p-2 bg-white border-2 border-gray-300 rounded-md text-left"
//               >
//                 <span className="block pr-8 truncate text-left">
//                   {minSquareFt || maxSquareFt
//                     ? `${minSquareFt || 0} - ${maxSquareFt || "Any"} ${areaIn}`
//                     : "Area"}
//                 </span>

//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//               </button>

//               {squareFtDropdownOpen &&
//                 createPortal(
//                   <div
//                     className="fixed p-4 bg-white border-2 border-gray-300 rounded-md shadow-lg z-[99999]"
//                     style={{
//                       top: areaDropdownPos.top,
//                       left: areaDropdownPos.left,
//                       width: DROPDOWN_WIDTH,
//                     }}
//                   >
//                     <div className="flex justify-end mb-2">
//                       <button
//                         onClick={() => setSquareFtDropdownOpen(false)}
//                         className="p-1 rounded hover:bg-gray-100"
//                       >
//                         <IoClose size={20} />
//                       </button>
//                     </div>
//                     <label className="text-sm text-gray-600">Area Unit</label>
//                     <select
//                       value={areaIn}
//                       onChange={(e) => setAreaIn(e.target.value)}
//                       className="w-full p-2 mb-3 border-2 border-gray-300 rounded-md focus:outline-none"
//                     >
//                       {areaUnits.map((unit) => (
//                         <option key={unit} value={unit}>
//                           {unit}
//                         </option>
//                       ))}
//                     </select>

//                     <label className="text-sm text-gray-600">Min Area</label>
//                     <input
//                       type="number"
//                       value={minSquareFt}
//                       onChange={(e) => setMinSquareFt(e.target.value)}
//                       className="w-full p-2 mb-3 border-2 border-gray-300 rounded-md focus:outline-none"
//                       placeholder="Min"
//                     />

//                     <label className="text-sm text-gray-600">Max Area</label>
//                     <input
//                       type="number"
//                       value={maxSquareFt}
//                       onChange={(e) => setMaxSquareFt(e.target.value)}
//                       className="w-full p-2 border-2 border-gray-300 rounded-md focus:outline-none"
//                       placeholder="Max"
//                     />
//                   </div>,
//                   document.body,
//                 )}
//             </div>

//             {/*Sharing Type */}
//             {propertyType === "PG/Co-living" && (
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <button
//                   ref={sharingTypeButtonRef}
//                   type="button"
//                   onClick={() => {
//                     const rect =
//                       sharingTypeButtonRef.current.getBoundingClientRect();
//                     let left = rect.left;
//                     const overflow =
//                       rect.left + DROPDOWN_WIDTH - window.innerWidth;

//                     if (overflow > 0) {
//                       left = rect.left - overflow - 10;
//                     }
//                     setSharingTypeDropdownPos({
//                       top: rect.bottom + 4,
//                       left,
//                       width: rect.width,
//                     });
//                     const wasOpen = sharingTypeOpen;
//                     closeAllDropdowns();
//                     setTimeout(() => {
//                       setSharingTypeOpen(!wasOpen);
//                     }, 0);
//                   }}
//                   className="relative flex items-center w-full h-16 p-2 bg-white border-2 border-gray-300 rounded-md text-left"
//                 >
//                   <span className="block pr-8 truncate text-left">
//                     {sharingType.length > 0
//                       ? sharingType.join(", ")
//                       : "Sharing Type"}
//                   </span>

//                   <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//                 </button>

//                 {sharingTypeOpen &&
//                   createPortal(
//                     <div
//                       className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                       style={{
//                         top: sharingTypeDropdownPos.top,
//                         left: sharingTypeDropdownPos.left,
//                         width: DROPDOWN_WIDTH,
//                       }}
//                     >
//                       <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                         <button
//                           onClick={() => setSharingTypeOpen(false)}
//                           className="p-1 rounded hover:bg-gray-100"
//                         >
//                           <IoClose size={20} />
//                         </button>
//                       </div>
//                       {[
//                         "Private Rooms",
//                         "2 Per Room",
//                         "More than 2 per room",
//                       ].map((option) => (
//                         <label
//                           key={option}
//                           className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                         >
//                           <input
//                             type="checkbox"
//                             checked={sharingType.includes(option)}
//                             onChange={() => toggleSharingType(option)}
//                           />
//                           <span>{option}</span>
//                         </label>
//                       ))}

//                       <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                         <button
//                           onClick={() => setSharingType([])}
//                           className="w-1/2 py-2 border rounded-md"
//                         >
//                           Clear
//                         </button>

//                         <button
//                           onClick={() => setSharingTypeOpen(false)}
//                           className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                         >
//                           Done
//                         </button>
//                       </div>
//                     </div>,
//                     document.body,
//                   )}
//               </div>
//             )}

//             {/*Available Form*/}
//             {propertyType === "Rent" && (
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <button
//                   ref={availableFromButtonRef}
//                   type="button"
//                   onClick={() => {
//                     const rect =
//                       availableFromButtonRef.current.getBoundingClientRect();
//                     let left = rect.left;
//                     const overflow =
//                       rect.left + DROPDOWN_WIDTH - window.innerWidth;
//                     if (overflow > 0) {
//                       left = rect.left - overflow - 10;
//                     }
//                     setAvailableFromDropdownPos({
//                       top: rect.bottom + 4,
//                       left,
//                       width: rect.width,
//                     });
//                     const wasOpen = availableFromOpen;
//                     closeAllDropdowns();
//                     setTimeout(() => {
//                       setAvailableFromOpen(!wasOpen);
//                     }, 0);
//                   }}
//                   className="relative flex items-center w-full h-16 p-2 bg-white border-2 border-gray-300 rounded-md text-left"
//                 >
//                   <span className="block pr-8 truncate text-left">
//                     {availableFrom.length > 0
//                       ? availableFrom.join(", ")
//                       : "Available From"}
//                   </span>

//                   <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//                 </button>

//                 {availableFromOpen &&
//                   createPortal(
//                     <div
//                       className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                       style={{
//                         top: availableFromDropdownPos.top,
//                         left: availableFromDropdownPos.left,
//                         width: DROPDOWN_WIDTH,
//                       }}
//                     >
//                       <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                         <button
//                           onClick={() => setAvailableFromOpen(false)}
//                           className="p-1 rounded hover:bg-gray-100"
//                         >
//                           <IoClose size={20} />
//                         </button>
//                       </div>
//                       {[
//                         "Immediately",
//                         "Any Time",
//                         "Within 1 Month",
//                         "After 1 Month",
//                         "Within 3 Month",
//                         "After 3 Month",
//                       ].map((option) => (
//                         <label
//                           key={option}
//                           className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                         >
//                           <input
//                             type="checkbox"
//                             checked={availableFrom.includes(option)}
//                             onChange={() => toggleAvailableFrom(option)}
//                           />
//                           <span>{option}</span>
//                         </label>
//                       ))}

//                       <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                         <button
//                           onClick={() => setAvailableFrom([])}
//                           className="w-1/2 py-2 border rounded-md"
//                         >
//                           Clear
//                         </button>

//                         <button
//                           onClick={() => setAvailableFromOpen(false)}
//                           className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                         >
//                           Done
//                         </button>
//                       </div>
//                     </div>,
//                     document.body,
//                   )}
//               </div>
//             )}

//             {/*Available For*/}
//             {(propertyType === "Rent" || propertyType === "PG/Co-living") && (
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <button
//                   ref={availableForButtonRef}
//                   type="button"
//                   onClick={() => {
//                     const rect =
//                       availableForButtonRef.current.getBoundingClientRect();

//                     let left = rect.left;
//                     const overflow =
//                       rect.left + DROPDOWN_WIDTH - window.innerWidth;
//                     if (overflow > 0) {
//                       left = rect.left - overflow - 10;
//                     }
//                     setAvailableForDropdownPos({
//                       top: rect.bottom + 4,
//                       left,
//                       width: rect.width,
//                     });

//                     const wasOpen = availableForOpen;
//                     closeAllDropdowns();
//                     setTimeout(() => {
//                       setAvailableForOpen(!wasOpen);
//                     }, 0);
//                   }}
//                   className="relative flex items-center w-full h-16 p-2 bg-white border-2 border-gray-300 rounded-md text-left"
//                 >
//                   <span className="block pr-8 truncate text-left">
//                     {availableFor.length > 0
//                       ? availableFor.join(", ")
//                       : "Available For"}
//                   </span>

//                   <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//                 </button>

//                 {availableForOpen &&
//                   createPortal(
//                     <div
//                       className="fixed z-[99999] bg-white border rounded-md shadow-lg max-h-72 overflow-y-auto"
//                       style={{
//                         top: availableForDropdownPos.top,
//                         left: availableForDropdownPos.left,
//                         width: DROPDOWN_WIDTH,
//                       }}
//                     >
//                       <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                         <button
//                           onClick={() => setAvailableForOpen(false)}
//                           className="p-1 rounded hover:bg-gray-100"
//                         >
//                           <IoClose size={20} />
//                         </button>
//                       </div>
//                       {getAvailableForOptions().map((option) => (
//                         <label
//                           key={option}
//                           className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                         >
//                           <input
//                             type="checkbox"
//                             checked={availableFor.includes(option)}
//                             onChange={() => toggleAvailableFor(option)}
//                           />
//                           <span>{option}</span>
//                         </label>
//                       ))}

//                       <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                         <button
//                           onClick={() => setAvailableFor([])}
//                           className="w-1/2 py-2 border rounded-md"
//                         >
//                           Clear
//                         </button>

//                         <button
//                           onClick={() => setAvailableForOpen(false)}
//                           className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                         >
//                           Done
//                         </button>
//                       </div>
//                     </div>,
//                     document.body,
//                   )}
//               </div>
//             )}

//             {/*Set Capacity */}
//             {propertyType === "PG/Co-living" && (
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <button
//                   ref={capacityButtonRef}
//                   type="button"
//                   onClick={() => {
//                     const rect =
//                       capacityButtonRef.current.getBoundingClientRect();

//                     let left = rect.left;
//                     const overflow =
//                       rect.left + DROPDOWN_WIDTH - window.innerWidth;
//                     if (overflow > 0) {
//                       left = rect.left - overflow - 10;
//                     }
//                     setCapacityDropdownPos({
//                       top: rect.bottom + 4,
//                       left,
//                       width: DROPDOWN_WIDTH,
//                     });
//                     const wasOpen = capacityOpen;
//                     closeAllDropdowns();

//                     setTimeout(() => {
//                       setCapacityOpen(!wasOpen);
//                     }, 0);
//                   }}
//                   className="relative flex items-center w-full h-16 p-2 bg-white border-2 border-gray-300 rounded-md text-left"
//                 >
//                   <span className="block pr-8 truncate text-left">
//                     {capacity.length > 0
//                       ? capacity.join(", ")
//                       : "Total Capacity"}
//                   </span>

//                   <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//                 </button>

//                 {capacityOpen &&
//                   createPortal(
//                     <div
//                       className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                       style={{
//                         top: capacityDropdownPos.top,
//                         left: capacityDropdownPos.left,
//                         width: capacityDropdownPos.width,
//                       }}
//                     >
//                       <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                         <button
//                           onClick={() => setCapacityOpen(false)}
//                           className="p-1 rounded hover:bg-gray-100"
//                         >
//                           <IoClose size={20} />
//                         </button>
//                       </div>

//                       {[
//                         "1-2 guest",
//                         "2-4 guest",
//                         "4-10 guest",
//                         "10+ guest",
//                       ].map((option) => (
//                         <label
//                           key={option}
//                           className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                         >
//                           <input
//                             type="checkbox"
//                             checked={capacity.includes(option)}
//                             onChange={() => toggleCapacity(option)}
//                           />
//                           <span>{option}</span>
//                         </label>
//                       ))}

//                       <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                         <button
//                           onClick={() => setCapacity([])}
//                           className="w-1/2 py-2 border rounded-md"
//                         >
//                           Clear
//                         </button>

//                         <button
//                           onClick={() => setCapacityOpen(false)}
//                           className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                         >
//                           Done
//                         </button>
//                       </div>
//                     </div>,
//                     document.body,
//                   )}
//               </div>
//             )}

//             {/*Investment Option */}
//             {propertyType === "Commercial Buy" && (
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <button
//                   ref={investmentButtonRef}
//                   type="button"
//                   onClick={() => {
//                     const rect =
//                       investmentButtonRef.current.getBoundingClientRect();

//                     let left = rect.left;
//                     const overflow =
//                       rect.left + DROPDOWN_WIDTH - window.innerWidth;
//                     if (overflow > 0) {
//                       left = rect.left - overflow - 10;
//                     }
//                     setInvestmentDropdownPos({
//                       top: rect.bottom + 4,
//                       left,
//                       width: rect.width,
//                     });
//                     const wasOpen = investmentOpen;
//                     closeAllDropdowns();
//                     setTimeout(() => {
//                       setInvestmentOpen(!wasOpen);
//                     }, 0);
//                   }}
//                   className="relative flex items-center w-full h-16 p-2 bg-white border-2 border-gray-300 rounded-md text-left"
//                 >
//                   <span className="block pr-8 truncate text-left">
//                     {investmentOptions.length > 0
//                       ? investmentOptions.join(", ")
//                       : "Investment Options"}
//                   </span>
//                   <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//                 </button>

//                 {investmentOpen &&
//                   createPortal(
//                     <div
//                       className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                       style={{
//                         top: investmentDropdownPos.top,
//                         left: investmentDropdownPos.left,
//                         width: DROPDOWN_WIDTH,
//                       }}
//                     >
//                       <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                         <button
//                           onClick={() => setInvestmentOpen(false)}
//                           className="p-1 rounded hover:bg-gray-100"
//                         >
//                           <IoClose size={20} />
//                         </button>
//                       </div>
//                       {investmentOptionsList.map((option) => (
//                         <label
//                           key={option}
//                           className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                         >
//                           <input
//                             type="checkbox"
//                             checked={investmentOptions.includes(option)}
//                             onChange={() => toggleInvestmentOption(option)}
//                           />
//                           <span>{option}</span>
//                         </label>
//                       ))}

//                       <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                         <button
//                           onClick={() => setInvestmentOptions([])}
//                           className="w-1/2 py-2 border rounded-md"
//                         >
//                           Clear
//                         </button>

//                         <button
//                           onClick={() => setInvestmentOpen(false)}
//                           className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                         >
//                           Done
//                         </button>
//                       </div>
//                     </div>,
//                     document.body,
//                   )}
//               </div>
//             )}

//             {/*Resale*/}
//             {propertyType === "Commercial Buy" && (
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <select
//                   value={purchaseType}
//                   onChange={(e) => setPurchaseType(e.target.value)}
//                   className="w-full h-16 p-2 border-2 border-gray-300 rounded-md focus:outline-none hover:bg-gray-300 appearance-none"
//                 >
//                   <option value="">Purchase Type</option>
//                   {purchaseTypeOptions.map((option) => (
//                     <option key={option} value={option}>
//                       {option}
//                     </option>
//                   ))}
//                 </select>
//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//               </div>
//             )}

//             {/* Plot/Land */}
//             {(propertyType === "Commercial Buy" ||
//               propertyType === "Commercial Lease") &&
//               buildingType === "Commercial" &&
//               propertyType2.includes("Plot/Land") && (
//                 <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                   <button
//                     ref={plotLandButtonRef}
//                     type="button"
//                     onClick={() => {
//                       const rect =
//                         plotLandButtonRef.current.getBoundingClientRect();

//                       let left = rect.left;
//                       const overflow =
//                         rect.left + DROPDOWN_WIDTH - window.innerWidth;

//                       if (overflow > 0) {
//                         left = rect.left - overflow - 10;
//                       }

//                       setPlotLandDropdownPos({
//                         top: rect.bottom + 4,
//                         left,
//                         width: DROPDOWN_WIDTH,
//                       });

//                       const wasOpen = plotLandOpen;
//                       closeAllDropdowns();

//                       setTimeout(() => {
//                         setPlotLandOpen(!wasOpen);
//                       }, 0);
//                     }}
//                     className="relative flex items-center w-full h-16 p-2 bg-white border-2 border-gray-300 rounded-md text-left"
//                   >
//                     <span className="block pr-8 truncate text-left">
//                       {plotLandTypes.length > 0
//                         ? plotLandTypes.join(", ")
//                         : "Plot/Land Type"}
//                     </span>

//                     <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//                   </button>

//                   {plotLandOpen &&
//                     createPortal(
//                       <div
//                         className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                         style={{
//                           top: plotLandDropdownPos.top,
//                           left: plotLandDropdownPos.left,
//                           width: plotLandDropdownPos.width,
//                         }}
//                       >
//                         <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                           <button
//                             onClick={() => setPlotLandOpen(false)}
//                             className="p-1 rounded hover:bg-gray-100"
//                           >
//                             <IoClose size={20} />
//                           </button>
//                         </div>

//                         {plotLandOptions.map((option) => (
//                           <label
//                             key={option}
//                             className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                           >
//                             <input
//                               type="checkbox"
//                               checked={plotLandTypes.includes(option)}
//                               onChange={() => togglePlotLandType(option)}
//                             />
//                             <span>{option}</span>
//                           </label>
//                         ))}

//                         <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                           <button
//                             onClick={() => setPlotLandTypes([])}
//                             className="w-1/2 py-2 border rounded-md"
//                           >
//                             Clear
//                           </button>

//                           <button
//                             onClick={() => setPlotLandOpen(false)}
//                             className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                           >
//                             Done
//                           </button>
//                         </div>
//                       </div>,
//                       document.body,
//                     )}
//                 </div>
//               )}

//             {/* Office Type */}
//             {propertyType === "Commercial Lease" &&
//               buildingType === "Commercial" &&
//               propertyType2.includes("Office Space") && (
//                 <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                   <button
//                     ref={officeTypeButtonRef}
//                     type="button"
//                     onClick={() => {
//                       const rect =
//                         officeTypeButtonRef.current.getBoundingClientRect();

//                       let left = rect.left;
//                       const overflow =
//                         rect.left + DROPDOWN_WIDTH - window.innerWidth;

//                       if (overflow > 0) {
//                         left = rect.left - overflow - 10;
//                       }

//                       setOfficeTypeDropdownPos({
//                         top: rect.bottom + 4,
//                         left,
//                         width: DROPDOWN_WIDTH,
//                       });

//                       const wasOpen = officeTypeOpen;
//                       closeAllDropdowns();

//                       setTimeout(() => {
//                         setOfficeTypeOpen(!wasOpen);
//                       }, 0);
//                     }}
//                     className="relative flex items-center w-full h-16 p-2 bg-white border-2 border-gray-300 rounded-md text-left"
//                   >
//                     <span className="block pr-8 truncate text-left">
//                       {officeType.length > 0
//                         ? officeType.join(", ")
//                         : "Office Type"}
//                     </span>

//                     <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//                   </button>

//                   {officeTypeOpen &&
//                     createPortal(
//                       <div
//                         className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                         style={{
//                           top: officeTypeDropdownPos.top,
//                           left: officeTypeDropdownPos.left,
//                           width: officeTypeDropdownPos.width,
//                         }}
//                       >
//                         <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                           <button
//                             onClick={() => setOfficeTypeOpen(false)}
//                             className="p-1 rounded hover:bg-gray-100"
//                           >
//                             <IoClose size={20} />
//                           </button>
//                         </div>

//                         {officeTypeOptions.map((option) => (
//                           <label
//                             key={option}
//                             className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                           >
//                             <input
//                               type="checkbox"
//                               checked={officeType.includes(option)}
//                               onChange={() =>
//                                 setOfficeType((prev) =>
//                                   prev.includes(option)
//                                     ? prev.filter((i) => i !== option)
//                                     : [...prev, option],
//                                 )
//                               }
//                             />
//                             <span>{option}</span>
//                           </label>
//                         ))}

//                         <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                           <button
//                             onClick={() => setOfficeType([])}
//                             className="w-1/2 py-2 border rounded-md"
//                           >
//                             Clear
//                           </button>

//                           <button
//                             onClick={() => setOfficeTypeOpen(false)}
//                             className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                           >
//                             Done
//                           </button>
//                         </div>
//                       </div>,
//                       document.body,
//                     )}
//                 </div>
//               )}

//             {/* Retail Type */}
//             {propertyType === "Commercial Lease" &&
//               buildingType === "Commercial" &&
//               propertyType2.includes("Retail Shops/Showrooms") && (
//                 <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                   <button
//                     ref={retailTypeButtonRef}
//                     type="button"
//                     onClick={() => {
//                       const rect =
//                         retailTypeButtonRef.current.getBoundingClientRect();

//                       let left = rect.left;
//                       const overflow =
//                         rect.left + DROPDOWN_WIDTH - window.innerWidth;

//                       if (overflow > 0) {
//                         left = rect.left - overflow - 10;
//                       }

//                       setRetailTypeDropdownPos({
//                         top: rect.bottom + 4,
//                         left,
//                         width: DROPDOWN_WIDTH,
//                       });

//                       const wasOpen = retailTypeOpen;
//                       closeAllDropdowns();

//                       setTimeout(() => {
//                         setRetailTypeOpen(!wasOpen);
//                       }, 0);
//                     }}
//                     className="relative flex items-center w-full h-16 p-2 bg-white border-2 border-gray-300 rounded-md text-left"
//                   >
//                     <span className="block pr-8 truncate text-left">
//                       {retailType.length > 0
//                         ? retailType.join(", ")
//                         : "Retail Type"}
//                     </span>

//                     <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//                   </button>

//                   {retailTypeOpen &&
//                     createPortal(
//                       <div
//                         className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                         style={{
//                           top: retailTypeDropdownPos.top,
//                           left: retailTypeDropdownPos.left,
//                           width: retailTypeDropdownPos.width,
//                         }}
//                       >
//                         <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                           <button
//                             onClick={() => setRetailTypeOpen(false)}
//                             className="p-1 rounded hover:bg-gray-100"
//                           >
//                             <IoClose size={20} />
//                           </button>
//                         </div>

//                         {retailTypeOptions.map((option) => (
//                           <label
//                             key={option}
//                             className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                           >
//                             <input
//                               type="checkbox"
//                               checked={retailType.includes(option)}
//                               onChange={() =>
//                                 setRetailType((prev) =>
//                                   prev.includes(option)
//                                     ? prev.filter((i) => i !== option)
//                                     : [...prev, option],
//                                 )
//                               }
//                             />
//                             <span>{option}</span>
//                           </label>
//                         ))}

//                         <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                           <button
//                             onClick={() => setRetailType([])}
//                             className="w-1/2 py-2 border rounded-md"
//                           >
//                             Clear
//                           </button>

//                           <button
//                             onClick={() => setRetailTypeOpen(false)}
//                             className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                           >
//                             Done
//                           </button>
//                         </div>
//                       </div>,
//                       document.body,
//                     )}
//                 </div>
//               )}

//             {/* Other Commercial Type */}
//             {propertyType === "Commercial Lease" &&
//               buildingType === "Commercial" &&
//               propertyType2.includes("Other Commercial spaces") && (
//                 <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                   <button
//                     ref={otherCommercialButtonRef}
//                     type="button"
//                     onClick={() => {
//                       const rect =
//                         otherCommercialButtonRef.current.getBoundingClientRect();

//                       let left = rect.left;
//                       const overflow =
//                         rect.left + DROPDOWN_WIDTH - window.innerWidth;

//                       if (overflow > 0) {
//                         left = rect.left - overflow - 10;
//                       }

//                       setOtherCommercialDropdownPos({
//                         top: rect.bottom + 4,
//                         left,
//                         width: DROPDOWN_WIDTH,
//                       });

//                       const wasOpen = otherCommercialOpen;
//                       closeAllDropdowns();

//                       setTimeout(() => {
//                         setOtherCommercialOpen(!wasOpen);
//                       }, 0);
//                     }}
//                     className="relative flex items-center w-full h-16 p-2 bg-white border-2 border-gray-300 rounded-md text-left"
//                   >
//                     <span className="block pr-8 truncate text-left">
//                       {otherCommercialType.length > 0
//                         ? otherCommercialType.join(", ")
//                         : "Other Commercial Type"}
//                     </span>

//                     <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-3 top-1/2" />
//                   </button>

//                   {otherCommercialOpen &&
//                     createPortal(
//                       <div
//                         className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                         style={{
//                           top: otherCommercialDropdownPos.top,
//                           left: otherCommercialDropdownPos.left,
//                           width: otherCommercialDropdownPos.width,
//                         }}
//                       >
//                         <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                           <button
//                             onClick={() => setOtherCommercialOpen(false)}
//                             className="p-1 rounded hover:bg-gray-100"
//                           >
//                             <IoClose size={20} />
//                           </button>
//                         </div>

//                         {otherCommercialOptions.map((option) => (
//                           <label
//                             key={option}
//                             className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                           >
//                             <input
//                               type="checkbox"
//                               checked={otherCommercialType.includes(option)}
//                               onChange={() =>
//                                 setOtherCommercialType((prev) =>
//                                   prev.includes(option)
//                                     ? prev.filter((i) => i !== option)
//                                     : [...prev, option],
//                                 )
//                               }
//                             />
//                             <span>{option}</span>
//                           </label>
//                         ))}

//                         <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                           <button
//                             onClick={() => setOtherCommercialType([])}
//                             className="w-1/2 py-2 border rounded-md"
//                           >
//                             Clear
//                           </button>

//                           <button
//                             onClick={() => setOtherCommercialOpen(false)}
//                             className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                           >
//                             Done
//                           </button>
//                         </div>
//                       </div>,
//                       document.body,
//                     )}
//                 </div>
//               )}
//           </div>
//         </div>

//         {/* Action Buttons */}
//         <div className="flex items-center justify-between px-6 mt-4 mb-3">
//           <h2 className="text-2xl font-bold text-gray-900">
//             <span className="text-[#8B1E3F]">{totalResults}</span> Results
//             <span className="mx-3 text-gray-400">|</span>
//             <span>
//               {getResultsTitle({
//                 bhkType,
//                 propertyType,
//                 propertyType2,
//                 buildingType,
//                 postedBy,
//                 filtersApplied,
//               })}
//             </span>
//           </h2>

//           <div className="flex gap-4">
//             <button
//               onClick={handleButtonClick}
//               className="w-40 p-3 text-rose-700 my-border rounded-md hover:bg-gray-300"
//             >
//               {filtersApplied ? "Reset Filters" : "Apply Filter"}
//             </button>

//             <button
//               onClick={handleSaveSearch}
//               className="w-40 p-3 my-border rounded-md hover:bg-gray-300"
//             >
//               Save Search
//             </button>
//           </div>
//         </div>
//       </div>

//       {/* Main Content */}
//       <div className="flex flex-col p-1 space-y-4 sm:p-6 bg-rose-50 rounded-xl">
//         <div className="flex-grow">
//           <div className="flex flex-col bg-white border-white shadow-md sm:flex-row-reverse">
//             <div
//               className="z-10 flex-1 p-4 border-white no-scrollbar"
//               style={{ scrollbarWidth: "none" }}
//             >
//               {/* Right: Properties */}
//               <div className="grid grid-cols-1 gap-6 xl:grid-cols-2 items-stretch">

//                 {getDisplayProperties().length > 0 ? (
//                   getDisplayProperties()
//                     .filter((property) => property.available_status !== "Sold")
//                     .map((property) => {
//                       let distance = null;
//                       if (userLocation && property.latitude && property.longitude) {
//                         distance = calculateDistance(
//                           parseFloat(userLocation.latitude),
//                           parseFloat(userLocation.longitude),
//                           parseFloat(property.latitude),
//                           parseFloat(property.longitude),
//                         ).toFixed(1);
//                       }

//                       const area = property.address_area || "";
//                       const city = property.city_name || "";

//                       const propLocation = area
//                         .toLowerCase()
//                         .includes(city.toLowerCase())
//                         ? area
//                         : `${area}, ${city}`;

//                       const type =
//                         property.property_type === "Office"
//                           ? "Office Space"
//                           : property.property_type === "Retail"
//                             ? "Retail Space"
//                             : property.property_type || "";

//                       const category = property.property_category_type || "";

//                       const subtitle = (() => {
//                         if (
//                           category === "Commercial Buy" ||
//                           category === "Commercial Lease"
//                         ) {
//                           return `${type} for ${category === "Commercial Buy" ? "Sale" : "Lease"
//                             } in ${propLocation}`;
//                         }

//                         if (
//                           category.includes("PG") ||
//                           category.includes("Co-Living") ||
//                           category.includes("Coliving")
//                         ) {
//                           return `${type} for Rent in ${propLocation}`;
//                         }

//                         const action = category === "Buy" ? "Sale" : category;

//                         return `${property.bhk_type} ${type} for ${action} in ${propLocation}`;
//                       })();

//                       return (
//                         <div
//                           key={property._id}
//                           className={`shadow-md rounded-2xl overflow-hidden flex flex-col h-full w-full max-w-full min-w-0 box-border block no-underline hover:no-underline ${hoveredPropertyId === property._id
//                             ? "bg-green-200"
//                             : ""
//                             }`}
//                           onMouseEnter={() =>
//                             setHoveredPropertyId(property._id)
//                           }
//                           onMouseLeave={() => setHoveredPropertyId(null)}
//                         >
//                           {/* ===== IMAGE WRAPPER (relative) — badges are positioned
//                                relative to THIS element only, so they always sit
//                                inside the image, exactly like the reference design ===== */}
//                           <div className="relative w-full overflow-hidden rounded-t-2xl flex-shrink-0">
//                             <Link
//                               to={`/propertydetails/${property._id}`}
//                               className="block overflow-hidden no-underline bg-white hover:no-underline"
//                             >
//                               {1 + (property?.property_images?.length || 0) >
//                                 1 ? (
//                                 <Slider
//                                   dots
//                                   infinite
//                                   speed={500}
//                                   slidesToShow={1}
//                                   slidesToScroll={1}
//                                   arrows
//                                   autoplay
//                                   autoplaySpeed={2000}
//                                   beforeChange={(current, next) =>
//                                     setActiveIndexes((prev) => ({
//                                       ...prev,
//                                       [property._id]: next,
//                                     }))
//                                   }
//                                   initialSlide={
//                                     activeIndexes[property._id] || 0
//                                   }
//                                   customPaging={(i) => {
//                                     const activeSlide =
//                                       activeIndexes[property._id] || 0;
//                                     const totalImages =
//                                       1 +
//                                       (property?.property_images?.length || 0);
//                                     const isActive =
//                                       i === activeSlide % totalImages;
//                                     return (
//                                       <div
//                                         style={{
//                                           width: "10px",
//                                           height: "10px",
//                                           borderRadius: "50%",
//                                           background: isActive
//                                             ? "#fff"
//                                             : "#888",
//                                           margin: "0 5px",
//                                           cursor: "pointer",
//                                         }}
//                                       />
//                                     );
//                                   }}
//                                   appendDots={(dots) => {
//                                     const totalImages =
//                                       1 +
//                                       (property?.property_images?.length || 0);
//                                     const visibleDots = dots.slice(
//                                       0,
//                                       totalImages,
//                                     );
//                                     return (
//                                       <div
//                                         style={{
//                                           position: "absolute",
//                                           bottom: "10px",
//                                           left: "50%",
//                                           transform: "translateX(-50%)",
//                                           display: "flex",
//                                           justifyContent: "center",
//                                           width: "100%",
//                                         }}
//                                       >
//                                         {visibleDots}
//                                       </div>
//                                     );
//                                   }}
//                                   className="rounded-t-2xl"
//                                 >
//                                   {/* First slide: cover image */}
//                                   <div key={`cover-${property._id}`}>
//                                     <img
//                                       src={property.cover_image}
//                                       alt="Cover"
//                                       className="w-full aspect-video object-cover rounded-t-2xl"
//                                     />
//                                   </div>

//                                   {/* Other property images */}
//                                   {(property?.property_images || []).map(
//                                     (imgObj) => (
//                                       <div key={imgObj._id}>
//                                         <img
//                                           src={imgObj.image}
//                                           alt="Property"
//                                           className="w-full aspect-video object-cover rounded-t-2xl"
//                                         />
//                                       </div>
//                                     ),
//                                   )}
//                                 </Slider>
//                               ) : (
//                                 // Just one image — no slider
//                                 <div>
//                                   <img
//                                     src={property.cover_image}
//                                     alt="Cover"
//                                     className="w-full aspect-video object-cover rounded-t-2xl"
//                                   />
//                                 </div>
//                               )}
//                             </Link>
//                             {/* Verified Badge (Top Left) */}
//                             {property.admin_approval === "Approved" && (
//                               <div className="absolute z-20 top-1.5 left-1.5 sm:top-2 sm:left-2 max-w-[55%]">
//                                 <div className="flex items-center bg-[#8B1E3F] text-white rounded-sm shadow-md px-1.5 py-0.5 sm:px-2 sm:py-1">
//                                   <span className="mr-1 text-[10px] sm:text-xs font-bold text-white flex-shrink-0">
//                                     ✓
//                                   </span>
//                                   <span className="text-[9px] sm:text-[11px] font-semibold leading-none truncate">
//                                     Verified
//                                   </span>
//                                 </div>
//                               </div>
//                             )}

//                             {/* Virtual Tour & Heart Icon (Top Right) */}
//                             <div className="absolute z-20 flex items-center gap-1.5 sm:gap-2 top-2 right-2 max-w-[70%]">
//                               {property.virtual_tour_availability === "Yes" && (
//                                 <span className="flex items-center gap-1 px-2 py-1 text-[10px] sm:text-xs font-normal text-white rounded-full bg-gray-800/60 backdrop-blur-sm whitespace-nowrap">
//                                   <PiCubeFocus className="text-sm text-white flex-shrink-0" />
//                                   <span className="hidden xs:inline sm:inline">Virtual Tour</span>
//                                 </span>
//                               )}
//                               <button
//                                 className="bg-gray-800/60 backdrop-blur-sm p-1.5 rounded-full shadow flex-shrink-0"
//                                 onClick={(e) => {
//                                   if (!accessToken) {
//                                     setIsLoginModalOpen(true);
//                                     return;
//                                   }
//                                   e.preventDefault();
//                                   if (property.is_favorite) {
//                                     removeFromFavorites(property.favorite_id);
//                                   } else {
//                                     addToFavorites(property._id);
//                                   }
//                                 }}
//                               >
//                                 <Heart
//                                   size={20}
//                                   stroke={
//                                     property.is_favorite ? "none" : "white"
//                                   }
//                                   color={
//                                     property.is_favorite
//                                       ? "red"
//                                       : "rgba(75, 85, 99, 0.4) "
//                                   }
//                                   fill={
//                                     property.is_favorite
//                                       ? "red"
//                                       : "rgba(75, 85, 99, 0.4) "
//                                   }
//                                   strokeWidth={2}
//                                 />
//                               </button>
//                             </div>

//                             {/* Ready to Move (sits under Verified badge, still inside the image) */}
//                             {property.construction_status === "Ready to Move" && (
//                               <div className="absolute z-20 top-11 sm:top-12 left-2 max-w-[65%]">
//                                 <span className="bg-green-600 text-white text-[10px] sm:text-[11px] font-semibold px-2 sm:px-3 py-1 rounded-md shadow-md whitespace-nowrap truncate">
//                                   Ready to Move
//                                 </span>
//                               </div>
//                             )}

//                             {/* Category Ribbon — bottom-left, overlapping the image,
//                                 pixel-matched to the reference design */}
//                             {(() => {
//                               const { badgeText, badgeColor } =
//                                 getCategoryBadge(property);
//                               if (!badgeText) return null;
//                               return (
//                                 <div className="absolute bottom-0 left-0 z-20 max-w-[65%]">
//                                   <span
//                                     className={`block text-white text-[10px] sm:text-xs font-semibold px-2 sm:px-3 py-1 rounded-se-lg truncate ${badgeColor}`}
//                                   >
//                                     {badgeText}
//                                   </span>
//                                 </div>
//                               );
//                             })()}

//                             {/* FEATURED Tag (Bottom Right of Image) */}
//                             {String(property.mark_as_featured).trim().toLowerCase() === "yes" && (
//                               <div className="absolute bottom-0 right-0 z-20">
//                                 <span className="px-2 sm:px-3 py-1 text-[10px] sm:text-xs font-semibold text-white bg-yellow-500 rounded-ss-lg whitespace-nowrap">
//                                   FEATURED
//                                 </span>
//                               </div>
//                             )}
//                           </div>
//                           {/* ===== END IMAGE WRAPPER ===== */}

//                           {/* Property Details */}
//                           <div className="flex flex-col flex-1 min-w-0 w-full p-2.5 xs:p-3 sm:p-4 text-black bg-white overflow-hidden">
//                             <div className="flex items-start justify-between gap-1.5 sm:gap-3 mb-0 min-w-0 flex-wrap xs:flex-nowrap">
//                               <h3
//                                 className="flex-1 min-w-0 m-0 text-sm xs:text-base sm:text-lg font-semibold leading-5 sm:leading-6 text-gray-900 truncate whitespace-nowrap overflow-hidden text-ellipsis"
//                                 title={property.property_name}
//                               >
//                                 {property.property_name || "N/A"}
//                               </h3>

//                               <span
//                                 className="flex-shrink-0 m-0 text-[10px] xs:text-xs sm:text-sm font-medium leading-5 sm:leading-6 text-black whitespace-nowrap"
//                                 title={property.furnished_type}
//                               >
//                                 {property.furnished_type || "Un-Furnished"}
//                               </span>
//                             </div>
//                             <p
//                               className="mt-0 mb-1 text-sm leading-5 text-gray-600 truncate min-w-0"
//                               title={subtitle}
//                             >
//                               {subtitle}
//                             </p>
//                             <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1 sm:gap-2 mb-1 min-w-0">
//                               {/* Left Side */}
//                               <div className="flex items-center flex-wrap gap-1.5 sm:gap-2 min-w-0">
//                                 <span className="text-lg xs:text-xl sm:text-2xl font-bold whitespace-nowrap">
//                                   ₹{" "}
//                                   {property.property_category_type === "Rent" ||
//                                     property.property_category_type === "PG/Co-living"
//                                     ? formatPrice(property.rent).replace("₹ ", "")
//                                     : formatPrice(property.property_price).replace("₹ ", "")}
//                                 </span>

//                                 {(property.property_category_type ===
//                                   "Rent" || property.property_category_type === "PG/Co-living") && (
//                                     <span className="text-xs sm:text-sm text-gray-500 whitespace-nowrap">
//                                       / {property.rent_duration || "Per Month"}
//                                     </span>
//                                   )}

//                                 {/* Ready to Move - Keep close to price */}
//                                 {property.property_category_type?.includes("Buy") &&
//                                   property.possession_status === "Ready To Move" && (
//                                     <div className="flex items-center gap-2 px-2 py-1 text-white border rounded-full bg-[#8B1E3F] border-[#8B1E3F] sm:px-3 flex-shrink-0">
//                                       <MdApartment className="text-base text-white flex-shrink-0" />
//                                       <span className="text-xs font-semibold text-white whitespace-nowrap">
//                                         Ready to Move
//                                       </span>
//                                     </div>
//                                   )}
//                               </div>

//                               {/* Right Side */}
//                               <div className="text-xs sm:text-sm font-medium whitespace-nowrap flex-shrink-0">
//                                 {(property.property_category_type ===
//                                   "Rent" || property.property_category_type === "PG/Co-living") && (
//                                     <>
//                                       <span className="text-gray-500">
//                                         Deposit:
//                                       </span>
//                                       <span className="ml-1 font-semibold">
//                                         ₹{" "}
//                                         {property.custom_deposit_amount?.toLocaleString(
//                                           "en-IN",
//                                         )}
//                                       </span>
//                                     </>
//                                   )}

//                                 {property.property_category_type?.includes(
//                                   "Buy",
//                                 ) &&
//                                   property.possession_status !==
//                                   "Ready To Move" &&
//                                   property.possession_date && (
//                                     <>
//                                       <span className="text-gray-500">
//                                         Possession:
//                                       </span>
//                                       <span className="ml-1 font-semibold">
//                                         {new Date(
//                                           property.possession_date,
//                                         ).toLocaleDateString("en-IN")}
//                                       </span>
//                                     </>
//                                   )}
//                               </div>
//                             </div>
//                             {/* Features Row */}
//                             <div className="grid grid-cols-3 gap-0.5 xs:gap-1 py-2 sm:py-3 border-t border-b border-gray-100 min-w-0">
//                               {/* First Column */}
//                               <div className="flex items-center gap-1 sm:gap-2 px-0.5 xs:px-1 sm:px-3 min-w-0">
//                                 <MdApartment className="text-base xs:text-lg sm:text-[22px] text-gray-700 flex-shrink-0" />

//                                 <div className="flex flex-col justify-center min-w-0">
//                                   <p className="m-0 text-xs sm:text-sm font-semibold leading-4 truncate">
//                                     {property.building_type === "Commercial"
//                                       ? property.property_type === "Office"
//                                         ? "Office Space"
//                                         : property.property_type === "Retail"
//                                           ? "Retail Space"
//                                           : property.property_type
//                                       : property.property_category_type?.includes(
//                                         "PG",
//                                       )
//                                         ? `${property.bathroom || 0} Bathrooms`
//                                         : property.bhk_type}
//                                   </p>

//                                   <p className="m-0 text-[10px] sm:text-xs leading-4 text-gray-500 truncate">
//                                     {property.building_type === "Commercial"
//                                       ? "Property Type"
//                                       : property.property_category_type?.includes(
//                                         "PG",
//                                       )
//                                         ? "Bathrooms"
//                                         : property.property_type}
//                                   </p>
//                                 </div>
//                               </div>

//                               {/* Second Column */}
//                               <div className="flex items-center gap-1 sm:gap-2 px-1 sm:px-3 border-l border-gray-200 min-w-0">
//                                 {property.property_category_type?.includes(
//                                   "PG",
//                                 ) ? (
//                                   <FaUser className="text-base sm:text-[20px] text-gray-700 flex-shrink-0" />
//                                 ) : (
//                                   <FaBath className="text-base sm:text-[20px] text-gray-700 flex-shrink-0" />
//                                 )}

//                                 <div className="flex flex-col justify-center min-w-0">
//                                   <p className="m-0 text-xs sm:text-sm font-semibold leading-4 truncate">
//                                     {property.property_category_type?.includes(
//                                       "PG",
//                                     )
//                                       ? property.available_for
//                                       : `${property.bathroom || 0} Baths`}
//                                   </p>

//                                   <p className="m-0 text-[10px] sm:text-xs leading-4 text-gray-500 truncate">
//                                     {property.property_category_type?.includes(
//                                       "PG",
//                                     )
//                                       ? "Available For"
//                                       : "Bathrooms"}
//                                   </p>
//                                 </div>
//                               </div>

//                               {/* Third Column */}
//                               <div className="flex items-center gap-1 sm:gap-2 px-1 sm:px-3 border-l border-gray-200 min-w-0">
//                                 <RiRuler2Line className="text-lg sm:text-[22px] text-gray-700 flex-shrink-0" />

//                                 <div className="flex flex-col justify-center min-w-0">
//                                   <p className="m-0 text-xs sm:text-sm font-semibold leading-4 truncate">
//                                     {property.area} {property.area_in}
//                                   </p>

//                                   <p className="m-0 text-[10px] sm:text-xs leading-4 text-gray-500 truncate">
//                                     Built Up Area
//                                   </p>
//                                 </div>
//                               </div>
//                             </div>
//                             {/* Divider */}
//                             <hr className="my-1 border-gray-100" />

//                             {/* Row 5 : Posted By | Days | Distance | Share */}
//                             <div className="flex items-center justify-between gap-2 pt-1 pb-2 text-xs sm:text-[13px] text-gray-600 flex-nowrap min-w-0 overflow-hidden">
//                               {/* Left */}
//                               <div className="flex items-center flex-nowrap min-w-0 gap-x-2 overflow-hidden">
//                                 {/* Posted By */}
//                                 <div className="flex items-center min-w-0 flex-shrink">
//                                   <AiOutlineClockCircle className="mr-1 text-[15px] text-gray-700 flex-shrink-0" />
//                                   <span className="truncate min-w-0 whitespace-nowrap overflow-hidden text-ellipsis">
//                                     Posted by {property.user_type || "Owner"}
//                                   </span>
//                                 </div>

//                                 {/* Dot */}
//                                 <span className="text-gray-400 hidden xs:inline flex-shrink-0">•</span>

//                                 {/* Days */}
//                                 <span className="whitespace-nowrap flex-shrink-0">
//                                   {property.days_since_created
//                                     ? `${property.days_since_created} days ago`
//                                     : "Recently"}
//                                 </span>

//                                 {/* Distance */}
//                                 {distance && (
//                                   <>
//                                     <span className="text-gray-400 hidden xs:inline flex-shrink-0">
//                                       •
//                                     </span>

//                                     <div className="flex items-center whitespace-nowrap flex-shrink-0">
//                                       <FaMapMarkerAlt className="mr-1 text-red-500 flex-shrink-0" />
//                                       {distance} km from you
//                                     </div>
//                                   </>
//                                 )}
//                               </div>

//                               {/* Share */}
//                               <FontAwesomeIcon
//                                 icon={faShareNodes}
//                                 className="ml-2 text-[17px] text-gray-500 transition-colors cursor-pointer hover:text-blue-500 flex-shrink-0"
//                                 onClick={(e) => {
//                                   e.preventDefault();
//                                   e.stopPropagation();
//                                   openShareModal1(
//                                     `${window.location.origin}/propertydetails/${property._id}`,
//                                     property._id,
//                                   );
//                                 }}
//                               />
//                             </div>

//                             {/* Row 6 : Owner Details */}
//                             {/* Row 6 : Owner Details */}
//                             <div className="flex flex-nowrap items-center justify-between gap-1.5 xs:gap-2 pt-3 mt-auto min-w-0 w-full overflow-hidden">
//                               {/* Left Side */}
//                               <div className="flex items-center min-w-0 flex-1 overflow-hidden">
//                                 {/* Avatar */}
//                                 <div className="flex items-center justify-center flex-shrink-0 w-7 h-7 xs:w-8 xs:h-8 sm:w-9 sm:h-9 md:w-10 md:h-10 overflow-hidden rounded-full bg-blue-100">
//                                   {property.property_owner_image &&
//                                     !property.property_owner_image.includes(
//                                       "default_profile",
//                                     ) ? (
//                                     <>
//                                       <img
//                                         src={`${process.env.REACT_APP_API_URL}/media/${property.property_owner_image}`}
//                                         alt={
//                                           property.connect_to_name || "Owner"
//                                         }
//                                         className="object-cover w-full h-full rounded-full"
//                                         onError={(e) => {
//                                           e.target.style.display = "none";
//                                           e.target.nextSibling.style.display =
//                                             "flex";
//                                         }}
//                                       />

//                                       {/* Fallback */}
//                                       <div className="items-center justify-center hidden w-full h-full">
//                                         <AiOutlineUser className="text-xl sm:text-2xl text-blue-600" />
//                                       </div>
//                                     </>
//                                   ) : (
//                                     <div className="flex items-center justify-center w-full h-full">
//                                       <AiOutlineUser className="text-xl sm:text-2xl text-blue-600" />
//                                     </div>
//                                   )}
//                                 </div>

//                                 {/* Name & User Type */}
//                                 <div className="flex flex-col justify-center min-w-0 flex-1 ml-2 sm:ml-3 leading-tight overflow-hidden">
//                                   <span
//                                     className="block min-w-0 max-w-full truncate whitespace-nowrap overflow-hidden text-ellipsis text-xs sm:text-sm font-semibold text-gray-900"
//                                     title={property.connect_to_name}
//                                   >
//                                     {property.connect_to_name || "Owner"}
//                                   </span>

//                                   <span className="block min-w-0 max-w-full truncate whitespace-nowrap overflow-hidden text-ellipsis text-[10px] sm:text-xs text-gray-500">
//                                     {property.user_type || "Owner"}
//                                   </span>
//                                 </div>
//                               </div>
//                               {/* RIGHT SIDE - Buttons */}
//                               <div className="flex items-center gap-1 xs:gap-1.5 sm:gap-2 flex-nowrap flex-shrink-0">
//                                 {/* Contact */}
//                                 <div
//                                   className="flex items-center justify-center min-w-[3.25rem] xs:min-w-[3.75rem] sm:w-20 h-7 xs:h-8 sm:h-9 text-[10px] xs:text-[11px] sm:text-sm text-white rounded-lg cursor-pointer my-bg whitespace-nowrap px-1.5 sm:px-2 flex-shrink-0"
//                                   onClick={() => handleContactClick(property)}
//                                 >
//                                   Contact
//                                 </div>

//                                 {/* WhatsApp */}
//                                 <a
//                                   href={`https://wa.me/91${property.connect_to_no}?text=${encodeURIComponent("Hello, I am interested in your property")}`}
//                                   target="_blank"
//                                   rel="noopener noreferrer"
//                                   onClick={(e) => e.stopPropagation()}
//                                   className="flex items-center justify-center w-8 h-8 sm:w-9 sm:h-9 flex-shrink-0 text-white bg-green-500 rounded-lg hover:bg-green-600"
//                                 >
//                                   <FaWhatsapp />
//                                 </a>

//                                 {/* Call */}
//                                 <a
//                                   href={`tel:+91${property.connect_to_no}`}
//                                   onClick={(e) => e.stopPropagation()}
//                                   className="flex items-center justify-center w-8 h-8 sm:w-9 sm:h-9 flex-shrink-0 rounded-lg bg-blue-500 text-white hover:bg-blue-600"
//                                 >
//                                   <FaPhoneAlt className="text-sm sm:text-base" />
//                                 </a>
//                               </div>
//                             </div>
//                           </div>
//                         </div>
//                       );
//                     })
//                 ) : (
//                   <div className="text-center text-black">
//                     <p>No properties available at the moment.</p>
//                   </div>
//                 )}
//               </div>

//               {isContactModalOpen && selectedProperty && (
//                 <ContactDetails
//                   fullName={
//                     freeViewCount <= 0 && paidViewCount <= 0
//                       ? `****${selectedProperty.connect_to_name?.slice(-1) || "N/A"}`
//                       : selectedProperty.connect_to_name || "N/A"
//                   }
//                   mobile={
//                     freeViewCount <= 0 && paidViewCount <= 0
//                       ? `*******${selectedProperty.connect_to_no?.slice(-3) || "000"}`
//                       : selectedProperty.connect_to_no || "N/A"
//                   }
//                   showUpgradePrompt={showUpgradePrompt}
//                   onClose={() => setIsContactModalOpen(false)}
//                 />
//               )}

//               {/* Pagination */}
//               {totalPages > 1 && (
//                 <div className="flex items-center justify-center gap-2 mt-4">
//                   <button
//                     onClick={() =>
//                       setCurrentPage((prev) => Math.max(prev - 1, 1))
//                     }
//                     disabled={currentPage === 1}
//                     className={`w-8 h-8 flex items-center justify-center rounded-full border-2 border-gray-300
//           ${currentPage === 1 ? "opacity-50 cursor-not-allowed" : ""}`}
//                   >
//                     <MdOutlineNavigateBefore className="text-xl text-gray-700" />
//                   </button>

//                   {getPaginationRange().map((page, index) => (
//                     <button
//                       key={index}
//                       onClick={() =>
//                         typeof page === "number" && setCurrentPage(page)
//                       }
//                       className={`px-3 py-1 text-sm transition-colors ${currentPage === page
//                         ? "rounded-full my-border w-8 h-8 flex items-center justify-center font-normal"
//                         : "text-gray-700"
//                         }`}
//                     >
//                       {page}
//                     </button>
//                   ))}

//                   <button
//                     onClick={() =>
//                       setCurrentPage((prev) => Math.min(prev + 1, totalPages))
//                     }
//                     disabled={currentPage === totalPages}
//                     className={`w-8 h-8 flex items-center justify-center rounded-full border-2 border-gray-300
//           ${currentPage === totalPages ? "opacity-50 cursor-not-allowed" : ""}`}
//                   >
//                     <MdOutlineNavigateNext className="text-xl text-gray-700" />
//                   </button>
//                 </div>
//               )}
//             </div>

//             {/* Left: Map */}
//             <div className="flex sticky top-0 w-full sm:w-3/4 md:w-1/2 lg:w-[560px]] h-screen overflow-hidden bg-white rounded-lg">
//               {loading ? (
//                 <p>Loading properties...</p>
//               ) : (
//                 <MapContainer
//                   center={getMapCenter()}
//                   zoom={12}
//                   scrollWheelZoom={false}
//                   style={{ width: "100%", height: "100%" }}
//                 >
//                   <ScrollWheelZoomOnHover />
//                   <TileLayer url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}" />
//                   {properties
//                     .filter((property) => {
//                       const lat = Number(property.latitude);
//                       const lng = Number(property.longitude);

//                       return Number.isFinite(lat) && Number.isFinite(lng);
//                     })
//                     .map((property) => (
//                       <Marker
//                         key={property._id}
//                         position={[
//                           Number(property.latitude),
//                           Number(property.longitude),
//                         ]}
//                         icon={createCustomIcon(
//                           property,
//                           property._id === activePropertyId ||
//                           property._id === hoveredPropertyId,
//                         )}
//                         eventHandlers={{
//                           mouseover: () => setHoveredPropertyId(property._id),
//                           mouseout: () => setHoveredPropertyId(null),
//                         }}
//                       >
//                         <Popup>
//                           <div className="w-full sm:w-[300px] relative">
//                             {/* Heart Button */}
//                             <button
//                               className="absolute z-10 top-2 right-2"
//                               onClick={(e) => {
//                                 e.preventDefault();
//                                 if (property.is_favorite) {
//                                   removeFromFavorites(property.favorite_id);
//                                 } else {
//                                   addToFavorites(property._id);
//                                 }
//                               }}
//                             >
//                               <Heart
//                                 size={18}
//                                 color={property.is_favorite ? "red" : "white"}
//                                 fill={property.is_favorite ? "red" : "white"}
//                               />
//                             </button>

//                             {/* Slider Implementation */}
//                             <div className="relative">
//                               <img
//                                 src={
//                                   propertyImages[currentIndex]?.image
//                                     ? `${process.env.REACT_APP_API_URL}${propertyImages[currentIndex]?.image}`
//                                     : `${property.cover_image}`
//                                 }
//                                 alt={`Property Image ${currentIndex + 1}`}
//                                 className="w-full h-[200px] object-cover"
//                               />
//                               <button
//                                 onClick={(e) => {
//                                   e.stopPropagation();
//                                   handlePrev();
//                                 }}
//                                 className="absolute p-1 transform -translate-y-1/2 bg-white rounded top-1/2 left-1 pe-2"
//                               >
//                                 <b>&#x3008;</b>
//                               </button>
//                               <button
//                                 onClick={(e) => {
//                                   e.stopPropagation();
//                                   handleNext();
//                                 }}
//                                 className="absolute p-1 transform -translate-y-1/2 bg-white rounded top-1/2 right-1 ps-2"
//                               >
//                                 <b>&#x232A;</b>
//                               </button>
//                             </div>

//                             {/* Property Info */}
//                             <div className="px-2">
//                               <div className="flex items-center justify-between text-lg font-semibold text-black">
//                                 <div className="flex items-center">
//                                   <BiRupee className="mr-1 text-black bg-white" />
//                                   <span>
//                                     {property.property_category_type === "Rent"
//                                       ? formatPrice(property.rent)
//                                       : formatPrice(property.property_price)}
//                                   </span>
//                                 </div>
//                                 <Link
//                                   key={property._id}
//                                   to={`/propertydetails/${property._id}`}
//                                   className="block no-underline bg-white border-2 rounded-lg hover:no-underline"
//                                 >
//                                   <button className="flex items-center text-white rounded-full btn btn-secondary">
//                                     <b>
//                                       <AiOutlineInfo />
//                                     </b>
//                                   </button>
//                                 </Link>
//                               </div>
//                               <div className="text-sm text-gray-600">
//                                 <p className="m-0">
//                                   <strong>{property.bhk_type}</strong> |{" "}
//                                   {property.city_name} | {property.area_sq} sq ft
//                                 </p>
//                                 <p className="m-0">{property.address}</p>
//                               </div>
//                             </div>
//                           </div>
//                         </Popup>
//                       </Marker>
//                     ))}
//                 </MapContainer>
//               )}
//             </div>
//           </div>
//         </div>
//       </div>

//       {isShareModalOpen && (
//         <div className="absolute right-0 z-50">
//           <ShareModal
//             currentShareUrl={currentShareUrl}
//             closeShareModal={handleCloseShareModal}
//             copyLink={() => {
//               const url = currentShareUrl;

//               if (navigator.clipboard && window.isSecureContext) {
//                 navigator.clipboard
//                   .writeText(url)
//                   .then(() => alert("Link copied!"))
//                   .catch((err) => {
//                     console.error(err);
//                     fallbackCopyTextToClipboard(url);
//                   });
//               } else {
//                 fallbackCopyTextToClipboard(url);
//               }

//               function fallbackCopyTextToClipboard(text) {
//                 const textArea = document.createElement("textarea");
//                 textArea.value = text;
//                 textArea.style.position = "fixed";
//                 textArea.style.left = "-9999px";
//                 document.body.appendChild(textArea);
//                 textArea.focus();
//                 textArea.select();

//                 try {
//                   const successful = document.execCommand("copy");
//                   alert(successful ? "Link copied!" : "Copy failed");
//                 } catch (err) {
//                   console.error("Fallback: Could not copy text: ", err);
//                   alert("Copy failed");
//                 }

//                 document.body.removeChild(textArea);
//               }
//             }}
//           />
//         </div>
//       )}

//       <Login1
//         isOpen={isLoginModalOpen}
//         onClose={() => setIsLoginModalOpen(false)}
//         onSwitchToSignUp={() => {
//           setIsLoginModalOpen(false);
//           setIsSignUpModalOpen(true);
//         }}
//       />
//       <SignUp1
//         isOpen={isSignUpModalOpen}
//         onClose={() => setIsSignUpModalOpen(false)}
//         onSwitchToLogin={() => {
//           setIsSignUpModalOpen(false);
//           setIsLoginModalOpen(true);
//         }}
//       />
//     </>
//   );
// };
// export default AdvisorDashboard;



// ==================

// import React, { useState, useEffect, useRef } from "react";
// import { createPortal } from "react-dom";
// import { IoClose } from "react-icons/io5";
// import { MapContainer, TileLayer, Marker, Popup, useMap } from "react-leaflet";
// import "leaflet/dist/leaflet.css";
// import L from "leaflet";
// import { FaRegHeart, FaHeart } from "react-icons/fa";
// import { BiRupee } from "react-icons/bi";
// import { AiOutlineInfo } from "react-icons/ai";
// import axios from "axios";
// import { useLocation } from "react-router-dom";
// import { Link } from "react-router-dom";
// import { RiArrowDropDownLine, RiRuler2Line } from "react-icons/ri";
// import { MdOutlineNavigateBefore, MdOutlineNavigateNext, MdApartment } from "react-icons/md";
// import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
// import { faShareNodes, faUserCircle } from "@fortawesome/free-solid-svg-icons";
// import { AiOutlineUser, AiOutlineClockCircle } from "react-icons/ai";
// import { MdOutlineBedroomParent } from "react-icons/md";
// import { FaMapMarkerAlt } from "react-icons/fa";
// import { BiArea } from "react-icons/bi";
// import { FaRupeeSign, FaBath, FaUser, FaWhatsapp, FaPhone } from "react-icons/fa";
// import { faChair } from "@fortawesome/free-solid-svg-icons";
// import { PiShareNetworkLight } from "react-icons/pi";
// import { ShareNetwork } from "@phosphor-icons/react";
// import { PiCubeFocus } from "react-icons/pi";
// import ShareModal from "../containers/ShareModal";
// import Slider from "react-slick";
// import {
//   Heart,
//   Building2,
//   // NEW (UI only): icons for the redesigned filter pills.
//   ArrowUpDown,
//   ShieldCheck,
//   Home,
//   LayoutGrid,
//   IndianRupee,
//   Sofa,
//   BedDouble,
//   UserRound,
//   HardHat,
//   Sparkles,
//   Bath,
//   Compass,
//   Image as ImageIcon,
//   Video as VideoIcon,
//   Ruler,
//   Users,
//   CalendarDays,
//   UserCheck,
//   Bed,
//   TrendingUp,
//   Map as MapIcon,
//   Briefcase,
//   Store,
//   Factory,
//   SlidersHorizontal,
//   // NEW (UI only): icons for the Owner-style property card
//   KeyRound,
//   Star,
//   ChevronRight,
// } from "lucide-react";
// import { toast } from "react-toastify";
// import { useCity } from "./SearchContext";
// import Login1 from "../auth/Login1";
// import SignUp1 from "../auth/SignUp1";
// import ContactDetails from "../containers/ContactDetails";
// import { FaPhoneAlt } from "react-icons/fa";
// import { getResultsTitle } from "./getResultsTitle";
// const userLocation = JSON.parse(sessionStorage.getItem("userLocation"));
// function calculateDistance(lat1, lon1, lat2, lon2) {
//   const R = 6371;
//   const dLat = (lat2 - lat1) * (Math.PI / 180);
//   const dLon = (lon2 - lon1) * (Math.PI / 180);
//   const a =
//     Math.sin(dLat / 2) * Math.sin(dLat / 2) +
//     Math.cos(lat1 * (Math.PI / 180)) *
//     Math.cos(lat2 * (Math.PI / 180)) *
//     Math.sin(dLon / 2) *
//     Math.sin(dLon / 2);
//   const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
//   return R * c;
// }

// /**
//  * Enables Leaflet's scroll-wheel zoom ONLY while the cursor is over the
//  * map container, and disables it as soon as the cursor leaves — so the
//  * page scrolls normally everywhere else. No UI/markers/popups/controls
//  * are affected; this only toggles the wheel-zoom interaction handler.
//  */
// function ScrollWheelZoomOnHover() {
//   const map = useMap();

//   useEffect(() => {
//     if (!map) return;

//     // Start disabled so page scroll works by default
//     map.scrollWheelZoom.disable();

//     const container = map.getContainer();

//     const enableZoom = () => map.scrollWheelZoom.enable();
//     const disableZoom = () => map.scrollWheelZoom.disable();

//     container.addEventListener("mouseenter", enableZoom);
//     container.addEventListener("mouseleave", disableZoom);

//     return () => {
//       container.removeEventListener("mouseenter", enableZoom);
//       container.removeEventListener("mouseleave", disableZoom);
//       map.scrollWheelZoom.disable();
//     };
//   }, [map]);

//   return null;
// }

// const AdvisorDashboard = () => {
//   const [hoveredPropertyId, setHoveredPropertyId] = useState(null);
//   const [squareFtDropdownOpen, setSquareFtDropdownOpen] = useState(false);
//   const [sortBy, setSortBy] = useState("");
//   const [verifiedOnly, setVerifiedOnly] = useState(false);
//   const [appliedSortBy, setAppliedSortBy] = useState("");
//   const [appliedVerifiedOnly, setAppliedVerifiedOnly] = useState(false);
//   const location = useLocation();
//   const [properties, setProperties] = useState([]);
//   const [loading, setLoading] = useState(true);
//   const [error, setError] = useState(null);
//   const [isFavorited, setIsFavorited] = useState(false);
//   const queryParams = new URLSearchParams(location.search);
//   const cityFromState = location.state?.cityName || "";
//   const label = queryParams.get("label");
//   const [search, setSearch] = useState("");
//   const [propertyType, setPropertyType] = useState("");
//   const [bhkType, setBhkType] = useState("");
//   const [furnishedStatus, setFurnishedStatus] = useState("");
//   const [minSquareFt, setMinSquareFt] = useState("");
//   const [maxSquareFt, setMaxSquareFt] = useState("");
//   const [filtersApplied, setFiltersApplied] = useState(false);
//   const [activePropertyId, setActivePropertyId] = useState(null);
//   const [currentShareUrl, setCurrentShareUrl] = useState("");
//   const [isShareModalOpen, setIsShareModalOpen] = useState(false);
//   const [activeShareId, setActiveShareId] = useState(null);
//   const accessToken = sessionStorage.getItem("accessToken");
//   const [activeIndexes, setActiveIndexes] = useState({});
//   const { searchCity, setSearchCity } = useCity();
//   const [currentPage, setCurrentPage] = useState(1);
//   const [totalPages, setTotalPages] = useState(1);
//   const [totalResults, setTotalResults] = useState(0);
//   const itemsPerPage = 10;
//   const [priceDropdownOpen, setPriceDropdownOpen] = useState(false);
//   const [minPrice, setMinPrice] = useState("");
//   const [maxPrice, setMaxPrice] = useState("");
//   const [currentIndex, setCurrentIndex] = useState(0);
//   const [propertyImages, setPropertyImages] = useState([]);
//   // Modal open states
//   const [postedBy, setPostedBy] = useState("");
//   const [isLoginModalOpen, setIsLoginModalOpen] = useState(false);
//   const [isSignUpModalOpen, setIsSignUpModalOpen] = useState(false);
//   const toggleSquareFtDropdown = () => {
//     setSquareFtDropdownOpen((prev) => !prev);
//   };

//   const [constructionStatus, setConstructionStatus] = useState([]);
//   const [constructionOpen, setConstructionOpen] = useState(false);
//   const [amenitiesList, setAmenitiesList] = useState([]);
//   const [selectedAmenities, setSelectedAmenities] = useState([]);
//   const [amenitiesOpen, setAmenitiesOpen] = useState(false);
//   const [bathrooms, setBathrooms] = useState("");
//   const [facing, setFacing] = useState("");
//   const [withPhoto, setWithPhoto] = useState("");
//   const [withVideos, setWithVideos] = useState("");
//   const [areaIn, setAreaIn] = useState("sq.ft");
//   const [sharingType, setSharingType] = useState([]);
//   const [availableFrom, setAvailableFrom] = useState([]);

//   const [sharingTypeOpen, setSharingTypeOpen] = useState(false);
//   const [availableFromOpen, setAvailableFromOpen] = useState(false);
//   const [availableFor, setAvailableFor] = useState([]);
//   const [availableForOpen, setAvailableForOpen] = useState(false);
//   const [capacity, setCapacity] = useState([]);
//   const [capacityOpen, setCapacityOpen] = useState(false);
//   const [investmentOptions, setInvestmentOptions] = useState([]);
//   const [purchaseType, setPurchaseType] = useState("");
//   const [investmentOpen, setInvestmentOpen] = useState(false);

//   const [plotLandTypes, setPlotLandTypes] = useState([]);
//   const [plotLandOpen, setPlotLandOpen] = useState(false);

//   const [officeType, setOfficeType] = useState([]);
//   const [retailType, setRetailType] = useState([]);
//   const [otherCommercialType, setOtherCommercialType] = useState([]);

//   const [officeTypeOpen, setOfficeTypeOpen] = useState(false);
//   const [retailTypeOpen, setRetailTypeOpen] = useState(false);
//   const [otherCommercialOpen, setOtherCommercialOpen] = useState(false);

//   const [selectedProperty, setSelectedProperty] = useState(null);
//   const [isContactModalOpen, setIsContactModalOpen] = useState(false);

//   const [buildingType, setBuildingType] = useState("");
//   const [propertyType2, setPropertyType2] = useState([]);
//   const [mode, setMode] = useState("search");
//   const [propertyTypeOpen, setPropertyTypeOpen] = useState(false);
//   const propertyTypeButtonRef = useRef(null);
//   //Property Portal
//   const [propertyTypeDropdownPos, setPropertyTypeDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   // Budget Portal
//   const budgetButtonRef = useRef(null);

//   const [budgetDropdownPos, setBudgetDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Construction Portal
//   const constructionButtonRef = useRef(null);

//   const [constructionDropdownPos, setConstructionDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Amenities Portal
//   const amenitiesButtonRef = useRef(null);
//   const [amenitiesDropdownPos, setAmenitiesDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Area Portal
//   const areaButtonRef = useRef(null);
//   const [areaDropdownPos, setAreaDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Sharing Type Portal
//   const sharingTypeButtonRef = useRef(null);
//   const [sharingTypeDropdownPos, setSharingTypeDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Available Portal
//   const availableFromButtonRef = useRef(null);
//   const [availableFromDropdownPos, setAvailableFromDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Available for Portal
//   const availableForButtonRef = useRef(null);
//   const [availableForDropdownPos, setAvailableForDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Capacity Portal
//   const capacityButtonRef = useRef(null);
//   const [capacityDropdownPos, setCapacityDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Invesment Portal
//   const investmentButtonRef = useRef(null);
//   const [investmentDropdownPos, setInvestmentDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 260,
//   });
//   //Plot Land Type
//   const plotLandButtonRef = useRef(null);
//   const [plotLandDropdownPos, setPlotLandDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 0,
//   });
//   //Office Type
//   const officeTypeButtonRef = useRef(null);
//   const [officeTypeDropdownPos, setOfficeTypeDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 0,
//   });
//   //Retail Type
//   const retailTypeButtonRef = useRef(null);
//   const [retailTypeDropdownPos, setRetailTypeDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 0,
//   });
//   //Other Commercial Type
//   const otherCommercialButtonRef = useRef(null);
//   const [otherCommercialDropdownPos, setOtherCommercialDropdownPos] = useState({
//     top: 0,
//     left: 0,
//     width: 0,
//   });

//   const [freeViewCount, setFreeViewCount] = useState(0);
//   const [paidViewCount, setPaidViewCount] = useState(0);
//   const [showUpgradePrompt, setShowUpgradePrompt] = useState(false);

//   const officeTypeOptions = [
//     "Ready to move office space",
//     "Bare shell office space",
//     "Co-working office space",
//   ];

//   const retailTypeOptions = [
//     "Mall",
//     "Commercial Project",
//     "Residential Project",
//     "Retail Complex/Building",
//     "Market/High Street",
//   ];

//   const otherCommercialOptions = [
//     "Factory",
//     "Ware House",
//     "Hotel Resorts",
//     "Guest-House/Banquet-Halls",
//     "Cold Storage",
//     "Manufacturing",
//     "Others",
//   ];

//   const commercialPropertyOptions = [
//     "Ready to move office space",
//     "Bare shell office space",
//     "Ware House",
//     "Factory",
//     "Hotel/Resorts",
//     "Others",
//     "Plot/Land",
//     "Cold Storage",
//     "Manufacturing",
//     "Guest-House/Banquet-Halls",
//     "Retail", // important
//   ];

//   const plotLandOptions = [
//     "Commercial Land/Inst. Land",
//     "Industrial Lands/Plots",
//     "Agricultural/Farm Land",
//   ];

//   const investmentOptionsList = [
//     "Pre-leased Spaces",
//     "Restaurants",
//     "SCO Plots",
//     "Business Center",
//     "Food Court",
//     "Multiplex",
//     "Co-working",
//     "Corner Shop",
//     "Main Road Shop"
//   ];

//   const purchaseTypeOptions = ["Resale", "New bookings"];

//   const priceOptions = [
//     500000,
//     1000000,
//     1500000,
//     2000000,
//     2500000,
//     3000000,
//     3500000,
//     4000000,
//     4500000,
//     5000000,
//     5500000,
//     6000000,
//     6500000,
//     7000000,
//     7500000,
//     8000000,
//     8500000,
//     9000000,
//     9500000,
//     10000000,
//     12500000,
//     15000000,
//     17500000,
//     20000000,
//     25000000,
//     30000000,
//     40000000,
//     50000000,
//     75000000,
//     100000000,
//     150000000,
//     200000000,
//     250000000,
//     300000000,
//     400000000,
//     500000000,
//     600000000,
//     700000000,
//     750000000,
//     900000000,
//     1000000000,
//     1500000000,
//     2000000000,
//     2500000000,
//     3000000000,
//     4000000000,
//     5000000000,
//     6000000000,
//     7000000000,
//     7500000000,
//     9000000000,
//     10000000000,
//   ];

//   const rentPriceOptions = [
//     5000,
//     6000,
//     7000,
//     8000,
//     9000,
//     10000,
//     15000,
//     20000,
//     25000,
//     30000,
//     40000,
//     50000,
//     60000,
//     70000,
//     80000,
//     90000,
//     100000,
//     200000,
//     300000,
//     400000,
//     500000,
//     600000,
//     700000,
//     800000,
//     900000,
//     1000000,
//   ];

//   const pgPriceOptions = [
//     5000,
//     6000,
//     7000,
//     8000,
//     9000,
//     10000,
//     15000,
//     20000,
//     25000,
//     30000,
//     40000,
//     50000,
//     60000,
//     70000,
//     80000,
//     90000,
//     100000,
//     200000,
//     300000,
//     400000,
//     500000,
//     600000,
//     700000,
//     800000,
//     900000,
//     1000000,
//   ];

//   const budgetOptions =
//     propertyType === "Rent"
//       ? rentPriceOptions
//       : propertyType === "PG/Co-living"
//         ? pgPriceOptions
//         : priceOptions;


//   const areaUnits = [
//     "sq.ft",
//     "sq.yards",
//     "sq.m",
//     "acre",
//     "marla",
//     "cents",
//     "bigha",
//     "kottah",
//     "kanal",
//     "grounds",
//     "ares",
//     "biswa",
//     "guntha",
//     "aankadam",
//     "hectares",
//     "rood",
//     "chataks",
//     "perch",
//   ];

//   const getTimeAgo = (dateString) => {
//     if (!dateString) return "";

//     const now = new Date();
//     const created = new Date(dateString);

//     const diffMs = now - created;

//     const minutes = Math.floor(diffMs / (1000 * 60));
//     const hours = Math.floor(diffMs / (1000 * 60 * 60));
//     const days = Math.floor(diffMs / (1000 * 60 * 60 * 24));

//     if (minutes < 60) {
//       return `${minutes} min ago`;
//     }

//     if (hours < 24) {
//       return `${hours} hr${hours > 1 ? "s" : ""} ago`;
//     }

//     if (days < 30) {
//       return `${days} day${days > 1 ? "s" : ""} ago`;
//     }

//     const months = Math.floor(days / 30);

//     if (months < 12) {
//       return `${months} month${months > 1 ? "s" : ""} ago`;
//     }

//     const years = Math.floor(months / 12);

//     return `${years} year${years > 1 ? "s" : ""} ago`;
//   };
//   const getCategoryBadge = (property) => {
//     const category = (property.property_category_type || "")
//       .trim()
//       .toLowerCase();

//     const building = (property.building_type || "")
//       .trim()
//       .toLowerCase();

//     let badgeText = "";
//     const badgeColor = "bg-[#D61F45]";

//     // Commercial Buy
//     if (
//       building.includes("commercial") &&
//       (category.includes("buy") || category.includes("sale"))
//     ) {
//       badgeText = "COMMERCIAL BUY";
//     }

//     // Commercial Lease
//     else if (
//       building.includes("commercial") &&
//       (category.includes("rent") || category.includes("lease"))
//     ) {
//       badgeText = "COMMERCIAL LEASE";
//     }

//     // Residential Buy
//     else if (
//       building.includes("residential") &&
//       (category.includes("buy") || category.includes("sale"))
//     ) {
//       badgeText = "FOR BUY";
//     }

//     // Residential Rent
//     else if (
//       building.includes("residential") &&
//       (category.includes("rent") || category.includes("lease"))
//     ) {
//       badgeText = "FOR RENT";
//     }

//     // PG / Co-Living
//     else if (
//       category.includes("pg") ||
//       category.includes("co-living") ||
//       category.includes("co living") ||
//       category.includes("coliving")
//     ) {
//       badgeText = "PG / CO-LIVING";
//     }

//     return {
//       badgeText,
//       badgeColor,
//     };
//   };
//   const DEFAULT_CENTER = [18.5204, 73.8567];
//   const getMapCenter = () => {
//     const firstValid = properties.find((property) => {
//       const lat = Number(property.latitude);
//       const lng = Number(property.longitude);

//       return Number.isFinite(lat) && Number.isFinite(lng);
//     });

//     if (firstValid) {
//       return [Number(firstValid.latitude), Number(firstValid.longitude)];
//     }

//     return DEFAULT_CENTER;
//   };

//   const formatPriceMinMax = (value) => {
//     const num = Number(value);
//     if (num >= 10000000)
//       return (num / 10000000).toFixed(1).replace(/\.0$/, "") + " Cr";
//     if (num >= 100000)
//       return (num / 100000).toFixed(1).replace(/\.0$/, "") + " L";
//     if (num >= 1000) return (num / 1000).toFixed(1).replace(/\.0$/, "") + " K";
//     return num;
//   };

//   //  Add to favorites
//   const addToFavorites = async (PropertyId) => {
//     if (!accessToken) {
//       toast.error("You must be logged in to perform this action");
//       return;
//     }

//     try {
//       const response = await axios.post(
//         `${process.env.REACT_APP_API_URL}/cust_api/add_to_favorite`,
//         {
//           user_id: accessToken,
//           property_id: PropertyId,
//         },
//       );
//       loadProperties();
//     } catch (error) {
//       loadProperties();
//       console.error("Error adding property to favorites:", error);
//     }
//   };

//   //  Remove to favorites
//   const removeFromFavorites = async (favoriteId) => {
//     const formData = new FormData();
//     formData.append("favorite_id", favoriteId);

//     try {
//       const response = await axios.delete(
//         `${process.env.REACT_APP_API_URL}/cust_api/remove_from_favorite`,
//         { data: formData },
//       );

//       if (response.data.status === 1) {
//         loadProperties();
//       } else {
//         loadProperties();
//         console.error("Failed to remove:", response.data.message);
//       }
//     } catch (error) {
//       console.error("Error unfavoriting:", error);
//     }
//   };

//   const togglePriceDropdown = () => {
//     setPriceDropdownOpen((prev) => !prev);
//   };

//   const handlePrev = () => {
//     setCurrentIndex((prev) =>
//       prev === 0 ? propertyImages.length - 1 : prev - 1,
//     );
//   };

//   const handleNext = () => {
//     setCurrentIndex((prev) =>
//       prev === propertyImages.length - 1 ? 0 : prev + 1,
//     );
//   };

//   const fetchAmenities = async () => {
//     try {
//       const formData = new FormData();

//       const response = await axios.post(
//         "https://api.nowaybroker.com/cust_api/get_amenities",
//         formData,
//       );

//       if (response.data.status === 1) {
//         setAmenitiesList(response.data.data);
//       }
//     } catch (error) {
//       console.log("Amenities fetch failed", error);
//     }
//   };

//   const toggleAmenity = (id) => {
//     const value = String(id);

//     setSelectedAmenities((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   const togglePropertyType = (type) => {
//     if (propertyType === "Commercial Lease" && buildingType === "Commercial") {
//       // Single select behavior
//       setPropertyType2([type]);
//     } else {
//       // Existing multi-select behavior
//       setPropertyType2((prev) =>
//         prev.includes(type)
//           ? prev.filter((item) => item !== type)
//           : [...prev, type],
//       );
//     }
//   };

//   const incrementBathrooms = () => {
//     setBathrooms((prev) => {
//       const current = parseInt(prev) || 0;
//       return current < 20 ? String(current + 1) : prev;
//     });
//   };

//   const decrementBathrooms = () => {
//     setBathrooms((prev) => {
//       const current = parseInt(prev) || 0;
//       return current > 0 ? String(current - 1) : "";
//     });
//   };

//   const handleBathroomInput = (e) => {
//     const value = e.target.value;

//     if (value === "") {
//       setBathrooms("");
//       return;
//     }

//     const numericValue = parseInt(value);

//     if (!isNaN(numericValue) && numericValue >= 0 && numericValue <= 20) {
//       setBathrooms(String(numericValue));
//     }
//   };

//   useEffect(() => {
//     if (label) {
//       setPostedBy(label);
//     }
//   }, [label]);

//   useEffect(() => {
//     fetchAmenities();
//   }, []);

//   useEffect(() => {
//     if (!label) return;

//     if (label === "Buy" || label === "Rent") {
//       setPropertyType(label);
//       setBuildingType("Residential");
//     } else if (label === "Commercial Buy" || label === "Commercial Lease") {
//       setPropertyType(label);
//       setBuildingType("Commercial");
//     } else {
//       setPropertyType(label);
//     }
//   }, [label]);
//   useEffect(() => {
//     setError(null);
//     const style = document.createElement("style");
//     style.innerHTML = `
//       .leaflet-popup-content-wrapper {
//         margin-bottom: 50px !important;
//         padding: 0 !important;
//       }

//       .leaflet-popup-content {
//         margin: 0 !important;
//         padding: 0 !important;
//       }

//       .leaflet-container a.leaflet-popup-close-button {
//         z-index: 1000;
//         top: 5px !important;
//         left: 10px;
//         border: none;
//         background-color: rgba(0, 0, 0, 0.6);
//         color: white;
//         cursor: pointer;
//         border-radius: 50%;
//       }

//       .leaflet-container a.leaflet-popup-close-button:hover {
//         background-color: rgba(0, 0, 0, 0.9);
//         color: white;
//       }

//       .leaflet-container .leaflet-popup-heart-button {
//         z-index: 1000;
//         position: absolute;
//         top: 5px;
//         right: 10px;
//         width: 26px;
//         height: 24px;
//         border: none;
//         background-color: rgba(0, 0, 0, 0.6);
//         color: white;
//         cursor: pointer;
//         border-radius: 20%;
//         display: flex;
//         align-items: center;
//         justify-content: center;
//         padding: 1px;
//       }

//       .leaflet-container .leaflet-popup-heart-button:hover {
//         background-color: rgba(0, 0, 0, 0.9);
//         color: white;
//       }

//       .custom-marker.active .marker-wrapper .price-tooltip{
//          background-color: green;
//       }

//       .marker-wrapper {
//         position: relative;
//         display: flex;
//         justify-content: center;
//         align-items: center;
//       }

//       .price-tooltip {
//   background: white;
//   color: black;
//   padding: 8px 12px;
//   border-radius: 18px;
//   font-weight: bold;
//   font-size: 1.1rem;
//   box-shadow: 0 2px 6px rgba(0, 0, 0, 0.15);
//   position: relative;
//   text-align: center;
//   white-space: nowrap;
//   z-index: 10;
// }


//       .price-tooltip:hover {
//         background-color: gray;
//         color: white;
//       }

//       .price-tooltip .pointer {
//         position: absolute;
//         bottom: -8px;
//         left: 50%;
//         transform: translateX(-50%);
//         width: 0;
//         height: 0;
//         border-left: 8px solid transparent;
//         border-right: 8px solid transparent;
//         border-top: 8px solid white;
//         background-color: lightgray;
//       }


//       .custom-marker {
//         display: flex;
//         align-items: center;
//         justify-content: center;
//       }
//       input[type="number"]::-webkit-outer-spin-button,
//       input[type="number"]::-webkit-inner-spin-button {
//         -webkit-appearance: none;
//         margin: 0;
//       }

//       input[type="number"] {
//         -moz-appearance: textfield;
//       }

//       .custom-button {
//         font-family: "Arial", sans-serif;
//         font-size: 1.5rem;
//         background-color: #fff;
//         padding: 0.5rem;
//         text-align: center;
//         cursor: pointer;
//       }

//       .custom-button:hover {
//         background-color: #f0f0f0;
//         color: #333;
//       }
//     `;
//     document.head.appendChild(style);
//   }, []);

//   const loadProperties = async () => {
//     try {
//       setLoading(true);

//       const formData = new FormData();

//       formData.append("page", currentPage);
//       formData.append("page_size", itemsPerPage);


//       // Use selected Property Category when filters are applied.
//       // Otherwise use the dashboard label.
//       const selectedCategory = filtersApplied ? propertyType : label;

//       if (selectedCategory === "Commercial Buy") {
//         formData.append("property_category_type", "Buy");
//         formData.append("building_type", "Commercial");
//       } else if (selectedCategory === "Commercial Lease") {
//         formData.append("property_category_type", "Rent");
//         formData.append("building_type", "Commercial");
//       } else if (selectedCategory === "Buy") {
//         formData.append("property_category_type", "Buy");
//         formData.append("building_type", "Residential");
//       } else if (selectedCategory === "Rent") {
//         formData.append("property_category_type", "Rent");
//         formData.append("building_type", "Residential");
//       } else if (selectedCategory === "PG/Co-living") {
//         formData.append("property_category_type", "PG/Co-living");
//       } else if (!filtersApplied && (postedBy || label)) {
//         formData.append("user_type", postedBy || label);
//       }

//       const cityFromSession = sessionStorage.getItem("cityName");

//       const cityToUse =
//         searchCity && searchCity.trim() !== ""
//           ? searchCity.trim()
//           : cityFromState || cityFromSession || "";

//       if (cityToUse) {
//         formData.append("city_name", cityToUse);
//       }
//       if (appliedSortBy) {
//         formData.append("sort_by", appliedSortBy); // newest | oldest | price_low | price_high
//       }
//       if (appliedVerifiedOnly) {
//         formData.append("verified", true);
//       }

//       if (filtersApplied) {
//         if (search) {
//           formData.append("search_keyword", search);
//         }

//         if (buildingType) {
//           formData.append("building_type", buildingType);
//         }

//         if (
//           propertyType === "Commercial Lease" &&
//           buildingType === "Commercial"
//         ) {
//           const mapped = mapCommercialLeaseTypes({
//             propertyType2,
//             officeType,
//             retailType,
//             otherCommercialType,
//             plotLandTypes,
//           });

//           if (mapped.property_type.length > 0) {
//             formData.append("property_type", mapped.property_type.join(","));
//           }

//           if (mapped.office_type.length > 0) {
//             formData.append("office_type", mapped.office_type.join(","));
//           }

//           if (mapped.sub_sub_property_type.length > 0) {
//             formData.append(
//               "sub_sub_property_type",
//               mapped.sub_sub_property_type.join(","),
//             );
//           }
//         }
//         else if (propertyType === "Commercial Buy") {
//           const mapped = mapCommercialTypes(propertyType2);

//           if (mapped.property_type.length > 0) {
//             formData.append("property_type", mapped.property_type.join(","));
//           }

//           if (mapped.office_type.length > 0) {
//             formData.append("office_type", mapped.office_type.join(","));
//           }

//           if (mapped.sub_sub_property_type.length > 0) {
//             formData.append(
//               "sub_sub_property_type",
//               mapped.sub_sub_property_type.join(","),
//             );
//           }
//         }
//         else {
//           if (propertyType2.length > 0) {
//             formData.append("property_type", propertyType2.join(","));
//           }
//         }

//         if (bhkType) {
//           formData.append("bhk_type", bhkType);
//         }

//         if (furnishedStatus) {
//           formData.append("furnished_type", furnishedStatus);
//         }

//         if (minPrice) {
//           formData.append("min_price", minPrice);
//         }

//         if (maxPrice) {
//           formData.append("max_price", maxPrice);
//         }

//         if (minSquareFt) {
//           formData.append("min_area", minSquareFt);
//         }

//         if (maxSquareFt) {
//           formData.append("max_area", maxSquareFt);
//         }

//         if ((minSquareFt || maxSquareFt) && areaIn) {
//           formData.append("area_in", areaIn);
//         }

//         if (constructionStatus.length > 0) {
//           formData.append("construction_status", constructionStatus.join(","));
//         }

//         if (selectedAmenities.length > 0) {
//           formData.append("amenities", selectedAmenities.join(","));
//         }

//         if (bathrooms) {
//           formData.append("number_of_minimum_bathrooms", bathrooms);
//         }

//         if (facing) {
//           formData.append("facing", facing);
//         }

//         if (withPhoto) {
//           formData.append("with_photo", withPhoto);
//         }

//         if (withVideos) {
//           formData.append("with_videos", withVideos);
//         }

//         if (availableFor.length > 0) {
//           formData.append("available_for", availableFor.join(","));
//         }

//         if (sharingType.length > 0) {
//           formData.append("sharing_type", sharingType.join(","));
//         }

//         if (availableFrom.length > 0) {
//           formData.append("available_from", availableFrom.join(","));
//         }

//         if (capacity.length > 0) {
//           formData.append("available_beds", mapCapacityToBeds(capacity));
//         }

//         if (investmentOptions.length > 0) {
//           formData.append("investment_options", investmentOptions.join(","));
//         }

//         if (purchaseType) {
//           formData.append("purchase_type", purchaseType);
//         }
//       }

//       const response = await axios.post(
//         `${process.env.REACT_APP_API_URL}/cust_api/filter_property`,
//         formData,
//         {
//           headers: {
//             "Content-Type": "multipart/form-data",
//           },
//         },
//       );

//       if (response.status === 200 && response.data.status === 1) {
//         setProperties(response.data.data || []);
//         setTotalPages(response.data.total_pages || 1);
//         setTotalResults(response.data.total_count || 0);
//         setError(null);
//       }
//       else {
//         setProperties([]);
//         setTotalPages(1);
//         setTotalResults(0);
//         setError("No properties available");
//       }
//     } catch (error) {
//       console.error("Load Properties Error:", error);

//       setProperties([]);
//       setTotalPages(1);
//       setTotalResults(0);
//       setError("Failed to load properties.");
//     } finally {
//       setLoading(false);
//     }
//   };
//   useEffect(() => {
//     loadProperties();
//   }, [label, currentPage, searchCity, filtersApplied, appliedSortBy, appliedVerifiedOnly]);

//   const formatPrice = (price) => {
//     if (price === null || price === undefined || price === "") return "";

//     price = Number(price);

//     const formatNumber = (num) => {
//       return num % 1 === 0
//         ? num.toFixed(0)
//         : num.toFixed(2).replace(/\.?0+$/, "");
//     };

//     if (price >= 10000000) {
//       return `₹ ${formatNumber(price / 10000000)} Cr`;
//     } else if (price >= 100000) {
//       return `₹ ${formatNumber(price / 100000)} L`;
//     } else if (price >= 1000) {
//       return `₹ ${formatNumber(price / 1000)} K`;
//     } else {
//       return `₹ ${price}`;
//     }
//   };

//   const createCustomIcon = (property, isActive = false) => {
//     let displayValue = "";
//     if (property.property_category_type === "Buy" && property.property_price) {
//       displayValue = formatPrice(property.property_price);
//     } else if (property.property_category_type === "Rent" && property.rent) {
//       displayValue = formatPrice(property.rent);
//     }

//     return L.divIcon({
//       className: `custom-marker ${isActive ? "active" : ""}`,
//       html: `
//         <div class="marker-wrapper">
//           <div class="price-tooltip">
//             ${displayValue}
//             <div class="pointer"></div>
//           </div>
//         </div>
//       `,
//       iconSize: [50, 60],
//       iconAnchor: [25, 60],
//     });
//   };

//   const handleButtonClick = async () => {
//     if (filtersApplied) {
//       setPropertyType("");
//       setBuildingType("");
//       setBhkType("");
//       setFurnishedStatus("");
//       setMinPrice("");
//       setMaxPrice("");
//       setMinSquareFt("");
//       setMaxSquareFt("");
//       setPostedBy("");
//       setConstructionStatus([]);
//       setSelectedAmenities([]);
//       setBathrooms("");
//       setFacing("");
//       setWithPhoto("");
//       setWithVideos("");
//       setPropertyType2([]);
//       setAvailableFor([]);
//       setSharingType([]);
//       setAvailableFrom([]);
//       setCapacity([]);
//       setInvestmentOptions([]);
//       setPurchaseType("");

//       setPlotLandTypes([]);

//       // Reset Sort By & Verified (both selected and applied state)
//       setSortBy("");
//       setVerifiedOnly(false);
//       setAppliedSortBy("");
//       setAppliedVerifiedOnly(false);

//       setPriceDropdownOpen(false);
//       setSquareFtDropdownOpen(false);
//       setAmenitiesOpen(false);

//       setFiltersApplied(false);
//       setMode("search");
//       setCurrentPage(1);

//       loadProperties();
//     } else {
//       // Lock in the currently selected Sort By & Verified values
//       setAppliedSortBy(sortBy);
//       setAppliedVerifiedOnly(verifiedOnly);

//       setFiltersApplied(true);
//       setMode("filter");
//       setCurrentPage(1);

//       loadProperties();
//       setAreaIn("sq.ft");
//     }
//   };

//   const toggleFavorite = async (propertyId) => {
//     const userId = sessionStorage.getItem("accessToken");
//     if (!userId) {
//       alert("Please log in to save properties to your favorites.");
//       return;
//     }

//     const data = { user_id: userId, property_id: propertyId };

//     try {
//       if (!isFavorited) {
//         await axios.post(
//           `${process.env.REACT_APP_API_URL}/cust_api/add_to_favorite`,
//           data,
//         );
//         setIsFavorited(true);
//         alert("Property has been saved to your favorites!");
//       } else {
//         await axios.post(
//           `${process.env.REACT_APP_API_URL}/cust_api/remove_from_favorite`,
//           data,
//         );
//         setIsFavorited(false);
//         alert("Property has been removed from your favorites!");
//       }
//     } catch (error) {
//       alert("Failed to update the property. Please try again.");
//     }
//   };

//   useEffect(() => {
//     window.scrollTo({ top: 0, behavior: "smooth" });
//   }, [currentPage]);

//   const openShareModal1 = (url, propertyId) => {
//     setCurrentShareUrl(url);
//     setActiveShareId(propertyId);
//     setIsShareModalOpen(true);
//   };

//   const handleCloseShareModal = () => {
//     setIsShareModalOpen(false);
//     setActiveShareId(null);
//   };

//   const handleSaveSearch = async () => {
//     if (!accessToken) {
//       toast.error("Please login first to save search.");
//       setIsLoginModalOpen(true);
//       return;
//     }

//     try {
//       const propertyIds = [];
//       const propertyNames = [];
//       const propertyCategories = [];
//       const buildingTypes = [];

//       properties.forEach((prop) => {
//         propertyIds.push(prop._id || "");
//         propertyNames.push(prop.property_name || "");
//         propertyCategories.push(prop.property_category_type || "");
//         buildingTypes.push(prop.building_type || "");
//       });

//       const formData = new FormData();

//       formData.append("user_id", accessToken);
//       formData.append("property_id", propertyIds.join("|"));
//       formData.append("property_name", propertyNames.join("|"));
//       formData.append("property_category_type", propertyCategories.join("|"));
//       formData.append("building_type", buildingTypes.join("|"));

//       const cityFromSession = sessionStorage.getItem("cityName");

//       formData.append("city_name", searchCity || cityFromSession || "");
//       formData.append("search_keyword", search || "");

//       if (
//         propertyType === "Commercial Lease" &&
//         buildingType === "Commercial"
//       ) {
//         const mapped = mapCommercialLeaseTypes({
//           propertyType2,
//           officeType,
//           retailType,
//           otherCommercialType,
//           plotLandTypes,
//         });

//         if (mapped.property_type.length)
//           formData.append("property_type", mapped.property_type.join(","));

//         if (mapped.office_type.length)
//           formData.append("office_type", mapped.office_type.join(","));

//         if (mapped.sub_sub_property_type.length)
//           formData.append(
//             "sub_sub_property_type",
//             mapped.sub_sub_property_type.join(","),
//           );
//       } else if (propertyType === "Commercial Buy") {
//         const mapped = mapCommercialTypes(propertyType2);

//         if (mapped.property_type.length)
//           formData.append("property_type", mapped.property_type.join(","));

//         if (mapped.office_type.length)
//           formData.append("office_type", mapped.office_type.join(","));

//         if (mapped.sub_sub_property_type.length)
//           formData.append(
//             "sub_sub_property_type",
//             mapped.sub_sub_property_type.join(","),
//           );
//       } else {
//         if (propertyType2.length > 0) {
//           formData.append("property_type", propertyType2.join(","));
//         }
//       }

//       if (bhkType) formData.append("bhk_type", bhkType);
//       if (furnishedStatus) formData.append("furnished_type", furnishedStatus);
//       if (minPrice) formData.append("min_price", minPrice);
//       if (maxPrice) formData.append("max_price", maxPrice);
//       if (minSquareFt) formData.append("min_area", minSquareFt);
//       if (maxSquareFt) formData.append("max_area", maxSquareFt);
//       if (areaIn) formData.append("area_in", areaIn);
//       if (postedBy) formData.append("user_type", postedBy);

//       if (constructionStatus.length > 0) {
//         formData.append("construction_status", constructionStatus.join(","));
//       }

//       if (selectedAmenities.length > 0) {
//         formData.append("amenities", selectedAmenities.join(","));
//       }

//       if (bathrooms) formData.append("no_of_bathrooms", bathrooms);
//       if (facing) formData.append("facing", facing);
//       if (withPhoto) formData.append("with_photo", withPhoto);
//       if (withVideos) formData.append("with_videos", withVideos);

//       if (availableFor.length > 0) {
//         formData.append("available_for", availableFor.join(","));
//       }

//       if (sharingType.length > 0) {
//         formData.append("sharing_type", sharingType.join(","));
//       }

//       if (availableFrom.length > 0) {
//         formData.append("available_from", availableFrom.join(","));
//       }

//       if (capacity.length > 0) {
//         formData.append("available_beds", mapCapacityToBeds(capacity));
//       }

//       if (investmentOptions.length > 0) {
//         formData.append("investment_options", investmentOptions.join(","));
//       }

//       if (purchaseType) {
//         formData.append("purchase_type", purchaseType);
//       }

//       const response = await fetch(
//         `${process.env.REACT_APP_API_URL}/cust_api/add_save_search_property`,
//         {
//           method: "POST",
//           body: formData,
//         },
//       );

//       const result = await response.json();

//       if (response.ok && result.status === 1) {
//         toast.success("Search saved successfully!");
//       } else {
//         toast.error(result.message || "Failed to save search.");
//       }
//     } catch (error) {
//       console.error("Save Search Error:", error);
//       toast.error("Something went wrong.");
//     }
//   };

//   const shouldShowFacingFilter = () => {
//     return propertyType2.includes("Plot/Land");
//   };

//   const getFilteredPropertyTypes = () => {
//     if (propertyType === "Commercial Lease" && buildingType === "Commercial") {
//       return [
//         "Office Space",
//         "Retail Shops/Showrooms",
//         "Other Commercial spaces",
//         "Plot/Land",
//       ];
//     }
//     if (propertyType === "Commercial Buy" || buildingType === "Commercial") {
//       return commercialPropertyOptions;
//     }

//     if (propertyType === "Buy") {
//       return [
//         "Flat/Apartment",
//         "Home/Villa",
//         "Service Apartment",
//         "Farmhouse",
//         "Plot/Land",
//         "Builder Floor",
//         "1RK/Studio Apartment",
//       ];
//     }

//     if (propertyType === "Rent") {
//       return [
//         "Flat/Apartment",
//         "Builder Floor",
//         "1RK/Studio Apartment",
//         "Independent House/Villa",
//         "Service Apartment",
//         "Farmhouse",
//       ];
//     }

//     if (propertyType === "PG/Co-living") {
//       return [
//         "Flat/Apartment",
//         "Builder Floor",
//         "1RK/Studio Apartment",
//         "Independent House/Villa",
//         "Service Apartment",
//       ];
//     }

//     return [
//       "Apartment",
//       "Flat/Apartment",
//       "Builder Floor",
//       "Independent House/Villa",
//       "Independent/Builder Floor",
//       "1RK/Studio Apartment",
//       "Service Apartment",
//       "Farmhouse",
//       "Office",
//       "Retail",
//       "Plot/Land",
//       "Storage",
//       "Industry",
//       "Hospitality",
//       "Other",
//       "Home/Villa",
//     ];
//   };

//   const toggleAvailableFor = (value) => {
//     setAvailableFor((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   const getAvailableForOptions = () => {
//     if (propertyType === "Rent") {
//       return ["Family", "Single Women", "Single Men", "Company Guest House"];
//     }

//     if (propertyType === "PG/Co-living") {
//       return ["Boys", "Girls", "Working"];
//     }

//     return [];
//   };

//   const toggleSharingType = (value) => {
//     setSharingType((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   const toggleAvailableFrom = (value) => {
//     setAvailableFrom((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   const toggleCapacity = (value) => {
//     setCapacity((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   const mapCapacityToBeds = (capacityArr) => {
//     const mapping = {
//       "1-2 guest": "1-2",
//       "2-4 guest": "2-4",
//       "4-10 guest": "4-10",
//       "10+ guest": "10+",
//     };

//     return capacityArr.map((item) => mapping[item]).join(",");
//   };

//   const toggleInvestmentOption = (value) => {
//     setInvestmentOptions((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   const togglePlotLandType = (value) => {
//     setPlotLandTypes((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   const toggleConstructionStatus = (value) => {
//     setConstructionStatus((prev) =>
//       prev.includes(value)
//         ? prev.filter((item) => item !== value)
//         : [...prev, value],
//     );
//   };

//   useEffect(() => {
//     if (!propertyType2.includes("Plot/Land")) {
//       setPlotLandTypes([]);
//     }
//   }, [propertyType2]);

//   const mapCommercialTypes = (selectedTypes) => {
//     const property_type = [];
//     const office_type = [];
//     const sub_sub_property_type = [];

//     selectedTypes.forEach((item) => {
//       const val = item.trim();

//       if (val === "Plot/Land") {
//         property_type.push("Plot/Land");

//         if (plotLandTypes.length > 0) {
//           office_type.push(...plotLandTypes);
//         }
//       } else if (val === "Retail") {
//         property_type.push("Retail");
//       } else if (val === "Others") {
//         sub_sub_property_type.push("Others");
//       } else {
//         office_type.push(val);
//       }
//     });

//     return { property_type, office_type, sub_sub_property_type };
//   };

//   const mapCommercialLeaseTypes = ({
//     propertyType2,
//     officeType,
//     retailType,
//     otherCommercialType,
//     plotLandTypes,
//   }) => {
//     let property_type = [];
//     let office_type = [];
//     let sub_sub_property_type = [];

//     propertyType2.forEach((type) => {
//       if (type === "Office Space") {
//         property_type.push("Office");
//         office_type.push(...officeType);
//       }
//       else if (type === "Retail Shops/Showrooms") {
//         property_type.push("Retail");
//         sub_sub_property_type.push(...retailType);
//       }
//       else if (type === "Other Commercial spaces") {
//         otherCommercialType.forEach((item) => {
//           if (item === "Others") {
//             sub_sub_property_type.push("Others");
//           } else {
//             office_type.push(item);
//           }
//         });
//       }
//       else if (type === "Plot/Land") {
//         property_type.push("Plot/Land");

//         if (plotLandTypes.length > 0) {
//           office_type.push(...plotLandTypes);
//         }
//       }
//     });

//     return {
//       property_type,
//       office_type,
//       sub_sub_property_type,
//       plotLandTypes,
//     };
//   };

//   const getPaginationRange = () => {
//     const range = [];
//     const groupSize = 3;
//     const groupStart =
//       Math.floor((currentPage - 1) / groupSize) * groupSize + 1;
//     const groupEnd = Math.min(groupStart + groupSize - 1, totalPages);

//     for (let i = groupStart; i <= groupEnd; i++) {
//       range.push(i);
//     }

//     if (groupEnd < totalPages) {
//       range.push("...");
//       range.push(totalPages);
//     }

//     return range;
//   };
//   const getDisplayProperties = () => {
//     let list = [...properties];

//     if (appliedVerifiedOnly) {
//       list = list.filter(
//         (property) =>
//           property.admin_approval === "Approved" || property.isVerified === true,
//       );
//     }

//     if (appliedSortBy) {
//       list.sort((a, b) => {
//         if (appliedSortBy === "newest") {
//           return new Date(b.created_at) - new Date(a.created_at);
//         }
//         if (appliedSortBy === "oldest") {
//           return new Date(a.created_at) - new Date(b.created_at);
//         }
//         const priceA = Number(a.property_price ?? a.rent ?? 0);
//         const priceB = Number(b.property_price ?? b.rent ?? 0);
//         return appliedSortBy === "price_low" ? priceA - priceB : priceB - priceA;
//       });
//     }

//     return list;
//   };
//   const checkPostLimits = async () => {
//     try {
//       const profileForm = new FormData();
//       profileForm.append("user_id", accessToken);

//       const profileResponse = await axios.post(
//         `${process.env.REACT_APP_API_URL}/cust_api/get_profile`,
//         profileForm,
//         {
//           headers: {
//             "Content-Type": "multipart/form-data",
//           },
//         },
//       );

//       const countData = profileResponse?.data?.count_data;

//       if (countData) {
//         setFreeViewCount(countData.free_view_count || 0);
//         setPaidViewCount(countData.paid_view_count || 0);
//       }
//     } catch (error) {
//       console.error("Error checking post limits:", error);
//     }
//   };

//   useEffect(() => {
//     if (accessToken) {
//       checkPostLimits();
//     }
//   }, [accessToken]);

//   const handleAddCount = async (updatedCount) => {
//     try {
//       const addCountFormData = new FormData();

//       if (freeViewCount > 0) {
//         addCountFormData.append("free_view_count", -1);
//       } else {
//         addCountFormData.append("paid_view_count", -1);
//       }

//       addCountFormData.append("user_id", accessToken);

//       const response = await fetch(
//         `${process.env.REACT_APP_API_URL}/cust_api/add_count`,
//         {
//           method: "POST",
//           body: addCountFormData,
//         },
//       );

//       const data = await response.json();

//       if (response.ok) {
//         checkPostLimits();
//       } else {
//         console.error("Failed to update count:", data.message);
//       }
//     } catch (error) {
//       console.error("API error:", error);
//     }
//   };

//   const handleContactClick = async (property) => {
//     if (!accessToken) {
//       setIsLoginModalOpen(true);
//       return;
//     }

//     setSelectedProperty(property);

//     if (freeViewCount > 0) {
//       await handleAddCount(freeViewCount);

//       setShowUpgradePrompt(false);
//       setIsContactModalOpen(true);
//       return;
//     }

//     if (paidViewCount > 0) {
//       await handleAddCount(paidViewCount);

//       setShowUpgradePrompt(false);
//       setIsContactModalOpen(true);
//       return;
//     }

//     setShowUpgradePrompt(true);
//     setIsContactModalOpen(true);
//   };

//   const closeAllDropdowns = () => {
//     setPropertyTypeOpen(false);
//     setAmenitiesOpen(false);
//     setConstructionOpen(false);
//     setAvailableForOpen(false);
//     setAvailableFromOpen(false);
//     setCapacityOpen(false);
//     setInvestmentOpen(false);
//     setSharingTypeOpen(false);
//     setPriceDropdownOpen(false);
//     setSquareFtDropdownOpen(false);
//     setPlotLandOpen(false);
//     setOfficeTypeOpen(false);
//     setRetailTypeOpen(false);
//     setOtherCommercialOpen(false);
//   };

//   useEffect(() => {
//     const handleScroll = () => {
//       closeAllDropdowns();
//     };

//     window.addEventListener("scroll", handleScroll);

//     return () => {
//       window.removeEventListener("scroll", handleScroll);
//     };
//   }, []);

//   const FILTER_WIDTH = "w-[218px]";
//   const DROPDOWN_WIDTH = 320;

//   // ==========================================================
//   // NEW (UI ONLY): shared pill styling for the filter bar.
//   // Presentation constants only — every select/button below
//   // keeps its own value, onChange, onClick, ref and disabled
//   // props exactly as they were.
//   // ==========================================================
//   const FILTER_PILL_SELECT =
//     "w-full h-14 pl-11 pr-9 bg-white border border-[#F1D9DF] rounded-full appearance-none focus:outline-none focus:border-[#D61F45] hover:border-[#D61F45]/60 hover:bg-[#FFF7F9] text-[14px] font-medium text-[#172033] transition-colors cursor-pointer";

//   const FILTER_PILL_BUTTON =
//     "relative flex items-center w-full h-14 pl-11 pr-9 bg-white border border-[#F1D9DF] rounded-full text-left text-[14px] font-medium text-[#172033] focus:outline-none hover:border-[#D61F45]/60 hover:bg-[#FFF7F9] transition-colors";

//   // Small red glyph pinned inside the left edge of a filter pill.
//   const FilterIcon = ({ icon: Icon }) => (
//     <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 z-[60] text-[#D61F45]">
//       <Icon size={17} strokeWidth={2.2} />
//     </span>
//   );
//   return (
//     <>
//       {/* UI ONLY: the flat rose panel becomes the brand gradient panel. */}
//       <div className="flex flex-col p-1 space-y-4 sm:p-6 bg-gradient-to-b from-[#FDF5F7] to-[#FBEEF1] rounded-xl">
//         <div className="relative">
//           {/* NEW (UI only): white pill bar with a soft pink glow, per the design.
//               It only wraps the existing scroll row — the row, its onScroll handler
//               and every filter inside it are unchanged. */}
//           <div className="bg-white rounded-[30px] px-3 py-3 shadow-[0_6px_30px_rgba(214,31,69,0.10)] ring-1 ring-[#FBE3E9]">
//             <div
//               className="flex gap-2 overflow-x-auto pb-2 whitespace-nowrap adb-filter-scroll"
//               onScroll={closeAllDropdowns}
//             >
//               {/* Sort By Dropdown */}
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <FilterIcon icon={ArrowUpDown} />
//                 <select
//                   value={sortBy}
//                   onChange={(e) => setSortBy(e.target.value)}
//                   className={FILTER_PILL_SELECT}
//                 >
//                   <option value="">Sort By</option>
//                   <option value="newest">Newest</option>
//                   <option value="price_low">Price Low to High</option>
//                   <option value="price_high">Price High to Low</option>
//                   <option value="oldest">Oldest</option>
//                 </select>
//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//               </div>

//               {/* Verified Filter Dropdown */}
//               <div className={`relative z-50 ${FILTER_WIDTH} flex-shrink-0`}>
//                 <FilterIcon icon={ShieldCheck} />
//                 <select
//                   value="verified"
//                   onChange={() => { }}
//                   onMouseDown={(e) => {
//                     e.preventDefault();
//                     setVerifiedOnly((prev) => !prev);
//                   }}
//                   className={`relative z-50 w-full h-14 pl-11 pr-9 rounded-full border appearance-none focus:outline-none cursor-pointer text-[14px] font-medium transition-colors ${verifiedOnly
//                     ? "border-[#D61F45] bg-[#D61F45] text-white"
//                     : "border-[#F1D9DF] bg-white text-[#172033] hover:border-[#D61F45]/60 hover:bg-[#FFF7F9]"
//                     }`}
//                 >
//                   <option value="verified">Verified Properties</option>
//                 </select>
//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//               </div>

//               {/* Property Category Dropdown */}
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <FilterIcon icon={Home} />
//                 <select
//                   value={propertyType}
//                   onChange={(e) => {
//                     const val = e.target.value;

//                     setPropertyType(val);

//                     setPropertyType2([]);
//                     setOfficeType([]);
//                     setRetailType([]);
//                     setOtherCommercialType([]);
//                     setPlotLandTypes([]);
//                     setAvailableFor([]);
//                     setSharingType([]);
//                     setAvailableFrom([]);
//                     setCapacity([]);
//                     setInvestmentOptions([]);
//                     setPurchaseType("");

//                     if (val === "Commercial Buy" || val === "Commercial Lease") {
//                       setBuildingType("Commercial");
//                     } else if (val === "Buy" || val === "Rent") {
//                       setBuildingType("Residential");
//                     } else {
//                       setBuildingType("");
//                     }
//                   }}
//                   className={FILTER_PILL_SELECT}
//                 >
//                   <option value="">Property Category</option>
//                   <option value="Buy">Buy</option>
//                   <option value="Rent">Rent</option>
//                   <option value="Commercial Buy">Commercial Buy</option>
//                   <option value="Commercial Lease">Commercial Lease</option>
//                   <option value="PG/Co-living">PG/Co-living</option>
//                 </select>
//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//               </div>

//               {/* Building Type Dropdown */}
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <FilterIcon icon={Building2} />
//                 <select
//                   value={buildingType}
//                   onChange={(e) => setBuildingType(e.target.value)}
//                   disabled={
//                     propertyType === "Buy" ||
//                     propertyType === "Rent" ||
//                     propertyType === "Commercial Buy" ||
//                     propertyType === "Commercial Lease"
//                   }
//                   className={FILTER_PILL_SELECT}
//                 >
//                   <option value="">Building Type</option>
//                   <option value="Commercial">Commercial</option>
//                   <option value="Residential">Residential</option>
//                 </select>
//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//               </div>

//               {/*Property Type*/}
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <FilterIcon icon={LayoutGrid} />
//                 <button
//                   ref={propertyTypeButtonRef}
//                   type="button"
//                   onClick={() => {
//                     const rect =
//                       propertyTypeButtonRef.current.getBoundingClientRect();

//                     setPropertyTypeDropdownPos({
//                       top: rect.bottom + 4,
//                       left: rect.left,
//                       width: rect.width,
//                     });
//                     const wasOpen = propertyTypeOpen;
//                     closeAllDropdowns();
//                     setTimeout(() => {
//                       setPropertyTypeOpen(!wasOpen);
//                     }, 0);
//                   }}
//                   className={FILTER_PILL_BUTTON}
//                 >
//                   <span className="block truncate text-left">
//                     {propertyType2.length > 0
//                       ? propertyType2.join(", ")
//                       : "Property Type"}
//                   </span>

//                   <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                 </button>

//                 {propertyTypeOpen &&
//                   createPortal(
//                     <div
//                       className="fixed z-[99999] bg-white border rounded-md shadow-lg max-h-72 overflow-y-auto"
//                       style={{
//                         top: propertyTypeDropdownPos.top,
//                         left: propertyTypeDropdownPos.left,
//                         width: DROPDOWN_WIDTH,
//                       }}
//                     >
//                       <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                         <button
//                           onClick={() => setPropertyTypeOpen(false)}
//                           className="p-1 rounded hover:bg-gray-100"
//                         >
//                           <IoClose size={20} />
//                         </button>
//                       </div>
//                       {getFilteredPropertyTypes().map((type) => (
//                         <label
//                           key={type}
//                           className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                         >
//                           <input
//                             type={
//                               propertyType === "Commercial Lease" &&
//                                 buildingType === "Commercial"
//                                 ? "radio"
//                                 : "checkbox"
//                             }
//                             name="propertyType"
//                             checked={propertyType2.includes(type)}
//                             onChange={() => togglePropertyType(type)}
//                           />

//                           <span>{type}</span>
//                         </label>
//                       ))}

//                       <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                         <button
//                           onClick={() => setPropertyType2([])}
//                           className="w-1/2 py-2 border rounded-md"
//                         >
//                           Clear
//                         </button>

//                         <button
//                           onClick={() => setPropertyTypeOpen(false)}
//                           className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                         >
//                           Done
//                         </button>
//                       </div>
//                     </div>,
//                     document.body,
//                   )}
//               </div>

//               {/* Budget Dropdown */}
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <FilterIcon icon={IndianRupee} />
//                 <button
//                   ref={budgetButtonRef}
//                   onClick={() => {
//                     const rect = budgetButtonRef.current.getBoundingClientRect();
//                     setBudgetDropdownPos({
//                       top: rect.bottom + 4,
//                       left: rect.left,
//                       width: rect.width,
//                     });
//                     const wasOpen = priceDropdownOpen;
//                     closeAllDropdowns();
//                     setTimeout(() => {
//                       setPriceDropdownOpen(!wasOpen);
//                     }, 0);
//                   }}
//                   className={FILTER_PILL_BUTTON}
//                 >
//                   <span className="block truncate">
//                     {minPrice && maxPrice
//                       ? `${formatPriceMinMax(minPrice)} - ${formatPriceMinMax(maxPrice)}`
//                       : minPrice
//                         ? `Above ${formatPriceMinMax(minPrice)}`
//                         : maxPrice
//                           ? `Below ${formatPriceMinMax(maxPrice)}`
//                           : "Budget"}
//                   </span>

//                   <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                 </button>

//                 {priceDropdownOpen &&
//                   createPortal(
//                     <div
//                       className="fixed p-4 bg-white border-2 border-gray-300 rounded-md shadow-lg z-[99999]"
//                       style={{
//                         top: budgetDropdownPos.top,
//                         left: budgetDropdownPos.left,
//                         width: DROPDOWN_WIDTH,
//                       }}
//                     >
//                       <div className="flex justify-end mb-2">
//                         <button
//                           onClick={() => setPriceDropdownOpen(false)}
//                           className="p-1 rounded hover:bg-gray-100"
//                         >
//                           <IoClose size={20} />
//                         </button>
//                       </div>
//                       <div className="flex flex-col gap-2">
//                         <label className="text-sm text-gray-600">Min Price</label>
//                         <select
//                           value={minPrice}
//                           onChange={(e) => setMinPrice(e.target.value)}
//                           className="p-2 border-2 border-gray-300 rounded-md focus:outline-none"
//                         >
//                           <option value="">Min</option>
//                           {budgetOptions
//                             .filter((price) => !maxPrice || price < Number(maxPrice))
//                             .map((price) => (
//                               <option key={price} value={price}>
//                                 {formatPriceMinMax(price)}
//                               </option>
//                             ))}
//                         </select>

//                         <label className="text-sm text-gray-600">Max Price</label>
//                         <select
//                           value={maxPrice}
//                           onChange={(e) => setMaxPrice(e.target.value)}
//                           className="p-2 border-2 border-gray-300 rounded-md focus:outline-none"
//                         >
//                           <option value="">Max</option>
//                           {budgetOptions
//                             .filter((price) => !minPrice || price > Number(minPrice))
//                             .map((price) => (
//                               <option key={price} value={price}>
//                                 {formatPriceMinMax(price)}
//                               </option>
//                             ))}
//                         </select>
//                       </div>
//                     </div>,
//                     document.body,
//                   )}
//               </div>

//               {/* Furnished Status Dropdown */}
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <FilterIcon icon={Sofa} />
//                 <select
//                   value={furnishedStatus}
//                   onChange={(e) => setFurnishedStatus(e.target.value)}
//                   className={FILTER_PILL_SELECT}
//                 >
//                   <option value="">Select Furnished</option>
//                   <option value="Furnished">Furnished</option>
//                   <option value="Semi-Furnished">Semi-Furnished</option>
//                   <option value="Unfurnished">Unfurnished</option>
//                 </select>
//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//               </div>

//               {/* BHK Type Dropdown */}
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <FilterIcon icon={BedDouble} />
//                 <select
//                   value={bhkType}
//                   onChange={(e) => setBhkType(e.target.value)}
//                   className={FILTER_PILL_SELECT}
//                 >
//                   <option value="">Select BHK</option>
//                   <option value="Studio">Studio/Single Room</option>
//                   <option value="1 RK">1 RK</option>
//                   <option value="1 BHK">1 BHK</option>
//                   <option value="1.5 BHK">1.5 BHK</option>
//                   <option value="2 BHK">2 BHK</option>
//                   <option value="2.5 BHK">2.5 BHK</option>
//                   <option value="3 BHK">3 BHK</option>
//                   <option value="3.5 BHK">3.5 BHK</option>
//                   <option value="4 BHK">4 BHK</option>
//                   <option value="5 BHK">5 BHK</option>
//                   <option value="6+ BHK">6+ BHK</option>
//                 </select>
//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//               </div>

//               {/* Posted By Dropdown */}
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <FilterIcon icon={UserRound} />
//                 <select
//                   value={postedBy}
//                   onChange={(e) => setPostedBy(e.target.value)}
//                   className={FILTER_PILL_SELECT}
//                 >
//                   <option value="">Posted By</option>
//                   <option value="Owner">Owner</option>
//                   <option value="Builder">Builder</option>
//                 </select>
//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//               </div>

//               {/* Construction Status */}
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <FilterIcon icon={HardHat} />
//                 <button
//                   ref={constructionButtonRef}
//                   type="button"
//                   onClick={() => {
//                     const rect =
//                       constructionButtonRef.current.getBoundingClientRect();
//                     setConstructionDropdownPos({
//                       top: rect.bottom + 4,
//                       left: rect.left,
//                       width: rect.width,
//                     });
//                     const wasOpen = constructionOpen;
//                     closeAllDropdowns();
//                     setTimeout(() => {
//                       setConstructionOpen(!wasOpen);
//                     }, 0);
//                   }}
//                   className={FILTER_PILL_BUTTON}
//                 >
//                   <span className="block truncate text-left">
//                     {constructionStatus.length > 0
//                       ? constructionStatus.join(", ")
//                       : "Construction Status"}
//                   </span>

//                   <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                 </button>

//                 {constructionOpen &&
//                   createPortal(
//                     <div
//                       className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                       style={{
//                         top: constructionDropdownPos.top,
//                         left: constructionDropdownPos.left,
//                         width: DROPDOWN_WIDTH,
//                       }}
//                     >
//                       <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                         <button
//                           onClick={() => setConstructionOpen(false)}
//                           className="p-1 rounded hover:bg-gray-100"
//                         >
//                           <IoClose size={20} />
//                         </button>
//                       </div>
//                       {["Ready To Move", "New Launch", "Under Construction"].map(
//                         (option) => (
//                           <label
//                             key={option}
//                             className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                           >
//                             <input
//                               type="checkbox"
//                               checked={constructionStatus.includes(option)}
//                               onChange={() => toggleConstructionStatus(option)}
//                             />
//                             <span>{option}</span>
//                           </label>
//                         ),
//                       )}

//                       <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                         <button
//                           onClick={() => setConstructionStatus([])}
//                           className="w-1/2 py-2 border rounded-md"
//                         >
//                           Clear
//                         </button>

//                         <button
//                           onClick={() => setConstructionOpen(false)}
//                           className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                         >
//                           Done
//                         </button>
//                       </div>
//                     </div>,
//                     document.body,
//                   )}
//               </div>

//               {/*Amenities */}
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <FilterIcon icon={Sparkles} />
//                 <button
//                   ref={amenitiesButtonRef}
//                   type="button"
//                   onClick={() => {
//                     const rect =
//                       amenitiesButtonRef.current.getBoundingClientRect();

//                     setAmenitiesDropdownPos({
//                       top: rect.bottom + 4,
//                       left: rect.left,
//                       width: rect.width,
//                     });
//                     const wasOpen = amenitiesOpen;
//                     closeAllDropdowns();
//                     setTimeout(() => {
//                       setAmenitiesOpen(!wasOpen);
//                     }, 0);
//                   }}
//                   className={FILTER_PILL_BUTTON}
//                 >
//                   <span className="block truncate text-left">
//                     {selectedAmenities.length > 0
//                       ? amenitiesList
//                         .filter((item) =>
//                           selectedAmenities.includes(String(item._id)),
//                         )
//                         .map((item) => item.amenity_name)
//                         .join(", ")
//                       : "Amenities"}
//                   </span>

//                   <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                 </button>

//                 {amenitiesOpen &&
//                   createPortal(
//                     <div
//                       className="fixed z-[99999] bg-white border rounded-md shadow-lg max-h-72 overflow-y-auto"
//                       style={{
//                         top: amenitiesDropdownPos.top,
//                         left: amenitiesDropdownPos.left,
//                         width: DROPDOWN_WIDTH,
//                       }}
//                     >
//                       <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                         <button
//                           onClick={() => setAmenitiesOpen(false)}
//                           className="p-1 rounded hover:bg-gray-100"
//                         >
//                           <IoClose size={20} />
//                         </button>
//                       </div>
//                       {amenitiesList.map((item) => (
//                         <label
//                           key={item._id}
//                           className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                         >
//                           <input
//                             type="checkbox"
//                             checked={selectedAmenities.includes(String(item._id))}
//                             onChange={() => toggleAmenity(item._id)}
//                           />

//                           <span>{item.amenity_name}</span>
//                         </label>
//                       ))}

//                       <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                         <button
//                           onClick={() => setSelectedAmenities([])}
//                           className="w-1/2 py-2 border rounded-md"
//                         >
//                           Clear
//                         </button>

//                         <button
//                           onClick={() => setAmenitiesOpen(false)}
//                           className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                         >
//                           Done
//                         </button>
//                       </div>
//                     </div>,
//                     document.body,
//                   )}
//               </div>

//               {/*Bathroom*/}
//               <div className={`${FILTER_WIDTH} flex-shrink-0`}>
//                 <div className="flex items-center h-14 overflow-hidden bg-white border border-[#F1D9DF] rounded-full">
//                   <button
//                     type="button"
//                     onClick={decrementBathrooms}
//                     className="flex items-center justify-center w-12 h-full text-xl font-bold text-[#D61F45] border-r border-[#F1D9DF] hover:bg-[#FFF7F9] transition-colors"
//                   >
//                     -
//                   </button>

//                   <input
//                     type="number"
//                     min="0"
//                     max="20"
//                     value={bathrooms}
//                     onChange={handleBathroomInput}
//                     placeholder="Bathrooms"
//                     className="w-full h-full text-center text-[14px] font-medium text-[#172033] focus:outline-none"
//                   />

//                   <button
//                     type="button"
//                     onClick={incrementBathrooms}
//                     className="flex items-center justify-center w-12 h-full text-xl font-bold text-[#D61F45] border-l border-[#F1D9DF] hover:bg-[#FFF7F9] transition-colors"
//                   >
//                     +
//                   </button>
//                 </div>
//               </div>

//               {/* Facing */}
//               {shouldShowFacingFilter() && (
//                 <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                   <FilterIcon icon={Compass} />
//                   <select
//                     value={facing}
//                     onChange={(e) => setFacing(e.target.value)}
//                     className={FILTER_PILL_SELECT}
//                   >
//                     <option value="">Facing</option>
//                     <option value="North">North</option>
//                     <option value="East">East</option>
//                     <option value="North-East">North-East</option>
//                     <option value="South-East">South-East</option>
//                     <option value="North-West">North-West</option>
//                     <option value="West">West</option>
//                     <option value="South">South</option>
//                     <option value="South-West">South-West</option>
//                   </select>

//                   <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                 </div>
//               )}

//               {/*Set Photos*/}
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <FilterIcon icon={ImageIcon} />
//                 <select
//                   value={withPhoto}
//                   onChange={(e) => setWithPhoto(e.target.value)}
//                   className={FILTER_PILL_SELECT}
//                 >
//                   <option value="">With Photo</option>
//                   <option value="Yes">Yes</option>
//                   <option value="No">No</option>
//                 </select>
//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//               </div>

//               {/*Set Video*/}
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <FilterIcon icon={VideoIcon} />
//                 <select
//                   value={withVideos}
//                   onChange={(e) => setWithVideos(e.target.value)}
//                   className={FILTER_PILL_SELECT}
//                 >
//                   <option value="">With Video</option>
//                   <option value="Yes">Yes</option>
//                   <option value="No">No</option>
//                 </select>
//                 <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//               </div>

//               {/* Sq. Ft Range Dropdown */}
//               <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                 <FilterIcon icon={Ruler} />
//                 <button
//                   ref={areaButtonRef}
//                   onClick={() => {
//                     const rect = areaButtonRef.current.getBoundingClientRect();
//                     let left = rect.left;
//                     const overflow =
//                       rect.left + DROPDOWN_WIDTH - window.innerWidth;
//                     if (overflow > 0) {
//                       left = rect.left - overflow - 10;
//                     }
//                     setAreaDropdownPos({
//                       top: rect.bottom + 4,
//                       left,
//                       width: rect.width,
//                     });

//                     const wasOpen = squareFtDropdownOpen;
//                     closeAllDropdowns();
//                     setTimeout(() => {
//                       setSquareFtDropdownOpen(!wasOpen);
//                     }, 0);
//                   }}
//                   className={FILTER_PILL_BUTTON}
//                 >
//                   <span className="block truncate text-left">
//                     {minSquareFt || maxSquareFt
//                       ? `${minSquareFt || 0} - ${maxSquareFt || "Any"} ${areaIn}`
//                       : "Area"}
//                   </span>

//                   <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                 </button>

//                 {squareFtDropdownOpen &&
//                   createPortal(
//                     <div
//                       className="fixed p-4 bg-white border-2 border-gray-300 rounded-md shadow-lg z-[99999]"
//                       style={{
//                         top: areaDropdownPos.top,
//                         left: areaDropdownPos.left,
//                         width: DROPDOWN_WIDTH,
//                       }}
//                     >
//                       <div className="flex justify-end mb-2">
//                         <button
//                           onClick={() => setSquareFtDropdownOpen(false)}
//                           className="p-1 rounded hover:bg-gray-100"
//                         >
//                           <IoClose size={20} />
//                         </button>
//                       </div>
//                       <label className="text-sm text-gray-600">Area Unit</label>
//                       <select
//                         value={areaIn}
//                         onChange={(e) => setAreaIn(e.target.value)}
//                         className="w-full p-2 mb-3 border-2 border-gray-300 rounded-md focus:outline-none"
//                       >
//                         {areaUnits.map((unit) => (
//                           <option key={unit} value={unit}>
//                             {unit}
//                           </option>
//                         ))}
//                       </select>

//                       <label className="text-sm text-gray-600">Min Area</label>
//                       <input
//                         type="number"
//                         value={minSquareFt}
//                         onChange={(e) => setMinSquareFt(e.target.value)}
//                         className="w-full p-2 mb-3 border-2 border-gray-300 rounded-md focus:outline-none"
//                         placeholder="Min"
//                       />

//                       <label className="text-sm text-gray-600">Max Area</label>
//                       <input
//                         type="number"
//                         value={maxSquareFt}
//                         onChange={(e) => setMaxSquareFt(e.target.value)}
//                         className="w-full p-2 border-2 border-gray-300 rounded-md focus:outline-none"
//                         placeholder="Max"
//                       />
//                     </div>,
//                     document.body,
//                   )}
//               </div>

//               {/*Sharing Type */}
//               {propertyType === "PG/Co-living" && (
//                 <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                   <FilterIcon icon={Users} />
//                   <button
//                     ref={sharingTypeButtonRef}
//                     type="button"
//                     onClick={() => {
//                       const rect =
//                         sharingTypeButtonRef.current.getBoundingClientRect();
//                       let left = rect.left;
//                       const overflow =
//                         rect.left + DROPDOWN_WIDTH - window.innerWidth;

//                       if (overflow > 0) {
//                         left = rect.left - overflow - 10;
//                       }
//                       setSharingTypeDropdownPos({
//                         top: rect.bottom + 4,
//                         left,
//                         width: rect.width,
//                       });
//                       const wasOpen = sharingTypeOpen;
//                       closeAllDropdowns();
//                       setTimeout(() => {
//                         setSharingTypeOpen(!wasOpen);
//                       }, 0);
//                     }}
//                     className={FILTER_PILL_BUTTON}
//                   >
//                     <span className="block truncate text-left">
//                       {sharingType.length > 0
//                         ? sharingType.join(", ")
//                         : "Sharing Type"}
//                     </span>

//                     <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                   </button>

//                   {sharingTypeOpen &&
//                     createPortal(
//                       <div
//                         className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                         style={{
//                           top: sharingTypeDropdownPos.top,
//                           left: sharingTypeDropdownPos.left,
//                           width: DROPDOWN_WIDTH,
//                         }}
//                       >
//                         <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                           <button
//                             onClick={() => setSharingTypeOpen(false)}
//                             className="p-1 rounded hover:bg-gray-100"
//                           >
//                             <IoClose size={20} />
//                           </button>
//                         </div>
//                         {[
//                           "Private Rooms",
//                           "2 Per Room",
//                           "More than 2 per room",
//                         ].map((option) => (
//                           <label
//                             key={option}
//                             className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                           >
//                             <input
//                               type="checkbox"
//                               checked={sharingType.includes(option)}
//                               onChange={() => toggleSharingType(option)}
//                             />
//                             <span>{option}</span>
//                           </label>
//                         ))}

//                         <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                           <button
//                             onClick={() => setSharingType([])}
//                             className="w-1/2 py-2 border rounded-md"
//                           >
//                             Clear
//                           </button>

//                           <button
//                             onClick={() => setSharingTypeOpen(false)}
//                             className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                           >
//                             Done
//                           </button>
//                         </div>
//                       </div>,
//                       document.body,
//                     )}
//                 </div>
//               )}

//               {/*Available Form*/}
//               {propertyType === "Rent" && (
//                 <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                   <FilterIcon icon={CalendarDays} />
//                   <button
//                     ref={availableFromButtonRef}
//                     type="button"
//                     onClick={() => {
//                       const rect =
//                         availableFromButtonRef.current.getBoundingClientRect();
//                       let left = rect.left;
//                       const overflow =
//                         rect.left + DROPDOWN_WIDTH - window.innerWidth;
//                       if (overflow > 0) {
//                         left = rect.left - overflow - 10;
//                       }
//                       setAvailableFromDropdownPos({
//                         top: rect.bottom + 4,
//                         left,
//                         width: rect.width,
//                       });
//                       const wasOpen = availableFromOpen;
//                       closeAllDropdowns();
//                       setTimeout(() => {
//                         setAvailableFromOpen(!wasOpen);
//                       }, 0);
//                     }}
//                     className={FILTER_PILL_BUTTON}
//                   >
//                     <span className="block truncate text-left">
//                       {availableFrom.length > 0
//                         ? availableFrom.join(", ")
//                         : "Available From"}
//                     </span>

//                     <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                   </button>

//                   {availableFromOpen &&
//                     createPortal(
//                       <div
//                         className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                         style={{
//                           top: availableFromDropdownPos.top,
//                           left: availableFromDropdownPos.left,
//                           width: DROPDOWN_WIDTH,
//                         }}
//                       >
//                         <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                           <button
//                             onClick={() => setAvailableFromOpen(false)}
//                             className="p-1 rounded hover:bg-gray-100"
//                           >
//                             <IoClose size={20} />
//                           </button>
//                         </div>
//                         {[
//                           "Immediately",
//                           "Any Time",
//                           "Within 1 Month",
//                           "After 1 Month",
//                           "Within 3 Month",
//                           "After 3 Month",
//                         ].map((option) => (
//                           <label
//                             key={option}
//                             className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                           >
//                             <input
//                               type="checkbox"
//                               checked={availableFrom.includes(option)}
//                               onChange={() => toggleAvailableFrom(option)}
//                             />
//                             <span>{option}</span>
//                           </label>
//                         ))}

//                         <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                           <button
//                             onClick={() => setAvailableFrom([])}
//                             className="w-1/2 py-2 border rounded-md"
//                           >
//                             Clear
//                           </button>

//                           <button
//                             onClick={() => setAvailableFromOpen(false)}
//                             className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                           >
//                             Done
//                           </button>
//                         </div>
//                       </div>,
//                       document.body,
//                     )}
//                 </div>
//               )}

//               {/*Available For*/}
//               {(propertyType === "Rent" || propertyType === "PG/Co-living") && (
//                 <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                   <FilterIcon icon={UserCheck} />
//                   <button
//                     ref={availableForButtonRef}
//                     type="button"
//                     onClick={() => {
//                       const rect =
//                         availableForButtonRef.current.getBoundingClientRect();

//                       let left = rect.left;
//                       const overflow =
//                         rect.left + DROPDOWN_WIDTH - window.innerWidth;
//                       if (overflow > 0) {
//                         left = rect.left - overflow - 10;
//                       }
//                       setAvailableForDropdownPos({
//                         top: rect.bottom + 4,
//                         left,
//                         width: rect.width,
//                       });

//                       const wasOpen = availableForOpen;
//                       closeAllDropdowns();
//                       setTimeout(() => {
//                         setAvailableForOpen(!wasOpen);
//                       }, 0);
//                     }}
//                     className={FILTER_PILL_BUTTON}
//                   >
//                     <span className="block truncate text-left">
//                       {availableFor.length > 0
//                         ? availableFor.join(", ")
//                         : "Available For"}
//                     </span>

//                     <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                   </button>

//                   {availableForOpen &&
//                     createPortal(
//                       <div
//                         className="fixed z-[99999] bg-white border rounded-md shadow-lg max-h-72 overflow-y-auto"
//                         style={{
//                           top: availableForDropdownPos.top,
//                           left: availableForDropdownPos.left,
//                           width: DROPDOWN_WIDTH,
//                         }}
//                       >
//                         <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                           <button
//                             onClick={() => setAvailableForOpen(false)}
//                             className="p-1 rounded hover:bg-gray-100"
//                           >
//                             <IoClose size={20} />
//                           </button>
//                         </div>
//                         {getAvailableForOptions().map((option) => (
//                           <label
//                             key={option}
//                             className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                           >
//                             <input
//                               type="checkbox"
//                               checked={availableFor.includes(option)}
//                               onChange={() => toggleAvailableFor(option)}
//                             />
//                             <span>{option}</span>
//                           </label>
//                         ))}

//                         <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                           <button
//                             onClick={() => setAvailableFor([])}
//                             className="w-1/2 py-2 border rounded-md"
//                           >
//                             Clear
//                           </button>

//                           <button
//                             onClick={() => setAvailableForOpen(false)}
//                             className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                           >
//                             Done
//                           </button>
//                         </div>
//                       </div>,
//                       document.body,
//                     )}
//                 </div>
//               )}

//               {/*Set Capacity */}
//               {propertyType === "PG/Co-living" && (
//                 <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                   <FilterIcon icon={Bed} />
//                   <button
//                     ref={capacityButtonRef}
//                     type="button"
//                     onClick={() => {
//                       const rect =
//                         capacityButtonRef.current.getBoundingClientRect();

//                       let left = rect.left;
//                       const overflow =
//                         rect.left + DROPDOWN_WIDTH - window.innerWidth;
//                       if (overflow > 0) {
//                         left = rect.left - overflow - 10;
//                       }
//                       setCapacityDropdownPos({
//                         top: rect.bottom + 4,
//                         left,
//                         width: DROPDOWN_WIDTH,
//                       });
//                       const wasOpen = capacityOpen;
//                       closeAllDropdowns();

//                       setTimeout(() => {
//                         setCapacityOpen(!wasOpen);
//                       }, 0);
//                     }}
//                     className={FILTER_PILL_BUTTON}
//                   >
//                     <span className="block truncate text-left">
//                       {capacity.length > 0
//                         ? capacity.join(", ")
//                         : "Total Capacity"}
//                     </span>

//                     <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                   </button>

//                   {capacityOpen &&
//                     createPortal(
//                       <div
//                         className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                         style={{
//                           top: capacityDropdownPos.top,
//                           left: capacityDropdownPos.left,
//                           width: capacityDropdownPos.width,
//                         }}
//                       >
//                         <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                           <button
//                             onClick={() => setCapacityOpen(false)}
//                             className="p-1 rounded hover:bg-gray-100"
//                           >
//                             <IoClose size={20} />
//                           </button>
//                         </div>

//                         {[
//                           "1-2 guest",
//                           "2-4 guest",
//                           "4-10 guest",
//                           "10+ guest",
//                         ].map((option) => (
//                           <label
//                             key={option}
//                             className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                           >
//                             <input
//                               type="checkbox"
//                               checked={capacity.includes(option)}
//                               onChange={() => toggleCapacity(option)}
//                             />
//                             <span>{option}</span>
//                           </label>
//                         ))}

//                         <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                           <button
//                             onClick={() => setCapacity([])}
//                             className="w-1/2 py-2 border rounded-md"
//                           >
//                             Clear
//                           </button>

//                           <button
//                             onClick={() => setCapacityOpen(false)}
//                             className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                           >
//                             Done
//                           </button>
//                         </div>
//                       </div>,
//                       document.body,
//                     )}
//                 </div>
//               )}

//               {/*Investment Option */}
//               {propertyType === "Commercial Buy" && (
//                 <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                   <FilterIcon icon={TrendingUp} />
//                   <button
//                     ref={investmentButtonRef}
//                     type="button"
//                     onClick={() => {
//                       const rect =
//                         investmentButtonRef.current.getBoundingClientRect();

//                       let left = rect.left;
//                       const overflow =
//                         rect.left + DROPDOWN_WIDTH - window.innerWidth;
//                       if (overflow > 0) {
//                         left = rect.left - overflow - 10;
//                       }
//                       setInvestmentDropdownPos({
//                         top: rect.bottom + 4,
//                         left,
//                         width: rect.width,
//                       });
//                       const wasOpen = investmentOpen;
//                       closeAllDropdowns();
//                       setTimeout(() => {
//                         setInvestmentOpen(!wasOpen);
//                       }, 0);
//                     }}
//                     className={FILTER_PILL_BUTTON}
//                   >
//                     <span className="block truncate text-left">
//                       {investmentOptions.length > 0
//                         ? investmentOptions.join(", ")
//                         : "Investment Options"}
//                     </span>
//                     <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                   </button>

//                   {investmentOpen &&
//                     createPortal(
//                       <div
//                         className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                         style={{
//                           top: investmentDropdownPos.top,
//                           left: investmentDropdownPos.left,
//                           width: DROPDOWN_WIDTH,
//                         }}
//                       >
//                         <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                           <button
//                             onClick={() => setInvestmentOpen(false)}
//                             className="p-1 rounded hover:bg-gray-100"
//                           >
//                             <IoClose size={20} />
//                           </button>
//                         </div>
//                         {investmentOptionsList.map((option) => (
//                           <label
//                             key={option}
//                             className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                           >
//                             <input
//                               type="checkbox"
//                               checked={investmentOptions.includes(option)}
//                               onChange={() => toggleInvestmentOption(option)}
//                             />
//                             <span>{option}</span>
//                           </label>
//                         ))}

//                         <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                           <button
//                             onClick={() => setInvestmentOptions([])}
//                             className="w-1/2 py-2 border rounded-md"
//                           >
//                             Clear
//                           </button>

//                           <button
//                             onClick={() => setInvestmentOpen(false)}
//                             className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                           >
//                             Done
//                           </button>
//                         </div>
//                       </div>,
//                       document.body,
//                     )}
//                 </div>
//               )}

//               {/*Resale*/}
//               {propertyType === "Commercial Buy" && (
//                 <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                   <select
//                     value={purchaseType}
//                     onChange={(e) => setPurchaseType(e.target.value)}
//                     className={FILTER_PILL_SELECT}
//                   >
//                     <option value="">Purchase Type</option>
//                     {purchaseTypeOptions.map((option) => (
//                       <option key={option} value={option}>
//                         {option}
//                       </option>
//                     ))}
//                   </select>
//                   <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                 </div>
//               )}

//               {/* Plot/Land */}
//               {(propertyType === "Commercial Buy" ||
//                 propertyType === "Commercial Lease") &&
//                 buildingType === "Commercial" &&
//                 propertyType2.includes("Plot/Land") && (
//                   <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                     <FilterIcon icon={MapIcon} />
//                     <button
//                       ref={plotLandButtonRef}
//                       type="button"
//                       onClick={() => {
//                         const rect =
//                           plotLandButtonRef.current.getBoundingClientRect();

//                         let left = rect.left;
//                         const overflow =
//                           rect.left + DROPDOWN_WIDTH - window.innerWidth;

//                         if (overflow > 0) {
//                           left = rect.left - overflow - 10;
//                         }

//                         setPlotLandDropdownPos({
//                           top: rect.bottom + 4,
//                           left,
//                           width: DROPDOWN_WIDTH,
//                         });

//                         const wasOpen = plotLandOpen;
//                         closeAllDropdowns();

//                         setTimeout(() => {
//                           setPlotLandOpen(!wasOpen);
//                         }, 0);
//                       }}
//                       className={FILTER_PILL_BUTTON}
//                     >
//                       <span className="block truncate text-left">
//                         {plotLandTypes.length > 0
//                           ? plotLandTypes.join(", ")
//                           : "Plot/Land Type"}
//                       </span>

//                       <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                     </button>

//                     {plotLandOpen &&
//                       createPortal(
//                         <div
//                           className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                           style={{
//                             top: plotLandDropdownPos.top,
//                             left: plotLandDropdownPos.left,
//                             width: plotLandDropdownPos.width,
//                           }}
//                         >
//                           <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                             <button
//                               onClick={() => setPlotLandOpen(false)}
//                               className="p-1 rounded hover:bg-gray-100"
//                             >
//                               <IoClose size={20} />
//                             </button>
//                           </div>

//                           {plotLandOptions.map((option) => (
//                             <label
//                               key={option}
//                               className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                             >
//                               <input
//                                 type="checkbox"
//                                 checked={plotLandTypes.includes(option)}
//                                 onChange={() => togglePlotLandType(option)}
//                               />
//                               <span>{option}</span>
//                             </label>
//                           ))}

//                           <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                             <button
//                               onClick={() => setPlotLandTypes([])}
//                               className="w-1/2 py-2 border rounded-md"
//                             >
//                               Clear
//                             </button>

//                             <button
//                               onClick={() => setPlotLandOpen(false)}
//                               className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                             >
//                               Done
//                             </button>
//                           </div>
//                         </div>,
//                         document.body,
//                       )}
//                   </div>
//                 )}

//               {/* Office Type */}
//               {propertyType === "Commercial Lease" &&
//                 buildingType === "Commercial" &&
//                 propertyType2.includes("Office Space") && (
//                   <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                     <FilterIcon icon={Briefcase} />
//                     <button
//                       ref={officeTypeButtonRef}
//                       type="button"
//                       onClick={() => {
//                         const rect =
//                           officeTypeButtonRef.current.getBoundingClientRect();

//                         let left = rect.left;
//                         const overflow =
//                           rect.left + DROPDOWN_WIDTH - window.innerWidth;

//                         if (overflow > 0) {
//                           left = rect.left - overflow - 10;
//                         }

//                         setOfficeTypeDropdownPos({
//                           top: rect.bottom + 4,
//                           left,
//                           width: DROPDOWN_WIDTH,
//                         });

//                         const wasOpen = officeTypeOpen;
//                         closeAllDropdowns();

//                         setTimeout(() => {
//                           setOfficeTypeOpen(!wasOpen);
//                         }, 0);
//                       }}
//                       className={FILTER_PILL_BUTTON}
//                     >
//                       <span className="block truncate text-left">
//                         {officeType.length > 0
//                           ? officeType.join(", ")
//                           : "Office Type"}
//                       </span>

//                       <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                     </button>

//                     {officeTypeOpen &&
//                       createPortal(
//                         <div
//                           className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                           style={{
//                             top: officeTypeDropdownPos.top,
//                             left: officeTypeDropdownPos.left,
//                             width: officeTypeDropdownPos.width,
//                           }}
//                         >
//                           <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                             <button
//                               onClick={() => setOfficeTypeOpen(false)}
//                               className="p-1 rounded hover:bg-gray-100"
//                             >
//                               <IoClose size={20} />
//                             </button>
//                           </div>

//                           {officeTypeOptions.map((option) => (
//                             <label
//                               key={option}
//                               className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                             >
//                               <input
//                                 type="checkbox"
//                                 checked={officeType.includes(option)}
//                                 onChange={() =>
//                                   setOfficeType((prev) =>
//                                     prev.includes(option)
//                                       ? prev.filter((i) => i !== option)
//                                       : [...prev, option],
//                                   )
//                                 }
//                               />
//                               <span>{option}</span>
//                             </label>
//                           ))}

//                           <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                             <button
//                               onClick={() => setOfficeType([])}
//                               className="w-1/2 py-2 border rounded-md"
//                             >
//                               Clear
//                             </button>

//                             <button
//                               onClick={() => setOfficeTypeOpen(false)}
//                               className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                             >
//                               Done
//                             </button>
//                           </div>
//                         </div>,
//                         document.body,
//                       )}
//                   </div>
//                 )}

//               {/* Retail Type */}
//               {propertyType === "Commercial Lease" &&
//                 buildingType === "Commercial" &&
//                 propertyType2.includes("Retail Shops/Showrooms") && (
//                   <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                     <FilterIcon icon={Store} />
//                     <button
//                       ref={retailTypeButtonRef}
//                       type="button"
//                       onClick={() => {
//                         const rect =
//                           retailTypeButtonRef.current.getBoundingClientRect();

//                         let left = rect.left;
//                         const overflow =
//                           rect.left + DROPDOWN_WIDTH - window.innerWidth;

//                         if (overflow > 0) {
//                           left = rect.left - overflow - 10;
//                         }

//                         setRetailTypeDropdownPos({
//                           top: rect.bottom + 4,
//                           left,
//                           width: DROPDOWN_WIDTH,
//                         });

//                         const wasOpen = retailTypeOpen;
//                         closeAllDropdowns();

//                         setTimeout(() => {
//                           setRetailTypeOpen(!wasOpen);
//                         }, 0);
//                       }}
//                       className={FILTER_PILL_BUTTON}
//                     >
//                       <span className="block truncate text-left">
//                         {retailType.length > 0
//                           ? retailType.join(", ")
//                           : "Retail Type"}
//                       </span>

//                       <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                     </button>

//                     {retailTypeOpen &&
//                       createPortal(
//                         <div
//                           className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                           style={{
//                             top: retailTypeDropdownPos.top,
//                             left: retailTypeDropdownPos.left,
//                             width: retailTypeDropdownPos.width,
//                           }}
//                         >
//                           <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                             <button
//                               onClick={() => setRetailTypeOpen(false)}
//                               className="p-1 rounded hover:bg-gray-100"
//                             >
//                               <IoClose size={20} />
//                             </button>
//                           </div>

//                           {retailTypeOptions.map((option) => (
//                             <label
//                               key={option}
//                               className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                             >
//                               <input
//                                 type="checkbox"
//                                 checked={retailType.includes(option)}
//                                 onChange={() =>
//                                   setRetailType((prev) =>
//                                     prev.includes(option)
//                                       ? prev.filter((i) => i !== option)
//                                       : [...prev, option],
//                                   )
//                                 }
//                               />
//                               <span>{option}</span>
//                             </label>
//                           ))}

//                           <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                             <button
//                               onClick={() => setRetailType([])}
//                               className="w-1/2 py-2 border rounded-md"
//                             >
//                               Clear
//                             </button>

//                             <button
//                               onClick={() => setRetailTypeOpen(false)}
//                               className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                             >
//                               Done
//                             </button>
//                           </div>
//                         </div>,
//                         document.body,
//                       )}
//                   </div>
//                 )}

//               {/* Other Commercial Type */}
//               {propertyType === "Commercial Lease" &&
//                 buildingType === "Commercial" &&
//                 propertyType2.includes("Other Commercial spaces") && (
//                   <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
//                     <FilterIcon icon={Factory} />
//                     <button
//                       ref={otherCommercialButtonRef}
//                       type="button"
//                       onClick={() => {
//                         const rect =
//                           otherCommercialButtonRef.current.getBoundingClientRect();

//                         let left = rect.left;
//                         const overflow =
//                           rect.left + DROPDOWN_WIDTH - window.innerWidth;

//                         if (overflow > 0) {
//                           left = rect.left - overflow - 10;
//                         }

//                         setOtherCommercialDropdownPos({
//                           top: rect.bottom + 4,
//                           left,
//                           width: DROPDOWN_WIDTH,
//                         });

//                         const wasOpen = otherCommercialOpen;
//                         closeAllDropdowns();

//                         setTimeout(() => {
//                           setOtherCommercialOpen(!wasOpen);
//                         }, 0);
//                       }}
//                       className={FILTER_PILL_BUTTON}
//                     >
//                       <span className="block truncate text-left">
//                         {otherCommercialType.length > 0
//                           ? otherCommercialType.join(", ")
//                           : "Other Commercial Type"}
//                       </span>

//                       <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
//                     </button>

//                     {otherCommercialOpen &&
//                       createPortal(
//                         <div
//                           className="fixed z-[99999] bg-white border rounded-md shadow-lg"
//                           style={{
//                             top: otherCommercialDropdownPos.top,
//                             left: otherCommercialDropdownPos.left,
//                             width: otherCommercialDropdownPos.width,
//                           }}
//                         >
//                           <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
//                             <button
//                               onClick={() => setOtherCommercialOpen(false)}
//                               className="p-1 rounded hover:bg-gray-100"
//                             >
//                               <IoClose size={20} />
//                             </button>
//                           </div>

//                           {otherCommercialOptions.map((option) => (
//                             <label
//                               key={option}
//                               className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
//                             >
//                               <input
//                                 type="checkbox"
//                                 checked={otherCommercialType.includes(option)}
//                                 onChange={() =>
//                                   setOtherCommercialType((prev) =>
//                                     prev.includes(option)
//                                       ? prev.filter((i) => i !== option)
//                                       : [...prev, option],
//                                   )
//                                 }
//                               />
//                               <span>{option}</span>
//                             </label>
//                           ))}

//                           <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
//                             <button
//                               onClick={() => setOtherCommercialType([])}
//                               className="w-1/2 py-2 border rounded-md"
//                             >
//                               Clear
//                             </button>

//                             <button
//                               onClick={() => setOtherCommercialOpen(false)}
//                               className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
//                             >
//                               Done
//                             </button>
//                           </div>
//                         </div>,
//                         document.body,
//                       )}
//                   </div>
//                 )}
//             </div>
//           </div>{/* /NEW white pill bar */}
//         </div>

//         {/* Action Buttons */}
//         <div className="flex items-center justify-between px-6 mt-4 mb-3">
//           <h2 className="text-2xl font-bold text-gray-900">
//             <span className="text-[#D61F45]">{totalResults}</span> Results
//             <span className="mx-3 text-gray-400">|</span>
//             <span>
//               {getResultsTitle({
//                 bhkType,
//                 propertyType,
//                 propertyType2,
//                 buildingType,
//                 postedBy,
//                 filtersApplied,
//               })}
//             </span>
//           </h2>

//           <div className="flex gap-4">
//             <button
//               onClick={handleButtonClick}
//               className="w-40 p-3 my-border rounded-full text-white bg-[#D61F45] font-semibold shadow-sm hover:bg-[#B91C3C] hover:shadow-md transition-all duration-200"
//             >
//               {filtersApplied ? "Reset Filters" : "Apply Filter"}
//             </button>

//             <button
//               onClick={handleSaveSearch}
//               className="w-40 p-3 my-border rounded-full text-[#D61F45] bg-white border border-[#D61F45] font-semibold hover:bg-[#D61F45] hover:text-white transition-all duration-200"
//             >
//               Save Search
//             </button>
//           </div>
//         </div>
//       </div>

//       {/* Main Content */}
//       {/* UI ONLY: clean white listing background, per the reference. */}
//       <div className="flex flex-col p-1 space-y-4 sm:p-6 bg-white rounded-xl">
//         <div className="flex-grow">
//           {/* ============ MODIFIED: COLUMN ORDER ============
//               Was `sm:flex-row-reverse`, which pushed the PROPERTY LIST (first in the
//               DOM) to the right and the MAP to the left. Now `sm:flex-row`, so the
//               DOM order is the visual order:
//                   1st child = PROPERTY LIST  -> LEFT   (~54%, flex-1)
//                   2nd child = GOOGLE MAP     -> RIGHT  (~46%)
//               This one word is the only thing that controls the sides.
//               `items-start` lets the sticky map hold its own height instead of being
//               stretched to the list's height. */}
//           <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:gap-5">
//             {/* ============ MODIFIED: LEFT SECTION — PROPERTY LISTINGS (~54%) ============
//                 `flex-1 min-w-0` takes whatever the map leaves, i.e. ~54% on desktop.
//                 The card grid, the data, and every handler inside are unchanged. */}
//             <div
//               className="z-10 flex-1 min-w-0 w-full p-4 bg-white border border-[#F1D9DF] rounded-2xl shadow-[0_2px_14px_rgba(17,24,39,0.05)] no-scrollbar"
//               style={{ scrollbarWidth: "none" }}
//             >
//               {/* Left: Properties */}
//               <div className="grid grid-cols-1 gap-6 xl:grid-cols-2 items-stretch">

//                 {getDisplayProperties().length > 0 ? (
//                   getDisplayProperties()
//                     .filter((property) => property.available_status !== "Sold")
//                     .map((property) => {
//                       let distance = null;
//                       if (userLocation && property.latitude && property.longitude) {
//                         distance = calculateDistance(
//                           parseFloat(userLocation.latitude),
//                           parseFloat(userLocation.longitude),
//                           parseFloat(property.latitude),
//                           parseFloat(property.longitude),
//                         ).toFixed(1);
//                       }

//                       const area = property.address_area || "";
//                       const city = property.city_name || "";

//                       const propLocation = area
//                         .toLowerCase()
//                         .includes(city.toLowerCase())
//                         ? area
//                         : `${area}, ${city}`;

//                       const type =
//                         property.property_type === "Office"
//                           ? "Office Space"
//                           : property.property_type === "Retail"
//                             ? "Retail Space"
//                             : property.property_type || "";

//                       const category = property.property_category_type || "";

//                       const subtitle = (() => {
//                         if (
//                           category === "Commercial Buy" ||
//                           category === "Commercial Lease"
//                         ) {
//                           return `${type} for ${category === "Commercial Buy" ? "Sale" : "Lease"
//                             } in ${propLocation}`;
//                         }

//                         if (
//                           category.includes("PG") ||
//                           category.includes("Co-Living") ||
//                           category.includes("Coliving")
//                         ) {
//                           return `${type} for Rent in ${propLocation}`;
//                         }

//                         const action = category === "Buy" ? "Sale" : category;

//                         return `${property.bhk_type} ${type} for ${action} in ${propLocation}`;
//                       })();

//                       // ===== Card helpers (UI only) =====
//                       const allImages = [
//                         property.cover_image,
//                         ...(property?.property_images || []).map((imgObj) => imgObj?.image),
//                       ].filter((img) => typeof img === "string" && img.trim() !== "");

//                       const isRentLike =
//                         property.property_category_type === "Rent" ||
//                         property.property_category_type === "PG/Co-living";

//                       const shareUrl = `${window.location.origin}/propertydetails/${property._id}`;

//                       const hasOwnerImage =
//                         property.property_owner_image &&
//                         !property.property_owner_image.includes("default_profile");

//                       return (
//                         <div
//                           key={property._id}
//                           className="w-full h-full min-w-0"
//                           onMouseEnter={() => setHoveredPropertyId(property._id)}
//                           onMouseLeave={() => setHoveredPropertyId(null)}
//                         >
//                           {/* Same card as the Owner Properties section */}
//                           <div
//                             className={`flex flex-col h-full overflow-hidden bg-white border shadow-md hover:shadow-xl transition-shadow duration-300 rounded-2xl min-h-[440px] sm:min-h-[460px] ${hoveredPropertyId === property._id
//                               ? "border-[#D61F45]/50 ring-2 ring-[#D61F45]/20"
//                               : "border-[#E2E8F0]"
//                               }`}
//                           >
//                             <div className="w-full overflow-hidden rounded-t-2xl">
//                               <div className="relative group">
//                                 <Link
//                                   to={`/propertydetails/${property._id}`}
//                                   className="block overflow-hidden"
//                                 >
//                                   {allImages.length > 1 ? (
//                                     <Slider
//                                       className="h-40 sm:h-44 md:h-48"
//                                       dots
//                                       infinite
//                                       speed={500}
//                                       slidesToShow={1}
//                                       slidesToScroll={1}
//                                       arrows
//                                       autoplay
//                                       autoplaySpeed={2000}
//                                       beforeChange={(current, next) =>
//                                         setActiveIndexes((prev) => ({
//                                           ...prev,
//                                           [property._id]: next,
//                                         }))
//                                       }
//                                       initialSlide={activeIndexes[property._id] || 0}
//                                       customPaging={(i) => {
//                                         const activeSlide =
//                                           activeIndexes[property._id] || 0;
//                                         const isActive =
//                                           i === activeSlide % allImages.length;
//                                         return (
//                                           <div
//                                             style={{
//                                               width: "8px",
//                                               height: "8px",
//                                               borderRadius: "50%",
//                                               background: isActive
//                                                 ? "#F5B800"
//                                                 : "rgba(255,255,255,0.6)",
//                                               margin: "0 4px",
//                                               cursor: "pointer",
//                                             }}
//                                           />
//                                         );
//                                       }}
//                                       appendDots={(dots) => (
//                                         <div
//                                           style={{
//                                             position: "absolute",
//                                             bottom: "10px",
//                                             left: "50%",
//                                             transform: "translateX(-50%)",
//                                             display: "flex",
//                                             justifyContent: "center",
//                                             width: "100%",
//                                             zIndex: 20,
//                                           }}
//                                         >
//                                           {dots}
//                                         </div>
//                                       )}
//                                     >
//                                       {allImages.map((imgUrl, idx) => (
//                                         <div key={`${property._id}-${idx}`}>
//                                           <img
//                                             src={imgUrl}
//                                             alt={property.property_name || "Property"}
//                                             className="object-cover w-full h-40 transition-transform duration-500 ease-out sm:h-44 md:h-48 group-hover:scale-105"
//                                           />
//                                         </div>
//                                       ))}
//                                     </Slider>
//                                   ) : (
//                                     <img
//                                       src={allImages[0] || "/image/app.png"}
//                                       alt={property.property_name || "Property"}
//                                       className="object-cover w-full h-40 transition-transform duration-500 ease-out sm:h-44 md:h-48 group-hover:scale-105"
//                                     />
//                                   )}
//                                 </Link>

//                                 {/* Gradient so badges stay legible */}
//                                 <div className="absolute inset-0 z-[5] pointer-events-none bg-gradient-to-t from-black/55 via-black/0 to-black/10" />

//                                 {/* Top-right: Virtual Tour, Share, Favourite */}
//                                 <div className="absolute z-20 flex items-center space-x-2 top-3 right-3">
//                                   {property.virtual_tour_availability === "Yes" && (
//                                     <span className="flex items-center gap-1 px-2 py-1 text-[10px] font-medium text-white rounded-full bg-[#0F2747]/70 backdrop-blur-sm sm:text-xs">
//                                       <PiCubeFocus className="text-sm text-white" />
//                                       Virtual Tour
//                                     </span>
//                                   )}

//                                   <button
//                                     type="button"
//                                     aria-label="Share property"
//                                     className="p-2 rounded-full shadow bg-[#0F2747]/60 backdrop-blur-sm hover:bg-[#0F2747]/80 transition-colors"
//                                     onClick={(e) => {
//                                       e.preventDefault();
//                                       e.stopPropagation();
//                                       openShareModal1(shareUrl, property._id);
//                                     }}
//                                   >
//                                     <FontAwesomeIcon
//                                       icon={faShareNodes}
//                                       className="text-white text-[13px]"
//                                     />
//                                   </button>

//                                   <button
//                                     type="button"
//                                     aria-label="Add to favourites"
//                                     className="p-2 rounded-full shadow bg-[#0F2747]/60 backdrop-blur-sm hover:bg-[#0F2747]/80 transition-colors"
//                                     onClick={(e) => {
//                                       e.preventDefault();
//                                       e.stopPropagation();
//                                       if (!accessToken) {
//                                         setIsLoginModalOpen(true);
//                                         return;
//                                       }
//                                       if (property.is_favorite) {
//                                         removeFromFavorites(property.favorite_id);
//                                       } else {
//                                         addToFavorites(property._id);
//                                       }
//                                     }}
//                                   >
//                                     <Heart
//                                       size={19}
//                                       stroke={property.is_favorite ? "none" : "white"}
//                                       color={
//                                         property.is_favorite
//                                           ? "#D61F45"
//                                           : "rgba(255, 255, 255, 0.85)"
//                                       }
//                                       fill={property.is_favorite ? "#D61F45" : "none"}
//                                       strokeWidth={2}
//                                     />
//                                   </button>
//                                 </div>

//                                 {/* Top-left: category pill, Verified, Ready to Move */}
//                                 <div className="absolute z-20 flex flex-col items-start gap-1.5 top-3 left-3 max-w-[62%]">
//                                   {(() => {
//                                     const { badgeText: rawBadge, badgeColor } =
//                                       getCategoryBadge(property);
//                                     if (!rawBadge) return null;

//                                     // Same wording as the Owner section
//                                     const badgeText =
//                                       rawBadge === "FOR BUY" ? "FOR SALE" : rawBadge;

//                                     const BadgeIcon =
//                                       badgeText === "FOR RENT" ||
//                                         badgeText === "COMMERCIAL LEASE"
//                                         ? KeyRound
//                                         : badgeText === "PG / CO-LIVING"
//                                           ? Users
//                                           : Home;

//                                     return (
//                                       <span
//                                         className={`flex items-center gap-1.5 text-white text-[10px] sm:text-xs font-semibold px-3 py-1.5 rounded-full shadow-md max-w-full ${badgeColor}`}
//                                       >
//                                         <BadgeIcon size={12} className="flex-shrink-0" strokeWidth={2.5} />
//                                         <span className="truncate">{badgeText}</span>
//                                       </span>
//                                     );
//                                   })()}

//                                   {property.admin_approval === "Approved" && (
//                                     <span className="flex items-center gap-1 bg-[#16A34A] text-white rounded-full shadow-md px-2.5 py-1">
//                                       <ShieldCheck size={13} className="text-white" strokeWidth={2.5} />
//                                       <span className="text-[11px] font-semibold leading-none">
//                                         Verified
//                                       </span>
//                                     </span>
//                                   )}

//                                   {property.construction_status === "Ready to Move" && (
//                                     <span className="flex items-center px-2.5 py-1 text-[11px] font-semibold leading-none text-white bg-green-600 rounded-full shadow-md whitespace-nowrap">
//                                       Ready to Move
//                                     </span>
//                                   )}
//                                 </div>

//                                 {/* Bottom-right: Featured */}
//                                 <div className="absolute z-20 bottom-3 right-3">
//                                   {String(property.mark_as_featured).trim().toLowerCase() === "yes" && (
//                                     <span className="flex items-center gap-1 px-3 py-1 text-[10px] sm:text-xs font-semibold text-[#172033] bg-gradient-to-r from-[#F5B800] to-[#D4A72C] rounded-full shadow-md">
//                                       <Star size={12} className="fill-[#172033] text-[#172033]" />
//                                       Featured
//                                     </span>
//                                   )}
//                                 </div>
//                               </div>
//                             </div>

//                             {/* Property Details */}
//                             <div className="flex flex-col flex-1 p-3 text-[#172033] bg-white">
//                               {/* Name + furnishing */}
//                               <div className="flex items-start justify-between gap-2 mb-0 sm:gap-3">
//                                 <h3
//                                   className="flex-1 min-w-0 m-0 text-base font-bold leading-6 text-[#172033] truncate sm:text-lg"
//                                   title={property.property_name}
//                                 >
//                                   {property.property_name || "N/A"}
//                                 </h3>

//                                 <span
//                                   className="flex-shrink-0 m-0 text-[11px] font-medium leading-none text-[#1E3A5F] bg-[#1E3A5F]/10 px-2.5 py-1.5 rounded-full sm:text-xs whitespace-nowrap"
//                                   title={property.furnished_type}
//                                 >
//                                   {property.furnished_type || "Un-Furnished"}
//                                 </span>
//                               </div>

//                               <p
//                                 className="mt-1 mb-1 text-sm leading-5 text-[#64748B] line-clamp-2 sm:truncate"
//                                 title={subtitle}
//                               >
//                                 <FaMapMarkerAlt className="inline-block mr-1 text-[#D61F45] align-[-2px]" />
//                                 {subtitle}
//                               </p>

//                               {/* Price row */}
//                               <div className="flex flex-wrap items-center justify-between gap-1 mb-1">
//                                 <div className="flex flex-wrap items-center gap-2">
//                                   <span className="text-xl font-extrabold text-[#D61F45] sm:text-2xl">
//                                     ₹{" "}
//                                     {isRentLike
//                                       ? formatPrice(property.rent).replace("₹ ", "")
//                                       : formatPrice(property.property_price).replace("₹ ", "")}
//                                   </span>

//                                   {isRentLike && (
//                                     <span className="text-sm text-[#64748B]">
//                                       /{property.rent_duration || "Per Month"}
//                                     </span>
//                                   )}

//                                   {property.property_category_type?.includes("Buy") &&
//                                     property.possession_status === "Ready To Move" && (
//                                       <button
//                                         type="button"
//                                         onClick={() => handleContactClick(property)}
//                                         className="flex items-center gap-1.5 px-3 py-1.5 text-white bg-[#D61F45] rounded-full shadow-sm hover:bg-[#B91C3C] transition-colors cursor-pointer sm:px-4"
//                                       >
//                                         <MdApartment className="text-base text-white" />
//                                         <span className="text-xs font-semibold whitespace-nowrap">
//                                           Get Best Deal
//                                         </span>
//                                       </button>
//                                     )}
//                                 </div>

//                                 <div className="text-sm font-medium whitespace-nowrap">
//                                   {isRentLike && (
//                                     <>
//                                       <span className="text-[#64748B]">Deposit:</span>
//                                       <span className="ml-1 font-semibold text-[#172033]">
//                                         ₹{" "}
//                                         {property.custom_deposit_amount?.toLocaleString("en-IN")}
//                                       </span>
//                                     </>
//                                   )}
//                                   {property.property_category_type?.includes("Buy") &&
//                                     property.possession_status !== "Ready To Move" &&
//                                     property.possession_date && (
//                                       <>
//                                         <span className="text-[#64748B]">Possession:</span>
//                                         <span className="ml-1 font-semibold text-[#172033]">
//                                           {new Date(property.possession_date).toLocaleDateString("en-IN")}
//                                         </span>
//                                       </>
//                                     )}
//                                 </div>
//                               </div>

//                               {/* Features Row */}
//                               <div className="grid grid-cols-3 py-3 border-t border-b border-[#E2E8F0] gap-x-0.5">
//                                 <div className="flex items-center gap-1 px-0.5 min-w-0">
//                                   <MdApartment className="text-[18px] text-[#1E3A5F] flex-shrink-0" />
//                                   <div className="flex flex-col justify-center min-w-0">
//                                     <p className="m-0 text-xs sm:text-[13px] font-semibold leading-4 truncate text-[#172033]">
//                                       {property.building_type === "Commercial"
//                                         ? property.property_type === "Office"
//                                           ? "Office Space"
//                                           : property.property_type === "Retail"
//                                             ? "Retail Space"
//                                             : property.property_type
//                                         : property.property_category_type?.includes("PG")
//                                           ? `${property.bathroom || 0} Bathrooms`
//                                           : property.bhk_type}
//                                     </p>
//                                     <p className="m-0 text-[10px] leading-4 text-[#64748B] truncate">
//                                       {property.building_type === "Commercial"
//                                         ? "Property Type"
//                                         : property.property_category_type?.includes("PG")
//                                           ? "Bathrooms"
//                                           : property.property_type}
//                                     </p>
//                                   </div>
//                                 </div>

//                                 <div className="flex items-center gap-1 px-0.5 border-l border-[#E2E8F0] min-w-0">
//                                   {property.property_category_type?.includes("PG") ? (
//                                     <FaUser className="text-[16px] text-[#1E3A5F] flex-shrink-0" />
//                                   ) : (
//                                     <FaBath className="text-[16px] text-[#1E3A5F] flex-shrink-0" />
//                                   )}
//                                   <div className="flex flex-col justify-center min-w-0">
//                                     <p className="m-0 text-xs sm:text-[13px] font-semibold leading-4 truncate text-[#172033]">
//                                       {property.property_category_type?.includes("PG")
//                                         ? property.available_for
//                                         : `${property.bathroom || 0} Baths`}
//                                     </p>
//                                     <p className="m-0 text-[10px] leading-4 text-[#64748B] truncate">
//                                       {property.property_category_type?.includes("PG")
//                                         ? "Available For"
//                                         : "Bathrooms"}
//                                     </p>
//                                   </div>
//                                 </div>

//                                 <div className="flex items-center gap-1 px-0.5 border-l border-[#E2E8F0] min-w-0">
//                                   <RiRuler2Line className="text-[18px] text-[#1E3A5F] flex-shrink-0" />
//                                   <div className="flex flex-col justify-center min-w-0">
//                                     <p className="m-0 text-xs sm:text-[13px] font-semibold leading-4 truncate text-[#172033]">
//                                       {property.area} {property.area_in}
//                                     </p>
//                                     <p className="m-0 text-[10px] leading-4 text-[#64748B] truncate">
//                                       Built Up Area
//                                     </p>
//                                   </div>
//                                 </div>
//                               </div>

//                               <hr className="my-1 border-[#E2E8F0]" />

//                               {/* Posted By | Days | Distance | Share */}
//                               <div className="flex items-center justify-between gap-2 pt-1 pb-2 text-[12px] sm:text-[13px] text-[#64748B]">
//                                 <div className="flex items-center flex-wrap min-w-0 gap-x-1">
//                                   <div className="flex items-center min-w-0">
//                                     <AiOutlineClockCircle className="mr-1 text-[15px] text-[#64748B] flex-shrink-0" />
//                                     <span className="truncate">
//                                       Posted by {property.user_type || "Owner"}
//                                     </span>
//                                   </div>
//                                   <span className="mx-1 text-[#CBD5E1] sm:mx-2">•</span>
//                                   <span className="whitespace-nowrap">
//                                     {property.days_since_created
//                                       ? `${property.days_since_created} days ago`
//                                       : "Recently"}
//                                   </span>
//                                   {distance && (
//                                     <>
//                                       <span className="mx-1 text-[#CBD5E1] sm:mx-2">•</span>
//                                       <div className="flex items-center whitespace-nowrap">
//                                         <FaMapMarkerAlt className="mr-1 text-[#D61F45]" />
//                                         {distance} km from you
//                                       </div>
//                                     </>
//                                   )}
//                                 </div>
//                                 <FontAwesomeIcon
//                                   icon={faShareNodes}
//                                   className="ml-2 text-[17px] text-[#64748B] transition-colors cursor-pointer hover:text-[#1E3A5F] flex-shrink-0"
//                                   onClick={(e) => {
//                                     e.preventDefault();
//                                     e.stopPropagation();
//                                     openShareModal1(shareUrl, property._id);
//                                   }}
//                                 />
//                               </div>

//                               {/* Owner box — click opens contact details (the old Contact button) */}
//                               <div className="flex items-center pt-3 mt-auto">
//                                 <div
//                                   role="button"
//                                   tabIndex={0}
//                                   onClick={() => handleContactClick(property)}
//                                   onKeyDown={(e) => {
//                                     if (e.key === "Enter" || e.key === " ") {
//                                       e.preventDefault();
//                                       handleContactClick(property);
//                                     }
//                                   }}
//                                   className="flex items-center w-full gap-3 p-2.5 bg-[#F5F7FA] border border-[#E2E8F0] rounded-xl cursor-pointer transition-colors hover:border-[#D61F45]/40 hover:bg-[#FFF7F9] sm:gap-4"
//                                 >
//                                   <div className="flex items-center justify-center flex-shrink-0 w-9 h-9 overflow-hidden rounded-full ring-2 ring-white shadow bg-[#0F2747]/10 sm:w-10 sm:h-10">
//                                     {hasOwnerImage ? (
//                                       <>
//                                         <img
//                                           src={`${process.env.REACT_APP_API_URL}/media/${property.property_owner_image}`}
//                                           alt={property.connect_to_name || "Owner"}
//                                           className="object-cover w-full h-full rounded-full"
//                                           onError={(e) => {
//                                             e.target.style.display = "none";
//                                             e.target.nextSibling.style.display = "flex";
//                                           }}
//                                         />
//                                         <div className="items-center justify-center hidden w-full h-full">
//                                           <AiOutlineUser className="text-2xl text-[#0F2747]" />
//                                         </div>
//                                       </>
//                                     ) : (
//                                       <div className="flex items-center justify-center w-full h-full">
//                                         <AiOutlineUser className="text-2xl text-[#0F2747]" />
//                                       </div>
//                                     )}
//                                   </div>

//                                   <div className="flex items-center min-w-0">
//                                     <span
//                                       className="text-sm font-semibold text-[#172033] truncate whitespace-nowrap"
//                                       title={property.connect_to_name}
//                                     >
//                                       {property.connect_to_name || "Owner"}
//                                     </span>
//                                     <div className="w-px h-4 mx-3 bg-[#E2E8F0] sm:mx-4 flex-shrink-0"></div>
//                                     <span className="text-sm text-[#64748B] whitespace-nowrap">
//                                       {property.user_type || "Owner"}
//                                     </span>
//                                   </div>

//                                   <ChevronRight
//                                     size={18}
//                                     className="flex-shrink-0 ml-auto text-[#94A3B8]"
//                                   />
//                                 </div>
//                               </div>
//                             </div>
//                           </div>
//                         </div>
//                       );
//                     })
//                 ) : (
//                   <div className="text-center text-black">
//                     <p>No properties available at the moment.</p>
//                   </div>
//                 )}
//               </div>

//               {isContactModalOpen && selectedProperty && (
//                 <ContactDetails
//                   fullName={
//                     freeViewCount <= 0 && paidViewCount <= 0
//                       ? `****${selectedProperty.connect_to_name?.slice(-1) || "N/A"}`
//                       : selectedProperty.connect_to_name || "N/A"
//                   }
//                   mobile={
//                     freeViewCount <= 0 && paidViewCount <= 0
//                       ? `*******${selectedProperty.connect_to_no?.slice(-3) || "000"}`
//                       : selectedProperty.connect_to_no || "N/A"
//                   }
//                   showUpgradePrompt={showUpgradePrompt}
//                   onClose={() => setIsContactModalOpen(false)}
//                 />
//               )}

//               {/* Pagination */}
//               {totalPages > 1 && (
//                 <div className="flex items-center justify-center gap-2 mt-4">
//                   <button
//                     onClick={() =>
//                       setCurrentPage((prev) => Math.max(prev - 1, 1))
//                     }
//                     disabled={currentPage === 1}
//                     className={`w-8 h-8 flex items-center justify-center rounded-full border-2 border-gray-300
//           ${currentPage === 1 ? "opacity-50 cursor-not-allowed" : ""}`}
//                   >
//                     <MdOutlineNavigateBefore className="text-xl text-gray-700" />
//                   </button>

//                   {getPaginationRange().map((page, index) => (
//                     <button
//                       key={index}
//                       onClick={() =>
//                         typeof page === "number" && setCurrentPage(page)
//                       }
//                       className={`px-3 py-1 text-sm transition-colors ${currentPage === page
//                         ? "rounded-full my-border w-8 h-8 flex items-center justify-center font-normal"
//                         : "text-gray-700"
//                         }`}
//                     >
//                       {page}
//                     </button>
//                   ))}

//                   <button
//                     onClick={() =>
//                       setCurrentPage((prev) => Math.min(prev + 1, totalPages))
//                     }
//                     disabled={currentPage === totalPages}
//                     className={`w-8 h-8 flex items-center justify-center rounded-full border-2 border-gray-300
//           ${currentPage === totalPages ? "opacity-50 cursor-not-allowed" : ""}`}
//                   >
//                     <MdOutlineNavigateNext className="text-xl text-gray-700" />
//                   </button>
//                 </div>
//               )}
//             </div>

//             {/* ============ MODIFIED: RIGHT SECTION — GOOGLE MAP (~46%) ============
//                 BUG FIXED: this className used to read `lg:w-[560px]]` — a stray second
//                 "]" — which is not a valid Tailwind arbitrary value, so NO class was
//                 generated at all and the map silently fell back to md:w-1/2.
//                 Now an explicit `lg:w-[46%]` (with `lg:flex-none` so flex can't shrink
//                 it), which is the width the reference calls for.
//                 sticky + h-screen are unchanged, so the map stays in view while the
//                 list scrolls. MapContainer, TileLayer, every Marker, Popup and
//                 price label inside are untouched. */}
//             <div className="flex sticky top-0 w-full sm:w-3/4 md:w-1/2 lg:w-[46%] lg:flex-none h-screen overflow-hidden bg-white border border-[#F1D9DF] rounded-2xl shadow-[0_2px_14px_rgba(17,24,39,0.05)]">
//               {loading ? (
//                 <p>Loading properties...</p>
//               ) : (
//                 <MapContainer
//                   center={getMapCenter()}
//                   zoom={12}
//                   scrollWheelZoom={false}
//                   style={{ width: "100%", height: "100%" }}
//                 >
//                   <ScrollWheelZoomOnHover />
//                   <TileLayer url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}" />
//                   {properties
//                     .filter((property) => {
//                       const lat = Number(property.latitude);
//                       const lng = Number(property.longitude);

//                       return Number.isFinite(lat) && Number.isFinite(lng);
//                     })
//                     .map((property) => (
//                       <Marker
//                         key={property._id}
//                         position={[
//                           Number(property.latitude),
//                           Number(property.longitude),
//                         ]}
//                         icon={createCustomIcon(
//                           property,
//                           property._id === activePropertyId ||
//                           property._id === hoveredPropertyId,
//                         )}
//                         eventHandlers={{
//                           mouseover: () => setHoveredPropertyId(property._id),
//                           mouseout: () => setHoveredPropertyId(null),
//                         }}
//                       >
//                         <Popup>
//                           <div className="w-full sm:w-[300px] relative">
//                             {/* Heart Button */}
//                             <button
//                               className="absolute z-10 top-2 right-2"
//                               onClick={(e) => {
//                                 e.preventDefault();
//                                 if (property.is_favorite) {
//                                   removeFromFavorites(property.favorite_id);
//                                 } else {
//                                   addToFavorites(property._id);
//                                 }
//                               }}
//                             >
//                               <Heart
//                                 size={18}
//                                 color={property.is_favorite ? "red" : "white"}
//                                 fill={property.is_favorite ? "red" : "white"}
//                               />
//                             </button>

//                             {/* Slider Implementation */}
//                             <div className="relative">
//                               <img
//                                 src={
//                                   propertyImages[currentIndex]?.image
//                                     ? `${process.env.REACT_APP_API_URL}${propertyImages[currentIndex]?.image}`
//                                     : `${property.cover_image}`
//                                 }
//                                 alt={`Property Image ${currentIndex + 1}`}
//                                 className="w-full h-[200px] object-cover"
//                               />
//                               <button
//                                 onClick={(e) => {
//                                   e.stopPropagation();
//                                   handlePrev();
//                                 }}
//                                 className="absolute p-1 transform -translate-y-1/2 bg-white rounded top-1/2 left-1 pe-2"
//                               >
//                                 <b>&#x3008;</b>
//                               </button>
//                               <button
//                                 onClick={(e) => {
//                                   e.stopPropagation();
//                                   handleNext();
//                                 }}
//                                 className="absolute p-1 transform -translate-y-1/2 bg-white rounded top-1/2 right-1 ps-2"
//                               >
//                                 <b>&#x232A;</b>
//                               </button>
//                             </div>

//                             {/* Property Info */}
//                             <div className="px-2">
//                               <div className="flex items-center justify-between text-lg font-semibold text-black">
//                                 <div className="flex items-center">
//                                   <BiRupee className="mr-1 text-black bg-white" />
//                                   <span>
//                                     {property.property_category_type === "Rent"
//                                       ? formatPrice(property.rent)
//                                       : formatPrice(property.property_price)}
//                                   </span>
//                                 </div>
//                                 <Link
//                                   key={property._id}
//                                   to={`/propertydetails/${property._id}`}
//                                   className="block no-underline bg-white border-2 rounded-lg hover:no-underline"
//                                 >
//                                   <button className="flex items-center text-white rounded-full btn btn-secondary">
//                                     <b>
//                                       <AiOutlineInfo />
//                                     </b>
//                                   </button>
//                                 </Link>
//                               </div>
//                               <div className="text-sm text-gray-600">
//                                 <p className="m-0">
//                                   <strong>{property.bhk_type}</strong> |{" "}
//                                   {property.city_name} | {property.area_sq} sq ft
//                                 </p>
//                                 <p className="m-0">{property.address}</p>
//                               </div>
//                             </div>
//                           </div>
//                         </Popup>
//                       </Marker>
//                     ))}
//                 </MapContainer>
//               )}
//             </div>
//           </div>
//         </div>
//       </div>

//       {isShareModalOpen && (
//         <div className="absolute right-0 z-50">
//           <ShareModal
//             currentShareUrl={currentShareUrl}
//             closeShareModal={handleCloseShareModal}
//             copyLink={() => {
//               const url = currentShareUrl;

//               if (navigator.clipboard && window.isSecureContext) {
//                 navigator.clipboard
//                   .writeText(url)
//                   .then(() => alert("Link copied!"))
//                   .catch((err) => {
//                     console.error(err);
//                     fallbackCopyTextToClipboard(url);
//                   });
//               } else {
//                 fallbackCopyTextToClipboard(url);
//               }

//               function fallbackCopyTextToClipboard(text) {
//                 const textArea = document.createElement("textarea");
//                 textArea.value = text;
//                 textArea.style.position = "fixed";
//                 textArea.style.left = "-9999px";
//                 document.body.appendChild(textArea);
//                 textArea.focus();
//                 textArea.select();

//                 try {
//                   const successful = document.execCommand("copy");
//                   alert(successful ? "Link copied!" : "Copy failed");
//                 } catch (err) {
//                   console.error("Fallback: Could not copy text: ", err);
//                   alert("Copy failed");
//                 }

//                 document.body.removeChild(textArea);
//               }
//             }}
//           />
//         </div>
//       )}

//       <Login1
//         isOpen={isLoginModalOpen}
//         onClose={() => setIsLoginModalOpen(false)}
//         onSwitchToSignUp={() => {
//           setIsLoginModalOpen(false);
//           setIsSignUpModalOpen(true);
//         }}
//       />
//       <SignUp1
//         isOpen={isSignUpModalOpen}
//         onClose={() => setIsSignUpModalOpen(false)}
//         onSwitchToLogin={() => {
//           setIsSignUpModalOpen(false);
//           setIsLoginModalOpen(true);
//         }}
//       />
//     </>
//   );
// };
// export default AdvisorDashboard;



// ====33333=======================================



import React, { useState, useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { IoClose } from "react-icons/io5";
import { MapContainer, TileLayer, Marker, Popup, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import L from "leaflet";
import { FaRegHeart, FaHeart } from "react-icons/fa";
import { BiRupee } from "react-icons/bi";
import { AiOutlineInfo } from "react-icons/ai";
import axios from "axios";
import { useLocation } from "react-router-dom";
import { Link } from "react-router-dom";
import { RiArrowDropDownLine, RiRuler2Line } from "react-icons/ri";
import { MdOutlineNavigateBefore, MdOutlineNavigateNext, MdApartment } from "react-icons/md";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import { faShareNodes, faUserCircle } from "@fortawesome/free-solid-svg-icons";
import { AiOutlineUser, AiOutlineClockCircle } from "react-icons/ai";
import { MdOutlineBedroomParent } from "react-icons/md";
import { FaMapMarkerAlt } from "react-icons/fa";
import { BiArea } from "react-icons/bi";
import { FaRupeeSign, FaBath, FaUser, FaWhatsapp, FaPhone } from "react-icons/fa";
import { faChair } from "@fortawesome/free-solid-svg-icons";
import { PiShareNetworkLight } from "react-icons/pi";
import { ShareNetwork } from "@phosphor-icons/react";
import { PiCubeFocus } from "react-icons/pi";
import ShareModal from "../containers/ShareModal";
import Slider from "react-slick";
import {
  Heart,
  Building2,
  // NEW (UI only): icons for the redesigned filter pills.
  ArrowUpDown,
  ShieldCheck,
  Home,
  LayoutGrid,
  IndianRupee,
  Sofa,
  BedDouble,
  UserRound,
  HardHat,
  Sparkles,
  Bath,
  Compass,
  Image as ImageIcon,
  Video as VideoIcon,
  Ruler,
  Users,
  CalendarDays,
  UserCheck,
  Bed,
  TrendingUp,
  Map as MapIcon,
  Briefcase,
  Store,
  Factory,
  SlidersHorizontal,
  // NEW (UI only): icons for the redesigned property card.
  KeyRound,
  Crown,
  Images,
} from "lucide-react";
import { toast } from "react-toastify";
import { useCity } from "./SearchContext";
import Login1 from "../auth/Login1";
import SignUp1 from "../auth/SignUp1";
import ContactDetails from "../containers/ContactDetails";
import { FaPhoneAlt } from "react-icons/fa";
import { getResultsTitle } from "./getResultsTitle";
const userLocation = JSON.parse(sessionStorage.getItem("userLocation"));
function calculateDistance(lat1, lon1, lat2, lon2) {
  const R = 6371;
  const dLat = (lat2 - lat1) * (Math.PI / 180);
  const dLon = (lon2 - lon1) * (Math.PI / 180);
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(lat1 * (Math.PI / 180)) *
    Math.cos(lat2 * (Math.PI / 180)) *
    Math.sin(dLon / 2) *
    Math.sin(dLon / 2);
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  return R * c;
}

/**
 * Enables Leaflet's scroll-wheel zoom ONLY while the cursor is over the
 * map container, and disables it as soon as the cursor leaves — so the
 * page scrolls normally everywhere else. No UI/markers/popups/controls
 * are affected; this only toggles the wheel-zoom interaction handler.
 */
function ScrollWheelZoomOnHover() {
  const map = useMap();

  useEffect(() => {
    if (!map) return;

    // Start disabled so page scroll works by default
    map.scrollWheelZoom.disable();

    const container = map.getContainer();

    const enableZoom = () => map.scrollWheelZoom.enable();
    const disableZoom = () => map.scrollWheelZoom.disable();

    container.addEventListener("mouseenter", enableZoom);
    container.addEventListener("mouseleave", disableZoom);

    return () => {
      container.removeEventListener("mouseenter", enableZoom);
      container.removeEventListener("mouseleave", disableZoom);
      map.scrollWheelZoom.disable();
    };
  }, [map]);

  return null;
}

const AdvisorDashboard = () => {
  const [hoveredPropertyId, setHoveredPropertyId] = useState(null);
  const [squareFtDropdownOpen, setSquareFtDropdownOpen] = useState(false);
  const [sortBy, setSortBy] = useState("");
  const [verifiedOnly, setVerifiedOnly] = useState(false);
  const [appliedSortBy, setAppliedSortBy] = useState("");
  const [appliedVerifiedOnly, setAppliedVerifiedOnly] = useState(false);
  const location = useLocation();
  const [properties, setProperties] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [isFavorited, setIsFavorited] = useState(false);
  const queryParams = new URLSearchParams(location.search);
  const cityFromState = location.state?.cityName || "";
  const label = queryParams.get("label");
  const [search, setSearch] = useState("");
  const [propertyType, setPropertyType] = useState("");
  const [bhkType, setBhkType] = useState("");
  const [furnishedStatus, setFurnishedStatus] = useState("");
  const [minSquareFt, setMinSquareFt] = useState("");
  const [maxSquareFt, setMaxSquareFt] = useState("");
  const [filtersApplied, setFiltersApplied] = useState(false);
  const [activePropertyId, setActivePropertyId] = useState(null);
  const [currentShareUrl, setCurrentShareUrl] = useState("");
  const [isShareModalOpen, setIsShareModalOpen] = useState(false);
  const [activeShareId, setActiveShareId] = useState(null);
  const accessToken = sessionStorage.getItem("accessToken");
  const [activeIndexes, setActiveIndexes] = useState({});
  const { searchCity, setSearchCity } = useCity();
  const [currentPage, setCurrentPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [totalResults, setTotalResults] = useState(0);
  const itemsPerPage = 10;
  const [priceDropdownOpen, setPriceDropdownOpen] = useState(false);
  const [minPrice, setMinPrice] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [currentIndex, setCurrentIndex] = useState(0);
  const [propertyImages, setPropertyImages] = useState([]);
  // Modal open states
  const [postedBy, setPostedBy] = useState("");
  const [isLoginModalOpen, setIsLoginModalOpen] = useState(false);
  const [isSignUpModalOpen, setIsSignUpModalOpen] = useState(false);
  const toggleSquareFtDropdown = () => {
    setSquareFtDropdownOpen((prev) => !prev);
  };

  const [constructionStatus, setConstructionStatus] = useState([]);
  const [constructionOpen, setConstructionOpen] = useState(false);
  const [amenitiesList, setAmenitiesList] = useState([]);
  const [selectedAmenities, setSelectedAmenities] = useState([]);
  const [amenitiesOpen, setAmenitiesOpen] = useState(false);
  const [bathrooms, setBathrooms] = useState("");
  const [facing, setFacing] = useState("");
  const [withPhoto, setWithPhoto] = useState("");
  const [withVideos, setWithVideos] = useState("");
  const [areaIn, setAreaIn] = useState("sq.ft");
  const [sharingType, setSharingType] = useState([]);
  const [availableFrom, setAvailableFrom] = useState([]);

  const [sharingTypeOpen, setSharingTypeOpen] = useState(false);
  const [availableFromOpen, setAvailableFromOpen] = useState(false);
  const [availableFor, setAvailableFor] = useState([]);
  const [availableForOpen, setAvailableForOpen] = useState(false);
  const [capacity, setCapacity] = useState([]);
  const [capacityOpen, setCapacityOpen] = useState(false);
  const [investmentOptions, setInvestmentOptions] = useState([]);
  const [purchaseType, setPurchaseType] = useState("");
  const [investmentOpen, setInvestmentOpen] = useState(false);

  const [plotLandTypes, setPlotLandTypes] = useState([]);
  const [plotLandOpen, setPlotLandOpen] = useState(false);

  const [officeType, setOfficeType] = useState([]);
  const [retailType, setRetailType] = useState([]);
  const [otherCommercialType, setOtherCommercialType] = useState([]);

  const [officeTypeOpen, setOfficeTypeOpen] = useState(false);
  const [retailTypeOpen, setRetailTypeOpen] = useState(false);
  const [otherCommercialOpen, setOtherCommercialOpen] = useState(false);

  const [selectedProperty, setSelectedProperty] = useState(null);
  const [isContactModalOpen, setIsContactModalOpen] = useState(false);

  const [buildingType, setBuildingType] = useState("");
  const [propertyType2, setPropertyType2] = useState([]);
  const [mode, setMode] = useState("search");
  const [propertyTypeOpen, setPropertyTypeOpen] = useState(false);
  const propertyTypeButtonRef = useRef(null);
  //Property Portal
  const [propertyTypeDropdownPos, setPropertyTypeDropdownPos] = useState({
    top: 0,
    left: 0,
    width: 260,
  });
  // Budget Portal
  const budgetButtonRef = useRef(null);

  const [budgetDropdownPos, setBudgetDropdownPos] = useState({
    top: 0,
    left: 0,
    width: 260,
  });
  //Construction Portal
  const constructionButtonRef = useRef(null);

  const [constructionDropdownPos, setConstructionDropdownPos] = useState({
    top: 0,
    left: 0,
    width: 260,
  });
  //Amenities Portal
  const amenitiesButtonRef = useRef(null);
  const [amenitiesDropdownPos, setAmenitiesDropdownPos] = useState({
    top: 0,
    left: 0,
    width: 260,
  });
  //Area Portal
  const areaButtonRef = useRef(null);
  const [areaDropdownPos, setAreaDropdownPos] = useState({
    top: 0,
    left: 0,
    width: 260,
  });
  //Sharing Type Portal
  const sharingTypeButtonRef = useRef(null);
  const [sharingTypeDropdownPos, setSharingTypeDropdownPos] = useState({
    top: 0,
    left: 0,
    width: 260,
  });
  //Available Portal
  const availableFromButtonRef = useRef(null);
  const [availableFromDropdownPos, setAvailableFromDropdownPos] = useState({
    top: 0,
    left: 0,
    width: 260,
  });
  //Available for Portal
  const availableForButtonRef = useRef(null);
  const [availableForDropdownPos, setAvailableForDropdownPos] = useState({
    top: 0,
    left: 0,
    width: 260,
  });
  //Capacity Portal
  const capacityButtonRef = useRef(null);
  const [capacityDropdownPos, setCapacityDropdownPos] = useState({
    top: 0,
    left: 0,
    width: 260,
  });
  //Invesment Portal
  const investmentButtonRef = useRef(null);
  const [investmentDropdownPos, setInvestmentDropdownPos] = useState({
    top: 0,
    left: 0,
    width: 260,
  });
  //Plot Land Type
  const plotLandButtonRef = useRef(null);
  const [plotLandDropdownPos, setPlotLandDropdownPos] = useState({
    top: 0,
    left: 0,
    width: 0,
  });
  //Office Type
  const officeTypeButtonRef = useRef(null);
  const [officeTypeDropdownPos, setOfficeTypeDropdownPos] = useState({
    top: 0,
    left: 0,
    width: 0,
  });
  //Retail Type
  const retailTypeButtonRef = useRef(null);
  const [retailTypeDropdownPos, setRetailTypeDropdownPos] = useState({
    top: 0,
    left: 0,
    width: 0,
  });
  //Other Commercial Type
  const otherCommercialButtonRef = useRef(null);
  const [otherCommercialDropdownPos, setOtherCommercialDropdownPos] = useState({
    top: 0,
    left: 0,
    width: 0,
  });

  const [freeViewCount, setFreeViewCount] = useState(0);
  const [paidViewCount, setPaidViewCount] = useState(0);
  const [showUpgradePrompt, setShowUpgradePrompt] = useState(false);

  const officeTypeOptions = [
    "Ready to move office space",
    "Bare shell office space",
    "Co-working office space",
  ];

  const retailTypeOptions = [
    "Mall",
    "Commercial Project",
    "Residential Project",
    "Retail Complex/Building",
    "Market/High Street",
  ];

  const otherCommercialOptions = [
    "Factory",
    "Ware House",
    "Hotel Resorts",
    "Guest-House/Banquet-Halls",
    "Cold Storage",
    "Manufacturing",
    "Others",
  ];

  const commercialPropertyOptions = [
    "Ready to move office space",
    "Bare shell office space",
    "Ware House",
    "Factory",
    "Hotel/Resorts",
    "Others",
    "Plot/Land",
    "Cold Storage",
    "Manufacturing",
    "Guest-House/Banquet-Halls",
    "Retail", // important
  ];

  const plotLandOptions = [
    "Commercial Land/Inst. Land",
    "Industrial Lands/Plots",
    "Agricultural/Farm Land",
  ];

  const investmentOptionsList = [
    "Pre-leased Spaces",
    "Restaurants",
    "SCO Plots",
    "Business Center",
    "Food Court",
    "Multiplex",
    "Co-working",
    "Corner Shop",
    "Main Road Shop"
  ];

  const purchaseTypeOptions = ["Resale", "New bookings"];

  const priceOptions = [
    500000,
    1000000,
    1500000,
    2000000,
    2500000,
    3000000,
    3500000,
    4000000,
    4500000,
    5000000,
    5500000,
    6000000,
    6500000,
    7000000,
    7500000,
    8000000,
    8500000,
    9000000,
    9500000,
    10000000,
    12500000,
    15000000,
    17500000,
    20000000,
    25000000,
    30000000,
    40000000,
    50000000,
    75000000,
    100000000,
    150000000,
    200000000,
    250000000,
    300000000,
    400000000,
    500000000,
    600000000,
    700000000,
    750000000,
    900000000,
    1000000000,
    1500000000,
    2000000000,
    2500000000,
    3000000000,
    4000000000,
    5000000000,
    6000000000,
    7000000000,
    7500000000,
    9000000000,
    10000000000,
  ];

  const rentPriceOptions = [
    5000,
    6000,
    7000,
    8000,
    9000,
    10000,
    15000,
    20000,
    25000,
    30000,
    40000,
    50000,
    60000,
    70000,
    80000,
    90000,
    100000,
    200000,
    300000,
    400000,
    500000,
    600000,
    700000,
    800000,
    900000,
    1000000,
  ];

  const pgPriceOptions = [
    5000,
    6000,
    7000,
    8000,
    9000,
    10000,
    15000,
    20000,
    25000,
    30000,
    40000,
    50000,
    60000,
    70000,
    80000,
    90000,
    100000,
    200000,
    300000,
    400000,
    500000,
    600000,
    700000,
    800000,
    900000,
    1000000,
  ];

  const budgetOptions =
    propertyType === "Rent"
      ? rentPriceOptions
      : propertyType === "PG/Co-living"
        ? pgPriceOptions
        : priceOptions;


  const areaUnits = [
    "sq.ft",
    "sq.yards",
    "sq.m",
    "acre",
    "marla",
    "cents",
    "bigha",
    "kottah",
    "kanal",
    "grounds",
    "ares",
    "biswa",
    "guntha",
    "aankadam",
    "hectares",
    "rood",
    "chataks",
    "perch",
  ];

  const getTimeAgo = (dateString) => {
    if (!dateString) return "";

    const now = new Date();
    const created = new Date(dateString);

    const diffMs = now - created;

    const minutes = Math.floor(diffMs / (1000 * 60));
    const hours = Math.floor(diffMs / (1000 * 60 * 60));
    const days = Math.floor(diffMs / (1000 * 60 * 60 * 24));

    if (minutes < 60) {
      return `${minutes} min ago`;
    }

    if (hours < 24) {
      return `${hours} hr${hours > 1 ? "s" : ""} ago`;
    }

    if (days < 30) {
      return `${days} day${days > 1 ? "s" : ""} ago`;
    }

    const months = Math.floor(days / 30);

    if (months < 12) {
      return `${months} month${months > 1 ? "s" : ""} ago`;
    }

    const years = Math.floor(months / 12);

    return `${years} year${years > 1 ? "s" : ""} ago`;
  };
  const getCategoryBadge = (property) => {
    const category = (property.property_category_type || "")
      .trim()
      .toLowerCase();

    const building = (property.building_type || "")
      .trim()
      .toLowerCase();

    let badgeText = "";
    const badgeColor = "bg-[#D61F45]";

    // Commercial Buy
    if (
      building.includes("commercial") &&
      (category.includes("buy") || category.includes("sale"))
    ) {
      badgeText = "COMMERCIAL BUY";
    }

    // Commercial Lease
    else if (
      building.includes("commercial") &&
      (category.includes("rent") || category.includes("lease"))
    ) {
      badgeText = "COMMERCIAL LEASE";
    }

    // Residential Buy
    else if (
      building.includes("residential") &&
      (category.includes("buy") || category.includes("sale"))
    ) {
      badgeText = "FOR BUY";
    }

    // Residential Rent
    else if (
      building.includes("residential") &&
      (category.includes("rent") || category.includes("lease"))
    ) {
      badgeText = "FOR RENT";
    }

    // PG / Co-Living
    else if (
      category.includes("pg") ||
      category.includes("co-living") ||
      category.includes("co living") ||
      category.includes("coliving")
    ) {
      badgeText = "PG / CO-LIVING";
    }

    return {
      badgeText,
      badgeColor,
    };
  };
  // NEW (UI only): picks a card icon from the badge text that
  // getCategoryBadge() already returns. Derived from real data --
  // no new field and no hardcoded category.
  const getCategoryIcon = (badgeText = "") => {
    const t = badgeText.toUpperCase();
    if (t.includes("COMMERCIAL")) return Building2;
    if (t.includes("PG") || t.includes("CO-LIVING")) return Users;
    if (t.includes("RENT") || t.includes("LEASE")) return KeyRound;
    return Home;
  };

  const DEFAULT_CENTER = [18.5204, 73.8567];
  const getMapCenter = () => {
    const firstValid = properties.find((property) => {
      const lat = Number(property.latitude);
      const lng = Number(property.longitude);

      return Number.isFinite(lat) && Number.isFinite(lng);
    });

    if (firstValid) {
      return [Number(firstValid.latitude), Number(firstValid.longitude)];
    }

    return DEFAULT_CENTER;
  };

  const formatPriceMinMax = (value) => {
    const num = Number(value);
    if (num >= 10000000)
      return (num / 10000000).toFixed(1).replace(/\.0$/, "") + " Cr";
    if (num >= 100000)
      return (num / 100000).toFixed(1).replace(/\.0$/, "") + " L";
    if (num >= 1000) return (num / 1000).toFixed(1).replace(/\.0$/, "") + " K";
    return num;
  };

  //  Add to favorites
  const addToFavorites = async (PropertyId) => {
    if (!accessToken) {
      toast.error("You must be logged in to perform this action");
      return;
    }

    try {
      const response = await axios.post(
        `${process.env.REACT_APP_API_URL}/cust_api/add_to_favorite`,
        {
          user_id: accessToken,
          property_id: PropertyId,
        },
      );
      loadProperties();
    } catch (error) {
      loadProperties();
      console.error("Error adding property to favorites:", error);
    }
  };

  //  Remove to favorites
  const removeFromFavorites = async (favoriteId) => {
    const formData = new FormData();
    formData.append("favorite_id", favoriteId);

    try {
      const response = await axios.delete(
        `${process.env.REACT_APP_API_URL}/cust_api/remove_from_favorite`,
        { data: formData },
      );

      if (response.data.status === 1) {
        loadProperties();
      } else {
        loadProperties();
        console.error("Failed to remove:", response.data.message);
      }
    } catch (error) {
      console.error("Error unfavoriting:", error);
    }
  };

  const togglePriceDropdown = () => {
    setPriceDropdownOpen((prev) => !prev);
  };

  const handlePrev = () => {
    setCurrentIndex((prev) =>
      prev === 0 ? propertyImages.length - 1 : prev - 1,
    );
  };

  const handleNext = () => {
    setCurrentIndex((prev) =>
      prev === propertyImages.length - 1 ? 0 : prev + 1,
    );
  };

  const fetchAmenities = async () => {
    try {
      const formData = new FormData();

      const response = await axios.post(
        `${process.env.REACT_APP_API_URL}/cust_api/get_amenities`,
        formData,
      );

      if (response.data.status === 1) {
        setAmenitiesList(response.data.data);
      }
    } catch (error) {
      console.log("Amenities fetch failed", error);
    }
  };

  const toggleAmenity = (id) => {
    const value = String(id);

    setSelectedAmenities((prev) =>
      prev.includes(value)
        ? prev.filter((item) => item !== value)
        : [...prev, value],
    );
  };

  const togglePropertyType = (type) => {
    if (propertyType === "Commercial Lease" && buildingType === "Commercial") {
      // Single select behavior
      setPropertyType2([type]);
    } else {
      // Existing multi-select behavior
      setPropertyType2((prev) =>
        prev.includes(type)
          ? prev.filter((item) => item !== type)
          : [...prev, type],
      );
    }
  };

  const incrementBathrooms = () => {
    setBathrooms((prev) => {
      const current = parseInt(prev) || 0;
      return current < 20 ? String(current + 1) : prev;
    });
  };

  const decrementBathrooms = () => {
    setBathrooms((prev) => {
      const current = parseInt(prev) || 0;
      return current > 0 ? String(current - 1) : "";
    });
  };

  const handleBathroomInput = (e) => {
    const value = e.target.value;

    if (value === "") {
      setBathrooms("");
      return;
    }

    const numericValue = parseInt(value);

    if (!isNaN(numericValue) && numericValue >= 0 && numericValue <= 20) {
      setBathrooms(String(numericValue));
    }
  };

  useEffect(() => {
    if (label) {
      setPostedBy(label);
    }
  }, [label]);

  useEffect(() => {
    fetchAmenities();
  }, []);

  useEffect(() => {
    if (!label) return;

    if (label === "Buy" || label === "Rent") {
      setPropertyType(label);
      setBuildingType("Residential");
    } else if (label === "Commercial Buy" || label === "Commercial Lease") {
      setPropertyType(label);
      setBuildingType("Commercial");
    } else {
      setPropertyType(label);
    }
  }, [label]);
  useEffect(() => {
    setError(null);
    const style = document.createElement("style");
    style.innerHTML = `
      .leaflet-popup-content-wrapper {
        margin-bottom: 50px !important;
        padding: 0 !important;
      }
      
      .leaflet-popup-content {
        margin: 0 !important;
        padding: 0 !important;
      }

      .leaflet-container a.leaflet-popup-close-button {
        z-index: 1000;
        top: 5px !important;
        left: 10px;
        border: none;
        background-color: rgba(0, 0, 0, 0.6);
        color: white;
        cursor: pointer;
        border-radius: 50%;
      }

      .leaflet-container a.leaflet-popup-close-button:hover {
        background-color: rgba(0, 0, 0, 0.9);
        color: white;
      }

      .leaflet-container .leaflet-popup-heart-button {
        z-index: 1000;
        position: absolute;
        top: 5px;
        right: 10px;
        width: 26px;
        height: 24px;
        border: none;
        background-color: rgba(0, 0, 0, 0.6);
        color: white;
        cursor: pointer;
        border-radius: 20%;
        display: flex;
        align-items: center;
        justify-content: center;
        padding: 1px;
      }

      .leaflet-container .leaflet-popup-heart-button:hover {
        background-color: rgba(0, 0, 0, 0.9);
        color: white;
      }

      .custom-marker.active .marker-wrapper .price-tooltip{
         background-color: green;
      }
      
      .marker-wrapper {
        position: relative;
        display: flex;
        justify-content: center;
        align-items: center;
      }

      .price-tooltip {
  background: white;
  color: black;
  padding: 8px 12px;
  border-radius: 18px;
  font-weight: bold;
  font-size: 1.1rem;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.15);
  position: relative;
  text-align: center;
  white-space: nowrap;
  z-index: 10;
}


      .price-tooltip:hover {
        background-color: gray;
        color: white;
      }

      .price-tooltip .pointer {
        position: absolute;
        bottom: -8px;
        left: 50%;
        transform: translateX(-50%);
        width: 0;
        height: 0;
        border-left: 8px solid transparent;
        border-right: 8px solid transparent;
        border-top: 8px solid white;
        background-color: lightgray;
      }
      

      .custom-marker {
        display: flex;
        align-items: center;
        justify-content: center;
      }
      input[type="number"]::-webkit-outer-spin-button,
      input[type="number"]::-webkit-inner-spin-button {
        -webkit-appearance: none;
        margin: 0;
      }

      input[type="number"] {
        -moz-appearance: textfield;
      }

      .custom-button {
        font-family: "Arial", sans-serif;
        font-size: 1.5rem;
        background-color: #fff;
        padding: 0.5rem;
        text-align: center;
        cursor: pointer;
      }

      .custom-button:hover {
        background-color: #f0f0f0;
        color: #333;
      }
    `;
    document.head.appendChild(style);
  }, []);

  const loadProperties = async () => {
    try {
      setLoading(true);

      const formData = new FormData();

      formData.append("page", currentPage);
      formData.append("page_size", itemsPerPage);


      // Use selected Property Category when filters are applied.
      // Otherwise use the dashboard label.
      const selectedCategory = filtersApplied ? propertyType : label;

      if (selectedCategory === "Commercial Buy") {
        formData.append("property_category_type", "Buy");
        formData.append("building_type", "Commercial");
      } else if (selectedCategory === "Commercial Lease") {
        formData.append("property_category_type", "Rent");
        formData.append("building_type", "Commercial");
      } else if (selectedCategory === "Buy") {
        formData.append("property_category_type", "Buy");
        formData.append("building_type", "Residential");
      } else if (selectedCategory === "Rent") {
        formData.append("property_category_type", "Rent");
        formData.append("building_type", "Residential");
      } else if (selectedCategory === "PG/Co-living") {
        formData.append("property_category_type", "PG/Co-living");
      } else if (!filtersApplied && (postedBy || label)) {
        formData.append("user_type", postedBy || label);
      }

      const cityFromSession = sessionStorage.getItem("cityName");

      const cityToUse =
        searchCity && searchCity.trim() !== ""
          ? searchCity.trim()
          : cityFromState || cityFromSession || "";

      if (cityToUse) {
        formData.append("city_name", cityToUse);
      }
      if (appliedSortBy) {
        formData.append("sort_by", appliedSortBy); // newest | oldest | price_low | price_high
      }
      if (appliedVerifiedOnly) {
        formData.append("verified", true);
      }

      if (filtersApplied) {
        if (search) {
          formData.append("search_keyword", search);
        }

        if (buildingType) {
          formData.append("building_type", buildingType);
        }

        if (
          propertyType === "Commercial Lease" &&
          buildingType === "Commercial"
        ) {
          const mapped = mapCommercialLeaseTypes({
            propertyType2,
            officeType,
            retailType,
            otherCommercialType,
            plotLandTypes,
          });

          if (mapped.property_type.length > 0) {
            formData.append("property_type", mapped.property_type.join(","));
          }

          if (mapped.office_type.length > 0) {
            formData.append("office_type", mapped.office_type.join(","));
          }

          if (mapped.sub_sub_property_type.length > 0) {
            formData.append(
              "sub_sub_property_type",
              mapped.sub_sub_property_type.join(","),
            );
          }
        }
        else if (propertyType === "Commercial Buy") {
          const mapped = mapCommercialTypes(propertyType2);

          if (mapped.property_type.length > 0) {
            formData.append("property_type", mapped.property_type.join(","));
          }

          if (mapped.office_type.length > 0) {
            formData.append("office_type", mapped.office_type.join(","));
          }

          if (mapped.sub_sub_property_type.length > 0) {
            formData.append(
              "sub_sub_property_type",
              mapped.sub_sub_property_type.join(","),
            );
          }
        }
        else {
          if (propertyType2.length > 0) {
            formData.append("property_type", propertyType2.join(","));
          }
        }

        if (bhkType) {
          formData.append("bhk_type", bhkType);
        }

        if (furnishedStatus) {
          formData.append("furnished_type", furnishedStatus);
        }

        if (minPrice) {
          formData.append("min_price", minPrice);
        }

        if (maxPrice) {
          formData.append("max_price", maxPrice);
        }

        if (minSquareFt) {
          formData.append("min_area", minSquareFt);
        }

        if (maxSquareFt) {
          formData.append("max_area", maxSquareFt);
        }

        if ((minSquareFt || maxSquareFt) && areaIn) {
          formData.append("area_in", areaIn);
        }

        if (constructionStatus.length > 0) {
          formData.append("construction_status", constructionStatus.join(","));
        }

        if (selectedAmenities.length > 0) {
          formData.append("amenities", selectedAmenities.join(","));
        }

        if (bathrooms) {
          formData.append("number_of_minimum_bathrooms", bathrooms);
        }

        if (facing) {
          formData.append("facing", facing);
        }

        if (withPhoto) {
          formData.append("with_photo", withPhoto);
        }

        if (withVideos) {
          formData.append("with_videos", withVideos);
        }

        if (availableFor.length > 0) {
          formData.append("available_for", availableFor.join(","));
        }

        if (sharingType.length > 0) {
          formData.append("sharing_type", sharingType.join(","));
        }

        if (availableFrom.length > 0) {
          formData.append("available_from", availableFrom.join(","));
        }

        if (capacity.length > 0) {
          formData.append("available_beds", mapCapacityToBeds(capacity));
        }

        if (investmentOptions.length > 0) {
          formData.append("investment_options", investmentOptions.join(","));
        }

        if (purchaseType) {
          formData.append("purchase_type", purchaseType);
        }
      }

      const response = await axios.post(
        `${process.env.REACT_APP_API_URL}/cust_api/filter_property`,
        formData,
        {
          headers: {
            "Content-Type": "multipart/form-data",
          },
        },
      );

      if (response.status === 200 && response.data.status === 1) {
        setProperties(response.data.data || []);
        setTotalPages(response.data.total_pages || 1);
        setTotalResults(response.data.total_count || 0);
        setError(null);
      }
      else {
        setProperties([]);
        setTotalPages(1);
        setTotalResults(0);
        setError("No properties available");
      }
    } catch (error) {
      console.error("Load Properties Error:", error);

      setProperties([]);
      setTotalPages(1);
      setTotalResults(0);
      setError("Failed to load properties.");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => {
    loadProperties();
  }, [label, currentPage, searchCity, filtersApplied, appliedSortBy, appliedVerifiedOnly]);

  const formatPrice = (price) => {
    if (price === null || price === undefined || price === "") return "";

    price = Number(price);

    const formatNumber = (num) => {
      return num % 1 === 0
        ? num.toFixed(0)
        : num.toFixed(2).replace(/\.?0+$/, "");
    };

    if (price >= 10000000) {
      return `₹ ${formatNumber(price / 10000000)} Cr`;
    } else if (price >= 100000) {
      return `₹ ${formatNumber(price / 100000)} L`;
    } else if (price >= 1000) {
      return `₹ ${formatNumber(price / 1000)} K`;
    } else {
      return `₹ ${price}`;
    }
  };

  const createCustomIcon = (property, isActive = false) => {
    let displayValue = "";
    if (property.property_category_type === "Buy" && property.property_price) {
      displayValue = formatPrice(property.property_price);
    } else if (property.property_category_type === "Rent" && property.rent) {
      displayValue = formatPrice(property.rent);
    }

    return L.divIcon({
      className: `custom-marker ${isActive ? "active" : ""}`,
      html: `
        <div class="marker-wrapper">
          <div class="price-tooltip">
            ${displayValue}
            <div class="pointer"></div>
          </div>
        </div>
      `,
      iconSize: [50, 60],
      iconAnchor: [25, 60],
    });
  };

  const handleButtonClick = async () => {
    if (filtersApplied) {
      setPropertyType("");
      setBuildingType("");
      setBhkType("");
      setFurnishedStatus("");
      setMinPrice("");
      setMaxPrice("");
      setMinSquareFt("");
      setMaxSquareFt("");
      setPostedBy("");
      setConstructionStatus([]);
      setSelectedAmenities([]);
      setBathrooms("");
      setFacing("");
      setWithPhoto("");
      setWithVideos("");
      setPropertyType2([]);
      setAvailableFor([]);
      setSharingType([]);
      setAvailableFrom([]);
      setCapacity([]);
      setInvestmentOptions([]);
      setPurchaseType("");

      setPlotLandTypes([]);

      // Reset Sort By & Verified (both selected and applied state)
      setSortBy("");
      setVerifiedOnly(false);
      setAppliedSortBy("");
      setAppliedVerifiedOnly(false);

      setPriceDropdownOpen(false);
      setSquareFtDropdownOpen(false);
      setAmenitiesOpen(false);

      setFiltersApplied(false);
      setMode("search");
      setCurrentPage(1);

      loadProperties();
    } else {
      // Lock in the currently selected Sort By & Verified values
      setAppliedSortBy(sortBy);
      setAppliedVerifiedOnly(verifiedOnly);

      setFiltersApplied(true);
      setMode("filter");
      setCurrentPage(1);

      loadProperties();
      setAreaIn("sq.ft");
    }
  };

  const toggleFavorite = async (propertyId) => {
    const userId = sessionStorage.getItem("accessToken");
    if (!userId) {
      alert("Please log in to save properties to your favorites.");
      return;
    }

    const data = { user_id: userId, property_id: propertyId };

    try {
      if (!isFavorited) {
        await axios.post(
          `${process.env.REACT_APP_API_URL}/cust_api/add_to_favorite`,
          data,
        );
        setIsFavorited(true);
        alert("Property has been saved to your favorites!");
      } else {
        await axios.post(
          `${process.env.REACT_APP_API_URL}/cust_api/remove_from_favorite`,
          data,
        );
        setIsFavorited(false);
        alert("Property has been removed from your favorites!");
      }
    } catch (error) {
      alert("Failed to update the property. Please try again.");
    }
  };

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, [currentPage]);

  const openShareModal1 = (url, propertyId) => {
    setCurrentShareUrl(url);
    setActiveShareId(propertyId);
    setIsShareModalOpen(true);
  };

  const handleCloseShareModal = () => {
    setIsShareModalOpen(false);
    setActiveShareId(null);
  };

  const handleSaveSearch = async () => {
    if (!accessToken) {
      toast.error("Please login first to save search.");
      setIsLoginModalOpen(true);
      return;
    }

    try {
      const propertyIds = [];
      const propertyNames = [];
      const propertyCategories = [];
      const buildingTypes = [];

      properties.forEach((prop) => {
        propertyIds.push(prop._id || "");
        propertyNames.push(prop.property_name || "");
        propertyCategories.push(prop.property_category_type || "");
        buildingTypes.push(prop.building_type || "");
      });

      const formData = new FormData();

      formData.append("user_id", accessToken);
      formData.append("property_id", propertyIds.join("|"));
      formData.append("property_name", propertyNames.join("|"));
      formData.append("property_category_type", propertyCategories.join("|"));
      formData.append("building_type", buildingTypes.join("|"));

      const cityFromSession = sessionStorage.getItem("cityName");

      formData.append("city_name", searchCity || cityFromSession || "");
      formData.append("search_keyword", search || "");

      if (
        propertyType === "Commercial Lease" &&
        buildingType === "Commercial"
      ) {
        const mapped = mapCommercialLeaseTypes({
          propertyType2,
          officeType,
          retailType,
          otherCommercialType,
          plotLandTypes,
        });

        if (mapped.property_type.length)
          formData.append("property_type", mapped.property_type.join(","));

        if (mapped.office_type.length)
          formData.append("office_type", mapped.office_type.join(","));

        if (mapped.sub_sub_property_type.length)
          formData.append(
            "sub_sub_property_type",
            mapped.sub_sub_property_type.join(","),
          );
      } else if (propertyType === "Commercial Buy") {
        const mapped = mapCommercialTypes(propertyType2);

        if (mapped.property_type.length)
          formData.append("property_type", mapped.property_type.join(","));

        if (mapped.office_type.length)
          formData.append("office_type", mapped.office_type.join(","));

        if (mapped.sub_sub_property_type.length)
          formData.append(
            "sub_sub_property_type",
            mapped.sub_sub_property_type.join(","),
          );
      } else {
        if (propertyType2.length > 0) {
          formData.append("property_type", propertyType2.join(","));
        }
      }

      if (bhkType) formData.append("bhk_type", bhkType);
      if (furnishedStatus) formData.append("furnished_type", furnishedStatus);
      if (minPrice) formData.append("min_price", minPrice);
      if (maxPrice) formData.append("max_price", maxPrice);
      if (minSquareFt) formData.append("min_area", minSquareFt);
      if (maxSquareFt) formData.append("max_area", maxSquareFt);
      if (areaIn) formData.append("area_in", areaIn);
      if (postedBy) formData.append("user_type", postedBy);

      if (constructionStatus.length > 0) {
        formData.append("construction_status", constructionStatus.join(","));
      }

      if (selectedAmenities.length > 0) {
        formData.append("amenities", selectedAmenities.join(","));
      }

      if (bathrooms) formData.append("no_of_bathrooms", bathrooms);
      if (facing) formData.append("facing", facing);
      if (withPhoto) formData.append("with_photo", withPhoto);
      if (withVideos) formData.append("with_videos", withVideos);

      if (availableFor.length > 0) {
        formData.append("available_for", availableFor.join(","));
      }

      if (sharingType.length > 0) {
        formData.append("sharing_type", sharingType.join(","));
      }

      if (availableFrom.length > 0) {
        formData.append("available_from", availableFrom.join(","));
      }

      if (capacity.length > 0) {
        formData.append("available_beds", mapCapacityToBeds(capacity));
      }

      if (investmentOptions.length > 0) {
        formData.append("investment_options", investmentOptions.join(","));
      }

      if (purchaseType) {
        formData.append("purchase_type", purchaseType);
      }

      const response = await fetch(
        `${process.env.REACT_APP_API_URL}/cust_api/add_save_search_property`,
        {
          method: "POST",
          body: formData,
        },
      );

      const result = await response.json();

      if (response.ok && result.status === 1) {
        toast.success("Search saved successfully!");
      } else {
        toast.error(result.message || "Failed to save search.");
      }
    } catch (error) {
      console.error("Save Search Error:", error);
      toast.error("Something went wrong.");
    }
  };

  const shouldShowFacingFilter = () => {
    return propertyType2.includes("Plot/Land");
  };

  const getFilteredPropertyTypes = () => {
    if (propertyType === "Commercial Lease" && buildingType === "Commercial") {
      return [
        "Office Space",
        "Retail Shops/Showrooms",
        "Other Commercial spaces",
        "Plot/Land",
      ];
    }
    if (propertyType === "Commercial Buy" || buildingType === "Commercial") {
      return commercialPropertyOptions;
    }

    if (propertyType === "Buy") {
      return [
        "Flat/Apartment",
        "Home/Villa",
        "Service Apartment",
        "Farmhouse",
        "Plot/Land",
        "Builder Floor",
        "1RK/Studio Apartment",
      ];
    }

    if (propertyType === "Rent") {
      return [
        "Flat/Apartment",
        "Builder Floor",
        "1RK/Studio Apartment",
        "Independent House/Villa",
        "Service Apartment",
        "Farmhouse",
      ];
    }

    if (propertyType === "PG/Co-living") {
      return [
        "Flat/Apartment",
        "Builder Floor",
        "1RK/Studio Apartment",
        "Independent House/Villa",
        "Service Apartment",
      ];
    }

    return [
      "Apartment",
      "Flat/Apartment",
      "Builder Floor",
      "Independent House/Villa",
      "Independent/Builder Floor",
      "1RK/Studio Apartment",
      "Service Apartment",
      "Farmhouse",
      "Office",
      "Retail",
      "Plot/Land",
      "Storage",
      "Industry",
      "Hospitality",
      "Other",
      "Home/Villa",
    ];
  };

  const toggleAvailableFor = (value) => {
    setAvailableFor((prev) =>
      prev.includes(value)
        ? prev.filter((item) => item !== value)
        : [...prev, value],
    );
  };

  const getAvailableForOptions = () => {
    if (propertyType === "Rent") {
      return ["Family", "Single Women", "Single Men", "Company Guest House"];
    }

    if (propertyType === "PG/Co-living") {
      return ["Boys", "Girls", "Working"];
    }

    return [];
  };

  const toggleSharingType = (value) => {
    setSharingType((prev) =>
      prev.includes(value)
        ? prev.filter((item) => item !== value)
        : [...prev, value],
    );
  };

  const toggleAvailableFrom = (value) => {
    setAvailableFrom((prev) =>
      prev.includes(value)
        ? prev.filter((item) => item !== value)
        : [...prev, value],
    );
  };

  const toggleCapacity = (value) => {
    setCapacity((prev) =>
      prev.includes(value)
        ? prev.filter((item) => item !== value)
        : [...prev, value],
    );
  };

  const mapCapacityToBeds = (capacityArr) => {
    const mapping = {
      "1-2 guest": "1-2",
      "2-4 guest": "2-4",
      "4-10 guest": "4-10",
      "10+ guest": "10+",
    };

    return capacityArr.map((item) => mapping[item]).join(",");
  };

  const toggleInvestmentOption = (value) => {
    setInvestmentOptions((prev) =>
      prev.includes(value)
        ? prev.filter((item) => item !== value)
        : [...prev, value],
    );
  };

  const togglePlotLandType = (value) => {
    setPlotLandTypes((prev) =>
      prev.includes(value)
        ? prev.filter((item) => item !== value)
        : [...prev, value],
    );
  };

  const toggleConstructionStatus = (value) => {
    setConstructionStatus((prev) =>
      prev.includes(value)
        ? prev.filter((item) => item !== value)
        : [...prev, value],
    );
  };

  useEffect(() => {
    if (!propertyType2.includes("Plot/Land")) {
      setPlotLandTypes([]);
    }
  }, [propertyType2]);

  const mapCommercialTypes = (selectedTypes) => {
    const property_type = [];
    const office_type = [];
    const sub_sub_property_type = [];

    selectedTypes.forEach((item) => {
      const val = item.trim();

      if (val === "Plot/Land") {
        property_type.push("Plot/Land");

        if (plotLandTypes.length > 0) {
          office_type.push(...plotLandTypes);
        }
      } else if (val === "Retail") {
        property_type.push("Retail");
      } else if (val === "Others") {
        sub_sub_property_type.push("Others");
      } else {
        office_type.push(val);
      }
    });

    return { property_type, office_type, sub_sub_property_type };
  };

  const mapCommercialLeaseTypes = ({
    propertyType2,
    officeType,
    retailType,
    otherCommercialType,
    plotLandTypes,
  }) => {
    let property_type = [];
    let office_type = [];
    let sub_sub_property_type = [];

    propertyType2.forEach((type) => {
      if (type === "Office Space") {
        property_type.push("Office");
        office_type.push(...officeType);
      }
      else if (type === "Retail Shops/Showrooms") {
        property_type.push("Retail");
        sub_sub_property_type.push(...retailType);
      }
      else if (type === "Other Commercial spaces") {
        otherCommercialType.forEach((item) => {
          if (item === "Others") {
            sub_sub_property_type.push("Others");
          } else {
            office_type.push(item);
          }
        });
      }
      else if (type === "Plot/Land") {
        property_type.push("Plot/Land");

        if (plotLandTypes.length > 0) {
          office_type.push(...plotLandTypes);
        }
      }
    });

    return {
      property_type,
      office_type,
      sub_sub_property_type,
      plotLandTypes,
    };
  };

  const getPaginationRange = () => {
    const range = [];
    const groupSize = 3;
    const groupStart =
      Math.floor((currentPage - 1) / groupSize) * groupSize + 1;
    const groupEnd = Math.min(groupStart + groupSize - 1, totalPages);

    for (let i = groupStart; i <= groupEnd; i++) {
      range.push(i);
    }

    if (groupEnd < totalPages) {
      range.push("...");
      range.push(totalPages);
    }

    return range;
  };
  const getDisplayProperties = () => {
    let list = [...properties];

    if (appliedVerifiedOnly) {
      list = list.filter(
        (property) =>
          property.admin_approval === "Approved" || property.isVerified === true,
      );
    }

    if (appliedSortBy) {
      list.sort((a, b) => {
        if (appliedSortBy === "newest") {
          return new Date(b.created_at) - new Date(a.created_at);
        }
        if (appliedSortBy === "oldest") {
          return new Date(a.created_at) - new Date(b.created_at);
        }
        const priceA = Number(a.property_price ?? a.rent ?? 0);
        const priceB = Number(b.property_price ?? b.rent ?? 0);
        return appliedSortBy === "price_low" ? priceA - priceB : priceB - priceA;
      });
    }

    return list;
  };
  const checkPostLimits = async () => {
    try {
      const profileForm = new FormData();
      profileForm.append("user_id", accessToken);

      const profileResponse = await axios.post(
        `${process.env.REACT_APP_API_URL}/cust_api/get_profile`,
        profileForm,
        {
          headers: {
            "Content-Type": "multipart/form-data",
          },
        },
      );

      const countData = profileResponse?.data?.count_data;

      if (countData) {
        setFreeViewCount(countData.free_view_count || 0);
        setPaidViewCount(countData.paid_view_count || 0);
      }
    } catch (error) {
      console.error("Error checking post limits:", error);
    }
  };

  useEffect(() => {
    if (accessToken) {
      checkPostLimits();
    }
  }, [accessToken]);

  const handleAddCount = async (updatedCount) => {
    try {
      const addCountFormData = new FormData();

      if (freeViewCount > 0) {
        addCountFormData.append("free_view_count", -1);
      } else {
        addCountFormData.append("paid_view_count", -1);
      }

      addCountFormData.append("user_id", accessToken);

      const response = await fetch(
        `${process.env.REACT_APP_API_URL}/cust_api/add_count`,
        {
          method: "POST",
          body: addCountFormData,
        },
      );

      const data = await response.json();

      if (response.ok) {
        checkPostLimits();
      } else {
        console.error("Failed to update count:", data.message);
      }
    } catch (error) {
      console.error("API error:", error);
    }
  };

  const handleContactClick = async (property) => {
    if (!accessToken) {
      setIsLoginModalOpen(true);
      return;
    }

    setSelectedProperty(property);

    if (freeViewCount > 0) {
      await handleAddCount(freeViewCount);

      setShowUpgradePrompt(false);
      setIsContactModalOpen(true);
      return;
    }

    if (paidViewCount > 0) {
      await handleAddCount(paidViewCount);

      setShowUpgradePrompt(false);
      setIsContactModalOpen(true);
      return;
    }

    setShowUpgradePrompt(true);
    setIsContactModalOpen(true);
  };

  const closeAllDropdowns = () => {
    setPropertyTypeOpen(false);
    setAmenitiesOpen(false);
    setConstructionOpen(false);
    setAvailableForOpen(false);
    setAvailableFromOpen(false);
    setCapacityOpen(false);
    setInvestmentOpen(false);
    setSharingTypeOpen(false);
    setPriceDropdownOpen(false);
    setSquareFtDropdownOpen(false);
    setPlotLandOpen(false);
    setOfficeTypeOpen(false);
    setRetailTypeOpen(false);
    setOtherCommercialOpen(false);
  };

  useEffect(() => {
    const handleScroll = () => {
      closeAllDropdowns();
    };

    window.addEventListener("scroll", handleScroll);

    return () => {
      window.removeEventListener("scroll", handleScroll);
    };
  }, []);

  const FILTER_WIDTH = "w-[218px]";
  const DROPDOWN_WIDTH = 320;

  // ==========================================================
  // NEW (UI ONLY): shared pill styling for the filter bar.
  // Presentation constants only — every select/button below
  // keeps its own value, onChange, onClick, ref and disabled
  // props exactly as they were.
  // ==========================================================
  const FILTER_PILL_SELECT =
    "w-full h-14 pl-11 pr-9 bg-white border border-[#F1D9DF] rounded-full appearance-none focus:outline-none focus:border-[#D61F45] hover:border-[#D61F45]/60 hover:bg-[#FFF7F9] text-[14px] font-medium text-[#172033] transition-colors cursor-pointer";

  const FILTER_PILL_BUTTON =
    "relative flex items-center w-full h-14 pl-11 pr-9 bg-white border border-[#F1D9DF] rounded-full text-left text-[14px] font-medium text-[#172033] focus:outline-none hover:border-[#D61F45]/60 hover:bg-[#FFF7F9] transition-colors";

  // Small red glyph pinned inside the left edge of a filter pill.
  const FilterIcon = ({ icon: Icon }) => (
    <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 z-[60] text-[#D61F45]">
      <Icon size={17} strokeWidth={2.2} />
    </span>
  );
  return (
    <>
      {/* UI ONLY: the flat rose panel becomes the brand gradient panel. */}
      <div className="flex flex-col p-1 space-y-4 sm:p-6 bg-gradient-to-b from-[#FDF5F7] to-[#FBEEF1] rounded-xl">
        <div className="relative">
          {/* NEW (UI only): white pill bar with a soft pink glow, per the design.
              It only wraps the existing scroll row — the row, its onScroll handler
              and every filter inside it are unchanged. */}
          <div className="bg-white rounded-[30px] px-3 py-3 shadow-[0_6px_30px_rgba(214,31,69,0.10)] ring-1 ring-[#FBE3E9]">
            <div
              className="flex gap-2 overflow-x-auto pb-2 whitespace-nowrap adb-filter-scroll"
              onScroll={closeAllDropdowns}
            >
              {/* Sort By Dropdown */}
              <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                <FilterIcon icon={ArrowUpDown} />
                <select
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value)}
                  className={FILTER_PILL_SELECT}
                >
                  <option value="">Sort By</option>
                  <option value="newest">Newest</option>
                  <option value="price_low">Price Low to High</option>
                  <option value="price_high">Price High to Low</option>
                  <option value="oldest">Oldest</option>
                </select>
                <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
              </div>

              {/* Verified Filter Dropdown */}
              <div className={`relative z-50 ${FILTER_WIDTH} flex-shrink-0`}>
                <FilterIcon icon={ShieldCheck} />
                <select
                  value="verified"
                  onChange={() => { }}
                  onMouseDown={(e) => {
                    e.preventDefault();
                    setVerifiedOnly((prev) => !prev);
                  }}
                  className={`relative z-50 w-full h-14 pl-11 pr-9 rounded-full border appearance-none focus:outline-none cursor-pointer text-[14px] font-medium transition-colors ${verifiedOnly
                    ? "border-[#D61F45] bg-[#D61F45] text-white"
                    : "border-[#F1D9DF] bg-white text-[#172033] hover:border-[#D61F45]/60 hover:bg-[#FFF7F9]"
                    }`}
                >
                  <option value="verified">Verified Properties</option>
                </select>
                <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
              </div>

              {/* Property Category Dropdown */}
              <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                <FilterIcon icon={Home} />
                <select
                  value={propertyType}
                  onChange={(e) => {
                    const val = e.target.value;

                    setPropertyType(val);

                    setPropertyType2([]);
                    setOfficeType([]);
                    setRetailType([]);
                    setOtherCommercialType([]);
                    setPlotLandTypes([]);
                    setAvailableFor([]);
                    setSharingType([]);
                    setAvailableFrom([]);
                    setCapacity([]);
                    setInvestmentOptions([]);
                    setPurchaseType("");

                    if (val === "Commercial Buy" || val === "Commercial Lease") {
                      setBuildingType("Commercial");
                    } else if (val === "Buy" || val === "Rent") {
                      setBuildingType("Residential");
                    } else {
                      setBuildingType("");
                    }
                  }}
                  className={FILTER_PILL_SELECT}
                >
                  <option value="">Property Category</option>
                  <option value="Buy">Buy</option>
                  <option value="Rent">Rent</option>
                  <option value="Commercial Buy">Commercial Buy</option>
                  <option value="Commercial Lease">Commercial Lease</option>
                  <option value="PG/Co-living">PG/Co-living</option>
                </select>
                <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
              </div>

              {/* Building Type Dropdown */}
              <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                <FilterIcon icon={Building2} />
                <select
                  value={buildingType}
                  onChange={(e) => setBuildingType(e.target.value)}
                  disabled={
                    propertyType === "Buy" ||
                    propertyType === "Rent" ||
                    propertyType === "Commercial Buy" ||
                    propertyType === "Commercial Lease"
                  }
                  className={FILTER_PILL_SELECT}
                >
                  <option value="">Building Type</option>
                  <option value="Commercial">Commercial</option>
                  <option value="Residential">Residential</option>
                </select>
                <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
              </div>

              {/*Property Type*/}
              <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                <FilterIcon icon={LayoutGrid} />
                <button
                  ref={propertyTypeButtonRef}
                  type="button"
                  onClick={() => {
                    const rect =
                      propertyTypeButtonRef.current.getBoundingClientRect();

                    setPropertyTypeDropdownPos({
                      top: rect.bottom + 4,
                      left: rect.left,
                      width: rect.width,
                    });
                    const wasOpen = propertyTypeOpen;
                    closeAllDropdowns();
                    setTimeout(() => {
                      setPropertyTypeOpen(!wasOpen);
                    }, 0);
                  }}
                  className={FILTER_PILL_BUTTON}
                >
                  <span className="block truncate text-left">
                    {propertyType2.length > 0
                      ? propertyType2.join(", ")
                      : "Property Type"}
                  </span>

                  <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                </button>

                {propertyTypeOpen &&
                  createPortal(
                    <div
                      className="fixed z-[99999] bg-white border rounded-md shadow-lg max-h-72 overflow-y-auto"
                      style={{
                        top: propertyTypeDropdownPos.top,
                        left: propertyTypeDropdownPos.left,
                        width: DROPDOWN_WIDTH,
                      }}
                    >
                      <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
                        <button
                          onClick={() => setPropertyTypeOpen(false)}
                          className="p-1 rounded hover:bg-gray-100"
                        >
                          <IoClose size={20} />
                        </button>
                      </div>
                      {getFilteredPropertyTypes().map((type) => (
                        <label
                          key={type}
                          className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
                        >
                          <input
                            type={
                              propertyType === "Commercial Lease" &&
                                buildingType === "Commercial"
                                ? "radio"
                                : "checkbox"
                            }
                            name="propertyType"
                            checked={propertyType2.includes(type)}
                            onChange={() => togglePropertyType(type)}
                          />

                          <span>{type}</span>
                        </label>
                      ))}

                      <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
                        <button
                          onClick={() => setPropertyType2([])}
                          className="w-1/2 py-2 border rounded-md"
                        >
                          Clear
                        </button>

                        <button
                          onClick={() => setPropertyTypeOpen(false)}
                          className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
                        >
                          Done
                        </button>
                      </div>
                    </div>,
                    document.body,
                  )}
              </div>

              {/* Budget Dropdown */}
              <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                <FilterIcon icon={IndianRupee} />
                <button
                  ref={budgetButtonRef}
                  onClick={() => {
                    const rect = budgetButtonRef.current.getBoundingClientRect();
                    setBudgetDropdownPos({
                      top: rect.bottom + 4,
                      left: rect.left,
                      width: rect.width,
                    });
                    const wasOpen = priceDropdownOpen;
                    closeAllDropdowns();
                    setTimeout(() => {
                      setPriceDropdownOpen(!wasOpen);
                    }, 0);
                  }}
                  className={FILTER_PILL_BUTTON}
                >
                  <span className="block truncate">
                    {minPrice && maxPrice
                      ? `${formatPriceMinMax(minPrice)} - ${formatPriceMinMax(maxPrice)}`
                      : minPrice
                        ? `Above ${formatPriceMinMax(minPrice)}`
                        : maxPrice
                          ? `Below ${formatPriceMinMax(maxPrice)}`
                          : "Budget"}
                  </span>

                  <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                </button>

                {priceDropdownOpen &&
                  createPortal(
                    <div
                      className="fixed p-4 bg-white border-2 border-gray-300 rounded-md shadow-lg z-[99999]"
                      style={{
                        top: budgetDropdownPos.top,
                        left: budgetDropdownPos.left,
                        width: DROPDOWN_WIDTH,
                      }}
                    >
                      <div className="flex justify-end mb-2">
                        <button
                          onClick={() => setPriceDropdownOpen(false)}
                          className="p-1 rounded hover:bg-gray-100"
                        >
                          <IoClose size={20} />
                        </button>
                      </div>
                      <div className="flex flex-col gap-2">
                        <label className="text-sm text-gray-600">Min Price</label>
                        <select
                          value={minPrice}
                          onChange={(e) => setMinPrice(e.target.value)}
                          className="p-2 border-2 border-gray-300 rounded-md focus:outline-none"
                        >
                          <option value="">Min</option>
                          {budgetOptions
                            .filter((price) => !maxPrice || price < Number(maxPrice))
                            .map((price) => (
                              <option key={price} value={price}>
                                {formatPriceMinMax(price)}
                              </option>
                            ))}
                        </select>

                        <label className="text-sm text-gray-600">Max Price</label>
                        <select
                          value={maxPrice}
                          onChange={(e) => setMaxPrice(e.target.value)}
                          className="p-2 border-2 border-gray-300 rounded-md focus:outline-none"
                        >
                          <option value="">Max</option>
                          {budgetOptions
                            .filter((price) => !minPrice || price > Number(minPrice))
                            .map((price) => (
                              <option key={price} value={price}>
                                {formatPriceMinMax(price)}
                              </option>
                            ))}
                        </select>
                      </div>
                    </div>,
                    document.body,
                  )}
              </div>

              {/* Furnished Status Dropdown */}
              <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                <FilterIcon icon={Sofa} />
                <select
                  value={furnishedStatus}
                  onChange={(e) => setFurnishedStatus(e.target.value)}
                  className={FILTER_PILL_SELECT}
                >
                  <option value="">Select Furnished</option>
                  <option value="Furnished">Furnished</option>
                  <option value="Semi-Furnished">Semi-Furnished</option>
                  <option value="Unfurnished">Unfurnished</option>
                </select>
                <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
              </div>

              {/* BHK Type Dropdown */}
              <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                <FilterIcon icon={BedDouble} />
                <select
                  value={bhkType}
                  onChange={(e) => setBhkType(e.target.value)}
                  className={FILTER_PILL_SELECT}
                >
                  <option value="">Select BHK</option>
                  <option value="Studio">Studio/Single Room</option>
                  <option value="1 RK">1 RK</option>
                  <option value="1 BHK">1 BHK</option>
                  <option value="1.5 BHK">1.5 BHK</option>
                  <option value="2 BHK">2 BHK</option>
                  <option value="2.5 BHK">2.5 BHK</option>
                  <option value="3 BHK">3 BHK</option>
                  <option value="3.5 BHK">3.5 BHK</option>
                  <option value="4 BHK">4 BHK</option>
                  <option value="5 BHK">5 BHK</option>
                  <option value="6+ BHK">6+ BHK</option>
                </select>
                <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
              </div>

              {/* Posted By Dropdown */}
              <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                <FilterIcon icon={UserRound} />
                <select
                  value={postedBy}
                  onChange={(e) => setPostedBy(e.target.value)}
                  className={FILTER_PILL_SELECT}
                >
                  <option value="">Posted By</option>
                  <option value="Owner">Owner</option>
                  <option value="Builder">Builder</option>
                </select>
                <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
              </div>

              {/* Construction Status */}
              <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                <FilterIcon icon={HardHat} />
                <button
                  ref={constructionButtonRef}
                  type="button"
                  onClick={() => {
                    const rect =
                      constructionButtonRef.current.getBoundingClientRect();
                    setConstructionDropdownPos({
                      top: rect.bottom + 4,
                      left: rect.left,
                      width: rect.width,
                    });
                    const wasOpen = constructionOpen;
                    closeAllDropdowns();
                    setTimeout(() => {
                      setConstructionOpen(!wasOpen);
                    }, 0);
                  }}
                  className={FILTER_PILL_BUTTON}
                >
                  <span className="block truncate text-left">
                    {constructionStatus.length > 0
                      ? constructionStatus.join(", ")
                      : "Construction Status"}
                  </span>

                  <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                </button>

                {constructionOpen &&
                  createPortal(
                    <div
                      className="fixed z-[99999] bg-white border rounded-md shadow-lg"
                      style={{
                        top: constructionDropdownPos.top,
                        left: constructionDropdownPos.left,
                        width: DROPDOWN_WIDTH,
                      }}
                    >
                      <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
                        <button
                          onClick={() => setConstructionOpen(false)}
                          className="p-1 rounded hover:bg-gray-100"
                        >
                          <IoClose size={20} />
                        </button>
                      </div>
                      {["Ready To Move", "New Launch", "Under Construction"].map(
                        (option) => (
                          <label
                            key={option}
                            className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
                          >
                            <input
                              type="checkbox"
                              checked={constructionStatus.includes(option)}
                              onChange={() => toggleConstructionStatus(option)}
                            />
                            <span>{option}</span>
                          </label>
                        ),
                      )}

                      <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
                        <button
                          onClick={() => setConstructionStatus([])}
                          className="w-1/2 py-2 border rounded-md"
                        >
                          Clear
                        </button>

                        <button
                          onClick={() => setConstructionOpen(false)}
                          className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
                        >
                          Done
                        </button>
                      </div>
                    </div>,
                    document.body,
                  )}
              </div>

              {/*Amenities */}
              <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                <FilterIcon icon={Sparkles} />
                <button
                  ref={amenitiesButtonRef}
                  type="button"
                  onClick={() => {
                    const rect =
                      amenitiesButtonRef.current.getBoundingClientRect();

                    setAmenitiesDropdownPos({
                      top: rect.bottom + 4,
                      left: rect.left,
                      width: rect.width,
                    });
                    const wasOpen = amenitiesOpen;
                    closeAllDropdowns();
                    setTimeout(() => {
                      setAmenitiesOpen(!wasOpen);
                    }, 0);
                  }}
                  className={FILTER_PILL_BUTTON}
                >
                  <span className="block truncate text-left">
                    {selectedAmenities.length > 0
                      ? amenitiesList
                        .filter((item) =>
                          selectedAmenities.includes(String(item._id)),
                        )
                        .map((item) => item.amenity_name)
                        .join(", ")
                      : "Amenities"}
                  </span>

                  <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                </button>

                {amenitiesOpen &&
                  createPortal(
                    <div
                      className="fixed z-[99999] bg-white border rounded-md shadow-lg max-h-72 overflow-y-auto"
                      style={{
                        top: amenitiesDropdownPos.top,
                        left: amenitiesDropdownPos.left,
                        width: DROPDOWN_WIDTH,
                      }}
                    >
                      <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
                        <button
                          onClick={() => setAmenitiesOpen(false)}
                          className="p-1 rounded hover:bg-gray-100"
                        >
                          <IoClose size={20} />
                        </button>
                      </div>
                      {amenitiesList.map((item) => (
                        <label
                          key={item._id}
                          className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
                        >
                          <input
                            type="checkbox"
                            checked={selectedAmenities.includes(String(item._id))}
                            onChange={() => toggleAmenity(item._id)}
                          />

                          <span>{item.amenity_name}</span>
                        </label>
                      ))}

                      <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
                        <button
                          onClick={() => setSelectedAmenities([])}
                          className="w-1/2 py-2 border rounded-md"
                        >
                          Clear
                        </button>

                        <button
                          onClick={() => setAmenitiesOpen(false)}
                          className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
                        >
                          Done
                        </button>
                      </div>
                    </div>,
                    document.body,
                  )}
              </div>

              {/*Bathroom*/}
              <div className={`${FILTER_WIDTH} flex-shrink-0`}>
                <div className="flex items-center h-14 overflow-hidden bg-white border border-[#F1D9DF] rounded-full">
                  <button
                    type="button"
                    onClick={decrementBathrooms}
                    className="flex items-center justify-center w-12 h-full text-xl font-bold text-[#D61F45] border-r border-[#F1D9DF] hover:bg-[#FFF7F9] transition-colors"
                  >
                    -
                  </button>

                  <input
                    type="number"
                    min="0"
                    max="20"
                    value={bathrooms}
                    onChange={handleBathroomInput}
                    placeholder="Bathrooms"
                    className="w-full h-full text-center text-[14px] font-medium text-[#172033] focus:outline-none"
                  />

                  <button
                    type="button"
                    onClick={incrementBathrooms}
                    className="flex items-center justify-center w-12 h-full text-xl font-bold text-[#D61F45] border-l border-[#F1D9DF] hover:bg-[#FFF7F9] transition-colors"
                  >
                    +
                  </button>
                </div>
              </div>

              {/* Facing */}
              {shouldShowFacingFilter() && (
                <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                  <FilterIcon icon={Compass} />
                  <select
                    value={facing}
                    onChange={(e) => setFacing(e.target.value)}
                    className={FILTER_PILL_SELECT}
                  >
                    <option value="">Facing</option>
                    <option value="North">North</option>
                    <option value="East">East</option>
                    <option value="North-East">North-East</option>
                    <option value="South-East">South-East</option>
                    <option value="North-West">North-West</option>
                    <option value="West">West</option>
                    <option value="South">South</option>
                    <option value="South-West">South-West</option>
                  </select>

                  <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                </div>
              )}

              {/*Set Photos*/}
              <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                <FilterIcon icon={ImageIcon} />
                <select
                  value={withPhoto}
                  onChange={(e) => setWithPhoto(e.target.value)}
                  className={FILTER_PILL_SELECT}
                >
                  <option value="">With Photo</option>
                  <option value="Yes">Yes</option>
                  <option value="No">No</option>
                </select>
                <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
              </div>

              {/*Set Video*/}
              <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                <FilterIcon icon={VideoIcon} />
                <select
                  value={withVideos}
                  onChange={(e) => setWithVideos(e.target.value)}
                  className={FILTER_PILL_SELECT}
                >
                  <option value="">With Video</option>
                  <option value="Yes">Yes</option>
                  <option value="No">No</option>
                </select>
                <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
              </div>

              {/* Sq. Ft Range Dropdown */}
              <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                <FilterIcon icon={Ruler} />
                <button
                  ref={areaButtonRef}
                  onClick={() => {
                    const rect = areaButtonRef.current.getBoundingClientRect();
                    let left = rect.left;
                    const overflow =
                      rect.left + DROPDOWN_WIDTH - window.innerWidth;
                    if (overflow > 0) {
                      left = rect.left - overflow - 10;
                    }
                    setAreaDropdownPos({
                      top: rect.bottom + 4,
                      left,
                      width: rect.width,
                    });

                    const wasOpen = squareFtDropdownOpen;
                    closeAllDropdowns();
                    setTimeout(() => {
                      setSquareFtDropdownOpen(!wasOpen);
                    }, 0);
                  }}
                  className={FILTER_PILL_BUTTON}
                >
                  <span className="block truncate text-left">
                    {minSquareFt || maxSquareFt
                      ? `${minSquareFt || 0} - ${maxSquareFt || "Any"} ${areaIn}`
                      : "Area"}
                  </span>

                  <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                </button>

                {squareFtDropdownOpen &&
                  createPortal(
                    <div
                      className="fixed p-4 bg-white border-2 border-gray-300 rounded-md shadow-lg z-[99999]"
                      style={{
                        top: areaDropdownPos.top,
                        left: areaDropdownPos.left,
                        width: DROPDOWN_WIDTH,
                      }}
                    >
                      <div className="flex justify-end mb-2">
                        <button
                          onClick={() => setSquareFtDropdownOpen(false)}
                          className="p-1 rounded hover:bg-gray-100"
                        >
                          <IoClose size={20} />
                        </button>
                      </div>
                      <label className="text-sm text-gray-600">Area Unit</label>
                      <select
                        value={areaIn}
                        onChange={(e) => setAreaIn(e.target.value)}
                        className="w-full p-2 mb-3 border-2 border-gray-300 rounded-md focus:outline-none"
                      >
                        {areaUnits.map((unit) => (
                          <option key={unit} value={unit}>
                            {unit}
                          </option>
                        ))}
                      </select>

                      <label className="text-sm text-gray-600">Min Area</label>
                      <input
                        type="number"
                        value={minSquareFt}
                        onChange={(e) => setMinSquareFt(e.target.value)}
                        className="w-full p-2 mb-3 border-2 border-gray-300 rounded-md focus:outline-none"
                        placeholder="Min"
                      />

                      <label className="text-sm text-gray-600">Max Area</label>
                      <input
                        type="number"
                        value={maxSquareFt}
                        onChange={(e) => setMaxSquareFt(e.target.value)}
                        className="w-full p-2 border-2 border-gray-300 rounded-md focus:outline-none"
                        placeholder="Max"
                      />
                    </div>,
                    document.body,
                  )}
              </div>

              {/*Sharing Type */}
              {propertyType === "PG/Co-living" && (
                <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                  <FilterIcon icon={Users} />
                  <button
                    ref={sharingTypeButtonRef}
                    type="button"
                    onClick={() => {
                      const rect =
                        sharingTypeButtonRef.current.getBoundingClientRect();
                      let left = rect.left;
                      const overflow =
                        rect.left + DROPDOWN_WIDTH - window.innerWidth;

                      if (overflow > 0) {
                        left = rect.left - overflow - 10;
                      }
                      setSharingTypeDropdownPos({
                        top: rect.bottom + 4,
                        left,
                        width: rect.width,
                      });
                      const wasOpen = sharingTypeOpen;
                      closeAllDropdowns();
                      setTimeout(() => {
                        setSharingTypeOpen(!wasOpen);
                      }, 0);
                    }}
                    className={FILTER_PILL_BUTTON}
                  >
                    <span className="block truncate text-left">
                      {sharingType.length > 0
                        ? sharingType.join(", ")
                        : "Sharing Type"}
                    </span>

                    <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                  </button>

                  {sharingTypeOpen &&
                    createPortal(
                      <div
                        className="fixed z-[99999] bg-white border rounded-md shadow-lg"
                        style={{
                          top: sharingTypeDropdownPos.top,
                          left: sharingTypeDropdownPos.left,
                          width: DROPDOWN_WIDTH,
                        }}
                      >
                        <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
                          <button
                            onClick={() => setSharingTypeOpen(false)}
                            className="p-1 rounded hover:bg-gray-100"
                          >
                            <IoClose size={20} />
                          </button>
                        </div>
                        {[
                          "Private Rooms",
                          "2 Per Room",
                          "More than 2 per room",
                        ].map((option) => (
                          <label
                            key={option}
                            className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
                          >
                            <input
                              type="checkbox"
                              checked={sharingType.includes(option)}
                              onChange={() => toggleSharingType(option)}
                            />
                            <span>{option}</span>
                          </label>
                        ))}

                        <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
                          <button
                            onClick={() => setSharingType([])}
                            className="w-1/2 py-2 border rounded-md"
                          >
                            Clear
                          </button>

                          <button
                            onClick={() => setSharingTypeOpen(false)}
                            className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
                          >
                            Done
                          </button>
                        </div>
                      </div>,
                      document.body,
                    )}
                </div>
              )}

              {/*Available Form*/}
              {propertyType === "Rent" && (
                <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                  <FilterIcon icon={CalendarDays} />
                  <button
                    ref={availableFromButtonRef}
                    type="button"
                    onClick={() => {
                      const rect =
                        availableFromButtonRef.current.getBoundingClientRect();
                      let left = rect.left;
                      const overflow =
                        rect.left + DROPDOWN_WIDTH - window.innerWidth;
                      if (overflow > 0) {
                        left = rect.left - overflow - 10;
                      }
                      setAvailableFromDropdownPos({
                        top: rect.bottom + 4,
                        left,
                        width: rect.width,
                      });
                      const wasOpen = availableFromOpen;
                      closeAllDropdowns();
                      setTimeout(() => {
                        setAvailableFromOpen(!wasOpen);
                      }, 0);
                    }}
                    className={FILTER_PILL_BUTTON}
                  >
                    <span className="block truncate text-left">
                      {availableFrom.length > 0
                        ? availableFrom.join(", ")
                        : "Available From"}
                    </span>

                    <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                  </button>

                  {availableFromOpen &&
                    createPortal(
                      <div
                        className="fixed z-[99999] bg-white border rounded-md shadow-lg"
                        style={{
                          top: availableFromDropdownPos.top,
                          left: availableFromDropdownPos.left,
                          width: DROPDOWN_WIDTH,
                        }}
                      >
                        <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
                          <button
                            onClick={() => setAvailableFromOpen(false)}
                            className="p-1 rounded hover:bg-gray-100"
                          >
                            <IoClose size={20} />
                          </button>
                        </div>
                        {[
                          "Immediately",
                          "Any Time",
                          "Within 1 Month",
                          "After 1 Month",
                          "Within 3 Month",
                          "After 3 Month",
                        ].map((option) => (
                          <label
                            key={option}
                            className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
                          >
                            <input
                              type="checkbox"
                              checked={availableFrom.includes(option)}
                              onChange={() => toggleAvailableFrom(option)}
                            />
                            <span>{option}</span>
                          </label>
                        ))}

                        <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
                          <button
                            onClick={() => setAvailableFrom([])}
                            className="w-1/2 py-2 border rounded-md"
                          >
                            Clear
                          </button>

                          <button
                            onClick={() => setAvailableFromOpen(false)}
                            className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
                          >
                            Done
                          </button>
                        </div>
                      </div>,
                      document.body,
                    )}
                </div>
              )}

              {/*Available For*/}
              {(propertyType === "Rent" || propertyType === "PG/Co-living") && (
                <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                  <FilterIcon icon={UserCheck} />
                  <button
                    ref={availableForButtonRef}
                    type="button"
                    onClick={() => {
                      const rect =
                        availableForButtonRef.current.getBoundingClientRect();

                      let left = rect.left;
                      const overflow =
                        rect.left + DROPDOWN_WIDTH - window.innerWidth;
                      if (overflow > 0) {
                        left = rect.left - overflow - 10;
                      }
                      setAvailableForDropdownPos({
                        top: rect.bottom + 4,
                        left,
                        width: rect.width,
                      });

                      const wasOpen = availableForOpen;
                      closeAllDropdowns();
                      setTimeout(() => {
                        setAvailableForOpen(!wasOpen);
                      }, 0);
                    }}
                    className={FILTER_PILL_BUTTON}
                  >
                    <span className="block truncate text-left">
                      {availableFor.length > 0
                        ? availableFor.join(", ")
                        : "Available For"}
                    </span>

                    <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                  </button>

                  {availableForOpen &&
                    createPortal(
                      <div
                        className="fixed z-[99999] bg-white border rounded-md shadow-lg max-h-72 overflow-y-auto"
                        style={{
                          top: availableForDropdownPos.top,
                          left: availableForDropdownPos.left,
                          width: DROPDOWN_WIDTH,
                        }}
                      >
                        <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
                          <button
                            onClick={() => setAvailableForOpen(false)}
                            className="p-1 rounded hover:bg-gray-100"
                          >
                            <IoClose size={20} />
                          </button>
                        </div>
                        {getAvailableForOptions().map((option) => (
                          <label
                            key={option}
                            className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
                          >
                            <input
                              type="checkbox"
                              checked={availableFor.includes(option)}
                              onChange={() => toggleAvailableFor(option)}
                            />
                            <span>{option}</span>
                          </label>
                        ))}

                        <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
                          <button
                            onClick={() => setAvailableFor([])}
                            className="w-1/2 py-2 border rounded-md"
                          >
                            Clear
                          </button>

                          <button
                            onClick={() => setAvailableForOpen(false)}
                            className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
                          >
                            Done
                          </button>
                        </div>
                      </div>,
                      document.body,
                    )}
                </div>
              )}

              {/*Set Capacity */}
              {propertyType === "PG/Co-living" && (
                <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                  <FilterIcon icon={Bed} />
                  <button
                    ref={capacityButtonRef}
                    type="button"
                    onClick={() => {
                      const rect =
                        capacityButtonRef.current.getBoundingClientRect();

                      let left = rect.left;
                      const overflow =
                        rect.left + DROPDOWN_WIDTH - window.innerWidth;
                      if (overflow > 0) {
                        left = rect.left - overflow - 10;
                      }
                      setCapacityDropdownPos({
                        top: rect.bottom + 4,
                        left,
                        width: DROPDOWN_WIDTH,
                      });
                      const wasOpen = capacityOpen;
                      closeAllDropdowns();

                      setTimeout(() => {
                        setCapacityOpen(!wasOpen);
                      }, 0);
                    }}
                    className={FILTER_PILL_BUTTON}
                  >
                    <span className="block truncate text-left">
                      {capacity.length > 0
                        ? capacity.join(", ")
                        : "Total Capacity"}
                    </span>

                    <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                  </button>

                  {capacityOpen &&
                    createPortal(
                      <div
                        className="fixed z-[99999] bg-white border rounded-md shadow-lg"
                        style={{
                          top: capacityDropdownPos.top,
                          left: capacityDropdownPos.left,
                          width: capacityDropdownPos.width,
                        }}
                      >
                        <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
                          <button
                            onClick={() => setCapacityOpen(false)}
                            className="p-1 rounded hover:bg-gray-100"
                          >
                            <IoClose size={20} />
                          </button>
                        </div>

                        {[
                          "1-2 guest",
                          "2-4 guest",
                          "4-10 guest",
                          "10+ guest",
                        ].map((option) => (
                          <label
                            key={option}
                            className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
                          >
                            <input
                              type="checkbox"
                              checked={capacity.includes(option)}
                              onChange={() => toggleCapacity(option)}
                            />
                            <span>{option}</span>
                          </label>
                        ))}

                        <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
                          <button
                            onClick={() => setCapacity([])}
                            className="w-1/2 py-2 border rounded-md"
                          >
                            Clear
                          </button>

                          <button
                            onClick={() => setCapacityOpen(false)}
                            className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
                          >
                            Done
                          </button>
                        </div>
                      </div>,
                      document.body,
                    )}
                </div>
              )}

              {/*Investment Option */}
              {propertyType === "Commercial Buy" && (
                <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                  <FilterIcon icon={TrendingUp} />
                  <button
                    ref={investmentButtonRef}
                    type="button"
                    onClick={() => {
                      const rect =
                        investmentButtonRef.current.getBoundingClientRect();

                      let left = rect.left;
                      const overflow =
                        rect.left + DROPDOWN_WIDTH - window.innerWidth;
                      if (overflow > 0) {
                        left = rect.left - overflow - 10;
                      }
                      setInvestmentDropdownPos({
                        top: rect.bottom + 4,
                        left,
                        width: rect.width,
                      });
                      const wasOpen = investmentOpen;
                      closeAllDropdowns();
                      setTimeout(() => {
                        setInvestmentOpen(!wasOpen);
                      }, 0);
                    }}
                    className={FILTER_PILL_BUTTON}
                  >
                    <span className="block truncate text-left">
                      {investmentOptions.length > 0
                        ? investmentOptions.join(", ")
                        : "Investment Options"}
                    </span>
                    <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                  </button>

                  {investmentOpen &&
                    createPortal(
                      <div
                        className="fixed z-[99999] bg-white border rounded-md shadow-lg"
                        style={{
                          top: investmentDropdownPos.top,
                          left: investmentDropdownPos.left,
                          width: DROPDOWN_WIDTH,
                        }}
                      >
                        <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
                          <button
                            onClick={() => setInvestmentOpen(false)}
                            className="p-1 rounded hover:bg-gray-100"
                          >
                            <IoClose size={20} />
                          </button>
                        </div>
                        {investmentOptionsList.map((option) => (
                          <label
                            key={option}
                            className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
                          >
                            <input
                              type="checkbox"
                              checked={investmentOptions.includes(option)}
                              onChange={() => toggleInvestmentOption(option)}
                            />
                            <span>{option}</span>
                          </label>
                        ))}

                        <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
                          <button
                            onClick={() => setInvestmentOptions([])}
                            className="w-1/2 py-2 border rounded-md"
                          >
                            Clear
                          </button>

                          <button
                            onClick={() => setInvestmentOpen(false)}
                            className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
                          >
                            Done
                          </button>
                        </div>
                      </div>,
                      document.body,
                    )}
                </div>
              )}

              {/*Resale*/}
              {propertyType === "Commercial Buy" && (
                <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                  <select
                    value={purchaseType}
                    onChange={(e) => setPurchaseType(e.target.value)}
                    className={FILTER_PILL_SELECT}
                  >
                    <option value="">Purchase Type</option>
                    {purchaseTypeOptions.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                  <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                </div>
              )}

              {/* Plot/Land */}
              {(propertyType === "Commercial Buy" ||
                propertyType === "Commercial Lease") &&
                buildingType === "Commercial" &&
                propertyType2.includes("Plot/Land") && (
                  <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                    <FilterIcon icon={MapIcon} />
                    <button
                      ref={plotLandButtonRef}
                      type="button"
                      onClick={() => {
                        const rect =
                          plotLandButtonRef.current.getBoundingClientRect();

                        let left = rect.left;
                        const overflow =
                          rect.left + DROPDOWN_WIDTH - window.innerWidth;

                        if (overflow > 0) {
                          left = rect.left - overflow - 10;
                        }

                        setPlotLandDropdownPos({
                          top: rect.bottom + 4,
                          left,
                          width: DROPDOWN_WIDTH,
                        });

                        const wasOpen = plotLandOpen;
                        closeAllDropdowns();

                        setTimeout(() => {
                          setPlotLandOpen(!wasOpen);
                        }, 0);
                      }}
                      className={FILTER_PILL_BUTTON}
                    >
                      <span className="block truncate text-left">
                        {plotLandTypes.length > 0
                          ? plotLandTypes.join(", ")
                          : "Plot/Land Type"}
                      </span>

                      <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                    </button>

                    {plotLandOpen &&
                      createPortal(
                        <div
                          className="fixed z-[99999] bg-white border rounded-md shadow-lg"
                          style={{
                            top: plotLandDropdownPos.top,
                            left: plotLandDropdownPos.left,
                            width: plotLandDropdownPos.width,
                          }}
                        >
                          <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
                            <button
                              onClick={() => setPlotLandOpen(false)}
                              className="p-1 rounded hover:bg-gray-100"
                            >
                              <IoClose size={20} />
                            </button>
                          </div>

                          {plotLandOptions.map((option) => (
                            <label
                              key={option}
                              className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
                            >
                              <input
                                type="checkbox"
                                checked={plotLandTypes.includes(option)}
                                onChange={() => togglePlotLandType(option)}
                              />
                              <span>{option}</span>
                            </label>
                          ))}

                          <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
                            <button
                              onClick={() => setPlotLandTypes([])}
                              className="w-1/2 py-2 border rounded-md"
                            >
                              Clear
                            </button>

                            <button
                              onClick={() => setPlotLandOpen(false)}
                              className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
                            >
                              Done
                            </button>
                          </div>
                        </div>,
                        document.body,
                      )}
                  </div>
                )}

              {/* Office Type */}
              {propertyType === "Commercial Lease" &&
                buildingType === "Commercial" &&
                propertyType2.includes("Office Space") && (
                  <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                    <FilterIcon icon={Briefcase} />
                    <button
                      ref={officeTypeButtonRef}
                      type="button"
                      onClick={() => {
                        const rect =
                          officeTypeButtonRef.current.getBoundingClientRect();

                        let left = rect.left;
                        const overflow =
                          rect.left + DROPDOWN_WIDTH - window.innerWidth;

                        if (overflow > 0) {
                          left = rect.left - overflow - 10;
                        }

                        setOfficeTypeDropdownPos({
                          top: rect.bottom + 4,
                          left,
                          width: DROPDOWN_WIDTH,
                        });

                        const wasOpen = officeTypeOpen;
                        closeAllDropdowns();

                        setTimeout(() => {
                          setOfficeTypeOpen(!wasOpen);
                        }, 0);
                      }}
                      className={FILTER_PILL_BUTTON}
                    >
                      <span className="block truncate text-left">
                        {officeType.length > 0
                          ? officeType.join(", ")
                          : "Office Type"}
                      </span>

                      <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                    </button>

                    {officeTypeOpen &&
                      createPortal(
                        <div
                          className="fixed z-[99999] bg-white border rounded-md shadow-lg"
                          style={{
                            top: officeTypeDropdownPos.top,
                            left: officeTypeDropdownPos.left,
                            width: officeTypeDropdownPos.width,
                          }}
                        >
                          <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
                            <button
                              onClick={() => setOfficeTypeOpen(false)}
                              className="p-1 rounded hover:bg-gray-100"
                            >
                              <IoClose size={20} />
                            </button>
                          </div>

                          {officeTypeOptions.map((option) => (
                            <label
                              key={option}
                              className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
                            >
                              <input
                                type="checkbox"
                                checked={officeType.includes(option)}
                                onChange={() =>
                                  setOfficeType((prev) =>
                                    prev.includes(option)
                                      ? prev.filter((i) => i !== option)
                                      : [...prev, option],
                                  )
                                }
                              />
                              <span>{option}</span>
                            </label>
                          ))}

                          <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
                            <button
                              onClick={() => setOfficeType([])}
                              className="w-1/2 py-2 border rounded-md"
                            >
                              Clear
                            </button>

                            <button
                              onClick={() => setOfficeTypeOpen(false)}
                              className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
                            >
                              Done
                            </button>
                          </div>
                        </div>,
                        document.body,
                      )}
                  </div>
                )}

              {/* Retail Type */}
              {propertyType === "Commercial Lease" &&
                buildingType === "Commercial" &&
                propertyType2.includes("Retail Shops/Showrooms") && (
                  <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                    <FilterIcon icon={Store} />
                    <button
                      ref={retailTypeButtonRef}
                      type="button"
                      onClick={() => {
                        const rect =
                          retailTypeButtonRef.current.getBoundingClientRect();

                        let left = rect.left;
                        const overflow =
                          rect.left + DROPDOWN_WIDTH - window.innerWidth;

                        if (overflow > 0) {
                          left = rect.left - overflow - 10;
                        }

                        setRetailTypeDropdownPos({
                          top: rect.bottom + 4,
                          left,
                          width: DROPDOWN_WIDTH,
                        });

                        const wasOpen = retailTypeOpen;
                        closeAllDropdowns();

                        setTimeout(() => {
                          setRetailTypeOpen(!wasOpen);
                        }, 0);
                      }}
                      className={FILTER_PILL_BUTTON}
                    >
                      <span className="block truncate text-left">
                        {retailType.length > 0
                          ? retailType.join(", ")
                          : "Retail Type"}
                      </span>

                      <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                    </button>

                    {retailTypeOpen &&
                      createPortal(
                        <div
                          className="fixed z-[99999] bg-white border rounded-md shadow-lg"
                          style={{
                            top: retailTypeDropdownPos.top,
                            left: retailTypeDropdownPos.left,
                            width: retailTypeDropdownPos.width,
                          }}
                        >
                          <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
                            <button
                              onClick={() => setRetailTypeOpen(false)}
                              className="p-1 rounded hover:bg-gray-100"
                            >
                              <IoClose size={20} />
                            </button>
                          </div>

                          {retailTypeOptions.map((option) => (
                            <label
                              key={option}
                              className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
                            >
                              <input
                                type="checkbox"
                                checked={retailType.includes(option)}
                                onChange={() =>
                                  setRetailType((prev) =>
                                    prev.includes(option)
                                      ? prev.filter((i) => i !== option)
                                      : [...prev, option],
                                  )
                                }
                              />
                              <span>{option}</span>
                            </label>
                          ))}

                          <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
                            <button
                              onClick={() => setRetailType([])}
                              className="w-1/2 py-2 border rounded-md"
                            >
                              Clear
                            </button>

                            <button
                              onClick={() => setRetailTypeOpen(false)}
                              className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
                            >
                              Done
                            </button>
                          </div>
                        </div>,
                        document.body,
                      )}
                  </div>
                )}

              {/* Other Commercial Type */}
              {propertyType === "Commercial Lease" &&
                buildingType === "Commercial" &&
                propertyType2.includes("Other Commercial spaces") && (
                  <div className={`relative ${FILTER_WIDTH} flex-shrink-0`}>
                    <FilterIcon icon={Factory} />
                    <button
                      ref={otherCommercialButtonRef}
                      type="button"
                      onClick={() => {
                        const rect =
                          otherCommercialButtonRef.current.getBoundingClientRect();

                        let left = rect.left;
                        const overflow =
                          rect.left + DROPDOWN_WIDTH - window.innerWidth;

                        if (overflow > 0) {
                          left = rect.left - overflow - 10;
                        }

                        setOtherCommercialDropdownPos({
                          top: rect.bottom + 4,
                          left,
                          width: DROPDOWN_WIDTH,
                        });

                        const wasOpen = otherCommercialOpen;
                        closeAllDropdowns();

                        setTimeout(() => {
                          setOtherCommercialOpen(!wasOpen);
                        }, 0);
                      }}
                      className={FILTER_PILL_BUTTON}
                    >
                      <span className="block truncate text-left">
                        {otherCommercialType.length > 0
                          ? otherCommercialType.join(", ")
                          : "Other Commercial Type"}
                      </span>

                      <RiArrowDropDownLine className="absolute text-2xl -translate-y-1/2 pointer-events-none right-2.5 top-1/2 text-[#D61F45]" />
                    </button>

                    {otherCommercialOpen &&
                      createPortal(
                        <div
                          className="fixed z-[99999] bg-white border rounded-md shadow-lg"
                          style={{
                            top: otherCommercialDropdownPos.top,
                            left: otherCommercialDropdownPos.left,
                            width: otherCommercialDropdownPos.width,
                          }}
                        >
                          <div className="sticky top-0 flex justify-end p-2 bg-white border-b">
                            <button
                              onClick={() => setOtherCommercialOpen(false)}
                              className="p-1 rounded hover:bg-gray-100"
                            >
                              <IoClose size={20} />
                            </button>
                          </div>

                          {otherCommercialOptions.map((option) => (
                            <label
                              key={option}
                              className="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-gray-100"
                            >
                              <input
                                type="checkbox"
                                checked={otherCommercialType.includes(option)}
                                onChange={() =>
                                  setOtherCommercialType((prev) =>
                                    prev.includes(option)
                                      ? prev.filter((i) => i !== option)
                                      : [...prev, option],
                                  )
                                }
                              />
                              <span>{option}</span>
                            </label>
                          ))}

                          <div className="sticky bottom-0 flex gap-2 p-2 bg-white border-t">
                            <button
                              onClick={() => setOtherCommercialType([])}
                              className="w-1/2 py-2 border rounded-md"
                            >
                              Clear
                            </button>

                            <button
                              onClick={() => setOtherCommercialOpen(false)}
                              className="w-1/2 py-2 text-white bg-rose-500 rounded-md"
                            >
                              Done
                            </button>
                          </div>
                        </div>,
                        document.body,
                      )}
                  </div>
                )}
            </div>
          </div>{/* /NEW white pill bar */}
        </div>

        {/* Action Buttons */}
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 sm:px-6 mt-4 mb-3">
          <h2 className="min-w-0 text-lg sm:text-2xl font-bold text-gray-900">
            <span className="text-[#D61F45]">{totalResults}</span> Results
            <span className="mx-3 text-gray-400">|</span>
            <span>
              {getResultsTitle({
                bhkType,
                propertyType,
                propertyType2,
                buildingType,
                postedBy,
                filtersApplied,
              })}
            </span>
          </h2>

          <div className="flex flex-1 sm:flex-none flex-wrap gap-2 sm:gap-4">
            <button
              onClick={handleButtonClick}
              className="flex-1 sm:flex-none sm:w-40 px-4 py-2.5 sm:p-3 text-sm sm:text-base whitespace-nowrap my-border rounded-full text-white bg-[#D61F45] font-semibold shadow-sm hover:bg-[#B91C3C] hover:shadow-md transition-all duration-200"
            >
              {filtersApplied ? "Reset Filters" : "Apply Filter"}
            </button>

            <button
              onClick={handleSaveSearch}
              className="flex-1 sm:flex-none sm:w-40 px-4 py-2.5 sm:p-3 text-sm sm:text-base whitespace-nowrap my-border rounded-full text-[#D61F45] bg-white border border-[#D61F45] font-semibold hover:bg-[#D61F45] hover:text-white transition-all duration-200"
            >
              Save Search
            </button>
          </div>
        </div>
      </div>

      {/* Main Content */}
      {/* UI ONLY: clean white listing background, per the reference. */}
      <div className="flex flex-col p-1 space-y-4 sm:p-6 bg-white rounded-xl">
        <div className="flex-grow">
          {/* ============ MODIFIED: COLUMN ORDER ============
              Was `sm:flex-row-reverse`, which pushed the PROPERTY LIST (first in the
              DOM) to the right and the MAP to the left. Now `sm:flex-row`, so the
              DOM order is the visual order:
                  1st child = PROPERTY LIST  -> LEFT   (~54%, flex-1)
                  2nd child = GOOGLE MAP     -> RIGHT  (~46%)
              This one word is the only thing that controls the sides.
              `items-start` lets the sticky map hold its own height instead of being
              stretched to the list's height. */}
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:gap-5">
            {/* ============ MODIFIED: LEFT SECTION — PROPERTY LISTINGS (~54%) ============
                `flex-1 min-w-0` takes whatever the map leaves, i.e. ~54% on desktop.
                The card grid, the data, and every handler inside are unchanged. */}
            <div
              className="z-10 flex-1 min-w-0 w-full p-4 bg-white border border-[#F1D9DF] rounded-2xl shadow-[0_2px_14px_rgba(17,24,39,0.05)] no-scrollbar"
              style={{ scrollbarWidth: "none" }}
            >
              {/* Left: Properties */}
              <div className="grid grid-cols-1 gap-6 xl:grid-cols-2 items-stretch">

                {getDisplayProperties().length > 0 ? (
                  getDisplayProperties()
                    .filter((property) => property.available_status !== "Sold")
                    .map((property) => {
                      let distance = null;
                      if (userLocation && property.latitude && property.longitude) {
                        distance = calculateDistance(
                          parseFloat(userLocation.latitude),
                          parseFloat(userLocation.longitude),
                          parseFloat(property.latitude),
                          parseFloat(property.longitude),
                        ).toFixed(1);
                      }

                      const area = property.address_area || "";
                      const city = property.city_name || "";

                      const propLocation = area
                        .toLowerCase()
                        .includes(city.toLowerCase())
                        ? area
                        : `${area}, ${city}`;

                      const type =
                        property.property_type === "Office"
                          ? "Office Space"
                          : property.property_type === "Retail"
                            ? "Retail Space"
                            : property.property_type || "";

                      const category = property.property_category_type || "";

                      const subtitle = (() => {
                        if (
                          category === "Commercial Buy" ||
                          category === "Commercial Lease"
                        ) {
                          return `${type} for ${category === "Commercial Buy" ? "Sale" : "Lease"
                            } in ${propLocation}`;
                        }

                        if (
                          category.includes("PG") ||
                          category.includes("Co-Living") ||
                          category.includes("Coliving")
                        ) {
                          return `${type} for Rent in ${propLocation}`;
                        }

                        const action = category === "Buy" ? "Sale" : category;

                        return `${property.bhk_type} ${type} for ${action} in ${propLocation}`;
                      })();

                      /* NEW (UI only): the real image list for this card, built
                         from cover_image + property_images -- nothing invented.
                         Used by the photo counter below. */
                      const cardImages = [
                        property.cover_image,
                        ...(property.property_images || []).map((i) => i?.image),
                      ].filter(Boolean);

                      return (
                        <div
                          key={property._id}
                          className={`shadow-md rounded-2xl overflow-hidden flex flex-col h-full w-full max-w-full min-w-0 box-border block no-underline hover:no-underline ${hoveredPropertyId === property._id
                            ? "bg-green-200"
                            : ""
                            }`}
                          onMouseEnter={() =>
                            setHoveredPropertyId(property._id)
                          }
                          onMouseLeave={() => setHoveredPropertyId(null)}
                        >
                          {/* ===== IMAGE WRAPPER (relative) — badges are positioned
                               relative to THIS element only, so they always sit
                               inside the image, exactly like the reference design ===== */}
                          <div className="relative w-full overflow-hidden rounded-t-2xl flex-shrink-0">
                            <Link
                              to={`/propertydetails/${property._id}`}
                              className="block overflow-hidden no-underline bg-white hover:no-underline"
                            >
                              {1 + (property?.property_images?.length || 0) >
                                1 ? (
                                <Slider
                                  key={`${property._id}-${activeIndexes[property._id] || 0}`}
                                  dots
                                  infinite
                                  speed={500}
                                  slidesToShow={1}
                                  slidesToScroll={1}
                                  arrows
                                  autoplay
                                  autoplaySpeed={2000}
                                  beforeChange={(current, next) =>
                                    setActiveIndexes((prev) => ({
                                      ...prev,
                                      [property._id]: next,
                                    }))
                                  }
                                  initialSlide={
                                    activeIndexes[property._id] || 0
                                  }
                                  customPaging={(i) => {
                                    const activeSlide =
                                      activeIndexes[property._id] || 0;
                                    const totalImages =
                                      1 +
                                      (property?.property_images?.length || 0);
                                    const isActive =
                                      i === activeSlide % totalImages;
                                    return (
                                      <div
                                        style={{
                                          width: "11px",
                                          height: "11px",
                                          boxShadow: "0 1px 3px rgba(0,0,0,0.35)",
                                          borderRadius: "50%",
                                          background: isActive
                                            ? "#D61F45"
                                            : "rgba(255,255,255,0.95)",
                                          margin: "0 5px",
                                          cursor: "pointer",
                                        }}
                                      />
                                    );
                                  }}
                                  appendDots={(dots) => {
                                    const totalImages =
                                      1 +
                                      (property?.property_images?.length || 0);
                                    const visibleDots = dots.slice(
                                      0,
                                      totalImages,
                                    );
                                    return (
                                      <div
                                        style={{
                                          position: "absolute",
                                          bottom: "10px",
                                          left: "50%",
                                          transform: "translateX(-50%)",
                                          display: "flex",
                                          justifyContent: "center",
                                          width: "100%",
                                        }}
                                      >
                                        {visibleDots}
                                      </div>
                                    );
                                  }}
                                  className="rounded-t-2xl"
                                >
                                  {/* First slide: cover image */}
                                  <div key={`cover-${property._id}`}>
                                    <img
                                      src={property.cover_image}
                                      alt="Cover"
                                      className="w-full aspect-video object-cover rounded-t-2xl"
                                    />
                                  </div>

                                  {/* Other property images */}
                                  {(property?.property_images || []).map(
                                    (imgObj) => (
                                      <div key={imgObj._id}>
                                        <img
                                          src={imgObj.image}
                                          alt="Property"
                                          className="w-full aspect-video object-cover rounded-t-2xl"
                                        />
                                      </div>
                                    ),
                                  )}
                                </Slider>
                              ) : (
                                // Just one image — no slider
                                <div>
                                  <img
                                    src={property.cover_image}
                                    alt="Cover"
                                    className="w-full aspect-video object-cover rounded-t-2xl"
                                  />
                                </div>
                              )}
                            </Link>
                            {/* ============ MODIFIED: IMAGE OVERLAY ============
                                Rebuilt to match the other two dashboards. Every badge
                                keeps its ORIGINAL condition -- admin_approval ===
                                "Approved", construction_status, mark_as_featured,
                                virtual_tour_availability and the getCategoryBadge()
                                result are unchanged; only position and styling are
                                new. The heart keeps its accessToken guard and both
                                removeFromFavorites / addToFavorites calls. */}

                            {/* TOP-LEFT: Featured, then Verified, then Ready to Move. */}
                            <div className="absolute z-20 flex flex-col items-start gap-1.5 top-3 left-3 max-w-[60%]">
                              {String(property.mark_as_featured).trim().toLowerCase() === "yes" && (
                                <span className="flex items-center gap-1.5 px-3.5 py-1.5 text-[11px] sm:text-xs font-bold text-[#16233B] rounded-full shadow-lg bg-[#F5C518]">
                                  <Crown size={13} className="fill-[#16233B] text-[#16233B]" />
                                  Featured
                                </span>
                              )}

                              {property.admin_approval === "Approved" && (
                                <span className="flex items-center gap-1 px-2.5 py-1 text-[10px] sm:text-[11px] font-semibold text-white rounded-full shadow-md bg-[#16A34A]">
                                  <ShieldCheck size={12} strokeWidth={2.5} className="text-white" />
                                  Verified
                                </span>
                              )}

                              {property.construction_status === "Ready to Move" && (
                                <span className="flex items-center gap-1 px-2.5 py-1 text-[10px] sm:text-[11px] font-semibold text-white rounded-full shadow-md bg-[#1E3A5F] whitespace-nowrap truncate">
                                  Get Best Deal
                                </span>
                              )}
                            </div>

                            {/* TOP-RIGHT: Virtual Tour + heart. */}
                            <div className="absolute z-20 flex items-center gap-2 top-3 right-3">
                              {property.virtual_tour_availability === "Yes" && (
                                <span className="flex items-center gap-1.5 px-3 py-2 text-[11px] sm:text-xs font-semibold text-white rounded-full bg-[#172033]/75 backdrop-blur-sm whitespace-nowrap">
                                  <PiCubeFocus className="text-base text-white flex-shrink-0" />
                                  <span className="hidden sm:inline">Virtual Tour</span>
                                </span>
                              )}

                              <button
                                type="button"
                                className="flex items-center justify-center flex-shrink-0 rounded-full w-10 h-10 bg-[#172033]/75 backdrop-blur-sm shadow transition-all duration-200 hover:bg-[#172033]/90 hover:scale-110"
                                onClick={(e) => {
                                  if (!accessToken) {
                                    setIsLoginModalOpen(true);
                                    return;
                                  }
                                  e.preventDefault();
                                  if (property.is_favorite) {
                                    removeFromFavorites(property.favorite_id);
                                  } else {
                                    addToFavorites(property._id);
                                  }
                                }}
                              >
                                <Heart
                                  size={19}
                                  stroke={property.is_favorite ? "none" : "white"}
                                  color={property.is_favorite ? "#D61F45" : "#ffffff"}
                                  fill={property.is_favorite ? "#D61F45" : "none"}
                                  strokeWidth={2}
                                />
                              </button>
                            </div>

                            {/* BOTTOM-LEFT: category pill, moved up from the old corner
                                ribbon. Its icon is derived from the same badgeText that
                                getCategoryBadge() already returns. */}
                            <div className="absolute z-20 bottom-3 left-3 max-w-[55%]">
                              {(() => {
                                const { badgeText, badgeColor } =
                                  getCategoryBadge(property);
                                if (!badgeText) return null;
                                const CatIcon = getCategoryIcon(badgeText);
                                return (
                                  <span
                                    className={`flex items-center gap-1.5 text-white text-[11px] sm:text-xs font-bold tracking-wide px-3.5 py-1.5 rounded-full shadow-lg max-w-full ${badgeColor}`}
                                  >
                                    <CatIcon size={14} strokeWidth={2.5} className="flex-shrink-0" />
                                    <span className="truncate">{badgeText}</span>
                                  </span>
                                );
                              })()}
                            </div>

                            {/* BOTTOM-RIGHT: photo counter -- derived from the real
                                image list, so it only renders with 2+ photos. */}
                            {cardImages.length > 1 && (
                              <span className="absolute z-20 bottom-3 right-3 flex items-center gap-1.5 px-2.5 py-1.5 text-[11px] font-semibold text-white rounded-lg bg-[#172033]/75 backdrop-blur-sm">
                                <Images size={14} />
                                {((activeIndexes[property._id] || 0) % cardImages.length) + 1}/
                                {cardImages.length}
                              </span>
                            )}
                          </div>
                          {/* ===== END IMAGE WRAPPER ===== */}

                          {/* Property Details */}
                          <div className="flex flex-col flex-1 min-w-0 w-full p-2.5 xs:p-3 sm:p-4 text-black bg-white overflow-hidden">
                            <div className="flex items-start justify-between gap-1.5 sm:gap-3 mb-0 min-w-0 flex-wrap xs:flex-nowrap">
                              <h3
                                className="flex-1 min-w-0 m-0 text-sm xs:text-base sm:text-lg font-semibold leading-5 sm:leading-6 text-gray-900 truncate whitespace-nowrap overflow-hidden text-ellipsis"
                                title={property.property_name}
                              >
                                {property.property_name || "N/A"}
                              </h3>

                              <span
                                className="flex-shrink-0 m-0 text-[11px] sm:text-xs font-semibold leading-none text-[#D61F45] bg-[#FDE8EC] px-3 py-1.5 rounded-full whitespace-nowrap"
                                title={property.furnished_type}
                              >
                                {property.furnished_type || "Un-Furnished"}
                              </span>
                            </div>
                            <p
                              className="mt-1 mb-1.5 text-sm leading-5 text-[#64748B] truncate min-w-0"
                              title={subtitle}
                            >
                              <FaMapMarkerAlt className="inline-block mr-1.5 text-[#D61F45] align-[-2px]" />
                              {subtitle}
                            </p>
                            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1 sm:gap-2 mb-1 min-w-0">
                              {/* Left Side */}
                              <div className="flex items-center flex-wrap gap-1.5 sm:gap-2 min-w-0">
                                <span className="text-lg xs:text-xl sm:text-2xl font-extrabold text-[#D61F45] whitespace-nowrap">
                                  ₹{" "}
                                  {property.property_category_type === "Rent" ||
                                    property.property_category_type === "PG/Co-living"
                                    ? formatPrice(property.rent).replace("₹ ", "")
                                    : formatPrice(property.property_price).replace("₹ ", "")}
                                </span>

                                {(property.property_category_type ===
                                  "Rent" || property.property_category_type === "PG/Co-living") && (
                                    <span className="text-xs sm:text-sm text-gray-500 whitespace-nowrap">
                                      / {property.rent_duration || "Per Month"}
                                    </span>
                                  )}

                                {/* Ready to Move - Keep close to price */}
                                {property.property_category_type?.includes("Buy") &&
                                  property.possession_status === "Ready To Move" && (
                                    <div className="flex items-center gap-2 px-2 py-1 text-white border rounded-full bg-[#D61F45] border-[#D61F45] sm:px-3 flex-shrink-0">
                                      <MdApartment className="text-base text-white flex-shrink-0" />
                                      <span className="text-xs font-semibold text-white whitespace-nowrap">
                                        Get Best Deal
                                      </span>
                                    </div>
                                  )}
                              </div>

                              {/* Right Side */}
                              <div className="text-xs sm:text-sm font-medium whitespace-nowrap flex-shrink-0">
                                {(property.property_category_type ===
                                  "Rent" || property.property_category_type === "PG/Co-living") && (
                                    <>
                                      <span className="text-gray-500">
                                        Deposit:
                                      </span>
                                      <span className="ml-1 font-semibold">
                                        ₹{" "}
                                        {property.custom_deposit_amount?.toLocaleString(
                                          "en-IN",
                                        )}
                                      </span>
                                    </>
                                  )}

                                {property.property_category_type?.includes(
                                  "Buy",
                                ) &&
                                  property.possession_status !==
                                  "Ready To Move" &&
                                  property.possession_date && (
                                    <>
                                      <span className="text-gray-500">
                                        Possession:
                                      </span>
                                      <span className="ml-1 font-semibold">
                                        {new Date(
                                          property.possession_date,
                                        ).toLocaleDateString("en-IN")}
                                      </span>
                                    </>
                                  )}
                              </div>
                            </div>
                            {/* Features Row */}
                            <div className="grid grid-cols-3 gap-x-0.5 py-2 sm:py-3 border-t border-b border-[#E2E8F0] min-w-0">
                              {/* First Column */}
                              <div className="flex items-center gap-1 px-0.5 min-w-0">
                                <MdApartment className="text-[18px] text-[#1E3A5F] flex-shrink-0" />

                                <div className="flex flex-col justify-center min-w-0">
                                  <p className="m-0 text-[11px] sm:text-xs font-semibold leading-4 truncate text-[#172033]">
                                    {property.building_type === "Commercial"
                                      ? property.property_type === "Office"
                                        ? "Office Space"
                                        : property.property_type === "Retail"
                                          ? "Retail Space"
                                          : property.property_type
                                      : property.property_category_type?.includes(
                                        "PG",
                                      )
                                        ? `${property.bathroom || 0} Bathrooms`
                                        : property.bhk_type}
                                  </p>

                                  <p className="m-0 text-[10px] leading-4 text-[#64748B] truncate">
                                    {property.building_type === "Commercial"
                                      ? "Property Type"
                                      : property.property_category_type?.includes(
                                        "PG",
                                      )
                                        ? "Bathrooms"
                                        : property.property_type}
                                  </p>
                                </div>
                              </div>

                              {/* Second Column */}
                              <div className="flex items-center gap-1 px-0.5 border-l border-gray-200 min-w-0">
                                {property.property_category_type?.includes(
                                  "PG",
                                ) ? (
                                  <FaUser className="text-[16px] text-[#1E3A5F] flex-shrink-0" />
                                ) : (
                                  <FaBath className="text-[16px] text-[#1E3A5F] flex-shrink-0" />
                                )}

                                <div className="flex flex-col justify-center min-w-0">
                                  <p className="m-0 text-[11px] sm:text-xs font-semibold leading-4 truncate text-[#172033]">
                                    {property.property_category_type?.includes(
                                      "PG",
                                    )
                                      ? property.available_for
                                      : `${property.bathroom || 0} Baths`}
                                  </p>

                                  <p className="m-0 text-[10px] leading-4 text-[#64748B] truncate">
                                    {property.property_category_type?.includes(
                                      "PG",
                                    )
                                      ? "Available For"
                                      : "Bathrooms"}
                                  </p>
                                </div>
                              </div>

                              {/* Third Column */}
                              <div className="flex items-center gap-1 px-0.5 border-l border-gray-200 min-w-0">
                                <RiRuler2Line className="text-[18px] text-[#1E3A5F] flex-shrink-0" />

                                <div className="flex flex-col justify-center min-w-0">
                                  <p className="m-0 text-[11px] sm:text-xs font-semibold leading-4 truncate text-[#172033]">
                                    {property.area} {property.area_in}
                                  </p>

                                  <p className="m-0 text-[10px] leading-4 text-[#64748B] truncate">
                                    Built Up Area
                                  </p>
                                </div>
                              </div>
                            </div>
                            {/* Divider */}
                            <hr className="my-1 border-gray-100" />

                            {/* Row 5 : Posted By | Days | Distance | Share */}
                            <div className="flex items-center justify-between gap-2 pt-1 pb-2 text-xs sm:text-[13px] text-gray-600 flex-nowrap min-w-0 overflow-hidden">
                              {/* Left */}
                              <div className="flex items-center flex-nowrap min-w-0 gap-x-2 overflow-hidden">
                                {/* Posted By */}
                                <div className="flex items-center min-w-0 flex-shrink">
                                  <AiOutlineClockCircle className="mr-1 text-[15px] text-gray-700 flex-shrink-0" />
                                  <span className="truncate min-w-0 whitespace-nowrap overflow-hidden text-ellipsis">
                                    Posted by {property.user_type || "Owner"}
                                  </span>
                                </div>

                                {/* Dot */}
                                <span className="text-gray-400 hidden xs:inline flex-shrink-0">•</span>

                                {/* Days */}
                                <span className="whitespace-nowrap flex-shrink-0">
                                  {property.days_since_created
                                    ? `${property.days_since_created} days ago`
                                    : "Recently"}
                                </span>

                                {/* Distance */}
                                {distance && (
                                  <>
                                    <span className="text-gray-400 hidden xs:inline flex-shrink-0">
                                      •
                                    </span>

                                    <div className="flex items-center whitespace-nowrap flex-shrink-0">
                                      <FaMapMarkerAlt className="mr-1 text-[#D61F45] flex-shrink-0" />
                                      {distance} km from you
                                    </div>
                                  </>
                                )}
                              </div>

                              {/* Share */}
                              <FontAwesomeIcon
                                icon={faShareNodes}
                                className="ml-2 text-[17px] text-gray-500 transition-colors cursor-pointer hover:text-blue-500 flex-shrink-0"
                                onClick={(e) => {
                                  e.preventDefault();
                                  e.stopPropagation();
                                  openShareModal1(
                                    `${window.location.origin}/propertydetails/${property._id}`,
                                    property._id,
                                  );
                                }}
                              />
                            </div>

                            {/* Row 6 : Owner Details */}
                            {/* Row 6 : Owner Details */}
                            <div className="flex flex-nowrap items-center justify-between gap-1.5 xs:gap-2 p-2.5 mt-auto min-w-0 w-full overflow-hidden rounded-xl bg-[#FDF5F7] border border-[#F7E3E9]">
                              {/* Left Side */}
                              <div className="flex items-center min-w-0 flex-1 overflow-hidden">
                                {/* Avatar */}
                                <div className="flex items-center justify-center flex-shrink-0 w-7 h-7 xs:w-8 xs:h-8 sm:w-9 sm:h-9 md:w-10 md:h-10 overflow-hidden rounded-full bg-blue-100">
                                  {property.property_owner_image &&
                                    !property.property_owner_image.includes(
                                      "default_profile",
                                    ) ? (
                                    <>
                                      <img
                                        src={`${process.env.REACT_APP_API_URL}/media/${property.property_owner_image}`}
                                        alt={
                                          property.connect_to_name || "Owner"
                                        }
                                        className="object-cover w-full h-full rounded-full"
                                        onError={(e) => {
                                          e.target.style.display = "none";
                                          e.target.nextSibling.style.display =
                                            "flex";
                                        }}
                                      />

                                      {/* Fallback */}
                                      <div className="items-center justify-center hidden w-full h-full">
                                        <AiOutlineUser className="text-xl sm:text-2xl text-blue-600" />
                                      </div>
                                    </>
                                  ) : (
                                    <div className="flex items-center justify-center w-full h-full">
                                      <AiOutlineUser className="text-xl sm:text-2xl text-blue-600" />
                                    </div>
                                  )}
                                </div>

                                {/* Name & User Type */}
                                <div className="flex flex-col justify-center min-w-0 flex-1 ml-2 sm:ml-3 leading-tight overflow-hidden">
                                  <span
                                    className="block min-w-0 max-w-full truncate whitespace-nowrap overflow-hidden text-ellipsis text-xs sm:text-sm font-semibold text-gray-900"
                                    title={property.connect_to_name}
                                  >
                                    {property.connect_to_name || "Owner"}
                                  </span>

                                  <span className="block min-w-0 max-w-full truncate whitespace-nowrap overflow-hidden text-ellipsis text-[10px] sm:text-xs text-gray-500">
                                    {property.user_type || "Owner"}
                                  </span>
                                </div>
                              </div>
                              {/* RIGHT SIDE - Buttons */}
                              <div className="flex items-center gap-1 xs:gap-1.5 sm:gap-2 flex-nowrap flex-shrink-0">
                                {/* Contact */}
                                <div
                                  className="flex items-center justify-center min-w-[3.25rem] xs:min-w-[3.75rem] sm:w-20 h-7 xs:h-8 sm:h-9 text-[10px] xs:text-[11px] sm:text-sm font-semibold text-white rounded-lg cursor-pointer bg-[#D61F45] hover:bg-[#B91C3C] transition-colors whitespace-nowrap px-1.5 sm:px-2 flex-shrink-0"
                                  onClick={() => handleContactClick(property)}
                                >
                                  Contact
                                </div>

                                {/* WhatsApp */}
                                <a
                                  href={`https://wa.me/91${property.connect_to_no}?text=${encodeURIComponent("Hello, I am interested in your property")}`}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  onClick={(e) => e.stopPropagation()}
                                  className="flex items-center justify-center w-8 h-8 sm:w-9 sm:h-9 flex-shrink-0 text-white bg-green-500 rounded-lg hover:bg-green-600"
                                >
                                  <FaWhatsapp />
                                </a>

                                {/* Call */}
                                <a
                                  href={`tel:+91${property.connect_to_no}`}
                                  onClick={(e) => e.stopPropagation()}
                                  className="flex items-center justify-center w-8 h-8 sm:w-9 sm:h-9 flex-shrink-0 rounded-lg bg-blue-500 text-white hover:bg-blue-600"
                                >
                                  <FaPhoneAlt className="text-sm sm:text-base" />
                                </a>
                              </div>
                            </div>
                          </div>
                        </div>
                      );
                    })
                ) : (
                  <div className="text-center text-black">
                    <p>No properties available at the moment.</p>
                  </div>
                )}
              </div>

              {isContactModalOpen && selectedProperty && (
                <ContactDetails
                  fullName={
                    freeViewCount <= 0 && paidViewCount <= 0
                      ? `****${selectedProperty.connect_to_name?.slice(-1) || "N/A"}`
                      : selectedProperty.connect_to_name || "N/A"
                  }
                  mobile={
                    freeViewCount <= 0 && paidViewCount <= 0
                      ? `*******${selectedProperty.connect_to_no?.slice(-3) || "000"}`
                      : selectedProperty.connect_to_no || "N/A"
                  }
                  showUpgradePrompt={showUpgradePrompt}
                  onClose={() => setIsContactModalOpen(false)}
                />
              )}

              {/* Pagination */}
              {totalPages > 1 && (
                <div className="flex flex-wrap items-center justify-center gap-1.5 sm:gap-2 mt-6 mb-2">
                  <button
                    onClick={() =>
                      setCurrentPage((prev) => Math.max(prev - 1, 1))
                    }
                    disabled={currentPage === 1}
                    className={`w-9 h-9 flex items-center justify-center rounded-full border border-[#E5E7EB] bg-white text-[#16233B] transition-all duration-200 hover:bg-[#D61F45] hover:border-[#D61F45] hover:text-white hover:shadow-[0_2px_8px_rgba(214,31,69,0.35)] disabled:hover:bg-white disabled:hover:text-[#16233B] disabled:hover:border-[#E5E7EB] disabled:hover:shadow-none
          ${currentPage === 1 ? "opacity-50 cursor-not-allowed" : ""}`}
                  >
                    <MdOutlineNavigateBefore className="text-xl" />
                  </button>

                  {getPaginationRange().map((page, index) => (
                    <button
                      key={index}
                      onClick={() =>
                        typeof page === "number" && setCurrentPage(page)
                      }
                      className={`text-sm transition-all duration-200 ${currentPage === page
                        ? "rounded-full w-9 h-9 flex items-center justify-center font-semibold text-white bg-[#D61F45] border border-[#D61F45] shadow-[0_2px_8px_rgba(214,31,69,0.35)]"
                        : page === "..."
                          ? "w-6 h-9 flex items-center justify-center text-[#64748B] cursor-default select-none"
                          : "rounded-full w-9 h-9 flex items-center justify-center font-medium text-[#16233B] bg-white border border-[#E5E7EB] hover:bg-[#D61F45] hover:text-white hover:border-[#D61F45] hover:shadow-[0_2px_8px_rgba(214,31,69,0.35)]"
                        }`}
                    >
                      {page}
                    </button>
                  ))}

                  <button
                    onClick={() =>
                      setCurrentPage((prev) => Math.min(prev + 1, totalPages))
                    }
                    disabled={currentPage === totalPages}
                    className={`w-9 h-9 flex items-center justify-center rounded-full border border-[#E5E7EB] bg-white text-[#16233B] transition-all duration-200 hover:bg-[#D61F45] hover:border-[#D61F45] hover:text-white hover:shadow-[0_2px_8px_rgba(214,31,69,0.35)] disabled:hover:bg-white disabled:hover:text-[#16233B] disabled:hover:border-[#E5E7EB] disabled:hover:shadow-none
          ${currentPage === totalPages ? "opacity-50 cursor-not-allowed" : ""}`}
                  >
                    <MdOutlineNavigateNext className="text-xl" />
                  </button>
                </div>
              )}
            </div>

            {/* ============ MODIFIED: RIGHT SECTION — GOOGLE MAP (~46%) ============
                BUG FIXED: this className used to read `lg:w-[560px]]` — a stray second
                "]" — which is not a valid Tailwind arbitrary value, so NO class was
                generated at all and the map silently fell back to md:w-1/2.
                Now an explicit `lg:w-[46%]` (with `lg:flex-none` so flex can't shrink
                it), which is the width the reference calls for.
                sticky + h-screen are unchanged, so the map stays in view while the
                list scrolls. MapContainer, TileLayer, every Marker, Popup and
                price label inside are untouched. */}
            <div className="flex sticky top-0 w-full sm:w-3/4 md:w-1/2 lg:w-[46%] lg:flex-none h-screen overflow-hidden bg-white border border-[#F1D9DF] rounded-2xl shadow-[0_2px_14px_rgba(17,24,39,0.05)]">
              {loading ? (
                <p>Loading properties...</p>
              ) : (
                /* ============ FIX: GREY TILES AT HIGH ZOOM ============
                   maxZoom caps the map itself and Leaflet greys out its own "+"
                   control once the limit is reached, so the user cannot zoom past
                   the point where tiles exist. minZoom stops the map unzooming to
                   a repeating world. zoomSnap/zoomDelta are pinned to whole steps
                   so no fractional zoom level is ever requested. minHeight keeps
                   the container from collapsing if its parent ever has no height.
                   center, zoom, scrollWheelZoom, ref and the hover wheel-zoom
                   handlers are unchanged. */
                <MapContainer
                  center={getMapCenter()}
                  zoom={12}
                  scrollWheelZoom={false}
                  maxZoom={18}
                  minZoom={4}
                  zoomSnap={1}
                  zoomDelta={1}
                  className="map-container"
                  style={{ width: "100%", height: "100%", minHeight: "400px" }}
                >
                  <ScrollWheelZoomOnHover />
                  {/* ============ MODIFIED: MAP TILES ============
                      The original "World_Topo_Map" is a topographic basemap whose
                      roads and place names are deliberately muted -- that is why
                      the map read as washed out. Same host, same {z}/{y}/{x} order,
                      same no-API-key access, but the STREET basemap, so roads and
                      labels read clearly like a normal city map.
                      (A CARTO URL was tried here first; CARTO now requires an API
                      key and renders an "API KEY REQUIRED" watermark without one.)
                      MapContainer, every Marker, Popup, zoom control and the
                      wheel-zoom handlers are untouched. */}
                  {/* ============ FIX: GREY TILES AT HIGH ZOOM ============
                      CAUSE: this layer had maxZoom={19} and NO maxNativeZoom, so
                      Leaflet requested real z18/z19 tiles. Where Esri has no street
                      data at that zoom it answers with a grey "Map data not yet
                      available" image and HTTP 200 -- a valid response, so Leaflet
                      cannot treat it as an error and paints it like any other tile.
                      The price markers stayed visible because they live in their own
                      pane, which is exactly the symptom that was reported.

                      FIX: maxNativeZoom is the deepest zoom Leaflet will actually
                      REQUEST. Past it, it scales up the z17 tiles rather than asking
                      for tiles that may not exist -- so the map stays a real map.
                      maxZoom sits one step above, making the deepest view a 2x
                      upscale at worst: slightly soft, never grey. */}
                  <TileLayer
                    url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}"
                    maxNativeZoom={17}
                    maxZoom={18}
                    minZoom={4}
                    attribution="Tiles &copy; Esri"
                  />
                  {properties
                    .filter((property) => {
                      const lat = Number(property.latitude);
                      const lng = Number(property.longitude);

                      return Number.isFinite(lat) && Number.isFinite(lng);
                    })
                    .map((property) => (
                      <Marker
                        key={property._id}
                        position={[
                          Number(property.latitude),
                          Number(property.longitude),
                        ]}
                        icon={createCustomIcon(
                          property,
                          property._id === activePropertyId ||
                          property._id === hoveredPropertyId,
                        )}
                        eventHandlers={{
                          mouseover: () => setHoveredPropertyId(property._id),
                          mouseout: () => setHoveredPropertyId(null),
                        }}
                      >
                        <Popup>
                          <div className="w-full sm:w-[300px] relative">
                            {/* Heart Button */}
                            <button
                              className="absolute z-10 top-2 right-2"
                              onClick={(e) => {
                                e.preventDefault();
                                if (property.is_favorite) {
                                  removeFromFavorites(property.favorite_id);
                                } else {
                                  addToFavorites(property._id);
                                }
                              }}
                            >
                              <Heart
                                size={18}
                                color={property.is_favorite ? "red" : "white"}
                                fill={property.is_favorite ? "red" : "white"}
                              />
                            </button>

                            {/* Slider Implementation */}
                            <div className="relative">
                              <img
                                src={
                                  propertyImages[currentIndex]?.image
                                    ? `${process.env.REACT_APP_API_URL}${propertyImages[currentIndex]?.image}`
                                    : `${property.cover_image}`
                                }
                                alt={`Property Image ${currentIndex + 1}`}
                                className="w-full h-[200px] object-cover"
                              />
                              <button
                                onClick={(e) => {
                                  e.stopPropagation();
                                  handlePrev();
                                }}
                                className="absolute p-1 transform -translate-y-1/2 bg-white rounded top-1/2 left-1 pe-2"
                              >
                                <b>&#x3008;</b>
                              </button>
                              <button
                                onClick={(e) => {
                                  e.stopPropagation();
                                  handleNext();
                                }}
                                className="absolute p-1 transform -translate-y-1/2 bg-white rounded top-1/2 right-1 ps-2"
                              >
                                <b>&#x232A;</b>
                              </button>
                            </div>

                            {/* Property Info */}
                            <div className="px-2">
                              <div className="flex items-center justify-between text-lg font-semibold text-black">
                                <div className="flex items-center">
                                  <BiRupee className="mr-1 text-black bg-white" />
                                  <span>
                                    {property.property_category_type === "Rent"
                                      ? formatPrice(property.rent)
                                      : formatPrice(property.property_price)}
                                  </span>
                                </div>
                                <Link
                                  key={property._id}
                                  to={`/propertydetails/${property._id}`}
                                  className="block no-underline bg-white border-2 rounded-lg hover:no-underline"
                                >
                                  <button className="flex items-center text-white rounded-full btn btn-secondary">
                                    <b>
                                      <AiOutlineInfo />
                                    </b>
                                  </button>
                                </Link>
                              </div>
                              <div className="text-sm text-gray-600">
                                <p className="m-0">
                                  <strong>{property.bhk_type}</strong> |{" "}
                                  {property.city_name} | {property.area_sq} sq ft
                                </p>
                                <p className="m-0">{property.address}</p>
                              </div>
                            </div>
                          </div>
                        </Popup>
                      </Marker>
                    ))}
                </MapContainer>
              )}
            </div>
          </div>
        </div>
      </div>

      {isShareModalOpen && (
        <div className="absolute right-0 z-50">
          <ShareModal
            currentShareUrl={currentShareUrl}
            closeShareModal={handleCloseShareModal}
            copyLink={() => {
              const url = currentShareUrl;

              if (navigator.clipboard && window.isSecureContext) {
                navigator.clipboard
                  .writeText(url)
                  .then(() => alert("Link copied!"))
                  .catch((err) => {
                    console.error(err);
                    fallbackCopyTextToClipboard(url);
                  });
              } else {
                fallbackCopyTextToClipboard(url);
              }

              function fallbackCopyTextToClipboard(text) {
                const textArea = document.createElement("textarea");
                textArea.value = text;
                textArea.style.position = "fixed";
                textArea.style.left = "-9999px";
                document.body.appendChild(textArea);
                textArea.focus();
                textArea.select();

                try {
                  const successful = document.execCommand("copy");
                  alert(successful ? "Link copied!" : "Copy failed");
                } catch (err) {
                  console.error("Fallback: Could not copy text: ", err);
                  alert("Copy failed");
                }

                document.body.removeChild(textArea);
              }
            }}
          />
        </div>
      )}

      <Login1
        isOpen={isLoginModalOpen}
        onClose={() => setIsLoginModalOpen(false)}
        onSwitchToSignUp={() => {
          setIsLoginModalOpen(false);
          setIsSignUpModalOpen(true);
        }}
      />
      <SignUp1
        isOpen={isSignUpModalOpen}
        onClose={() => setIsSignUpModalOpen(false)}
        onSwitchToLogin={() => {
          setIsSignUpModalOpen(false);
          setIsLoginModalOpen(true);
        }}
      />
    </>
  );
};
export default AdvisorDashboard;