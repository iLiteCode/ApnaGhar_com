// Lightweight centralized translations (English / Marathi / Hindi) for customer-interface labels only.
// Database content (names, addresses, prices, descriptions) is never passed through here.
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useSite } from "../site/siteConfig";

export const LANG_KEY = "apnaghar_lang";
export const LANGUAGES = [
  { code: "en", label: "English", native: "English", htmlLang: "en" },
  { code: "mr", label: "Marathi", native: "मराठी", htmlLang: "mr" },
  { code: "hi", label: "Hindi", native: "हिंदी", htmlLang: "hi" },
];

const en = {
  // navbar
  forBuyers: "For Buyers", forTenants: "For Tenants", forOwners: "For Owners", forBuilders: "For Builders",
  downloadApp: "Download App", postProperty: "Post Property", postProject: "Post Project", free: "FREE",
  helpSupport: "Help & Support", notifications: "Notifications", noNotifications: "No new notifications",
  notificationsHint: "Updates about your properties and enquiries will appear here.", newCount: "new",
  shortlist: "Shortlisted Properties", compare: "Compare Properties", language: "Language", theme: "Theme",
  more: "More", menu: "Menu", closeMenu: "Close menu", account: "Account", login: "Login", close: "Close",
  contactUs: "Contact Us",
  // profile menu
  myAccount: "My Account", manageAccount: "Manage your ApnaGhar account", guest: "Guest",
  myProfile: "My Profile", myProperties: "My Properties", myProjects: "My Projects", savedProperties: "Saved Properties",
  recentlyViewed: "Recently Viewed", savedSearches: "Saved Searches", myEnquiries: "My Enquiries",
  scheduledVisits: "Scheduled Site Visits", mySubscription: "My Subscription", paymentHistory: "Payment History",
  accountSettings: "Account Settings", logout: "Logout", logoutTitle: "Are you sure?", logoutText: "You will be logged out!",
  logoutYes: "Yes, logout!", cancel: "Cancel", loginRequired: "Please login to continue",
  // shortlist
  savedProjects: "Saved Projects", properties: "Properties", projects: "Projects", viewDetails: "View Details",
  remove: "Remove", removeFromShortlist: "Remove from shortlist", noSavedProperties: "No saved properties yet",
  noSavedProjects: "No saved projects yet", noSavedHint: "Tap the heart on any listing to shortlist it.",
  loginToShortlist: "Login to see your shortlisted listings", viewAllSaved: "View all saved",
  removed: "Removed from shortlist", loading: "Loading…", retry: "Retry", loadError: "Could not load data.",
  // compare
  compareHint: "Select 2 to 4 listings of the same type to compare.", compareNow: "Compare Now", clearAll: "Clear All",
  addToCompare: "Add to Compare", removeFromCompare: "Remove from Compare", highlightDifferences: "Highlight Differences",
  searchListings: "Search listings to add…", addCurrent: "Add this listing", noCompare: "Nothing selected for comparison",
  compareMax: "You can compare up to 4 listings.", compareSameType: "Only listings of the same type can be compared.",
  compareDuplicate: "Already in your comparison.", compareMin: "Select at least 2 listings to compare.",
  notAvailable: "Not Available", loadNearby: "Load nearby connectivity", backToSelection: "Back to selection",
  rentNote: "Rental listings and sale listings are not compared on price.", monthly: "per month",
  selected: "selected", add: "Add", added: "Added", noResults: "No matching listings.",
  // compare fields
  fName: "Name", fImage: "Image", fPrice: "Price", fPricePerSqft: "Price per Sq.ft", fType: "Property Type",
  fConfig: "Configuration", fCarpet: "Carpet Area", fBuiltup: "Built-up Area", fBeds: "Bedrooms", fBaths: "Bathrooms",
  fFurnishing: "Furnishing", fParking: "Parking", fLift: "Lift", fStatus: "Status", fLocation: "Location",
  gBasic: "Basic Amenities", gSecurity: "Security & Safety Amenities", gSports: "Sports & Fitness Amenities",
  gLifestyle: "Lifestyle Amenities", gOther: "Other Amenities", nMetro: "Nearby Metro Stations", nBus: "Nearby Bus Stops",
  nSchool: "Nearby Schools", nHospital: "Nearby Hospitals", nIt: "Nearby IT Parks", nMall: "Nearby Shopping Malls",
  nConn: "Nearby Connectivity", nearestAway: "nearest", sections: "Details", listing: "Listing", project: "Project",
  // recent
  clearHistory: "Clear History", noRecent: "No recently viewed listings", noRecentHint: "Listings you open will appear here.",
  // theme
  light: "Light Mode", dark: "Dark Mode", system: "System Default", switchToDark: "Switch to Dark Mode", switchToLight: "Switch to Light Mode",
  chooseLanguage: "Choose language",
};

const mr = {
  forBuyers: "खरेदीदारांसाठी", forTenants: "भाडेकरूंसाठी", forOwners: "मालकांसाठी", forBuilders: "बिल्डरांसाठी",
  downloadApp: "अ‍ॅप डाउनलोड करा", postProperty: "मालमत्ता पोस्ट करा", postProject: "प्रकल्प पोस्ट करा", free: "मोफत",
  helpSupport: "मदत आणि सहाय्य", notifications: "सूचना", noNotifications: "नवीन सूचना नाहीत",
  notificationsHint: "तुमच्या मालमत्ता आणि चौकशींबद्दलच्या अपडेट्स येथे दिसतील.", newCount: "नवीन",
  shortlist: "निवडक मालमत्ता", compare: "मालमत्तांची तुलना", language: "भाषा", theme: "थीम",
  more: "अधिक", menu: "मेनू", closeMenu: "मेनू बंद करा", account: "खाते", login: "लॉगिन", close: "बंद करा",
  contactUs: "आमच्याशी संपर्क साधा",
  myAccount: "माझे खाते", manageAccount: "तुमचे ApnaGhar खाते व्यवस्थापित करा", guest: "पाहुणा",
  myProfile: "माझी प्रोफाइल", myProperties: "माझ्या मालमत्ता", myProjects: "माझे प्रकल्प", savedProperties: "जतन केलेल्या मालमत्ता",
  recentlyViewed: "अलीकडे पाहिलेले", savedSearches: "जतन केलेले शोध", myEnquiries: "माझ्या चौकशी",
  scheduledVisits: "नियोजित साइट भेटी", mySubscription: "माझे सबस्क्रिप्शन", paymentHistory: "पेमेंट इतिहास",
  accountSettings: "खाते सेटिंग्ज", logout: "लॉगआउट", logoutTitle: "तुम्हाला खात्री आहे का?", logoutText: "तुम्ही लॉगआउट व्हाल!",
  logoutYes: "होय, लॉगआउट करा!", cancel: "रद्द करा", loginRequired: "पुढे जाण्यासाठी कृपया लॉगिन करा",
  savedProjects: "जतन केलेले प्रकल्प", properties: "मालमत्ता", projects: "प्रकल्प", viewDetails: "तपशील पहा",
  remove: "काढा", removeFromShortlist: "निवडक यादीतून काढा", noSavedProperties: "अजून कोणतीही मालमत्ता जतन केलेली नाही",
  noSavedProjects: "अजून कोणताही प्रकल्प जतन केलेला नाही", noSavedHint: "कोणत्याही लिस्टिंगवरील हृदयावर टॅप करून ती जतन करा.",
  loginToShortlist: "निवडक लिस्टिंग पाहण्यासाठी लॉगिन करा", viewAllSaved: "सर्व जतन केलेले पहा",
  removed: "निवडक यादीतून काढले", loading: "लोड होत आहे…", retry: "पुन्हा प्रयत्न करा", loadError: "डेटा लोड करता आला नाही.",
  compareHint: "तुलनेसाठी एकाच प्रकारच्या २ ते ४ लिस्टिंग निवडा.", compareNow: "आता तुलना करा", clearAll: "सर्व काढा",
  addToCompare: "तुलनेत जोडा", removeFromCompare: "तुलनेतून काढा", highlightDifferences: "फरक हायलाइट करा",
  searchListings: "जोडण्यासाठी लिस्टिंग शोधा…", addCurrent: "ही लिस्टिंग जोडा", noCompare: "तुलनेसाठी काहीही निवडलेले नाही",
  compareMax: "तुम्ही जास्तीत जास्त ४ लिस्टिंगची तुलना करू शकता.", compareSameType: "फक्त एकाच प्रकारच्या लिस्टिंगची तुलना करता येते.",
  compareDuplicate: "ही लिस्टिंग आधीच तुलनेत आहे.", compareMin: "तुलनेसाठी किमान २ लिस्टिंग निवडा.",
  notAvailable: "उपलब्ध नाही", loadNearby: "जवळील कनेक्टिव्हिटी लोड करा", backToSelection: "निवडीकडे परत",
  rentNote: "भाड्याच्या आणि विक्रीच्या लिस्टिंगच्या किमतींची थेट तुलना केली जात नाही.", monthly: "प्रति महिना",
  selected: "निवडले", add: "जोडा", added: "जोडले", noResults: "जुळणाऱ्या लिस्टिंग नाहीत.",
  fName: "नाव", fImage: "प्रतिमा", fPrice: "किंमत", fPricePerSqft: "प्रति चौ.फूट किंमत", fType: "मालमत्तेचा प्रकार",
  fConfig: "कॉन्फिगरेशन", fCarpet: "कार्पेट क्षेत्र", fBuiltup: "बिल्ट-अप क्षेत्र", fBeds: "बेडरूम", fBaths: "बाथरूम",
  fFurnishing: "फर्निशिंग", fParking: "पार्किंग", fLift: "लिफ्ट", fStatus: "स्थिती", fLocation: "स्थान",
  gBasic: "मूलभूत सुविधा", gSecurity: "सुरक्षा सुविधा", gSports: "क्रीडा व फिटनेस सुविधा",
  gLifestyle: "लाइफस्टाइल सुविधा", gOther: "इतर सुविधा", nMetro: "जवळची मेट्रो स्थानके", nBus: "जवळचे बस थांबे",
  nSchool: "जवळच्या शाळा", nHospital: "जवळची रुग्णालये", nIt: "जवळचे आयटी पार्क", nMall: "जवळचे शॉपिंग मॉल",
  nConn: "जवळील कनेक्टिव्हिटी", nearestAway: "सर्वात जवळ", sections: "तपशील", listing: "लिस्टिंग", project: "प्रकल्प",
  clearHistory: "इतिहास साफ करा", noRecent: "अलीकडे पाहिलेली लिस्टिंग नाही", noRecentHint: "तुम्ही उघडलेल्या लिस्टिंग येथे दिसतील.",
  light: "लाइट मोड", dark: "डार्क मोड", system: "सिस्टम डिफॉल्ट", switchToDark: "डार्क मोडवर जा", switchToLight: "लाइट मोडवर जा",
  chooseLanguage: "भाषा निवडा",
};

const hi = {
  forBuyers: "खरीदारों के लिए", forTenants: "किरायेदारों के लिए", forOwners: "मालिकों के लिए", forBuilders: "बिल्डरों के लिए",
  downloadApp: "ऐप डाउनलोड करें", postProperty: "प्रॉपर्टी पोस्ट करें", postProject: "प्रोजेक्ट पोस्ट करें", free: "मुफ़्त",
  helpSupport: "सहायता और सपोर्ट", notifications: "सूचनाएं", noNotifications: "कोई नई सूचना नहीं",
  notificationsHint: "आपकी प्रॉपर्टी और पूछताछ से जुड़े अपडेट यहाँ दिखेंगे।", newCount: "नई",
  shortlist: "शॉर्टलिस्ट की गई प्रॉपर्टी", compare: "प्रॉपर्टी की तुलना", language: "भाषा", theme: "थीम",
  more: "और", menu: "मेनू", closeMenu: "मेनू बंद करें", account: "खाता", login: "लॉगिन", close: "बंद करें",
  contactUs: "हमसे संपर्क करें",
  myAccount: "मेरा खाता", manageAccount: "अपना ApnaGhar खाता प्रबंधित करें", guest: "अतिथि",
  myProfile: "मेरी प्रोफ़ाइल", myProperties: "मेरी प्रॉपर्टी", myProjects: "मेरे प्रोजेक्ट", savedProperties: "सहेजी गई प्रॉपर्टी",
  recentlyViewed: "हाल ही में देखे गए", savedSearches: "सहेजी गई खोजें", myEnquiries: "मेरी पूछताछ",
  scheduledVisits: "निर्धारित साइट विज़िट", mySubscription: "मेरी सदस्यता", paymentHistory: "भुगतान इतिहास",
  accountSettings: "खाता सेटिंग्स", logout: "लॉगआउट", logoutTitle: "क्या आप निश्चित हैं?", logoutText: "आप लॉगआउट हो जाएंगे!",
  logoutYes: "हाँ, लॉगआउट करें!", cancel: "रद्द करें", loginRequired: "आगे बढ़ने के लिए कृपया लॉगिन करें",
  savedProjects: "सहेजे गए प्रोजेक्ट", properties: "प्रॉपर्टी", projects: "प्रोजेक्ट", viewDetails: "विवरण देखें",
  remove: "हटाएं", removeFromShortlist: "शॉर्टलिस्ट से हटाएं", noSavedProperties: "अभी तक कोई प्रॉपर्टी सहेजी नहीं गई",
  noSavedProjects: "अभी तक कोई प्रोजेक्ट सहेजा नहीं गया", noSavedHint: "किसी भी लिस्टिंग के हार्ट पर टैप करके उसे शॉर्टलिस्ट करें।",
  loginToShortlist: "शॉर्टलिस्ट की गई लिस्टिंग देखने के लिए लॉगिन करें", viewAllSaved: "सभी सहेजे गए देखें",
  removed: "शॉर्टलिस्ट से हटाया गया", loading: "लोड हो रहा है…", retry: "पुनः प्रयास करें", loadError: "डेटा लोड नहीं हो सका।",
  compareHint: "तुलना के लिए एक ही प्रकार की 2 से 4 लिस्टिंग चुनें।", compareNow: "अभी तुलना करें", clearAll: "सभी हटाएं",
  addToCompare: "तुलना में जोड़ें", removeFromCompare: "तुलना से हटाएं", highlightDifferences: "अंतर हाइलाइट करें",
  searchListings: "जोड़ने के लिए लिस्टिंग खोजें…", addCurrent: "यह लिस्टिंग जोड़ें", noCompare: "तुलना के लिए कुछ भी चुना नहीं गया",
  compareMax: "आप अधिकतम 4 लिस्टिंग की तुलना कर सकते हैं।", compareSameType: "केवल एक ही प्रकार की लिस्टिंग की तुलना की जा सकती है।",
  compareDuplicate: "यह पहले से तुलना में है।", compareMin: "तुलना के लिए कम से कम 2 लिस्टिंग चुनें।",
  notAvailable: "उपलब्ध नहीं", loadNearby: "आस-पास की कनेक्टिविटी लोड करें", backToSelection: "चयन पर वापस जाएं",
  rentNote: "किराये और बिक्री की लिस्टिंग की कीमतों की सीधे तुलना नहीं की जाती।", monthly: "प्रति माह",
  selected: "चुने गए", add: "जोड़ें", added: "जोड़ा गया", noResults: "कोई मिलती-जुलती लिस्टिंग नहीं।",
  fName: "नाम", fImage: "छवि", fPrice: "कीमत", fPricePerSqft: "प्रति वर्ग फ़ुट कीमत", fType: "प्रॉपर्टी का प्रकार",
  fConfig: "कॉन्फ़िगरेशन", fCarpet: "कार्पेट एरिया", fBuiltup: "बिल्ट-अप एरिया", fBeds: "बेडरूम", fBaths: "बाथरूम",
  fFurnishing: "फर्निशिंग", fParking: "पार्किंग", fLift: "लिफ्ट", fStatus: "स्थिति", fLocation: "स्थान",
  gBasic: "बुनियादी सुविधाएं", gSecurity: "सुरक्षा सुविधाएं", gSports: "खेल और फिटनेस सुविधाएं",
  gLifestyle: "लाइफस्टाइल सुविधाएं", gOther: "अन्य सुविधाएं", nMetro: "आस-पास के मेट्रो स्टेशन", nBus: "आस-पास के बस स्टॉप",
  nSchool: "आस-पास के स्कूल", nHospital: "आस-पास के अस्पताल", nIt: "आस-पास के आईटी पार्क", nMall: "आस-पास के शॉपिंग मॉल",
  nConn: "आस-पास की कनेक्टिविटी", nearestAway: "निकटतम", sections: "विवरण", listing: "लिस्टिंग", project: "प्रोजेक्ट",
  clearHistory: "इतिहास साफ़ करें", noRecent: "हाल ही में देखी गई कोई लिस्टिंग नहीं", noRecentHint: "आपके द्वारा खोली गई लिस्टिंग यहाँ दिखेंगी।",
  light: "लाइट मोड", dark: "डार्क मोड", system: "सिस्टम डिफ़ॉल्ट", switchToDark: "डार्क मोड पर जाएं", switchToLight: "लाइट मोड पर जाएं",
  chooseLanguage: "भाषा चुनें",
};

const DICT = { en, mr, hi };

// null = this visitor has never chosen a language
const readLang = () => {
  try {
    const v = localStorage.getItem(LANG_KEY);
    return DICT[v] ? v : null;
  } catch (e) {
    return null;
  }
};

const I18nContext = createContext({ lang: "en", setLang: () => {}, t: (k) => en[k] || "" });

export const I18nProvider = ({ children }) => {
  const [chosen, setLangState] = useState(readLang);
  const { config, on } = useSite();
  const fallback = DICT[config?.regional?.default_language] ? config.regional.default_language : "en";
  const lang = on("language_selection") && chosen ? chosen : fallback;

  useEffect(() => {
    const l = LANGUAGES.find((x) => x.code === lang) || LANGUAGES[0];
    document.documentElement.setAttribute("lang", l.htmlLang);
  }, [lang]);

  const setLang = useCallback((code) => {
    if (!DICT[code]) return;
    try { localStorage.setItem(LANG_KEY, code); } catch (e) { /* ignore */ }
    setLangState(code);
  }, []);

  const value = useMemo(
    // a missing key falls back to English, never to the raw key
    () => ({ lang, setLang, t: (k) => DICT[lang][k] || en[k] || "" }),
    [lang, setLang],
  );
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
};

export const useI18n = () => useContext(I18nContext);
